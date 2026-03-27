"""
Ingest OCR + classification into ledger: context, amounts, optional persistence.
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Optional

from financial.amounts import merge_structured_fields, parse_total_amount_string
from financial.context import analyze_document_context
from financial.schemas import InvoiceRecord, iso_now
from financial.store import LedgerStore, new_invoice_id
from financial.suggestions import build_suggestions


def _text_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8", errors="replace")).hexdigest()[:32]


def build_financial_analysis(
    text: str,
    image_path: str,
    classification: Optional[Dict[str, Any]] = None,
    preview_chars: int = 4000,
) -> Dict[str, Any]:
    """
    Run context stages, merge structured fields, suggestions — no DB.
    """
    structured = merge_structured_fields(text or "")
    signals, machine_stage = analyze_document_context(text, classification, structured)

    total_val = parse_total_amount_string(structured.get("total_amount"))
    if total_val is None and structured.get("largest_amount_value") is not None:
        total_val = float(structured["largest_amount_value"])

    amounts_extracted: Dict[str, Any] = {
        "rollup_total": total_val,
        "currency": structured.get("currency") or "USD",
        "structured_fields_merged": True,
        "labeled_amounts": structured.get("labeled_amounts") or [],
    }

    suggestions = build_suggestions(
        text,
        machine_stage.value,
        structured,
        classification,
    )

    return {
        "structured_fields": structured,
        "context_signals": [s.to_dict() for s in signals],
        "machine_pl_stage": machine_stage.value,
        "pl_stage": machine_stage.value,
        "suggestions": suggestions,
        "amounts_extracted": amounts_extracted,
        "text_preview": (text or "")[:preview_chars],
        "ocr_text_hash": _text_hash(text or ""),
    }


def ingest_document_result(
    document_result: Dict[str, Any],
    store: Optional[LedgerStore] = None,
    persist: bool = False,
    invoice_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Given process_document() output, return financial layer + optional InvoiceRecord in DB.

    document_result keys: image_path, text, classification, embedding (optional)
    """
    text = document_result.get("text") or ""
    image_path = document_result.get("image_path") or ""
    classification = document_result.get("classification")

    analysis = build_financial_analysis(text, image_path, classification)
    inv_id = invoice_id or new_invoice_id()

    record = InvoiceRecord(
        id=inv_id,
        source_path=image_path,
        ingested_at=iso_now(),
        classification=classification,
        structured_fields=analysis["structured_fields"],
        context_signals=analysis["context_signals"],
        machine_pl_stage=analysis["machine_pl_stage"],
        pl_stage=analysis["machine_pl_stage"],
        user_pl_stage_override=None,
        user_tags=[],
        user_notes="",
        amounts_extracted=analysis["amounts_extracted"],
        ocr_text_hash=analysis["ocr_text_hash"],
        text_preview=analysis["text_preview"],
    )

    out: Dict[str, Any] = {
        "invoice_record": record.to_dict(),
        "suggestions": analysis["suggestions"],
        "machine_pl_stage": analysis["machine_pl_stage"],
        "context_signals": analysis["context_signals"],
        "structured_fields": analysis["structured_fields"],
    }

    if persist and store is not None:
        store.insert_invoice(record)
        from financial.schemas import ProcessingRevision

        store.append_revision(
            ProcessingRevision(
                invoice_id=inv_id,
                created_at=record.ingested_at,
                payload={"action": "ingest", "source": "ingest_document_result"},
            )
        )

    return out


def apply_user_patch(
    store: LedgerStore,
    invoice_id: str,
    user_tags: Optional[List[str]] = None,
    user_notes: Optional[str] = None,
    pl_stage: Optional[str] = None,
    user_pl_stage_override: Optional[str] = None,
) -> Optional[InvoiceRecord]:
    rec = store.get_invoice(invoice_id)
    if not rec:
        return None
    if user_tags is not None:
        rec.user_tags = user_tags
    if user_notes is not None:
        rec.user_notes = user_notes
    if user_pl_stage_override is not None:
        rec.user_pl_stage_override = user_pl_stage_override
    if pl_stage is not None:
        rec.pl_stage = pl_stage
    elif user_pl_stage_override is not None:
        rec.pl_stage = user_pl_stage_override
    store.update_invoice(rec)
    from financial.schemas import ProcessingRevision

    store.append_revision(
        ProcessingRevision(
            invoice_id=invoice_id,
            created_at=iso_now(),
            payload={
                "user_tags": rec.user_tags,
                "user_notes": rec.user_notes,
                "pl_stage": rec.pl_stage,
            },
        )
    )
    return rec
