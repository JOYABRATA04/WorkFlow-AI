from tempfile import TemporaryDirectory

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import BASE_DIR
from app.rag.embeddings import embed_texts
from app.rag.vector_store import COSINE_CONFIG, check_vector_store, search_collection


if __name__ == "__main__":
    print(check_vector_store())
    documents = [
        "Employees receive twelve casual leave days every year.",
        "The domestic hotel reimbursement limit is 3500 rupees.",
        "Employees must use passwords of at least 12 characters.",
    ]
    with TemporaryDirectory(dir=BASE_DIR / "storage") as directory:
        collection = chromadb.PersistentClient(
            path=directory, settings=ChromaSettings(anonymized_telemetry=False)
        ).create_collection(
            name="smoke_test", embedding_function=None, configuration=COSINE_CONFIG,
        )
        collection.add(
            ids=["leave", "travel", "it"],
            documents=documents,
            embeddings=embed_texts(documents),
            metadatas=[{"source": name} for name in ("Leave Policy", "Travel Policy", "IT Policy")],
        )
        result = search_collection(collection, "How many casual leave days do employees get?", top_k=1)
        assert result["ids"] == [["leave"]], result
        assert result["metadatas"] == [[{"source": "Leave Policy"}]], result
        print("ChromaDB stored three vectors and retrieved the Leave Policy first.")
