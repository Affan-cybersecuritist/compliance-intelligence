from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from app.core.config import settings

class TfidfRetriever:
    def __init__(self):
        self.chunks: list[str] = []
        self.vectorizer = TfidfVectorizer(stop_words="english")
        self.doc_vectors = None

    def index_chunks(self, chunks: list[str]) -> None:
        if not chunks:
            raise ValueError("No chunks to index — document may be empty or unreadable.")
        self.chunks = chunks
        self.doc_vectors = self.vectorizer.fit_transform(chunks)

    def get_relevant_chunks(self, control_description: str, top_k: int = 3) -> list[str]:
        if self.doc_vectors is None or not self.chunks:
            return []

        query_vec = self.vectorizer.transform([control_description])
        similarities = cosine_similarity(query_vec, self.doc_vectors)[0]
        ranked_indices = similarities.argsort()[::-1][:top_k]
        
        return [self.chunks[i] for i in ranked_indices if similarities[i] > 0.05]

class EmbeddingRetriever:
    _model = None
    _model_name = None

    def __init__(self, model_name: str | None = None):
        self.model_name = model_name or settings.EMBEDDING_MODEL
        self.chunks: list[str] = []
        self.chunk_embeddings = None

    @classmethod
    def _get_model(cls, model_name: str):
        if cls._model is None or cls._model_name != model_name:
            from sentence_transformers import SentenceTransformer
            cls._model = SentenceTransformer(model_name)
            cls._model_name = model_name
        return cls._model

    def index_chunks(self, chunks: list[str]) -> None:
        if not chunks:
            raise ValueError("No chunks to index — document may be empty or unreadable.")

        self.chunks = chunks
        model = self._get_model(self.model_name)
        self.chunk_embeddings = model.encode(chunks, normalize_embeddings=True)

    def get_relevant_chunks(self, control_description: str, top_k: int = 2) -> list[str]:
        if self.chunk_embeddings is None or not self.chunks:
            return []

        model = self._get_model(self.model_name)
        query_vec = model.encode([control_description], normalize_embeddings=True)
        similarities = cosine_similarity(query_vec, self.chunk_embeddings)[0]

        ranked_indices = similarities.argsort()[::-1][:top_k]
        
        return [self.chunks[i] for i in ranked_indices if similarities[i] > 0.20]

class HybridRetriever:
    """Reciprocal-rank fusion of embeddings and TF-IDF: embeddings catch paraphrase, TF-IDF catches
    exact terms. On the labelled policy it surfaces the supporting sentence more often than either alone (docs/EVAL_ollama.md)."""

    def __init__(self):
        self.parts = (EmbeddingRetriever(), TfidfRetriever())

    def index_chunks(self, chunks: list[str]) -> None:
        for r in self.parts:
            r.index_chunks(chunks)

    def get_relevant_chunks(self, query: str, top_k: int = 3) -> list[str]:
        score: dict[str, float] = {}
        for r in self.parts:
            for rank, chunk in enumerate(r.get_relevant_chunks(query, top_k=6)):
                score[chunk] = score.get(chunk, 0.0) + 1.0 / (60 + rank)
        return sorted(score, key=score.get, reverse=True)[:top_k]


def get_retriever(method: str | None = None):
    method = (method or settings.RETRIEVAL_METHOD).lower()
    if method == "tfidf":
        retriever = TfidfRetriever()
    elif method == "embeddings":
        retriever = EmbeddingRetriever()
    elif method == "hybrid":
        retriever = HybridRetriever()
    else:
        raise ValueError(f"Unknown RETRIEVAL_METHOD: {method!r} (expected 'tfidf', 'embeddings' or 'hybrid')")
    retriever.method_name = method
    return retriever
