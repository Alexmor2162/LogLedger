"""
CSV export for invoices and P&L snapshots under data/exports/.
"""

from __future__ import annotations

import csv
import json
import os
from typing import Iterable, List, Optional

from financial.schemas import InvoiceRecord, PLSnapshot
from financial.store import LedgerStore


def default_exports_dir() -> str:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "data", "exports")


def export_invoices_csv(
    store: LedgerStore,
    out_path: str,
    tag: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> str:
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    rows = store.list_invoices(tag=tag, date_from=date_from, date_to=date_to, limit=100000)
    fieldnames = [
        "id",
        "source_path",
        "ingested_at",
        "machine_pl_stage",
        "pl_stage",
        "user_tags",
        "user_notes",
        "ocr_text_hash",
        "classification_json",
        "structured_fields_json",
        "context_signals_json",
        "amounts_extracted_json",
        "text_preview",
    ]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(
                {
                    "id": r.id,
                    "source_path": r.source_path,
                    "ingested_at": r.ingested_at,
                    "machine_pl_stage": r.machine_pl_stage,
                    "pl_stage": r.pl_stage,
                    "user_tags": json.dumps(r.user_tags),
                    "user_notes": r.user_notes.replace("\n", " ")[:500],
                    "ocr_text_hash": r.ocr_text_hash or "",
                    "classification_json": json.dumps(r.classification) if r.classification else "",
                    "structured_fields_json": json.dumps(r.structured_fields),
                    "context_signals_json": json.dumps(r.context_signals),
                    "amounts_extracted_json": json.dumps(r.amounts_extracted),
                    "text_preview": (r.text_preview or "")[:2000],
                }
            )
    return out_path


def export_pl_csv(
    snapshots: Iterable[PLSnapshot],
    out_path: str,
) -> str:
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    fieldnames = [
        "id",
        "period_start",
        "period_end",
        "bucket",
        "total",
        "currency",
        "source_invoice_ids_json",
        "computed_at",
    ]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for s in snapshots:
            w.writerow(
                {
                    "id": s.id or "",
                    "period_start": s.period_start,
                    "period_end": s.period_end,
                    "bucket": s.bucket,
                    "total": s.total,
                    "currency": s.currency,
                    "source_invoice_ids_json": json.dumps(s.source_invoice_ids),
                    "computed_at": s.computed_at,
                }
            )
    return out_path


def export_pl_from_store(
    store: LedgerStore,
    out_path: str,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> str:
    snaps = store.list_pl_snapshots(date_from=date_from, date_to=date_to)
    return export_pl_csv(snaps, out_path)
