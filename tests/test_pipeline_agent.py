import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pipeline_agent as pa


def make_run(tmp_path):
    run = pa.cmd_init(tmp_path / "runs", "test-run")
    return run


def fill(run, stage, name="file.txt", content="x"):
    p = run / pa.STAGE_DIRS[stage] / name
    p.write_text(content)
    return p


def test_init_creates_layout_and_manifest(tmp_path):
    run = make_run(tmp_path)
    for d in pa.STAGE_DIRS.values():
        assert (run / d).is_dir()
    m = pa.load_manifest(run)
    assert m["name"] == "test-run"
    assert all(m["stages"][s]["status"] == "pending" for s in pa.STAGES)


def test_advance_requires_previous_stages(tmp_path):
    run = make_run(tmp_path)
    fill(run, "voice")
    try:
        pa.cmd_advance(run, "voice")
        assert False, "should have refused"
    except SystemExit:
        pass


def test_advance_requires_files(tmp_path):
    run = make_run(tmp_path)
    try:
        pa.cmd_advance(run, "assets")
        assert False, "should have refused"
    except SystemExit:
        pass


def test_advance_happy_path(tmp_path):
    run = make_run(tmp_path)
    fill(run, "assets")
    pa.cmd_advance(run, "assets")
    m = pa.load_manifest(run)
    assert m["stages"]["assets"]["status"] == "done"
    assert m["stages"]["assets"]["at"] is not None


def test_qc_fails_on_zero_byte(tmp_path):
    run = make_run(tmp_path)
    fill(run, "assets", content="")
    assert pa.cmd_qc(run) is False


def test_qc_fails_when_done_stage_emptied(tmp_path):
    run = make_run(tmp_path)
    f = fill(run, "assets")
    pa.cmd_advance(run, "assets")
    f.unlink()
    assert pa.cmd_qc(run) is False


def test_qc_passes_clean_run(tmp_path):
    run = make_run(tmp_path)
    for s in pa.STAGES:
        fill(run, s)
        pa.cmd_advance(run, s)
    assert pa.cmd_qc(run) is True


def test_report_lists_all_stages(tmp_path):
    run = make_run(tmp_path)
    text = pa.cmd_report(run)
    for s in pa.STAGES:
        assert f"| {s} |" in text


def test_health_demo_mode():
    results = pa.cmd_health(demo=True)
    assert len(results) == 3
