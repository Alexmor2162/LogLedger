"""
Period-based P&L rollups from invoice records (heuristic buckets).
"""

from __future__ import annotations

import re
from calendar import monthrange
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from financial.schemas import InvoiceRecord, PLSnapshot, iso_now
from financial.store import LedgerStore

_REVENUE_HINTS = re.compile(
    r"\b(revenue|sales|income|credit\s+note\s+refund)\b",
    re.IGNORECASE,
)
_EXPENSE_HINTS = re.compile(
    r"\b(expense|purchase|supplier|vendor\s+bill|payment\s+to|fee|service\s+charge)\b",
    re.IGNORECASE,
)


def _month_bounds(ingested_at: str) -> Tuple[str, str]:
    """Return (period_start, period_end) as YYYY-MM-DD for month of ingested_at."""
    try:
        dt = datetime.fromisoformat(ingested_at.replace("Z", "+00:00"))
        if dt.tzinfo:
            dt = dt.replace(tzinfo=None)
    except ValueError:
        dt = datetime.utcnow()
    start = datetime(dt.year, dt.month, 1)
    last = monthrange(dt.year, dt.month)[1]
    end = datetime(dt.year, dt.month, last)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


def _parse_date_from_fields(fields: Dict[str, Any]) -> Optional[Tuple[int, int]]:
    """Try to get (year, month) from structured date string."""
    raw = fields.get("date")
    if not raw:
        return None
    s = str(raw).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            part = s[:10] if len(s) >= 10 else s
            dt = datetime.strptime(part, fmt)
            return dt.year, dt.month
        except ValueError:
            continue
    m = re.search(r"(\d{4})[/-](\d{1,2})", s)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", s)
    if m:
        return int(m.group(3)), int(m.group(1))
    return None


def _period_for_invoice(rec: InvoiceRecord) -> Tuple[str, str]:
    ym = _parse_date_from_fields(rec.structured_fields or {})
    if ym:
        y, mo = ym
        last = monthrange(y, mo)[1]
        return f"{y:04d}-{mo:02d}-01", f"{y:04d}-{mo:02d}-{last:02d}"
    return _month_bounds(rec.ingested_at)


def _bucket_for_invoice(rec: InvoiceRecord) -> str:
    text = (rec.text_preview or "") + " " + str(rec.structured_fields or {})
    if _REVENUE_HINTS.search(text):
        return "revenue"
    if _EXPENSE_HINTS.search(text):
        return "expense"
    if rec.classification and rec.classification.get("label"):
        lab = str(rec.classification["label"]).lower()
        if "invoice" in lab or "receipt" in lab or "bill" in lab:
            return "expense"
    return "unknown"


def _amount_from_record(rec: InvoiceRecord) -> Tuple[float, str]:
    amt = rec.amounts_extracted or {}
    if isinstance(amt.get("rollup_total"), (int, float)):
        return float(amt["rollup_total"]), str(amt.get("currency") or "USD")
    sf = rec.structured_fields or {}
    raw = sf.get("total_amount")
    if raw:
        try:
            v = float(str(raw).replace(",", ""))
            return v, "USD"
        except ValueError:
            pass
    if isinstance(largest := amt.get("largest_amount_value"), (int, float)):
        return float(largest), str(amt.get("currency") or "USD")
    return 0.0, "USD"


def rollup_invoices(
    invoices: List[InvoiceRecord],
    default_currency: str = "USD",
) -> List[PLSnapshot]:
    """
    Aggregate invoices by calendar month and bucket (revenue / expense / unknown).
    """
    # key: (period_start, period_end, bucket, currency)
    agg: Dict[Tuple[str, str, str, str], Tuple[float, List[str]]] = {}
    computed = iso_now()

    for rec in invoices:
        p0, p1 = _period_for_invoice(rec)
        bucket = _bucket_for_invoice(rec)
        total, cur = _amount_from_record(rec)
        if not cur:
            cur = default_currency
        key = (p0, p1, bucket, cur)
        cur_sum, ids = agg.get(key, (0.0, []))
        cur_sum += total
        ids = ids + [rec.id]
        agg[key] = (cur_sum, ids)

    out: List[PLSnapshot] = []
    for (p0, p1, bucket, cur), (tot, ids) in sorted(agg.items()):
        out.append(
            PLSnapshot(
                period_start=p0,
                period_end=p1,
                bucket=bucket,
                total=tot,
                currency=cur,
                source_invoice_ids=sorted(set(ids)),
                computed_at=computed,
            )
        )
    return out


def recompute_and_store_pl(
    store: LedgerStore,
    default_currency: str = "USD",
) -> List[PLSnapshot]:
    """Recompute all P&L snapshots from invoices in the store."""
    invoices = store.list_invoices(limit=1000000)
    snaps = rollup_invoices(invoices, default_currency=default_currency)
    store.clear_pl_snapshots()
    for s in snaps:
        store.upsert_pl_snapshot(s)
    return snaps
