import faiss
import numpy as np
from typing import List, Tuple, Optional


class FAISSIndex:
    """
    Minimal FAISS index for 384-dimensional vectors.
    """
    
    def __init__(self, dimension: int = 384, metric: str = "L2"):
        """
        Initialize FAISS index.
        
        Args:
            dimension: Dimension of vectors (default: 384 for all-MiniLM-L6-v2)
            metric: Distance metric - "L2" for Euclidean or "IP" for Inner Product (cosine similarity)
        """
        self.dimension = dimension
        self.metric = metric
        
        # Create index based on metric
        if metric == "L2":
            self.index = faiss.IndexFlatL2(dimension)
        elif metric == "IP":
            self.index = faiss.IndexFlatIP(dimension)
        else:
            raise ValueError(f"Unsupported metric: {metric}. Use 'L2' or 'IP'")
    
    def add(self, vectors: np.ndarray):
        """
        Add vectors to the index.
        
        Args:
            vectors: NumPy array of shape (n, 384) containing vectors to add
        """
        # Ensure vectors are float32 and have correct shape
        if vectors.dtype != np.float32:
            vectors = vectors.astype(np.float32)
        
        if vectors.ndim == 1:
            vectors = vectors.reshape(1, -1)
        
        if vectors.shape[1] != self.dimension:
            raise ValueError(
                f"Vector dimension mismatch: expected {self.dimension}, got {vectors.shape[1]}"
            )
        
        self.index.add(vectors)
    
    def search(self, query_vectors: np.ndarray, k: int = 5) -> Tuple[np.ndarray, np.ndarray]:
        """
        Search for k nearest neighbors.
        
        Args:
            query_vectors: NumPy array of shape (n, 384) or (384,) containing query vectors
            k: Number of nearest neighbors to return
            
        Returns:
            Tuple of (distances, indices) arrays
            - distances: Shape (n_queries, k) - distances to nearest neighbors
            - indices: Shape (n_queries, k) - indices of nearest neighbors in the index
        """
        # Ensure vectors are float32 and have correct shape
        if query_vectors.dtype != np.float32:
            query_vectors = query_vectors.astype(np.float32)
        
        if query_vectors.ndim == 1:
            query_vectors = query_vectors.reshape(1, -1)
        
        if query_vectors.shape[1] != self.dimension:
            raise ValueError(
                f"Vector dimension mismatch: expected {self.dimension}, got {query_vectors.shape[1]}"
            )
        
        distances, indices = self.index.search(query_vectors, k)
        return distances, indices
    
    def get_size(self) -> int:
        """
        Get the number of vectors in the index.
        
        Returns:
            Number of vectors currently in the index
        """
        return self.index.ntotal

    def save(self, index_path: str) -> None:
        """
        Persist the underlying FAISS index to disk.

        Args:
            index_path: Path to write the FAISS index (e.g. `retrieval/index.faiss`)
        """
        faiss.write_index(self.index, str(index_path))

    @classmethod
    def load(cls, index_path: str) -> "FAISSIndex":
        """
        Load a saved FAISS index from disk.

        Note: We infer the metric type based on the loaded index class.
        """
        index = faiss.read_index(str(index_path))
        dimension = int(getattr(index, "d", 0))

        # Best-effort metric inference
        if isinstance(index, faiss.IndexFlatIP):
            metric = "IP"
        else:
            metric = "L2"

        obj = cls(dimension=dimension, metric=metric)
        obj.index = index
        return obj


def create_index(dimension: int = 384, metric: str = "L2") -> FAISSIndex:
    """
    Convenience function to create a new FAISS index.
    
    Args:
        dimension: Dimension of vectors (default: 384)
        metric: Distance metric - "L2" or "IP"
        
    Returns:
        FAISSIndex instance
    """
    return FAISSIndex(dimension=dimension, metric=metric)


if __name__ == "__main__":
    # Example usage
    import sys
    
    # Create index
    index = create_index(dimension=384, metric="L2")
    
    # Generate some random vectors for demonstration
    # In practice, you would use embeddings from your embedding model
    np.random.seed(42)
    vectors = np.random.rand(10, 384).astype(np.float32)
    
    # Add vectors to index
    index.add(vectors)
    print(f"Index size: {index.get_size()}")
    
    # Search for similar vectors
    query = np.random.rand(1, 384).astype(np.float32)
    distances, indices = index.search(query, k=3)
    
    print(f"\nQuery vector shape: {query.shape}")
    print(f"Found {len(indices[0])} nearest neighbors:")
    for i, (dist, idx) in enumerate(zip(distances[0], indices[0])):
        print(f"  {i+1}. Index: {idx}, Distance: {dist:.4f}")
