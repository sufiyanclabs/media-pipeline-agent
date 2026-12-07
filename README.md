# media-pipeline-agent

Run-folder management and QC gates for a self-hosted media production
pipeline — the standalone, sanitized version of the agent tooling behind
a real, running production system: Docker services on one machine, a
self-hosted social scheduler (Postiz), a Cloudflare Tunnel for access,
local AI tooling (Ollama, ComfyUI, local TTS), and one hard rule —
**nothing publishes until it passes QC.**

Standard library only. No dependencies, no API keys, no accounts.

## The production discipline it encodes

- **Per-run folders.** Every production batch gets its own run folder
  (`runs/YYYY-MM-DD_HHMM_<slug>/`) with a fixed stage layout, so a batch
  can be reviewed, archived or deleted as one unit.
- **Stage gates.** Work moves `assets → voice → animate → edit → review
  → publish`. A stage cannot be marked done before the previous stage,
  and not while its folder is empty.
- **QC before publish.** The QC gate fails a run on zero-byte files, on
  stages marked done without evidence, and probes media durations with
  `ffprobe` when available.
- **Service health.** One command checks the scheduler, the local LLM
  and the image generator before a production session starts.
- **Run reports.** Every run can emit a markdown report: stage status,
  file counts and sizes — the paper trail for what shipped.

## Quick start

```bash
python3 pipeline_agent.py demo /tmp/work        # full self-demo, no setup
python3 pipeline_agent.py init ./runs 2026-12-06_2130_lake-story
python3 pipeline_agent.py status ./runs/2026-12-06_2130_lake-story
python3 pipeline_agent.py advance ./runs/2026-12-06_2130_lake-story assets
python3 pipeline_agent.py qc ./runs/2026-12-06_2130_lake-story
python3 pipeline_agent.py health                # checks Postiz/Ollama/ComfyUI
python3 pipeline_agent.py report ./runs/2026-12-06_2130_lake-story
```

Service endpoints are environment variables: `POSTIZ_URL`,
`OLLAMA_URL`, `COMFYUI_URL` (defaults are the standard local ports).

## Docker

```bash
docker build -t media-pipeline-agent .
docker run --rm media-pipeline-agent            # runs the demo
```

## Tests

```bash
pip install pytest
python -m pytest -q     # 9 tests: layout, gate ordering, QC failures, reports
```

CI runs the tests and the end-to-end demo on every push.

## Why this exists

Faceless-channel production fails in boring ways: a render lands in the
wrong folder, a stage gets skipped, a zero-byte file reaches the edit,
the scheduler is down and nobody notices until post time. This agent is
the boring, reliable answer: one folder per run, gates between stages,
QC before publish, health before work.
