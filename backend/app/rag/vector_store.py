from functools import lru_cache
from threading import Lock

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import settings
from app.rag.embeddings import embed_query

COSINE_CONFIG = {"hnsw": {"space": "cosine"}}
collection_lock = Lock()


@lru_cache(maxsize=1)
def get_chroma_client():
    return chromadb.PersistentClient(
        path=str(settings.chroma_path),
        settings=ChromaSettings(anonymized_telemetry=False),
    )


def get_collection():
    # Concurrent health requests must wait for the persistent client to initialize.
    with collection_lock:
        return get_chroma_client().get_or_create_collection(
            name=settings.chroma_collection,
            embedding_function=None,
            configuration=COSINE_CONFIG,
        )


def search_collection(collection, query: str, top_k: int = 5, *, where=None) -> dict:
    if top_k < 1:
        raise ValueError("top_k must be positive.")
    count = collection.count()
    if not count:
        return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
    return collection.query(
        query_embeddings=[embed_query(query)],
        n_results=min(top_k, count),
        where=where,
        include=["documents", "metadatas", "distances"],
    )


def check_vector_store() -> dict:
    collection = get_collection()
    return {"status": "connected", "collection": collection.name, "document_count": collection.count()}
