import pytest

from app.services.retrieval.retriever import EmbeddingRetriever, TfidfRetriever, get_retriever


def test_tfidf_retriever_raises_on_empty_chunks():
    r = TfidfRetriever()
    with pytest.raises(ValueError):
        r.index_chunks([])


def test_tfidf_retriever_returns_nothing_before_indexing():
    r = TfidfRetriever()
    assert r.get_relevant_chunks("anything") == []


def test_tfidf_retriever_finds_relevant_chunk():
    r = TfidfRetriever()
    r.index_chunks(
        [
            "Employees must use multi-factor authentication to access systems.",
            "The office kitchen is cleaned every Friday afternoon.",
        ]
    )
    results = r.get_relevant_chunks("Access control and authentication requirements", top_k=1)
    assert results
    assert "authentication" in results[0]


def test_get_retriever_factory_selects_tfidf():
    assert isinstance(get_retriever("tfidf"), TfidfRetriever)


def test_get_retriever_factory_selects_embeddings():
    assert isinstance(get_retriever("embeddings"), EmbeddingRetriever)


def test_get_retriever_factory_rejects_unknown_method():
    with pytest.raises(ValueError):
        get_retriever("carrier-pigeon")


def test_embedding_retriever_raises_on_empty_chunks():
    r = EmbeddingRetriever()
    with pytest.raises(ValueError):
        r.index_chunks([])


def test_embedding_retriever_finds_relevant_chunk():
    r = EmbeddingRetriever()
    r.index_chunks(
        [
            "Employees must use multi-factor authentication to access systems.",
            "The office kitchen is cleaned every Friday afternoon.",
        ]
    )
    results = r.get_relevant_chunks("Access control and authentication requirements", top_k=1)
    assert results
    assert "authentication" in results[0]
