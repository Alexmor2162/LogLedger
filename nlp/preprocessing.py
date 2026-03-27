"""
Text Preprocessing Pipeline for OCR Output

This module provides functions for cleaning and normalizing text extracted from OCR,
specifically optimized for logistics documents (invoices, receipts, etc.).
"""

import re
import string
from typing import List, Optional, Dict, Union
import unicodedata


def clean_ocr_text(text: str, remove_special_chars: bool = False) -> str:
    """
    Clean OCR text by removing common OCR artifacts and errors.
    
    Args:
        text: Raw OCR text
        remove_special_chars: If True, remove all special characters except basic punctuation
        
    Returns:
        Cleaned text string
    """
    if not text:
        return ""
    
    # Remove common OCR artifacts
    # Remove zero-width characters
    text = re.sub(r'[\u200b-\u200f\ufeff]', '', text)
    
    # Fix common OCR mistakes (numbers/letters confusion)
    # '0' -> 'O' in certain contexts (but be careful with actual zeros)
    # '1' -> 'I' or 'l' in certain contexts
    # These are context-dependent, so we'll be conservative
    
    # Remove excessive whitespace
    text = re.sub(r'\s+', ' ', text)
    
    # Remove leading/trailing whitespace
    text = text.strip()
    
    # Fix common OCR spacing issues
    # Fix spacing around punctuation
    text = re.sub(r'\s+([.,;:!?])', r'\1', text)  # Remove space before punctuation
    text = re.sub(r'([.,;:!?])\s*([A-Za-z])', r'\1 \2', text)  # Add space after punctuation
    
    # Fix spacing around numbers and currency
    text = re.sub(r'\s+(\$|€|£|¥)', r'\1', text)  # Remove space before currency
    text = re.sub(r'(\d)\s+([A-Za-z])', r'\1 \2', text)  # Fix space between number and letter
    
    if remove_special_chars:
        # Keep only alphanumeric, basic punctuation, and whitespace
        allowed_chars = string.ascii_letters + string.digits + string.punctuation + ' \n\t'
        text = ''.join(c for c in text if c in allowed_chars)
    
    # Remove excessive newlines (more than 2 consecutive)
    text = re.sub(r'\n{3,}', '\n\n', text)
    
    return text


def normalize_text(
    text: str,
    lowercase: bool = False,
    remove_punctuation: bool = False,
    normalize_whitespace: bool = True
) -> str:
    """
    Normalize text format.
    
    Args:
        text: Input text
        lowercase: Convert to lowercase
        remove_punctuation: Remove all punctuation
        normalize_whitespace: Normalize whitespace characters
        
    Returns:
        Normalized text string
    """
    if not text:
        return ""
    
    # Normalize unicode (NFD -> NFC)
    text = unicodedata.normalize('NFC', text)
    
    if lowercase:
        text = text.lower()
    
    if normalize_whitespace:
        # Replace all whitespace variants with single space
        text = re.sub(r'\s+', ' ', text)
        text = text.strip()
    
    if remove_punctuation:
        # Remove punctuation but keep spaces
        text = text.translate(str.maketrans('', '', string.punctuation))
    
    return text


def segment_document(text: str, method: str = "line") -> List[str]:
    """
    Segment document text into logical sections.
    
    Args:
        text: Full document text
        method: Segmentation method - "line", "paragraph", or "sentence"
        
    Returns:
        List of text segments
    """
    if not text:
        return []
    
    if method == "line":
        # Split by newlines
        segments = [line.strip() for line in text.split('\n') if line.strip()]
    
    elif method == "paragraph":
        # Split by double newlines (paragraphs)
        segments = [para.strip() for para in text.split('\n\n') if para.strip()]
    
    elif method == "sentence":
        # Split by sentence endings
        # Simple sentence splitting (can be improved with NLTK/spaCy)
        sentence_endings = r'[.!?]+'
        segments = [s.strip() for s in re.split(sentence_endings, text) if s.strip()]
    
    else:
        raise ValueError(f"Unknown segmentation method: {method}")
    
    return segments


def _looks_like_invoice_id(token: str) -> bool:
    """Reject generic words the OCR often places after 'Receipt' / 'Invoice'."""
    if not token or len(token) > 48:
        return False
    t = token.strip().lower()
    bad = frozenset(
        {
            "receipt",
            "invoice",
            "bill",
            "number",
            "no",
            "total",
            "subtotal",
            "date",
            "due",
            "from",
            "to",
            "copy",
            "original",
            "tax",
            "amount",
            "payment",
            "balance",
        }
    )
    if t in bad:
        return False
    # Prefer tokens that look like real IDs (digits or INV-… style)
    if re.search(r"\d", token):
        return True
    if len(token) >= 4 and re.match(r"^[A-Za-z]{2,}[\w\-]*$", token):
        return True
    return False


