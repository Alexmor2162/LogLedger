"""
Parse currency amounts and extend structured field extraction from OCR text.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from nlp.preprocessing import extract_structured_fields

# Currency symbols / codes near numbers
_AMOUNT_RE = re.compile(
    r"(?:^|\s)([\$€£]|USD|EUR|GBP)\s*([\d,]+\.?\d*)|([\d,]+\.?\d*)\s*(?:USD|EUR|GBP|\$|€|£)",
    re.IGNORECASE,
)

# Standalone money-like decimals (e.g. "14.47" or "14,47" without $) — common on receipts
_STANDALONE_MONEY = re.compile(
    r"(?<![\d.])(\d{1,7}[.,]\d{2})(?![\d])",
    re.MULTILINE,
)

# Label → regex for (amount) capture group 1 = value string
_LABELED_AMOUNT_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("subtotal", re.compile(r"(?i)(sub\s*total|sub-total)[^\n\d]{0,24}([\d,]+\.?\d{0,2})")),
    ("tax", re.compile(r"(?i)(sales\s+tax|vat|gst|hst|tax)[^\n\d]{0,20}([\d,]+\.?\d{0,2})")),
    ("tip", re.compile(r"(?i)(tip|gratuity)[^\n\d]{0,20}([\d,]+\.?\d{0,2})")),
    ("discount", re.compile(r"(?i)(discount|savings|off)[^\n\d]{0,20}([\d,]+\.?\d{0,2})")),
    ("service_charge", re.compile(r"(?i)(service\s*(?:charge|fee)|svc)[^\n\d]{0,20}([\d,]+\.?\d{0,2})")),
    (
        "other_payment",
        re.compile(r"(?i)(other\s+payments?|additional\s+payment|misc(?:ellaneous)?\s*(?:fee|charge)?)[^\n\d]{0,28}([\d,]+\.?\d{0,2})"),
    ),
    ("change", re.compile(r"(?i)(change|cash\s*back)[^\n\d]{0,20}([\d,]+\.?\d{0,2})")),
    ("payment", re.compile(r"(?i)(amount\s*tendered|paid|payment\s*received)[^\n\d]{0,24}([\d,]+\.?\d{0,2})")),
]


def _parse_number(s: str) -> Optional[float]:
    s = s.replace(",", "").strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_money_token(raw: str) -> Optional[float]:
    """
    Parse a single OCR amount token, including European decimal comma (14,47).
    """
    raw = raw.strip().replace(" ", "")
    if not raw:
        return None
    # European-style: exactly digits, comma, two fraction digits (not thousand sep)
    if re.match(r"^\d{1,6},\d{2}$", raw):
        return _parse_number(raw.replace(",", "."))
    # US thousands: 1,234.56
    if re.match(r"^\d{1,3}(,\d{3})+(\.\d+)?$", raw):
        return _parse_number(raw.replace(",", ""))
    return _parse_number(raw.replace(",", ""))


def largest_currency_amount(text: str) -> Optional[Tuple[float, str]]:
    """Return (value, raw) for the largest currency-like amount found."""
    best: Optional[Tuple[float, str]] = None
    for m in _AMOUNT_RE.finditer(text or ""):
        grp = m.group(2) or m.group(3)
        if not grp:
            continue
        val = parse_money_token(grp)
        if val is None:
            continue
        raw = m.group(0).strip()
        if best is None or val > best[0]:
            best = (val, raw)
    # Bare decimals like 14.47 (no currency symbol) — many receipt OCR outputs
    for m in _STANDALONE_MONEY.finditer(text or ""):
        val = parse_money_token(m.group(1))
        if val is None:
            continue
        raw = m.group(0).strip()
        if best is None or val > best[0]:
            best = (val, raw)
    return best


def _collect_labeled_amounts(text: str) -> List[Dict[str, Any]]:
    """Key payment lines: subtotal, tax, tip, other payments, etc."""
    rows: List[Dict[str, Any]] = []
    seen: set = set()
    t = text or ""
    for key, pat in _LABELED_AMOUNT_PATTERNS:
        for m in pat.finditer(t):
            raw_num = m.group(2)
            val = parse_money_token(raw_num)
            if val is None:
                continue
            sig = (key, round(val, 2), m.start())
            if sig in seen:
                continue
            seen.add(sig)
            rows.append(
                {
                    "key": key,
                    "amount": val,
                    "raw": m.group(0).strip()[:120],
                }
            )
    return rows


def _total_line_candidates(text: str) -> List[Tuple[float, str]]:
    """Backward-compatible: amounts on total/due lines (no positions)."""
    scored = _scored_grand_total_candidates(text)
    return [(v, snip) for v, _, _, _, snip in scored]


# (priority, regex) — higher priority = stronger signal for *final* invoice/receipt total.
# Multiple totals on a page: we later prefer higher priority, then last occurrence in text.
# Spacer between label and amount: must NOT consume digits (otherwise "14,47" → "14," + "7").
_SP = r"[^\d\n]{0,50}"

_GRAND_TOTAL_PATTERNS: List[Tuple[int, re.Pattern]] = [
    (120, re.compile(rf"(?is)(?<![a-z])grand\s+total\b{_SP}[\$€£]?\s*([\d,]+\.?\d{{0,2}})")),
    (118, re.compile(rf"(?is)(?<![a-z])invoice\s+total\b{_SP}[\$€£]?\s*([\d,]+\.?\d{{0,2}})")),
    (115, re.compile(rf"(?is)\b(?:net\s+due|net\s+amount\s+due|balance\s+due|amount\s+due|total\s+due)\b{_SP}[\$€£]?\s*([\d,]+\.?\d{{0,2}})")),
    (112, re.compile(rf"(?is)\b(?:pay\s+this\s+amount|amount\s+payable|total\s+payable|total\s+amount\s+due)\b{_SP}[\$€£]?\s*([\d,]+\.?\d{{0,2}})")),
    (108, re.compile(rf"(?is)\border\s+total\b{_SP}[\$€£]?\s*([\d,]+\.?\d{{0,2}})")),
    (105, re.compile(rf"(?is)(?<![a-z])(?:grand\s+)?total\b(?!\s*weight){_SP}[\$€£]?\s*([\d,]+\.?\d{{0,2}})")),
    (100, re.compile(rf"(?is)\b(?:amt\.?\s*due|amount\s+owing)\b{_SP}[\$€£]?\s*([\d,]+\.?\d{{0,2}})")),
    (95, re.compile(rf"(?is)(?:amount\s*due|balance\s*due|pay\s*this|you\s*pay)\b{_SP}[\$€£]?\s*([\d,]+\.?\d{{0,2}})")),
    (92, re.compile(r"(?is)^\s*total\b\s*[:#]?\s*[\$€£]?\s*([\d,]+\.?\d{0,2})", re.MULTILINE)),
    (88, re.compile(rf"(?is)(?<![a-z])(?:grand\s+)?(?:total|amount\s*due|balance\s*due|total\s*due)\b{_SP}\n\s*[\$€£]?\s*([\d,]+\.?\d{{0,2}})")),
]


def _scored_grand_total_candidates(text: str) -> List[Tuple[float, int, int, int, str]]:
    """
    Return (value, start, end, priority, snippet) for each match.
    Snippet is truncated for debugging / UI.
    """
    out: List[Tuple[float, int, int, int, str]] = []
    t = text or ""
    for priority, pat in _GRAND_TOTAL_PATTERNS:
        for m in pat.finditer(t):
            g1 = m.group(1)
            if not g1:
                continue
            val = parse_money_token(g1)
            if val is None or val <= 0:
                continue
            snip = m.group(0).strip().replace("\n", " ")[:140]
            out.append((val, m.start(), m.end(), priority, snip))
    return out


def _labeled_amount_by_key(labeled: List[Dict[str, Any]], key: str) -> List[float]:
    return [float(r["amount"]) for r in labeled if r.get("key") == key and r.get("amount") is not None]


def _pick_best_grand_total(
    scored: List[Tuple[float, int, int, int, str]],
    labeled: List[Dict[str, Any]],
) -> Optional[Tuple[float, str]]:
    """
    Choose final total when OCR has many numbers: prefer strong labels, then last match
    (totals usually appear at the bottom), and avoid equaling a detected subtotal on weak labels.
    """
    if not scored:
        return None
    subtotals = _labeled_amount_by_key(labeled, "subtotal")

    def is_probably_subtotal_repeat(val: float, pri: int) -> bool:
        if pri >= 115:
            return False
        for s in subtotals:
            if abs(val - s) < 0.02:
                return True
        return False

    filtered: List[Tuple[float, int, int, int, str]] = []
    for val, start, end, pri, snip in scored:
        if is_probably_subtotal_repeat(val, pri):
            continue
        filtered.append((val, start, end, pri, snip))

    pool = filtered if filtered else list(scored)
    # Sort: highest priority first, then latest in document (largest end index)
    pool.sort(key=lambda x: (-x[3], -x[2]))
    val, _s, _e, _pri, _snip = pool[0]
    reason = "grand_total_line"
    if len({x[0] for x in pool}) > 1:
        reason = "grand_total_resolved_multi"
    return (val, reason)


def _format_amount_for_field(val: float) -> str:
    if abs(val - int(val)) < 1e-9:
        return str(int(val))
    s = f"{val:.2f}".rstrip("0").rstrip(".")
    return s or str(val)


def _apply_grand_total_resolution(out: Dict[str, Any], text: str) -> None:
    """
    When multiple amounts exist (line items, subtotal, tax, grand total), pick the best
    scored label instead of the first regex hit or largest number.
    """
    labeled = list(out.get("labeled_amounts") or [])
    scored = _scored_grand_total_candidates(text)
    if not scored:
        return
    picked = _pick_best_grand_total(scored, labeled)
    if not picked:
        return
    best_val, reason = picked
    cur = parse_money_token(str(out.get("total_amount") or ""))
    if cur is not None and abs(cur - best_val) < 0.02:
        out["total_amount_resolved"] = reason
        return
    out["total_amount"] = _format_amount_for_field(best_val)
    out["total_amount_resolved"] = reason
    out.pop("total_amount_heuristic", None)


def _refine_zero_total(out: Dict[str, Any], text: str) -> None:
    """If total is missing/0 but OCR has a clear Total line or bare money amount, fix it."""
    raw_total = out.get("total_amount")
    tv = parse_money_token(str(raw_total)) if raw_total not in (None, "") else None
    if tv is not None and tv > 0:
        return

    scored = _scored_grand_total_candidates(text)
    labeled = list(out.get("labeled_amounts") or [])
    picked = _pick_best_grand_total(scored, labeled) if scored else None
    if picked:
        val, reason = picked
        out["total_amount"] = _format_amount_for_field(val)
        out["total_amount_refined"] = True
        out["total_amount_resolved"] = reason
        return

    cands = _total_line_candidates(text)
    if cands:
        best_val = max(c[0] for c in cands)
        if best_val > 0:
            out["total_amount"] = _format_amount_for_field(best_val)
            out["total_amount_refined"] = True
            return

    largest = largest_currency_amount(text)
    if largest and largest[0] > 0:
        v, raw = largest
        out["total_amount"] = _format_amount_for_field(v)
        out["total_amount_heuristic"] = True
        out.setdefault("largest_amount_value", v)
        out.setdefault("largest_amount_raw", raw)


def merge_structured_fields(text: str) -> Dict[str, Any]:
    """
    Start with extract_structured_fields; add parsed amounts, labeled lines, and total refinement.
    """
    base = extract_structured_fields(text)
    out: Dict[str, Any] = {k: v for k, v in base.items()}

    labeled = _collect_labeled_amounts(text or "")
    if labeled:
        out["labeled_amounts"] = labeled

    largest = largest_currency_amount(text or "")
    if largest:
        out["largest_amount_value"] = largest[0]
        out["largest_amount_raw"] = largest[1]

    # If total_amount missing but we have a clear "Total" line, try regex (not inside "Subtotal")
    if not out.get("total_amount"):
        m = re.search(
            r"(?i)(?:(?<![a-z])(?:grand\s+)?total\b|amount\s+due|balance\s+due)[\s:]*[\$€£]?\s*([\d,]+\.?\d*)",
            text or "",
        )
        if m:
            out["total_amount"] = m.group(1).strip()

    # Last resort: largest currency-like number in OCR (may be a line item, not grand total)
    if not out.get("total_amount") and out.get("largest_amount_raw"):
        raw = str(out["largest_amount_raw"])
        m = re.search(r"([\d,]+\.?\d*)", raw)
        if m:
            out["total_amount"] = m.group(1).strip()
            out["total_amount_heuristic"] = True

    # Fix "0" or missing total when OCR puts the amount on the next line or without $
    _refine_zero_total(out, text or "")

    # Prefer scored grand-total lines over first-match / largest-number heuristics
    _apply_grand_total_resolution(out, text or "")

    return out


def parse_total_amount_string(s: Optional[str]) -> Optional[float]:
    if not s:
        return None
    return parse_money_token(str(s))


def extract_amount_lines(text: str, max_lines: int = 30) -> List[Dict[str, Any]]:
    """Heuristic (label, amount) pairs from line-oriented text."""
    lines = (text or "").splitlines()
    rows: List[Dict[str, Any]] = []
    line_re = re.compile(r"^(.{2,50}?)[\s:.\-]+\s*[\$€£]?\s*([\d,]+\.?\d*)\s*$")
    for line in lines:
        line = line.strip()
        if len(line) < 4:
            continue
        m = line_re.match(line)
        if m:
            label, num = m.group(1).strip(), m.group(2)
            val = parse_money_token(num)
            if val is not None:
                rows.append({"label": label, "amount": val, "raw": line})
        if len(rows) >= max_lines:
            break
    return rows
