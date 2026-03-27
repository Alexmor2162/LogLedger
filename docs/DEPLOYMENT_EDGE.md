# Simulated edge & resource methodology

This document describes how to **talk about** edge-style constraints in research without claiming a physical edge deployment unless you actually ran one.

## What “simulated edge” means here

A **profile** (e.g. 4 GB RAM cap, laptop CPU) used to reason about:

- **Latency** — wall-clock time for ingest (OCR → classify → optional embedding → financial layer).
- **Memory** — process RSS (e.g. via `psutil` in a one-off script) or OS tools.
- **Storage** — size of `data/ledger/`, `data/ledger/images/`, optional `retrieval/index.faiss`.

## How to enforce limits (descriptive)

- **macOS / Linux:** `ulimit` for address space or file descriptors; describe limits in prose — the app does not enforce a RAM cap in code.
- **Docker:** `--memory` on the container; report the limit you used.
- **Honesty:** State clearly whether numbers are from a **real** device, a **VM** with a cap, or **developer laptop** timings.

## What to report

| Item | Example |
|------|---------|
| Hardware / profile | “MacBook, 16 GB RAM, M1” or “Docker 4 GB limit” |
| Cold vs warm | First run loads models; note **warmup** runs separately |
| Metric | p50 / p95 / mean latency over N runs of the same image |
| Storage | Directory sizes before/after N ingests |

## Limits

- Numbers are **environment-dependent** (GPU, disk, cached models).
- Embedding and transformer loads dominate memory; turning off embedding in the API reduces work (query param on ingest where supported).

## Reproducibility

Record: Python version, `requirements.txt` snapshot, model names (`nlp/embeddings.py`, classifier checkpoints if any), and the **exact** CLI or API calls used for measurement.

## Quick profiling script

From the repo root:

```bash
python3 scripts/measure_resources.py --image path/to/sample.jpg --warmup 1 --runs 3
```

Optional: `--no-embedding`, `--no-financial`. Install **`psutil`** for RSS columns in the printed table.