def extract_structured_fields(text: str) -> Dict[str, Optional[str]]:
    """
    Extract common structured fields from logistics documents.
    
    Heuristic regex on OCR text — not a learned extractor. Noisy OCR, unusual
    layouts, or wording (e.g. \"Amt Due\" instead of \"Total\") often yield nulls.
    
    Args:
        text: Document text
        
    Returns:
        Dictionary with extracted fields
    """
    fields = {
        'invoice_number': None,
        'date': None,
        'total_amount': None,
        'vendor_name': None,
        'customer_name': None
    }
    
    # Extract invoice/receipt number (stricter patterns first — avoid "Receipt" as ID)
    invoice_patterns = [
        r'(?:invoice|inv)[\s#:]*#?\s*([A-Z0-9][A-Z0-9\-]{2,})',
        r'INV[\s#:]*([A-Z0-9][A-Z0-9\-]+)',
        r'(?:receipt|bill)\s*#?\s*([A-Z0-9][A-Z0-9\-]{2,})',
        r'(?:#|no\.?|number|ref\.?)[\s:]*([A-Z0-9][A-Z0-9\-]{2,})',
    ]
    for pattern in invoice_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            cand = match.group(1).strip()
            if _looks_like_invoice_id(cand):
                fields['invoice_number'] = cand
                break
            # Bad capture (e.g. second word "Receipt") — try next pattern
            continue
    
    # Extract date (common formats)
    date_patterns = [
        r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',  # MM/DD/YYYY or DD/MM/YYYY
        r'(\d{1,2}\.\d{1,2}\.\d{2,4})',  # DD.MM.YYYY (EU) or M.D.YY
        r'(\d{4}[/-]\d{1,2}[/-]\d{1,2})',    # YYYY/MM/DD
        r'(\d{1,2}\s+\w+\s+\d{4})'            # DD Month YYYY
    ]
    for pattern in date_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            fields['date'] = match.group(1).strip()
            break
    
    # Extract total amount (currency patterns + total on line before amount — common OCR split).
    # IMPORTANT: use word boundaries so "total" does NOT match inside "Subtotal" (classic receipt bug).
    total_patterns = [
        r'(?i)(?<![a-z])(?:grand\s+)?total\b[\s:]*[\$€£]?\s*([\d,]+\.?\d*)',
        r'(?i)(?:amount\s+due|balance\s+due|pay\s+this|order\s+total|amt\.?\s*due)[\s:]*[\$€£]?\s*([\d,]+\.?\d*)',
        r'(?i)\$([\d,]+\.?\d*)\s*(?<![a-z])(?:grand\s+)?total\b',
        r'(?i)(?<![a-z])(?:grand\s+)?total\b[\s:]*([\d,]+\.?\d*)\s*(?:USD|EUR|GBP)',
        r'(?is)(?<![a-z])(?:grand\s+)?(?:total|amount\s*due|balance\s*due)\b[^\n]{0,45}\n\s*[\$€£]?\s*([\d,]+\.?\d{0,2})',
        # Last resort: standalone "Amount" line (not inside other words); avoid generic (?:total|amount|sum)
        r'(?i)^\s*amount[\s:]*[\$€£]?\s*([\d,]+\.?\d*)\s*$',
    ]
    for pattern in total_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            fields['total_amount'] = match.group(1).strip()
            break
    
    # Extract vendor/seller name (usually at top of document)
    # Look for common patterns like "From:", "Vendor:", "Seller:"
    vendor_patterns = [
        r'(?:from|vendor|seller|merchant)[\s:]+([A-Z][A-Za-z\s&]+?)(?:\n|$)',
        r'^([A-Z][A-Za-z\s&]{3,30})(?:\n|address|street)'
    ]
    for pattern in vendor_patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            fields['vendor_name'] = match.group(1).strip()
            break
    
    # Extract customer/buyer name
    customer_patterns = [
        r'(?:to|bill\s+to|customer|buyer)[\s:]+([A-Z][A-Za-z\s&]+?)(?:\n|$)',
        r'bill\s+to[\s:]+([A-Z][A-Za-z\s&]+?)(?:\n|address)'
    ]
    for pattern in customer_patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            fields['customer_name'] = match.group(1).strip()
            break
    
    return fields


def preprocess_pipeline(
    text: str,
    clean: bool = True,
    normalize: bool = True,
    lowercase: bool = False,
    segment: Optional[str] = None
) -> Union[str, List[str]]:
    """
    Complete preprocessing pipeline.
    
    Args:
        text: Raw OCR text
        clean: Apply OCR cleaning
        normalize: Apply text normalization
        lowercase: Convert to lowercase
        segment: Segmentation method (None, "line", "paragraph", "sentence")
        
    Returns:
        Preprocessed text (string or list of segments)
    """
    if not text:
        return "" if segment is None else []
    
    # Step 1: Clean OCR artifacts
    if clean:
        text = clean_ocr_text(text)
    
    # Step 2: Normalize
    if normalize:
        text = normalize_text(text, lowercase=lowercase)
    
    # Step 3: Segment (if requested)
    if segment:
        return segment_document(text, method=segment)
    
    return text


if __name__ == "__main__":
    # Example usage
    sample_ocr_text = """
    INVOICE #INV-2024-001
    
    From: ABC Company Inc.
    123 Main Street
    New York, NY 10001
    
    Bill To: XYZ Corporation
    456 Business Ave
    Los Angeles, CA 90001
    
    Date: 01/15/2024
    
    Item    Description    Quantity    Price    Total
    1       Product A      10          $50.00   $500.00
    2       Product B      5           $30.00   $150.00
    
    Total Amount: $650.00
    
    Thank you for your business!
    """
    
    print("Original OCR Text:")
    print(sample_ocr_text)
    print("\n" + "="*80 + "\n")
    
    # Clean text
    cleaned = clean_ocr_text(sample_ocr_text)
    print("Cleaned Text:")
    print(cleaned)
    print("\n" + "="*80 + "\n")
    
    # Extract structured fields
    fields = extract_structured_fields(cleaned)
    print("Extracted Fields:")
    for key, value in fields.items():
        print(f"  {key}: {value}")
    print("\n" + "="*80 + "\n")
    
    # Segment by lines
    segments = segment_document(cleaned, method="line")
    print("Segmented by Lines:")
    for i, segment in enumerate(segments[:5], 1):  # Show first 5
        print(f"  {i}. {segment}")
    print("\n" + "="*80 + "\n")
    
    # Full pipeline
    processed = preprocess_pipeline(sample_ocr_text, clean=True, normalize=True)
    print("Fully Processed Text:")
    print(processed[:200] + "..." if len(processed) > 200 else processed)
