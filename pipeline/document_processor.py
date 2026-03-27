"""
Complete Document Processing Pipeline

This module provides a unified interface for processing logistics documents
through the complete pipeline: OCR (Tesseract) → Classification → Embedding → Retrieval
"""

from pathlib import Path
from typing import Dict, Optional, List, Tuple
import numpy as np
import json

from ocr.ocr_pipeline import extract_text_from_image, extract_text_batch
from nlp.classifier import classify_document_type
from nlp.embeddings import generate_embeddings
from retrieval.faiss_index import FAISSIndex, create_index


class DocumentProcessor:
    """
    Complete document processing pipeline.
    """
    
    def __init__(
        self,
        ocr_finetuned_path: Optional[str] = None,
        classifier_finetuned_path: Optional[str] = None,
        embedding_model: str = "all-MiniLM-L6-v2",
        index_path: Optional[str] = None
    ):
        """
        Initialize document processor.
        
        Args:
            ocr_finetuned_path: Path to fine-tuned OCR model
            classifier_finetuned_path: Path to fine-tuned classifier model
            embedding_model: Embedding model name
            index_path: Path to FAISS index file
        """
        self.ocr_finetuned_path = ocr_finetuned_path
        self.classifier_finetuned_path = classifier_finetuned_path
        self.embedding_model = embedding_model
        self.index_path = Path(index_path) if index_path else Path("retrieval/index.faiss")
        
        # Initialize FAISS index (lazy loading)
        self._index = None
        self._index_metadata = {}

        # Persisted metadata path (keys are FAISS vector ids)
        self.metadata_path = self.index_path.with_suffix(".metadata.json")
    
    def process_document(
        self,
        image_path: str,
        return_embedding: bool = True,
        return_classification: bool = True,
        include_financial: bool = True,
        persist_ledger: bool = False,
        ledger_db_path: Optional[str] = None,
        invoice_id: Optional[str] = None,
    ) -> Dict:
        """
        Process a single document through the complete pipeline.
        
        Args:
            image_path: Path to document image
            return_embedding: If True, generate embedding
            return_classification: If True, classify document
            
        Returns:
            Dictionary with:
            - text: Extracted text
            - classification: Document type and confidence
            - embedding: Document embedding (if requested)
        """
        result = {
            'image_path': image_path,
            'text': None,
            'classification': None,
            'embedding': None,
            'financial': None,
        }
        
        # Step 1: OCR (Tesseract)
        try:
            text = extract_text_from_image(
                image_path,
                finetuned_model_path=self.ocr_finetuned_path,
                apply_preprocessing=True
            )
            result['text'] = text or ""
        except Exception as e:
            print(f"OCR error: {e}")
            result['text'] = f"[OCR Error: {str(e)[:200]}]"
            text = result['text']

        if not (text or "").strip():
            return result
        
        # Step 2: Classification
        if return_classification:
            classification = classify_document_type(
                text,
                model_path=self.classifier_finetuned_path
            )
            result['classification'] = classification
        
        # Step 3: Embedding
        if return_embedding:
            embedding = generate_embeddings(text, model_name=self.embedding_model)
            result['embedding'] = embedding

        # Optional: financial context / ledger ingest (OCR + classification)
        if include_financial and (result.get('text') or '').strip():
            from financial.ingest import ingest_document_result
            from financial.store import LedgerStore, default_db_path

            store = None
            if persist_ledger:
                dbp = ledger_db_path or default_db_path()
                store = LedgerStore(dbp)
            fin = ingest_document_result(
                result,
                store=store,
                persist=persist_ledger,
                invoice_id=invoice_id,
            )
            result['financial'] = fin
        
        return result
    
    def process_batch(
        self,
        image_paths: List[str],
        return_embeddings: bool = True,
        return_classifications: bool = True,
        include_financial: bool = False,
        persist_ledger: bool = False,
        ledger_db_path: Optional[str] = None,
    ) -> List[Dict]:
        """
        Process multiple documents in batch.
        
        Args:
            image_paths: List of image paths
            return_embeddings: If True, generate embeddings
            return_classifications: If True, classify documents
            
        Returns:
            List of result dictionaries
        """
        results = []
        
        # Batch OCR
        texts = extract_text_batch(
            image_paths,
            finetuned_model_path=self.ocr_finetuned_path,
            apply_preprocessing=True
        )
        
        # Process each document
        for image_path, text in zip(image_paths, texts):
            result = {
                'image_path': image_path,
                'text': text,
                'classification': None,
                'embedding': None,
                'financial': None,
            }
            
            if text.strip():
                # Classification
                if return_classifications:
                    result['classification'] = classify_document_type(
                        text,
                        model_path=self.classifier_finetuned_path
                    )
                
                # Embedding
                if return_embeddings:
                    result['embedding'] = generate_embeddings(
                        text,
                        model_name=self.embedding_model
                    )

                if include_financial and text.strip():
                    from financial.ingest import ingest_document_result
                    from financial.store import LedgerStore, default_db_path

                    store = None
                    if persist_ledger:
                        dbp = ledger_db_path or default_db_path()
                        store = LedgerStore(dbp)
                    result['financial'] = ingest_document_result(
                        result,
                        store=store,
                        persist=persist_ledger,
                        invoice_id=None,
                    )
            
            results.append(result)
        
        return results
    
    def index_document(self, document_result: Dict, document_id: str):
        """
        Add document to FAISS index for retrieval.
        
        Args:
            document_result: Result from process_document()
            document_id: Unique identifier for the document
        """
        if document_result['embedding'] is None:
            raise ValueError("Document must have embedding to index")
        
        # Lazy load index
        if self._index is None:
            self._load_or_create_index()
        
        # Add embedding to index
        embedding = document_result['embedding']
        if embedding.ndim == 1:
            embedding = embedding.reshape(1, -1)
        
        self._index.add(embedding.astype(np.float32))
        
        # Store metadata
        current_size = self._index.get_size()
        self._index_metadata[current_size - 1] = {
            'document_id': document_id,
            'image_path': document_result['image_path'],
            'text': document_result['text'],
            'classification': document_result['classification']
        }
    
    def search_similar(
        self,
        query_text: str,
        k: int = 5
    ) -> List[Dict]:
        """
        Search for similar documents.
        
        Args:
            query_text: Query text
            k: Number of results to return
            
        Returns:
            List of similar documents with metadata
        """
        # Generate query embedding
        query_embedding = generate_embeddings(query_text, model_name=self.embedding_model)
        
        # Lazy load index
        if self._index is None:
            self._load_or_create_index()
        
        # Search
        if self._index.get_size() == 0:
            return []
        
        query_embedding = query_embedding.reshape(1, -1).astype(np.float32)
        distances, indices = self._index.search(query_embedding, k)
        
        # Get results with metadata
        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx in self._index_metadata:
                result = self._index_metadata[idx].copy()
                result['distance'] = float(dist)
                results.append(result)
        
        return results

    def get_index_size(self) -> int:
        """
        Return the current FAISS index size, loading from disk if needed.
        """
        if self._index is None:
            self._load_or_create_index()
        if self._index is None:
            return 0
        return self._index.get_size()
    
    def _load_or_create_index(self):
        """Load existing index or create new one."""
        if self.index_path.exists():
            # Load index
            self._index = FAISSIndex.load(str(self.index_path))

            # Load metadata if present
            if self.metadata_path.exists():
                with open(self.metadata_path, "r", encoding="utf-8") as f:
                    raw = json.load(f)

                # Convert keys back to ints (FAISS ids)
                self._index_metadata = {int(k): v for k, v in raw.items()}
            else:
                self._index_metadata = {}
            return

        # Create new index (384 dimensions for all-MiniLM-L6-v2)
        self._index = create_index(dimension=384, metric="L2")
    
    def save_index(self):
        """Save FAISS index and metadata."""
        if self._index is None:
            return

        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self._index.save(str(self.index_path))

        # JSON requires string keys
        serializable_metadata = {str(k): v for k, v in self._index_metadata.items()}
        with open(self.metadata_path, "w", encoding="utf-8") as f:
            json.dump(serializable_metadata, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    # Example usage
    processor = DocumentProcessor()
    
    # Process a document
    result = processor.process_document("data/raw/invoice_001.jpg")
    print(f"Document Type: {result['classification']['label']}")
    print(f"Embedding shape: {result['embedding'].shape}")
    
    # Index for retrieval
    processor.index_document(result, "doc_001")
    
    # Search
    results = processor.search_similar("invoice with total amount", k=3)
    print(f"Found {len(results)} similar documents")
