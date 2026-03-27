# Financial ledger: invoices, progressive P&L, rollups, export

SQLite-backed **invoice history**, **progressive P&L stages**, **monthly rollups**, and **CSV export**, integrated with OCR → classification (`pipeline/document_processor.py`). Product UIs should use the **HTTP API** or `cli.py`.

## Data locations

| Artifact | Default path |
|----------|----------------|
| Ledger database | `data/ledger/ledger.sqlite` |
| Stored source images (persist ingest) | `data/ledger/images/{invoice_id}{ext}` |
| CSV exports | `data/exports/` |

Override DB with **`LEDGER_DB_PATH`**.

## Model (summary)

- **`InvoiceRecord`:** id, source_path, ingested_at, classification, structured_fields, context_signals, machine_pl_stage, pl_stage, user_pl_stage_override, user_tags, user_notes, amounts_extracted, ocr_text_hash, text_preview.
- **`ProcessingRevision`:** append-only log for ingest and user updates.
- **`PLSnapshot`:** monthly bucket totals for rollups.

Rollups are **management heuristics**, not GAAP.

## HTTP API

```bash
uvicorn api.main:app --reload --app-dir .
```

| Variable | Purpose |
|----------|---------|
| `LEDGER_DB_PATH` | SQLite path |
| `CORS_ORIGINS` | Allowed browser origins |
| `FINANCIAL_API_KEY` | If set, require `X-API-Key` (except `/health`) |

### Endpoints (selection)

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Liveness |
| `POST` | `/documents/ingest` | JSON `{ "path", "persist_ledger", "return_embedding" }` |
| `POST` | `/documents/ingest/upload` | Multipart upload |
| `GET` | `/ledger/invoices` | List (filters: tag, from, to) |
| `GET` | `/ledger/invoices/{id}` | Detail + revisions |
| `GET` | `/ledger/invoices/{id}/governance` | Governance report (summary, checklist, audit timeline) |
| `PATCH` | `/ledger/invoices/{id}` | Tags, notes, pl_stage, user_pl_stage_override |
| `GET` | `/ledger/invoices/{id}/image` | Stored image |
| `GET` | `/ledger/pl` | P&L snapshots |
| `POST` | `/ledger/rollup` | Recompute snapshots |
| `GET` | `/exports/invoices.csv`, `/exports/pl.csv` | CSV downloads |

Existing ingest/list/detail JSON shapes are stable; **`/governance`** is additive.

## CLI

```bash
python cli.py ledger list
python cli.py ledger show INV_ID
python cli.py ledger ingest path/to.jpg --persist
python cli.py ledger rollup
python cli.py ledger export-invoices --out data/exports/invoices.csv
```

See also: `docs/RESEARCH_HITL_GOVERNANCE.md`.
