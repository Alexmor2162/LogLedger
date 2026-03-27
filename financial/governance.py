"""
Read-only governance report for research / audit narratives.

Assembles human-in-the-loop and machine context from existing invoice + revision
records without changing persistence.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from financial.suggestions import build_suggestions


def build_governance_report(
    invoice: Dict[str, Any],
    revisions: List[Dict[str, Any]],
    *,
    suggestions_override: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Build a governance-shaped dict for API/research output.

    Args:
        invoice: InvoiceRecord.to_dict() shape.
        revisions: List of revision dicts (invoice_id, created_at, payload).
        suggestions_override: If provided, used as reviewer_checklist; else computed via build_suggestions.
    """
    classification = invoice.get("classification") or {}
    label = classification.get("label")
    conf = classification.get("confidence")
    machine_stage = invoice.get("machine_pl_stage") or ""
    pl_stage = invoice.get("pl_stage") or ""
    override = invoice.get("user_pl_stage_override")
    structured = invoice.get("structured_fields") or {}
    text_preview = (invoice.get("text_preview") or "")[:8000]

    if suggestions_override is not None:
        checklist = list(suggestions_override)
    else:
        checklist = build_suggestions(
            text_preview,
            machine_stage,
            structured_fields=structured,
            classification=classification if label else None,
        )

    summary = _build_summary_paragraph(
        invoice_id=invoice.get("id", ""),
        label=label,
        confidence=conf,
        machine_pl_stage=machine_stage,
        pl_stage=pl_stage,
        user_pl_stage_override=override,
        structured_fields=structured,
    )

    timeline = _audit_timeline(revisions)

    return {
        "summary_paragraph": summary,
        "audit_timeline": timeline,
        "reviewer_checklist": checklist,
        "governance_metadata": {
            "ingested_at": invoice.get("ingested_at"),
            "ocr_text_hash": invoice.get("ocr_text_hash"),
            "has_user_override": bool(override),
        },
    }


def _build_summary_paragraph(
    *,
    invoice_id: str,
    label: Any,
    confidence: Any,
    machine_pl_stage: str,
    pl_stage: str,
    user_pl_stage_override: Any,
    structured_fields: Dict[str, Any],
) -> str:
    parts: List[str] = []
    parts.append(
        f"Document record {invoice_id!r} combines machine inference with optional human review."
    )
    if label:
        c = float(confidence) if confidence is not None else None
        parts.append(
            f"The classifier assigned type {label!r}"
            + (f" (confidence {c:.2f})" if c is not None else "")
            + "."
        )
    else:
        parts.append("No document-type label is stored for this record.")
    parts.append(
        f"Progressive machine stage is {machine_pl_stage!r}; effective P&L stage is {pl_stage!r}."
    )
    if user_pl_stage_override:
        parts.append(f"A reviewer stage override is set: {user_pl_stage_override!r}.")
    date = structured_fields.get("date")
    total = structured_fields.get("total_amount")
    if date or total:
        parts.append(
            "Extracted fields (heuristic): "
            + ", ".join(
                f"{k}={structured_fields.get(k)}"
                for k in ("date", "total_amount", "invoice_number")
                if structured_fields.get(k)
            )
            + "."
        )
    parts.append(
        "Financial rollups are heuristic; verify amounts against the source image before decisions."
    )
    return " ".join(parts)


def _audit_timeline(revisions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for rev in sorted(revisions, key=lambda r: r.get("created_at") or ""):
        payload = rev.get("payload") or {}
        action = payload.get("action", "update")
        if action == "ingest":
            desc = "Initial ingest persisted (machine outputs recorded)."
        elif "user_tags" in payload or "user_notes" in payload or "pl_stage" in payload:
            desc = "Human update: tags, notes, and/or P&L stage."
        else:
            desc = f"Revision event ({action})."
        out.append(
            {
                "created_at": rev.get("created_at"),
                "description": desc,
                "payload_summary": {k: payload[k] for k in list(payload.keys())[:12]},
            }
        )
    return out
