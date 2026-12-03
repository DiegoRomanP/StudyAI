"""An unscoped query never searches the whole index."""

import pytest

from app.rag.vector_store import VectorStore

DOCUMENT_ID = 990001


@pytest.fixture
def store():
    store = VectorStore()
    store.add(DOCUMENT_ID, ["texto"], [[1.0, 0.0, 0.0]])
    yield store
    store.delete_by_document_id(DOCUMENT_ID)


@pytest.mark.parametrize("scope", [None, []])
def test_query_without_documents_returns_nothing(store, scope):
    assert store.query([1.0, 0.0, 0.0], top_k=5, filter_document_ids=scope) == []


def test_query_with_documents_searches_only_them(store):
    assert [hit["text"] for hit in store.query([1.0, 0.0, 0.0], top_k=5, filter_document_ids=[DOCUMENT_ID])] == ["texto"]
