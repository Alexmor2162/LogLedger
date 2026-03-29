# IPD prototype — logistics document classifier + ledger API

## Setup

```bash
python3 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
npm run install-frontend
```

## Run (API + React)

From the repo root:

```bash
./scripts/dev.sh
```

- UI: http://localhost:5173  
- API: http://127.0.0.1:8000/docs  

**API only:**

```bash
python3 launch_app.py --api --reload
```

**Ledger CLI:**

```bash
python3 cli.py ledger list
```

## Environment (optional)

| Variable | Purpose |
|----------|---------|
| `LEDGER_DB_PATH` | SQLite path (default `data/ledger/ledger.sqlite`) |
| `FINANCIAL_API_KEY` | If set, send `X-API-Key` on API requests |
| `CORS_ORIGINS` | Allowed browser origins (comma-separated) |

## Documentation

| Doc | Topic |
|-----|--------|
| [PROJECT_PHASES.md](PROJECT_PHASES.md) | Index: research notes + links |
| [docs/FINANCIAL_LEDGER.md](docs/FINANCIAL_LEDGER.md) | Ledger model, API, CLI |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | Run stack, workflow, troubleshooting |
| [docs/RESEARCH_HITL_GOVERNANCE.md](docs/RESEARCH_HITL_GOVERNANCE.md) | HITL + governance narrative |
| [docs/EVALUATION_CLASSIFIER.md](docs/EVALUATION_CLASSIFIER.md) | Fine-tune DistilBERT + weak labels + metrics for thesis |
| [docs/DEPLOYMENT_EDGE.md](docs/DEPLOYMENT_EDGE.md) | Edge / resource methodology |
| [scripts/measure_resources.py](scripts/measure_resources.py) | Latency + disk profiling CLI |


## Cloud deployment (GCP)

For near-free single-VM hosting (FastAPI + React + SQLite + Tesseract), follow:

- [docs/HOSTING_GCP.md](docs/HOSTING_GCP.md)
- Deployment assets under `deploy/gcp/` (bootstrap, systemd, nginx, validate, backup, swap)

## Tests

```bash
python3 -m pytest tests/ -q
```
