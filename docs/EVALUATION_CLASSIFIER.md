# Document classifier: training, weak labels, and evaluation evidence

This supports the **research narrative** that the pipeline uses a **fine-tuned lightweight transformer** (DistilBERT) for **logistics-related document types**, with **reproducible metrics** you can paste into the thesis or viva pack.

## Why “weak” labels?

The JSON files under `data/annotations/` often use a **single constant** `document_type` (e.g. all `"invoice"`) while the underlying SROIE-style text is frequently **receipt-like**. Training a classifier on one class only is impossible.

We therefore assign **binary weak labels** (`invoice` vs `receipt`) from OCR text using deterministic keyword rules in `nlp/training/weak_labels.py`. This is **weak supervision**: good enough to train a model and report **internal consistency** metrics; it is **not** a substitute for a fully expert-labelled corpus. Say that explicitly in your thesis.

## One-time setup

```bash
cd /path/to/ipd-prototype
source venv/bin/activate
pip install -r requirements.txt
```

## Train (downloads `distilbert-base-uncased` from Hugging Face)

```bash
python3 nlp/training/train_classifier.py
```

Output directory (default): `nlp/training/checkpoints/best_model/`  
This path is what `nlp/classifier.py` auto-detects as the fine-tuned checkpoint.

Options: `--epochs`, `--batch-size`, `--val-fraction`, `--annotations-dir`.

## Evaluate → thesis-friendly files

After training:

```bash
python3 nlp/training/evaluate_classifier.py
```

Generates:

- `nlp/training/reports/classifier_metrics.json` — machine-readable metrics + confusion matrix  
- `nlp/training/reports/classifier_metrics.md` — short table for appendices  

The eval script uses the **same stratified held-out fraction** (default 15%, seed 42) as training, so the **validation slice** matches the training split’s validation portion.

## What to tell the examiner

1. **Task:** Binary classification **invoice vs receipt** on OCR text (logistics-style slips).  
2. **Model:** DistilBERT sequence classifier, fine-tuned locally.  
3. **Labels:** Weak supervision from rules; limitation acknowledged.  
4. **Evidence:** `classifier_metrics.md` / `.json` after you run the scripts.  
5. **Checkpoint:** Keep `nlp/training/checkpoints/best_model/` on your submission medium (USB/zip); it is **gitignored** because of size.

### Interpreting very high F1 scores

If Macro F1 is near **1.0**, that mainly shows the model **fits the weak labelling rules** on the held-out split—not that every label is **human-gold truth**. For a stronger claim, manually label a small random subset (e.g. 50 documents) and report **agreement with the model** separately.

## If annotations are missing

These scripts expect `data/annotations/*.json` with a `text` field. If that folder is empty on another machine, copy your annotations or regenerate OCR+JSON for your corpus first.
