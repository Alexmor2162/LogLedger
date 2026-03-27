"""
JSON-serializable models for ledger, API responses, and exports.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class ProgressivePLStage(str, Enum):
    """Ordered progressive understanding of financial / P&L relevance."""

    UNKNOWN = "unknown"
    LOGISTICS_DOC = "logistics_doc"
    INVOICE_LIKE = "invoice_like"
    HAS_DATE_AND_TOTAL = "has_date_and_total"
    PL_KEYWORDS = "pl_keywords"
    LINE_ITEMS_SUSPECTED = "line_items_suspected"


@dataclass
class ContextSignal:
    """A single detectable signal from OCR/classification."""

    code: str
    label: str
    confidence: float  # 0..1
    detail: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "label": self.label,
            "confidence": self.confidence,
            "detail": self.detail,
        }

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "ContextSignal":
        return ContextSignal(
            code=d["code"],
            label=d["label"],
            confidence=float(d.get("confidence", 0.0)),
            detail=d.get("detail"),
        )


@dataclass
class InvoiceRecord:
    id: str
    source_path: str
    ingested_at: str  # ISO8601
    classification: Optional[Dict[str, Any]] = None
    structured_fields: Dict[str, Any] = field(default_factory=dict)
    context_signals: List[Dict[str, Any]] = field(default_factory=list)
    machine_pl_stage: str = ProgressivePLStage.UNKNOWN.value
    pl_stage: str = ProgressivePLStage.UNKNOWN.value  # effective (user may override)
    user_pl_stage_override: Optional[str] = None
    user_tags: List[str] = field(default_factory=list)
    user_notes: str = ""
    amounts_extracted: Dict[str, Any] = field(default_factory=dict)
    ocr_text_hash: Optional[str] = None
    text_preview: str = ""  # first N chars for list views; full text optional

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "InvoiceRecord":
        return InvoiceRecord(
            id=d["id"],
            source_path=d["source_path"],
            ingested_at=d["ingested_at"],
            classification=d.get("classification"),
            structured_fields=dict(d.get("structured_fields") or {}),
            context_signals=list(d.get("context_signals") or []),
            machine_pl_stage=d.get("machine_pl_stage", ProgressivePLStage.UNKNOWN.value),
            pl_stage=d.get("pl_stage", ProgressivePLStage.UNKNOWN.value),
            user_pl_stage_override=d.get("user_pl_stage_override"),
            user_tags=list(d.get("user_tags") or []),
            user_notes=d.get("user_notes") or "",
            amounts_extracted=dict(d.get("amounts_extracted") or {}),
            ocr_text_hash=d.get("ocr_text_hash"),
            text_preview=d.get("text_preview") or "",
        )


@dataclass
class ProcessingRevision:
    invoice_id: str
    created_at: str
    payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"invoice_id": self.invoice_id, "created_at": self.created_at, "payload": self.payload}


@dataclass
class PLSnapshot:
    id: Optional[int] = None
    period_start: str = ""  # YYYY-MM-DD
    period_end: str = ""
    bucket: str = "unknown"  # revenue | expense | unknown
    total: float = 0.0
    currency: str = "USD"
    source_invoice_ids: List[str] = field(default_factory=list)
    computed_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        if d.get("id") is None:
            d.pop("id", None)
        return d


def iso_now() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
