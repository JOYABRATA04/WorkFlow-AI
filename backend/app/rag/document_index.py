from collections.abc import Callable
from datetime import datetime

from chromadb.api.models.Collection import Collection

from app.rag.chunking import Chunk
from app.rag.embeddings import embed_texts
from app.rag.vector_store import get_collection, search_collection

INDEX_BATCH_SIZE = 128


class DocumentIndex:
    def __init__(self, collection: Callable[[], Collection] = get_collection):
        self.collection = collection

    def add(
        self, version: int, document_id: int, name: str, uploaded_at: datetime, chunks: list[Chunk],
    ) -> None:
        collection = self.collection()
        base = {
            "version_id": version, "document_id": document_id, "document_name": name,
            "uploaded_at": uploaded_at.isoformat(),
        }
        for start in range(0, len(chunks), INDEX_BATCH_SIZE):
            batch = chunks[start:start + INDEX_BATCH_SIZE]
            texts = [chunk.text for chunk in batch]
            metadata = [
                {
                    **base,
                    **({"page": chunk.page_number} if chunk.page_number is not None else {}),
                    **({"section": chunk.section} if chunk.section is not None else {}),
                }
                for chunk in batch
            ]
            collection.upsert(
                ids=[f"{version}:{index}" for index in range(start, start + len(batch))],
                documents=texts, embeddings=embed_texts(texts), metadatas=metadata,
            )

    def delete(self, version: int) -> None:
        self.collection().delete(where={"version_id": version})

    def candidates(self, query: str, versions: list[int], top_k: int) -> list[tuple[str, float]]:
        result = search_collection(
            self.collection(), query, top_k, where={"version_id": {"$in": versions}},
        )
        return list(zip(result["ids"][0], result["distances"][0], strict=True))
