#!/usr/bin/env python3
"""Media Pipeline Agent - run-folder management and QC gates for a
self-hosted media production pipeline.

Sanitized, standalone version of the agent tooling used in a real
self-hosted production system (Docker services, a self-hosted social
scheduler, local AI tooling, per-run folders and QC gates before
anything is published).

Standard library only. Stages, in order:

    assets -> voice -> animate -> edit -> review -> publish

Usage:
    python3 pipeline_agent.py init <runs-dir> <run-name>
    python3 pipeline_agent.py status <run-dir>
    python3 pipeline_agent.py advance <run-dir> <stage>
    python3 pipeline_agent.py qc <run-dir>
    python3 pipeline_agent.py health [--demo]
    python3 pipeline_agent.py report <run-dir>
    python3 pipeline_agent.py demo <work-dir>
"""
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

STAGES = ["assets", "voice", "animate", "edit", "review", "publish"]
STAGE_DIRS = {
    "assets": "04-assets", "voice": "05-voice", "animate": "06-animate",
    "edit": "07-edit", "review": "08-review", "publish": "09-publish",
}
# Minimum evidence a stage is real: at least one non-empty file.
MIN_FILES = {s: 1 for s in STAGES}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def manifest_path(run_dir: Path) -> Path:
    return run_dir / "run.json"


def load_manifest(run_dir: Path) -> dict:
    p = manifest_path(run_dir)
    if not p.exists():
        raise SystemExit(f"no run manifest at {p} - is this a run folder?")
    return json.loads(p.read_text())


def save_manifest(run_dir: Path, m: dict) -> None:
    manifest_path(run_dir).write_text(json.dumps(m, indent=2) + "\n")


def cmd_init(runs_dir: Path, name: str) -> Path:
    run_dir = runs_dir / name
    if run_dir.exists():
        raise SystemExit(f"run folder already exists: {run_dir}")
    for d in STAGE_DIRS.values():
        (run_dir / d).mkdir(parents=True)
    m = {
        "name": name, "created": now(),
        "stages": {s: {"status": "pending", "at": None} for s in STAGES},
    }
    save_manifest(run_dir, m)
    print(f"run created: {run_dir}")
    for s in STAGES:
        print(f"  {STAGE_DIRS[s]:12s} <- stage '{s}'")
    return run_dir


def stage_files(run_dir: Path, stage: str) -> list:
    d = run_dir / STAGE_DIRS[stage]
    if not d.exists():
        return []
    return [p for p in d.rglob("*") if p.is_file()]


def cmd_status(run_dir: Path) -> dict:
    m = load_manifest(run_dir)
    print(f"run: {m['name']}  (created {m['created']})")
    rows = {}
    for s in STAGES:
        files = stage_files(run_dir, s)
        total = sum(p.stat().st_size for p in files)
        rows[s] = {"status": m["stages"][s]["status"], "files": len(files), "bytes": total}
        print(f"  {s:8s} {m['stages'][s]['status']:9s} files={len(files):3d}  bytes={total}")
    return rows


def cmd_advance(run_dir: Path, stage: str) -> None:
    if stage not in STAGES:
        raise SystemExit(f"unknown stage '{stage}' (one of: {', '.join(STAGES)})")
    m = load_manifest(run_dir)
    idx = STAGES.index(stage)
    for prev in STAGES[:idx]:
        if m["stages"][prev]["status"] != "done":
            raise SystemExit(f"cannot advance '{stage}': stage '{prev}' is not done yet")
    if not stage_files(run_dir, stage):
        raise SystemExit(f"cannot advance '{stage}': its folder has no files yet")
    m["stages"][stage] = {"status": "done", "at": now()}
    save_manifest(run_dir, m)
    print(f"stage '{stage}' marked done at {m['stages'][stage]['at']}")


def probe_duration(path: Path):
    """Seconds of media duration via ffprobe if available, else None."""
    if not shutil.which("ffprobe"):
        return None
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=15)
        return round(float(out.stdout.strip()), 2)
    except Exception:
        return None


