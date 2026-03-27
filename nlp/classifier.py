from transformers import AutoTokenizer, AutoModelForSequenceClassification
import torch
import json
from typing import Union, List, Dict, Optional
from pathlib import Path
import os


# Global model cache for efficiency
_model_cache = {}
_tokenizer_cache = {}
_label_mapping_cache = {}


def load_label_mapping(model_path: str) -> Optional[Dict]:
    """
    Load label mapping from fine-tuned model directory.
    
    Args:
        model_path: Path to model directory
        
    Returns:
        Label mapping dictionary or None
    """
    label_file = Path(model_path) / "label_mapping.json"
    if label_file.exists():
        with open(label_file, 'r') as f:
            return json.load(f)
    return None


def classify_text(
    text: Union[str, List[str]],
    model_name: Optional[str] = None,
    model_path: Optional[str] = None,
    use_finetuned: bool = False,
    max_length: int = 512,
    return_probs: bool = True
) -> Union[Dict[str, Union[str, float]], List[Dict[str, Union[str, float]]]]:
    """
    Classify text using a pre-trained or fine-tuned model.
    
    Args:
        text: Single text string or list of text strings to classify
        model_name: Hugging Face model identifier (for pre-trained models)
        model_path: Path to fine-tuned model directory (for fine-tuned models)
        use_finetuned: If True, use fine-tuned model from model_path
        max_length: Maximum sequence length
        return_probs: If True, return probabilities for all classes
        
    Returns:
        For single text: Dictionary with 'label' and optionally 'probabilities'
        For multiple texts: List of such dictionaries
    """
    # Determine which model to use (local path must exist; else HF treats path as repo id and fails)
    default_pretrained = "distilbert-base-uncased-finetuned-sst-2-english"
    if use_finetuned and model_path and Path(model_path).exists():
        model_identifier = str(Path(model_path).resolve())
        is_finetuned = True
    elif model_name:
        model_identifier = model_name
        is_finetuned = False
    else:
        default_finetuned = "nlp/training/checkpoints/best_model"
        if Path(default_finetuned).exists():
            model_identifier = str(Path(default_finetuned).resolve())
            is_finetuned = True
        else:
            model_identifier = default_pretrained
            is_finetuned = False

    # If we think we're using a local model but path doesn't exist, use pretrained
    if is_finetuned and not Path(model_identifier).exists():
        model_identifier = default_pretrained
        is_finetuned = False

    # Load tokenizer and model (with caching)
    if model_identifier not in _tokenizer_cache:
        _tokenizer_cache[model_identifier] = AutoTokenizer.from_pretrained(model_identifier)
    tokenizer = _tokenizer_cache[model_identifier]
    
    if model_identifier not in _model_cache:
        _model_cache[model_identifier] = AutoModelForSequenceClassification.from_pretrained(model_identifier)
        _model_cache[model_identifier].eval()
    model = _model_cache[model_identifier]
    
    # Load label mapping if fine-tuned
    id_to_label = None
    if is_finetuned:
        if model_identifier not in _label_mapping_cache:
            mapping = load_label_mapping(model_identifier)
            if mapping:
                _label_mapping_cache[model_identifier] = mapping.get('id_to_label', {})
        id_to_label = _label_mapping_cache.get(model_identifier)
        
        # Convert string keys to int
        if id_to_label:
            id_to_label = {int(k): v for k, v in id_to_label.items()}
    
    # Handle single string or list of strings
    is_single = isinstance(text, str)
    texts = [text] if is_single else text
    
    # Tokenize inputs
    inputs = tokenizer(
        texts,
        padding=True,
        truncation=True,
        max_length=max_length,
        return_tensors="pt"
    )
    
    # Perform classification
    with torch.no_grad():
        outputs = model(**inputs)
        predictions = torch.nn.functional.softmax(outputs.logits, dim=-1)
    
    # Process results
    results = []
    for pred in predictions:
        scores = pred.tolist()
        predicted_idx = scores.index(max(scores))
        
        # Get label name
        if id_to_label:
            label = id_to_label.get(predicted_idx, f"LABEL_{predicted_idx}")
        elif hasattr(model.config, 'id2label') and model.config.id2label:
            label = model.config.id2label.get(predicted_idx, f"LABEL_{predicted_idx}")
        else:
            label = f"LABEL_{predicted_idx}"
        
        result = {
            'label': label,
            'confidence': scores[predicted_idx]
        }
        
        if return_probs:
            # Add probabilities for all classes
            probabilities = {}
            for idx, score in enumerate(scores):
                if id_to_label:
                    prob_label = id_to_label.get(idx, f"LABEL_{idx}")
                elif hasattr(model.config, 'id2label') and model.config.id2label:
                    prob_label = model.config.id2label.get(idx, f"LABEL_{idx}")
                else:
                    prob_label = f"LABEL_{idx}"
                probabilities[prob_label] = score
            result['probabilities'] = probabilities
        
        results.append(result)
    
    # Return single result or list based on input
    return results[0] if is_single else results


