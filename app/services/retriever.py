"""
Embeds the uploaded document's chunks and, for each compliance control,
retrieves the most relevant chunk(s) to hand to the LLM for evaluation.

Two retrieval strategies, picked via RETRIEVAL_METHOD (a config choice,
same pattern as LLM_PROVIDER in evaluator.py):

- "tfidf": TF-IDF + cosine similarity (scikit-learn). Fully local, no
  model download. Keyword-based — misses paraphrases that share no
  vocabulary with the control text.
- "embeddings" (default): a local sentence-transformers model. Still
  free and runs on CPU, no API key — but catches semantic matches TF-IDF
  misses, since it compares meaning rather than shared words.
"""

import os

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "all-MiniLM-L6-v2")


class TfidfRetriever:
    def __init__(self):
        self.chunks: list[str] = []
        self.vectorizer = TfidfVectorizer(stop_words="english")
        self.doc_vectors = None

    def index_chunks(self, chunks: list[str]) -> None:
        """Fits the TF-IDF vectorizer on the document's chunks."""
        if not chunks:
            raise ValueError("No chunks to index — document may be empty or unreadable.")

        self.chunks = chunks
        self.doc_vectors = self.vectorizer.fit_transform(chunks)

    def get_relevant_chunks(self, control_description: str, top_k: int = 3) -> list[str]:
        """
        Given a control's description (e.g. 'Access control policy...'),
        returns the top_k most relevant chunks from the uploaded document,
        ranked by TF-IDF cosine similarity.
        """
        if self.doc_vectors is None or not self.chunks:
            return []

        query_vec = self.vectorizer.transform([control_description])
        similarities = cosine_similarity(query_vec, self.doc_vectors)[0]

        ranked_indices = similarities.argsort()[::-1][:top_k]

        # Skip chunks with weak relevance — better to tell the evaluator
        # "nothing found" than hand it a marginally-related chunk that a
        # small local model may confidently misjudge as a real match.
        # Raised from 0.03: that let through near-zero-overlap chunks on
        # unrelated documents, which a model could still cite as "evidence"
        # for the wrong control (a real quote, just about the wrong topic).
        # Keep relevant chunks with cosine similarity above threshold
        return [self.chunks[i] for i in ranked_indices if similarities[i] > 0.05]


class EmbeddingRetriever:
    """Real semantic retrieval via a local sentence-transformers model.

    The model is loaded once and shared across instances/requests — loading
    it per-request would be needlessly slow.
    """

    _model = None
    _model_name = None

    def __init__(self, model_name: str | None = None):
        self.model_name = model_name or EMBEDDING_MODEL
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

        # Cosine similarity threshold for dense embeddings
        return [self.chunks[i] for i in ranked_indices if similarities[i] > 0.20]


def get_retriever(method: str | None = None):
    """Factory: which retrieval strategy to use, a config choice via RETRIEVAL_METHOD
    (or an explicit override, e.g. a per-request query param)."""
    method = (method or os.environ.get("RETRIEVAL_METHOD") or "embeddings").lower()
    if method == "tfidf":
        retriever = TfidfRetriever()
    elif method == "embeddings":
        retriever = EmbeddingRetriever()
    else:
        raise ValueError(f"Unknown RETRIEVAL_METHOD: {method!r} (expected 'tfidf' or 'embeddings')")
    retriever.method_name = method
    return retriever
