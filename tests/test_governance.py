"""Tests for governance report assembly."""

from __future__ import annotations

from financial.governance import build_governance_report


def test_build_governance_report_basic() -> None:
    invoice = {
        "id": "inv_test_1",
        "ingested_at": "2025-01-01T12:00:00Z",
        "classification": {"label": "invoice", "confidence": 0.82},
        "machine_pl_stage": "has_date_and_total",
        "pl_stage": "has_date_and_total",
        "user_pl_stage_override": None,
        "structured_fields": {"date": "2025-01-01", "total_amount": "100.00"},
        "text_preview": "Invoice total 100 USD",
        "ocr_text_hash": "abc123",
    }
    revisions = [
        {
            "invoice_id": "inv_test_1",
            "created_at": "2025-01-01T12:00:01Z",
            "payload": {"action": "ingest", "source": "ingest_document_result"},
        },
        {
            "invoice_id": "inv_test_1",
            "created_at": "2025-01-02T10:00:00Z",
            "payload": {"user_tags": ["reviewed"], "pl_stage": "has_date_and_total"},
        },
    ]
    gov = build_governance_report(invoice, revisions)
    assert "summary_paragraph" in gov
    assert "inv_test_1" in gov["summary_paragraph"]
    assert len(gov["audit_timeline"]) == 2
    assert gov["audit_timeline"][0]["description"]
    assert isinstance(gov["reviewer_checklist"], list)
    assert gov["governance_metadata"]["ingested_at"] == "2025-01-01T12:00:00Z"
    assert gov["governance_metadata"]["has_user_override"] is False


def test_governance_suggestions_override() -> None:
    inv = {
        "id": "x",
        "classification": None,
        "machine_pl_stage": "unknown",
        "pl_stage": "unknown",
        "structured_fields": {},
        "text_preview": "",
    }
    gov = build_governance_report(inv, [], suggestions_override=["Check A", "Check B"])
    assert gov["reviewer_checklist"] == ["Check A", "Check B"]
