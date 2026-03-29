"""Smoke tests when nlp/training/checkpoints/best_model exists (gitignored)."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CKPT = ROOT / "nlp" / "training" / "checkpoints" / "best_model"


@pytest.mark.skipif(not CKPT.is_dir(), reason="Fine-tuned checkpoint not present (run train_classifier.py)")
def test_classify_document_type_uses_logistics_labels() -> None:
    from nlp.classifier import classify_document_type

    r = classify_document_type(
        "RECEIPT Thank you CASHIER TOTAL 12.50 CHANGE 0.50",
        model_path=str(CKPT),
    )
    assert r["label"] in ("invoice", "receipt")
    assert "probabilities" in r
    assert set(r["probabilities"].keys()) == {"invoice", "receipt"}
