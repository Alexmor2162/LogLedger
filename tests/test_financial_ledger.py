"""Unit and light integration tests for financial ledger."""

from __future__ import annotations

from pathlib import Path

import pytest

from financial.context import analyze_document_context, compute_machine_pl_stage
from financial.export_csv import export_invoices_csv
from financial.ingest import ingest_document_result
from financial.rollup import recompute_and_store_pl, rollup_invoices
from financial.schemas import InvoiceRecord, ProgressivePLStage, iso_now
from financial.store import LedgerStore
from financial.amounts import merge_structured_fields, largest_currency_amount, parse_money_token
from nlp.preprocessing import extract_structured_fields


def test_extract_does_not_use_receipt_as_invoice_number() -> None:
    messy = "Receipt\nReceipt\nStore purchase"
    sf = extract_structured_fields(messy)
    assert sf.get("invoice_number") is None or sf["invoice_number"].lower() != "receipt"


def test_extract_eu_date_dots() -> None:
    sf = extract_structured_fields("Purchase on 15.03.2024 for $10.00")
    assert sf.get("date") == "15.03.2024"


def test_total_amount_next_line_and_bare_decimals() -> None:
    t1 = "CAFE RECEIPT\nTOTAL\n$14.47"
    sf1 = merge_structured_fields(t1)
    assert parse_money_token(sf1["total_amount"]) == 14.47

    t2 = "Line 1\n3.50\nAmount 14.47"
    sf2 = merge_structured_fields(t2)
    assert parse_money_token(sf2["total_amount"]) == 14.47


def test_labeled_amounts_subtotal_tax_other() -> None:
    text = "Subtotal 10.00 Sales Tax 1.00 Other Payment 3.47 Total 14.47"
    sf = merge_structured_fields(text)
    assert "labeled_amounts" in sf
    keys = {row["key"] for row in sf["labeled_amounts"]}
    assert "subtotal" in keys
    assert "tax" in keys
    assert "other_payment" in keys
    assert parse_money_token(sf["total_amount"]) == 14.47


def test_receipt_subtotal_vs_grand_total_multiline() -> None:
    text = "STORE RECEIPT\nSubtotal $10.00\nTax $1.00\nTotal $14.47"
    sf = merge_structured_fields(text)
    assert parse_money_token(sf["total_amount"]) == 14.47


def test_grand_total_beats_column_total_and_subtotal() -> None:
    text = """
    Qty Total 5.00
    Subtotal 100.00
    Tax 8.00
    Grand Total 108.00
    """
    sf = merge_structured_fields(text)
    assert parse_money_token(sf["total_amount"]) == 108.0


def test_european_decimal_comma_in_total() -> None:
    sf = merge_structured_fields("Total 14,47 EUR")
    assert abs(parse_money_token(sf["total_amount"]) - 14.47) < 0.001


def test_progressive_stage_invoice_keywords() -> None:
    text = "INVOICE #123\nTotal: $450.00\nDate: 01/15/2024"
    sf = merge_structured_fields(text)
    stage = compute_machine_pl_stage(text, sf)
    assert _stage_rank(stage) >= _stage_rank(ProgressivePLStage.INVOICE_LIKE)


def _stage_rank(s: ProgressivePLStage) -> int:
    order = list(ProgressivePLStage)
    return order.index(s)


def test_pl_keywords_stage() -> None:
    text = (
        "Profit and Loss summary. Revenue from operations. "
        "Operating expense categories. Net income discussion."
    )
    sf = merge_structured_fields(text)
    stage = compute_machine_pl_stage(text, sf)
    assert stage == ProgressivePLStage.PL_KEYWORDS


def test_context_signals_include_classifier() -> None:
    text = "Invoice total $50"
    sigs, stage = analyze_document_context(
        text,
        classification={"label": "invoice", "confidence": 0.9},
        structured_fields=merge_structured_fields(text),
    )
    codes = {s.code for s in sigs}
    assert "classifier_label" in codes


def test_largest_currency_amount() -> None:
    t = "Subtotal $10.00\nTotal $999.99 USD"
    best = largest_currency_amount(t)
    assert best is not None
    assert best[0] == 999.99


def test_rollup_groups_month(tmp_path: Path) -> None:
    inv = InvoiceRecord(
        id="i1",
        source_path="/x.jpg",
        ingested_at="2024-03-15T12:00:00Z",
        structured_fields={"date": "2024-03-01", "total_amount": "100"},
        classification={"label": "invoice", "confidence": 0.8},
        amounts_extracted={"rollup_total": 100.0, "currency": "USD"},
        text_preview="Vendor bill payment to supplier",
    )
    snaps = rollup_invoices([inv])
    assert len(snaps) >= 1
    assert snaps[0].bucket in ("expense", "unknown", "revenue")


def test_store_insert_and_export_csv(tmp_path: Path) -> None:
    db = tmp_path / "ledger.sqlite"
    store = LedgerStore(str(db))
    doc = {
        "image_path": str(tmp_path / "a.jpg"),
        "text": "Invoice\nTotal $25.00\nDate 2024-01-01",
        "classification": {"label": "invoice", "confidence": 0.7},
    }
    fin = ingest_document_result(doc, store=store, persist=True)
    inv_id = fin["invoice_record"]["id"]
    assert store.get_invoice(inv_id) is not None

    out = tmp_path / "out.csv"
    export_invoices_csv(store, str(out))
    txt = out.read_text(encoding="utf-8")
    assert inv_id in txt


def test_recompute_pl(tmp_path: Path) -> None:
    db = tmp_path / "ledger2.sqlite"
    store = LedgerStore(str(db))
    rec = InvoiceRecord(
        id="x1",
        source_path="p",
        ingested_at=iso_now(),
        structured_fields={"date": "2024-05-10", "total_amount": "50"},
        amounts_extracted={"rollup_total": 50.0},
        text_preview="expense payment",
    )
    store.insert_invoice(rec)
    snaps = recompute_and_store_pl(store)
    assert isinstance(snaps, list)
    loaded = store.list_pl_snapshots()
    assert len(loaded) >= 1


def test_api_health() -> None:
    from fastapi.testclient import TestClient

    from api.main import app

    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_api_requires_key_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from api.main import app

    monkeypatch.setenv("FINANCIAL_API_KEY", "secret")
    client = TestClient(app)
    r = client.get("/ledger/invoices")
    assert r.status_code == 401
    r2 = client.get("/ledger/invoices", headers={"X-API-Key": "secret"})
    assert r2.status_code == 200