def cmd_qc(run_dir: Path) -> bool:
    """QC gates: manifest sanity, no empty files, done-stages have
    evidence, media durations probed when ffprobe exists."""
    m = load_manifest(run_dir)
    problems, notes = [], []
    for s in STAGES:
        files = stage_files(run_dir, s)
        for f in files:
            if f.stat().st_size == 0:
                problems.append(f"{s}: zero-byte file {f.name}")
        if m["stages"][s]["status"] == "done" and len(files) < MIN_FILES[s]:
            problems.append(f"{s}: marked done but folder is empty")
        media = [f for f in files if f.suffix.lower() in (".mp4", ".wav", ".mp3", ".mov")]
        for f in media:
            d = probe_duration(f)
            if d is not None:
                notes.append(f"{s}: {f.name} duration {d}s")
    done = [s for s in STAGES if m["stages"][s]["status"] == "done"]
    print(f"QC for run '{m['name']}': {len(done)}/{len(STAGES)} stages done")
    for n in notes:
        print(f"  note: {n}")
    if problems:
        for p in problems:
            print(f"  FAIL: {p}")
        print("QC RESULT: FAIL")
        return False
    print("QC RESULT: PASS")
    return True


def check_url(url: str, timeout: float = 3.0) -> bool:
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status < 500
    except Exception:
        return False


def cmd_health(demo: bool = False) -> dict:
    services = {
        "scheduler (Postiz)": os.environ.get("POSTIZ_URL", "http://localhost:4007"),
        "llm (Ollama)": os.environ.get("OLLAMA_URL", "http://localhost:11434"),
        "image gen (ComfyUI)": os.environ.get("COMFYUI_URL", "http://localhost:8188"),
    }
    results = {}
    for name, url in services.items():
        up = True if demo else check_url(url)
        results[name] = "up (demo)" if demo else ("up" if up else "down/unreachable")
        print(f"  {name:22s} {url:28s} {results[name]}")
    return results


def cmd_report(run_dir: Path) -> str:
    m = load_manifest(run_dir)
    lines = [f"# Run report: {m['name']}", "", f"Created: {m['created']}", "",
             "| Stage | Status | Files | Bytes |", "|---|---|---|---|"]
    for s in STAGES:
        files = stage_files(run_dir, s)
        total = sum(p.stat().st_size for p in files)
        lines.append(f"| {s} | {m['stages'][s]['status']} | {len(files)} | {total} |")
    text = "\n".join(lines) + "\n"
    out = run_dir / "REPORT.md"
    out.write_text(text)
    print(text)
    print(f"report written: {out}")
    return text


def cmd_demo(work_dir: Path) -> None:
    runs = work_dir / "runs"
    run_dir = cmd_init(runs, "demo-run")
    samples = {
        "assets": ("shot-list.txt", "shot 1: opening\nshot 2: reveal\n"),
        "voice": ("narration.txt", "narration script placeholder\n"),
        "animate": ("scene-01.txt", "rendered scene placeholder\n"),
        "edit": ("edit-notes.txt", "assembly cut notes\n"),
        "review": ("qc-notes.txt", "reviewed: sync ok, levels ok\n"),
        "publish": ("post.txt", "scheduled via the self-hosted scheduler\n"),
    }
    for stage, (fname, content) in samples.items():
        (run_dir / STAGE_DIRS[stage] / fname).write_text(content)
        cmd_advance(run_dir, stage)
    cmd_status(run_dir)
    ok = cmd_qc(run_dir)
    cmd_report(run_dir)
    print("DEMO RESULT:", "PASS" if ok else "FAIL")
    if not ok:
        raise SystemExit(1)


def main(argv) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd, args = argv[1], argv[2:]
    if cmd == "init" and len(args) == 2:
        cmd_init(Path(args[0]), args[1])
    elif cmd == "status" and len(args) == 1:
        cmd_status(Path(args[0]))
    elif cmd == "advance" and len(args) == 2:
        cmd_advance(Path(args[0]), args[1])
    elif cmd == "qc" and len(args) == 1:
        return 0 if cmd_qc(Path(args[0])) else 1
    elif cmd == "health":
        cmd_health(demo="--demo" in args)
    elif cmd == "report" and len(args) == 1:
        cmd_report(Path(args[0]))
    elif cmd == "demo" and len(args) == 1:
        cmd_demo(Path(args[0]))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
