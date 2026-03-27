from sentence_transformers import SentenceTransformer
import numpy as np
from typing import Union, List


def generate_embeddings(
    text: Union[str, List[str]],
    model_name: str = "all-MiniLM-L6-v2"
) -> Union[np.ndarray, List[np.ndarray]]:
    """
    Generate sentence embeddings using all-MiniLM-L6-v2 model.
    
    Args:
        text: Single text string or list of text strings to embed
        model_name: Hugging Face model identifier (default: all-MiniLM-L6-v2)
        
    Returns:
        NumPy array with embedding vector for single text, or list of arrays for multiple texts
    """
    # Load the sentence transformer model
    model = SentenceTransformer(model_name)
    
    # Handle single string or list of strings
    is_single = isinstance(text, str)
    texts = [text] if is_single else text
    
    # Generate embeddings
    embeddings = model.encode(texts, convert_to_numpy=True)
    
    # Return single embedding or list based on input
    return embeddings[0] if is_single else embeddings


if __name__ == "__main__":
    # Example usage
    import sys
    
    if len(sys.argv) > 1:
        text = " ".join(sys.argv[1:])
    else:
        text = "This is a sample sentence for embedding generation."
    
    embedding = generate_embeddings(text)
    print(f"Text: {text}")
    print(f"Embedding shape: {embedding.shape}")
    print(f"Embedding vector (first 10 values): {embedding[:10]}")
    
    # Example with multiple texts
    texts = [
        "The quick brown fox jumps over the lazy dog.",
        "Machine learning is fascinating.",
        "Natural language processing enables computers to understand text."
    ]
    embeddings = generate_embeddings(texts)
    print(f"\nMultiple texts:")
    for text, emb in zip(texts, embeddings):
        print(f"Text: {text}")
        print(f"Embedding shape: {emb.shape}\n")
