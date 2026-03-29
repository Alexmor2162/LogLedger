#!/usr/bin/env python3
"""
Fine-tune DistilBERT for binary logistics document type (invoice vs receipt).

Uses weak labels from OCR text (see weak_labels.py) when gold JSON labels are uniform.
Saves to nlp/training/checkpoints/best_model for nlp.classifier.classify_document_type.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
import inspect

from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    Trainer,
    TrainingArguments,
)

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nlp.training.weak_labels import weak_label_from_text  # noqa: E402

LABELS = ["invoice", "receipt"]
LABEL2ID = {l: i for i, l in enumerate(LABELS)}
ID2LABEL = {i: l for i, l in enumerate(LABELS)}


def _load_annotation_rows(annotations_dir: Path) -> tuple[list[str], list[int]]:
    texts: list[str] = []
    label_ids: list[int] = []
    for p in sorted(annotations_dir.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        text = (data.get("text") or "").strip()
        if len(text) < 20:
            continue
        lab, _ = weak_label_from_text(text)
        texts.append(text[:4000])
        label_ids.append(LABEL2ID[lab])
    return texts, label_ids


def _compute_metrics_builder():
    def compute_metrics(eval_pred):
        logits, labels = eval_pred
        preds = np.argmax(logits, axis=-1)
        return {
            "accuracy": float(accuracy_score(labels, preds)),
            "f1_macro": float(f1_score(labels, preds, average="macro", zero_division=0)),
            "f1_weighted": float(f1_score(labels, preds, average="weighted", zero_division=0)),
        }

    return compute_metrics


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--annotations-dir",
        type=Path,
        default=ROOT / "data" / "annotations",
        help="Directory of *.json annotations with OCR text",
    )
    ap.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "nlp" / "training" / "checkpoints" / "best_model",
        help="Where to save the fine-tuned model",
    )
    ap.add_argument("--model-name", default="distilbert-base-uncased")
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--max-length", type=int, default=256)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--val-fraction", type=float, default=0.15)
    args = ap.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    texts, label_ids = _load_annotation_rows(args.annotations_dir)
    if len(texts) < 50:
        print("Need at least 50 annotated texts; found", len(texts), file=sys.stderr)
        sys.exit(1)
    if len(set(label_ids)) < 2:
        print("Need both classes in weak labels; got only one.", file=sys.stderr)
        sys.exit(1)

    x_train, x_val, y_train, y_val = train_test_split(
        texts,
        label_ids,
        test_size=args.val_fraction,
        random_state=args.seed,
        stratify=label_ids,
    )

    tokenizer = AutoTokenizer.from_pretrained(args.model_name)
    model = AutoModelForSequenceClassification.from_pretrained(
        args.model_name,
        num_labels=len(LABELS),
        id2label=ID2LABEL,
        label2id=LABEL2ID,
    )

    def tok(examples):
        enc = tokenizer(
            examples["text"],
            truncation=True,
            padding="max_length",
            max_length=args.max_length,
        )
        enc["labels"] = examples["labels"]
        return enc

    train_ds = [{"text": t, "labels": y} for t, y in zip(x_train, y_train)]
    val_ds = [{"text": t, "labels": y} for t, y in zip(x_val, y_val)]

    from datasets import Dataset

    train_hf = Dataset.from_list(train_ds).map(tok, batched=True, remove_columns=["text"])
    val_hf = Dataset.from_list(val_ds).map(tok, batched=True, remove_columns=["text"])
    train_hf.set_format("torch", columns=["input_ids", "attention_mask", "labels"])
    val_hf.set_format("torch", columns=["input_ids", "attention_mask", "labels"])

    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)

    ta_sig = inspect.signature(TrainingArguments.__init__).parameters
    eval_kw = "eval_strategy" if "eval_strategy" in ta_sig else "evaluation_strategy"

    targs = TrainingArguments(
        output_dir=str(out.parent / "runs" / "current"),
        learning_rate=args.lr,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        num_train_epochs=args.epochs,
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="f1_macro",
        greater_is_better=True,
        save_total_limit=1,
        logging_steps=50,
        report_to=[],
        seed=args.seed,
        **{eval_kw: "epoch"},
    )

    trainer = Trainer(
        model=model,
        args=targs,
        train_dataset=train_hf,
        eval_dataset=val_hf,
        compute_metrics=_compute_metrics_builder(),
    )
    trainer.train()
    metrics = trainer.evaluate()
    trainer.save_model(str(out))
    tokenizer.save_pretrained(str(out))

    mapping = {
        "id_to_label": {str(i): lab for i, lab in ID2LABEL.items()},
        "label_to_id": LABEL2ID,
        "weak_labeling": True,
        "base_model": args.model_name,
        "n_train": len(x_train),
        "n_val": len(x_val),
        "eval_metrics": {k: float(v) for k, v in metrics.items() if isinstance(v, float)},
    }
    (out / "label_mapping.json").write_text(json.dumps(mapping, indent=2), encoding="utf-8")

    print(json.dumps({"saved_model": str(out), **mapping["eval_metrics"]}, indent=2))


if __name__ == "__main__":
    main()
