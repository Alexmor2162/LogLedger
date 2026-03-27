"""
REST API: ingest documents, ledger CRUD, P&L rollup, CSV exports.
Run: uvicorn api.main:app --reload --app-dir .
"""

from __future__ import annotations

import mimetypes
import os
import shutil
import tempfile
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from financial.export_csv import default_exports_dir, export_invoices_csv, export_pl_from_store
from financial.governance import build_governance_report
from financial.ingest import apply_user_patch
from financial.rollup import recompute_and_store_pl
from financial.store import (
    LedgerStore,
    default_db_path,
    default_ledger_images_dir,
    is_path_within_ledger_images,
    new_invoice_id,
)


def _ledger_db_path() -> str:
    return os.environ.get("LEDGER_DB_PATH", default_db_path())


def get_store() -> LedgerStore:
    return LedgerStore(_ledger_db_path())


def _default_cors() -> List[str]:
    raw = os.environ.get(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
    )
    return [x.strip() for x in raw.split(",") if x.strip()]


def verify_api_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    expected = os.environ.get("FINANCIAL_API_KEY")
    if not expected:
        return
    if x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


app = FastAPI(title="IPD Financial Ledger API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_default_cors(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class IngestPathBody(BaseModel):
    path: str
    persist_ledger: bool = True
    return_embedding: bool = False


class InvoicePatchBody(BaseModel):
    user_tags: Optional[List[str]] = None
    user_notes: Optional[str] = None
    pl_stage: Optional[str] = None
    user_pl_stage_override: Optional[str] = None


@app.post("/documents/ingest")
def post_ingest_path(
    body: IngestPathBody,
    _: None = Depends(verify_api_key),
) -> Dict[str, Any]:
    from pipeline.document_processor import DocumentProcessor

    if not os.path.isfile(body.path):
        raise HTTPException(status_code=400, detail=f"File not found: {body.path}")

    process_path = body.path
    inv_id: Optional[str] = None
    if body.persist_ledger:
        inv_id = new_invoice_id()
        ext = os.path.splitext(body.path)[1] or ".png"
        os.makedirs(default_ledger_images_dir(), exist_ok=True)
        process_path = os.path.join(default_ledger_images_dir(), f"{inv_id}{ext}")
        shutil.copy2(body.path, process_path)

    proc = DocumentProcessor()
    result = proc.process_document(
        process_path,
        return_embedding=body.return_embedding,
        return_classification=True,
        include_financial=True,
        persist_ledger=body.persist_ledger,
        ledger_db_path=_ledger_db_path(),
        invoice_id=inv_id,
    )
    fin = result.get("financial") or {}
    return {
        "image_path": result.get("image_path"),
        "text": result.get("text"),
        "classification": result.get("classification"),
        "financial": fin,
    }


@app.post("/documents/ingest/upload")
async def post_ingest_upload(
    file: UploadFile = File(...),
    persist_ledger: bool = True,
    return_embedding: bool = False,
    _: None = Depends(verify_api_key),
) -> Dict[str, Any]:
    suffix = os.path.splitext(file.filename or "")[1] or ".png"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    process_path = tmp_path
    inv_id: Optional[str] = None
    if persist_ledger:
        inv_id = new_invoice_id()
        os.makedirs(default_ledger_images_dir(), exist_ok=True)
        process_path = os.path.join(default_ledger_images_dir(), f"{inv_id}{suffix}")
        shutil.copy2(tmp_path, process_path)

    try:
        from pipeline.document_processor import DocumentProcessor

        proc = DocumentProcessor()
        result = proc.process_document(
            process_path,
            return_embedding=return_embedding,
            return_classification=True,
            include_financial=True,
            persist_ledger=persist_ledger,
            ledger_db_path=_ledger_db_path(),
            invoice_id=inv_id,
        )
        fin = result.get("financial") or {}
        return {
            "image_path": result.get("image_path"),
            "upload_filename": file.filename,
            "text": result.get("text"),
            "classification": result.get("classification"),
            "financial": fin,
        }
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


@app.get("/ledger/invoices")
def get_invoices(
    tag: Optional[str] = None,
    date_from: Optional[str] = Query(default=None, alias="from"),
    date_to: Optional[str] = Query(default=None, alias="to"),
    limit: int = 500,
    offset: int = 0,
    store: LedgerStore = Depends(get_store),
    _: None = Depends(verify_api_key),
) -> Dict[str, Any]:
    rows = store.list_invoices(tag=tag, date_from=date_from, date_to=date_to, limit=limit, offset=offset)
    return {"invoices": [r.to_dict() for r in rows]}


@app.get("/ledger/invoices/{invoice_id}")
def get_invoice(
    invoice_id: str,
    store: LedgerStore = Depends(get_store),
    _: None = Depends(verify_api_key),
) -> Dict[str, Any]:
    rec = store.get_invoice(invoice_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Not found")
    revs = store.list_revisions(invoice_id)
    return {"invoice": rec.to_dict(), "revisions": [r.to_dict() for r in revs]}


@app.get("/ledger/invoices/{invoice_id}/governance")
def get_invoice_governance(
    invoice_id: str,
    store: LedgerStore = Depends(get_store),
    _: None = Depends(verify_api_key),
) -> Dict[str, Any]:
    """Read-only governance narrative: summary, audit timeline, reviewer checklist."""
    rec = store.get_invoice(invoice_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Not found")
    revs = store.list_revisions(invoice_id)
    inv_dict = rec.to_dict()
    rev_dicts = [r.to_dict() for r in revs]
    gov = build_governance_report(inv_dict, rev_dicts)
    return {"governance": gov}


@app.get("/ledger/invoices/{invoice_id}/image")
def get_invoice_image(
    invoice_id: str,
    store: LedgerStore = Depends(get_store),
    _: None = Depends(verify_api_key),
) -> FileResponse:
    """Serve the stored source image for an invoice (copied under data/ledger/images/ at ingest)."""
    rec = store.get_invoice(invoice_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Not found")
    path = rec.source_path
    if not path or not os.path.isfile(path) or not is_path_within_ledger_images(path):
        raise HTTPException(status_code=404, detail="Image not available")
    media_type, _ = mimetypes.guess_type(path)
    return FileResponse(path, media_type=media_type or "application/octet-stream", filename=os.path.basename(path))


@app.patch("/ledger/invoices/{invoice_id}")
def patch_invoice(
    invoice_id: str,
    body: InvoicePatchBody,
    store: LedgerStore = Depends(get_store),
    _: None = Depends(verify_api_key),
) -> Dict[str, Any]:
    rec = apply_user_patch(
        store,
        invoice_id,
        user_tags=body.user_tags,
        user_notes=body.user_notes,
        pl_stage=body.pl_stage,
        user_pl_stage_override=body.user_pl_stage_override,
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Not found")
    return {"invoice": rec.to_dict()}


@app.get("/ledger/pl")
def get_pl(
    date_from: Optional[str] = Query(default=None, alias="from"),
    date_to: Optional[str] = Query(default=None, alias="to"),
    store: LedgerStore = Depends(get_store),
    _: None = Depends(verify_api_key),
) -> Dict[str, Any]:
    snaps = store.list_pl_snapshots(date_from=date_from, date_to=date_to)
    return {"snapshots": [s.to_dict() for s in snaps]}


class RollupBody(BaseModel):
    default_currency: str = Field(default="USD")


@app.post("/ledger/rollup")
def post_rollup(
    body: RollupBody,
    store: LedgerStore = Depends(get_store),
    _: None = Depends(verify_api_key),
) -> Dict[str, Any]:
    snaps = recompute_and_store_pl(store, default_currency=body.default_currency)
    return {"snapshots": [s.to_dict() for s in snaps], "count": len(snaps)}


@app.get("/exports/invoices.csv")
def export_invoices(
    tag: Optional[str] = None,
    date_from: Optional[str] = Query(default=None, alias="from"),
    date_to: Optional[str] = Query(default=None, alias="to"),
    store: LedgerStore = Depends(get_store),
    _: None = Depends(verify_api_key),
) -> FileResponse:
    out_dir = default_exports_dir()
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "invoices_export.csv")
    export_invoices_csv(store, path, tag=tag, date_from=date_from, date_to=date_to)
    return FileResponse(path, media_type="text/csv", filename="invoices.csv")


@app.get("/exports/pl.csv")
def export_pl(
    date_from: Optional[str] = Query(default=None, alias="from"),
    date_to: Optional[str] = Query(default=None, alias="to"),
    store: LedgerStore = Depends(get_store),
    _: None = Depends(verify_api_key),
) -> FileResponse:
    out_dir = default_exports_dir()
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "pl_export.csv")
    export_pl_from_store(store, path, date_from=date_from, date_to=date_to)
    return FileResponse(path, media_type="text/csv", filename="pl_history.csv")


@app.get("/", response_class=HTMLResponse)
def root() -> str:
    """So opening http://127.0.0.1:8000/ in a browser is not a bare 404."""
    return """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"/><title>IPD Ledger API</title></head>
<body style="font-family:system-ui,sans-serif;max-width:42rem;margin:2rem;line-height:1.5">
  <h1>IPD Financial Ledger API</h1>
  <p>There is no web UI on this port — this is the <strong>REST API</strong>.</p>
  <ul>
    <li><a href="/docs">OpenAPI docs (Swagger)</a></li>
    <li><a href="/health">Health check</a></li>
  </ul>
  <p>For the React UI, run <code>npm run dev</code> in <code>frontend/react</code> and open <strong>http://localhost:5173</strong>.</p>
</body>
</html>"""


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}
