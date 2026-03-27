"""
Progressive P&L / invoice context stages from OCR text + classification.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from financial.schemas import ContextSignal, ProgressivePLStage

# Stage ordering (highest index wins as machine stage)
_STAGE_ORDER = [
    ProgressivePLStage.UNKNOWN,
    ProgressivePLStage.LOGISTICS_DOC,
    ProgressivePLStage.INVOICE_LIKE,
    ProgressivePLStage.HAS_DATE_AND_TOTAL,
    ProgressivePLStage.PL_KEYWORDS,
    ProgressivePLStage.LINE_ITEMS_SUSPECTED,
]

_STAGE_INDEX = {s: i for i, s in enumerate(_STAGE_ORDER)}


_FINANCIAL_KEYWORDS = re.compile(
    r"\b(invoice|receipt|bill|total|subtotal|tax|vat|gst|amount\s+due|balance\s+due|"
    r"payment|payable|usd|eur|gbp|\$|€|£)\b",
    re.IGNORECASE,
)

_LOGISTICS_KEYWORDS = re.compile(
    r"\b(tracking|shipment|freight|carrier|delivery|bol|waybill|container|warehouse)\b",
    re.IGNORECASE,
)

_INVOICE_LIKE = re.compile(
    r"\b(invoice|inv\.?|receipt|bill\s+to|sold\s+to|vendor|customer)\b",
    re.IGNORECASE,
)

_PL_KEYWORDS = re.compile(
    r"\b(revenue|sales|turnover|gross\s+profit|cogs|cost\s+of\s+goods|operating\s+expense|"
    r"opex|ebitda|net\s+income|profit\s+and\s+loss|income\s+statement|p&l|p\s*/\s*l)\b",
    re.IGNORECASE,
)

# Multiple lines that look like "Label ... $123.45"
_LINE_ITEM_LINES = re.compile(
    r"^.{2,60}[\s:]\s*[\$€£]?\s*[\d,]+\.?\d*\s*$",
    re.MULTILINE,
)


def _confidence_from_hits(hits: int, max_hits: int = 5) -> float:
    return min(1.0, 0.3 + 0.14 * min(hits, max_hits))


def compute_context_signals(
    text: str,
    classification: Optional[Dict[str, Any]] = None,
    structured_fields: Optional[Dict[str, Any]] = None,
) -> List[ContextSignal]:
    """Derive discrete signals from OCR text, classifier label, and extracted fields."""
    signals: List[ContextSignal] = []
    t = text or ""
    low = t.lower()

    if _FINANCIAL_KEYWORDS.search(t):
        n = len(_FINANCIAL_KEYWORDS.findall(t))
        signals.append(
            ContextSignal(
                code="financial_keywords",
                label="Financial keywords present",
                confidence=_confidence_from_hits(n),
                detail=f"~{n} keyword matches",
            )
        )

    if _LOGISTICS_KEYWORDS.search(t):
        n = len(_LOGISTICS_KEYWORDS.findall(t))
        signals.append(
            ContextSignal(
                code="logistics_keywords",
                label="Logistics / shipping cues",
                confidence=_confidence_from_hits(n, max_hits=4),
                detail=f"~{n} matches",
            )
        )

    if _INVOICE_LIKE.search(t):
        signals.append(
            ContextSignal(
                code="invoice_like",
                label="Invoice / receipt wording",
                confidence=0.75,
                detail="Matched invoice/receipt patterns",
            )
        )

    if structured_fields:
        if structured_fields.get("date"):
            signals.append(
                ContextSignal(
                    code="field_date",
                    label="Date field extracted",
                    confidence=0.7,
                    detail=str(structured_fields.get("date"))[:80],
                )
            )
        if structured_fields.get("total_amount"):
            signals.append(
                ContextSignal(
                    code="field_total",
                    label="Total amount field extracted",
                    confidence=0.72,
                    detail=str(structured_fields.get("total_amount"))[:40],
                )
            )

    if _PL_KEYWORDS.search(t):
        n = len(_PL_KEYWORDS.findall(t))
        signals.append(
            ContextSignal(
                code="pl_keywords",
                label="P&L / income-statement keywords",
                confidence=_confidence_from_hits(n, max_hits=6),
                detail=f"~{n} matches",
            )
        )

    line_matches = _LINE_ITEM_LINES.findall(t)
    if len(line_matches) >= 3:
        signals.append(
            ContextSignal(
                code="line_items_table",
                label="Multiple label+amount lines (suspected table)",
                confidence=min(0.9, 0.4 + 0.1 * len(line_matches)),
                detail=f"{len(line_matches)} candidate lines",
            )
        )

    if classification and classification.get("label"):
        lab = str(classification["label"])
        conf = float(classification.get("confidence") or 0.5)
        signals.append(
            ContextSignal(
                code="classifier_label",
                label=f"Classifier: {lab}",
                confidence=min(1.0, max(0.2, conf)),
                detail=lab,
            )
        )

    return signals


def compute_machine_pl_stage(
    text: str,
    structured_fields: Optional[Dict[str, Any]] = None,
) -> ProgressivePLStage:
    """Pick the highest applicable progressive stage (ordered enum)."""
    t = text or ""
    sf = structured_fields or {}
    candidates: List[ProgressivePLStage] = [ProgressivePLStage.UNKNOWN]

    if _LOGISTICS_KEYWORDS.search(t) or _FINANCIAL_KEYWORDS.search(t):
        candidates.append(ProgressivePLStage.LOGISTICS_DOC)
    if _INVOICE_LIKE.search(t) or sf.get("invoice_number"):
        candidates.append(ProgressivePLStage.INVOICE_LIKE)
    if sf.get("date") and sf.get("total_amount"):
        candidates.append(ProgressivePLStage.HAS_DATE_AND_TOTAL)
    if _PL_KEYWORDS.search(t):
        candidates.append(ProgressivePLStage.PL_KEYWORDS)
    if len(_LINE_ITEM_LINES.findall(t)) >= 3:
        candidates.append(ProgressivePLStage.LINE_ITEMS_SUSPECTED)

    return max(candidates, key=lambda s: _STAGE_INDEX[s])


def merge_stage_with_classifier(
    base_stage: ProgressivePLStage,
    classification: Optional[Dict[str, Any]],
) -> ProgressivePLStage:
    """Nudge stage using classifier label when text is sparse."""
    if not classification:
        return base_stage
    label = (classification.get("label") or "").lower()
    idx = _STAGE_INDEX.get(base_stage, 0)

    if "invoice" in label or "receipt" in label:
        idx = max(idx, _STAGE_INDEX[ProgressivePLStage.INVOICE_LIKE])
    return _STAGE_ORDER[min(idx, len(_STAGE_ORDER) - 1)]


def analyze_document_context(
    text: str,
    classification: Optional[Dict[str, Any]] = None,
    structured_fields: Optional[Dict[str, Any]] = None,
) -> Tuple[List[ContextSignal], ProgressivePLStage]:
    """
    Full context analysis: signals + machine progressive stage.
    """
    sf = dict(structured_fields or {})
    signals = compute_context_signals(text, classification, sf)
    stage = compute_machine_pl_stage(text, sf)
    stage = merge_stage_with_classifier(stage, classification)
    return signals, stage
