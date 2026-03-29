#!/usr/bin/env python3
"""
Evaluate the fine-tuned checkpoint on a held-out split (same weak labels as training).
Writes JSON + Markdown under nlp/training/reports/ for thesis / examiner evidence.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from transformers import AutoModelForSequenceClassification, AutoTokenizer

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nlp.training.weak_labels import weak_label_from_text  # noqa: E402

LABELS = ["invoice", "receipt"]
LABEL2ID = {l: i for i, l in enumerate(LABELS)}


def _load_rows(annotations_dir: Path):
    texts, y = [], []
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
        y.append(LABEL2ID[lab])
    return texts, np.array(y, dtype=np.int64)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--annotations-dir", type=Path, default=ROOT / "data" / "annotations")
    ap.add_argument(
        "--model-dir",
        type=Path,
        default=ROOT / "nlp" / "training" / "checkpoints" / "best_model",
    )
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--val-fraction", type=float, default=0.15)
    ap.add_argument(
        "--reports-dir",
        type=Path,
        default=ROOT / "nlp" / "training" / "reports",
    )
    ap.add_argument("--batch-size", type=int, default=16)
    args = ap.parse_args()

    texts, y = _load_rows(args.annotations_dir)
    if len(set(y.tolist())) < 2:
        print("Need two classes in weak labels.", file=sys.stderr)
        sys.exit(1)

    _, x_test, _, y_test = train_test_split(
        texts,
        y,
        test_size=args.val_fraction,
        random_state=args.seed,
        stratify=y,
    )

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    tok = AutoTokenizer.from_pretrained(args.model_dir)
    model = AutoModelForSequenceClassification.from_pretrained(args.model_dir)
    model.eval()
    model.to(device)

    preds = []
    for i in range(0, len(x_test), args.batch_size):
        batch = x_test[i : i + args.batch_size]
        enc = tok(
            batch,
            truncation=True,
            padding=True,
            max_length=256,
            return_tensors="pt",
        )
        enc = {k: v.to(device) for k, v in enc.items()}
        with torch.no_grad():
            logits = model(**enc).logits.cpu().numpy()
        preds.extend(np.argmax(logits, axis=-1).tolist())

    y_pred = np.array(preds, dtype=np.int64)
    macro_f1 = float(f1_score(y_test, y_pred, average="macro", zero_division=0))
    weighted_f1 = float(f1_score(y_test, y_pred, average="weighted", zero_division=0))
    report = classification_report(
        y_test,
        y_pred,
        target_names=LABELS,
        zero_division=0,
        output_dict=True,
    )
    cm = confusion_matrix(y_test, y_pred).tolist()

    args.reports_dir.mkdir(parents=True, exist_ok=True)
    try:
        model_rel = str(args.model_dir.resolve().relative_to(ROOT))
    except ValueError:
        model_rel = str(args.model_dir)
    payload = {
        "model_dir": model_rel,
        "n_eval": int(len(y_test)),
        "val_fraction": args.val_fraction,
        "seed": args.seed,
        "weak_labels": True,
        "macro_f1": macro_f1,
        "weighted_f1": weighted_f1,
        "classification_report": report,
        "confusion_matrix": {"labels": LABELS, "matrix": cm},
    }
    jpath = args.reports_dir / "classifier_metrics.json"
    jpath.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md = [
        "# Document classifier evaluation (weak labels)",
        "",
        f"- **Checkpoint:** `{model_rel}`",
        f"- **Eval size:** {len(y_test)} (held-out {args.val_fraction:.0%} stratified split)",
        f"- **Macro F1:** {macro_f1:.4f}",
        f"- **Weighted F1:** {weighted_f1:.4f}",
        "",
        "## Confusion matrix (rows=true, cols=pred)",
        "",
        f"| | pred {LABELS[0]} | pred {LABELS[1]} |",
        "|---|---|---|",
        f"| true {LABELS[0]} | {cm[0][0]} | {cm[0][1]} |",
        f"| true {LABELS[1]} | {cm[1][0]} | {cm[1][1]} |",
        "",
        "*Labels are weakly supervised from OCR text (see `nlp/training/weak_labels.py`).*",
        "",
    ]
    (args.reports_dir / "classifier_metrics.md").write_text("\n".join(md), encoding="utf-8")
    print(f"Wrote {jpath} and classifier_metrics.md")


if __name__ == "__main__":
    main()
