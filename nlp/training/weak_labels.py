"""
Weak document-type labels derived from OCR text.

Gold `document_type` in data/annotations is often a single constant (e.g. all "invoice")
while SROIE-style receipts are semantically receipts. These rules produce a binary
receipt vs invoice target for classifier training and evaluation.
"""

from __future__ import annotations

import re
from typing import Literal, Tuple

DocLabel = Literal["invoice", "receipt"]

_RX_RECEIPT = re.compile(
    r"\b(receipt|thank\s+you|cashier|change\b|cash\s+paid|member\b|pos\b|"
    r"sold\s+are\s+not\s+returnable|please\s+come\s+again)\b",
    re.I,
)
_RX_INVOICE = re.compile(
    r"\b(invoice|bill\s+to|remit\s+to|purchase\s+order|net\s*30|tax\s+invoice|"
    r"amount\s+due|payment\s+terms)\b",
    re.I,
)


def weak_label_from_text(text: str) -> Tuple[DocLabel, str]:
    """
    Return (label, reason) where reason is 'receipt_kw', 'invoice_kw', or 'default_receipt'.
    """
    t = text or ""
    has_r = bool(_RX_RECEIPT.search(t))
    has_i = bool(_RX_INVOICE.search(t))
    if has_i and not has_r:
        return "invoice", "invoice_kw"
    if has_r and not has_i:
        return "receipt", "receipt_kw"
    if has_i and has_r:
        # Both: prefer invoice when explicit invoice/tax language wins
        return "invoice", "both_pref_invoice"
    # Neither: SROIE corpus skew — default receipt for neutral POS-like slips
    if len(t) > 80 and "TOTAL" in t.upper():
        return "receipt", "default_receipt"
    return "invoice", "default_invoice"
