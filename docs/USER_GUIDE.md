# User guide (developer)

## Run stack

1. Install Python deps: `pip install -r requirements.txt`
2. Install frontend: `npm run install-frontend` (from repo root)
3. Start API + React: `./scripts/dev.sh`  
   - UI: http://localhost:5173  
   - API: http://127.0.0.1:8000/docs  

API only:

```bash
python launch_app.py --api --reload
```

## Typical workflow

1. **Classify & ingest** — upload an image; pipeline runs OCR, classification, financial analysis, optional ledger persist.
2. **Document library** — list invoices, open one, edit tags/notes/stage, view structured fields and governance panel.
3. **P&L rollups** — recompute monthly snapshots, export CSV.

## API key

If `FINANCIAL_API_KEY` is set, every request (except `GET /health`) needs header:

```http
X-API-Key: your-secret
```

The React app should send this if configured in your environment (see `frontend/react/src/api.js` patterns).

## Troubleshooting

- **Backend offline in UI** — start `launch_app.py` on port 8000 (or match `VITE_API_BASE` if you override it).
- **No image for invoice** — ingest with `persist_ledger=true` and a supported image type; image must exist under `data/ledger/images/`.
- **Tesseract errors** — install Tesseract and ensure `tesseract` is on `PATH` (see `ocr/ocr_pipeline.py` for Windows/macOS hints).

Further detail: `docs/FINANCIAL_LEDGER.md`, `docs/RESEARCH_HITL_GOVERNANCE.md`, `docs/DEPLOYMENT_EDGE.md`.
