"""
Human-readable verification suggestions from OCR text and progressive stages.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from financial.schemas import ProgressivePLStage


def build_suggestions(
    text: str,
    machine_pl_stage: str,
    structured_fields: Optional[Dict[str, Any]] = None,
    classification: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Return bullet strings: what to verify next (ordered)."""
    bullets: List[str] = []
    sf = structured_fields or {}
    stage = machine_pl_stage

    if not (text or "").strip():
        bullets.append("No OCR text — re-scan or improve image quality.")
        return bullets

    if stage == ProgressivePLStage.UNKNOWN.value:
        bullets.append("Low signal: confirm this is a financial document (invoice, receipt, or statement).")

    if stage in (
        ProgressivePLStage.UNKNOWN.value,
        ProgressivePLStage.LOGISTICS_DOC.value,
    ):
        bullets.append("Look for invoice/receipt headers, totals, and tax lines.")

    if not sf.get("date"):
        bullets.append("Verify document date — OCR may have missed it.")
    if not sf.get("total_amount"):
        bullets.append("Locate the grand total / amount due (watch for multiple totals).")

    if stage == ProgressivePLStage.PL_KEYWORDS.value or stage == ProgressivePLStage.LINE_ITEMS_SUSPECTED.value:
        bullets.append("This may be P&L-like: map lines to revenue vs expense buckets for rollup.")
        bullets.append("If this is a management P&L PDF, line-by-line review is recommended (MVP focuses on invoices).")

    if classification and classification.get("label"):
        conf = classification.get("confidence")
        bullets.append(
            f"Classifier suggests “{classification['label']}”"
            + (f" (confidence {float(conf):.2f})" if conf is not None else "")
            + " — reconcile with layout."
        )

    if len(bullets) < 2:
        bullets.append("Cross-check vendor name and currency against your records.")

    return bullets[:12]