def classify_document_type(
    text: Union[str, List[str]],
    model_path: Optional[str] = None
) -> Union[Dict, List[Dict]]:
    """
    Classify document type (invoice, receipt, etc.) using fine-tuned model.
    
    Args:
        text: Document text (single or list)
        model_path: Path to fine-tuned model (default: auto-detect)
        
    Returns:
        Classification result with document type
    """
    # Use fine-tuned model only if path exists; otherwise classify_text uses pretrained
    if model_path is None:
        default_check = Path("nlp/training/checkpoints/best_model")
        if default_check.exists():
            model_path = str(default_check.resolve())
        else:
            checkpoint_dir = Path("nlp/training/checkpoints")
            if checkpoint_dir.exists():
                checkpoints = list(checkpoint_dir.glob("*/final_model"))
                if checkpoints:
                    model_path = str(checkpoints[-1].resolve())
                else:
                    model_path = None
            else:
                model_path = None

    return classify_text(
        text,
        model_path=model_path,
        use_finetuned=(model_path is not None),
        return_probs=True
    )


if __name__ == "__main__":
    # Example usage
    import sys
    
    if len(sys.argv) > 1:
        text = " ".join(sys.argv[1:])
    else:
        # Example logistics document text
        text = """
        INVOICE #INV-2024-001
        
        From: ABC Company Inc.
        123 Main Street, New York, NY 10001
        
        Bill To: XYZ Corporation
        456 Business Ave, Los Angeles, CA 90001
        
        Date: 2024-01-15
        
        Item    Description    Quantity    Price    Total
        1       Product A      10          $50.00   $500.00
        2       Product B      5           $30.00   $150.00
        
        Total Amount: $650.00
        """
    
    # Classify using fine-tuned model (if available) or pre-trained
    result = classify_document_type(text)
    print(f"Document Text (first 100 chars): {text[:100]}...")
    print(f"\nClassification:")
    print(f"  Document Type: {result['label']}")
    print(f"  Confidence: {result['confidence']:.4f} ({result['confidence']*100:.2f}%)")
    
    if 'probabilities' in result:
        print(f"\n  All Probabilities:")
        for label, prob in sorted(result['probabilities'].items(), key=lambda x: x[1], reverse=True):
            print(f"    {label}: {prob:.4f} ({prob*100:.2f}%)")
    
    # Example with multiple texts
    texts = [
        "INVOICE #001 - Total: $500.00",
        "RECEIPT - Thank you for your purchase",
        "SHIPPING LABEL - Delivery to: 123 Main St"
    ]
    results = classify_document_type(texts)
    print("\n" + "="*60)
    print("Multiple Documents:")
    print("="*60)
    for text, result in zip(texts, results):
        print(f"\nText: {text}")
        print(f"  Type: {result['label']}")
        print(f"  Confidence: {result['confidence']:.4f}")
