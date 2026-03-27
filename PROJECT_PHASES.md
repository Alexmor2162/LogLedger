# Project phases (reference)

This file is a **lightweight index** into the current prototype. For operational detail, use the linked docs.

## Research layer (HITL + edge story)

**Human-in-the-loop governance** — progressive P&L stages, reviewer suggestions, durable ledger + revision history, and a read-only governance narrative — is documented in **[`docs/RESEARCH_HITL_GOVERNANCE.md`](docs/RESEARCH_HITL_GOVERNANCE.md)**. The API exposes **`GET /ledger/invoices/{id}/governance`** (additive; see [`docs/FINANCIAL_LEDGER.md`](docs/FINANCIAL_LEDGER.md)).

**Simulated edge / resource methodology** (memory caps, what to measure, honest limits) is in **[`docs/DEPLOYMENT_EDGE.md`](docs/DEPLOYMENT_EDGE.md)**. For a reproducible timing + disk table, run:

```bash
python3 scripts/measure_resources.py --image path/to/sample.jpg --warmup 1 --runs 3
```

(Optional: `pip install psutil` for RSS lines.)

## README

Setup, run commands, and the full documentation table: **[`README.md`](README.md)**.
