# Document classifier evaluation (weak labels)

- **Checkpoint:** `nlp/training/checkpoints/best_model`
- **Eval size:** 146 (held-out 15% stratified split)
- **Macro F1:** 1.0000
- **Weighted F1:** 1.0000

## Confusion matrix (rows=true, cols=pred)

| | pred invoice | pred receipt |
|---|---|---|
| true invoice | 128 | 0 |
| true receipt | 0 | 18 |

*Labels are weakly supervised from OCR text (see `nlp/training/weak_labels.py`).*
