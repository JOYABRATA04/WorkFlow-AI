from functools import lru_cache
import os

from app.config import BASE_DIR, settings

MODEL_CACHE = BASE_DIR / "storage" / "models"


@lru_cache(maxsize=1)
def get_embedding_model():
    os.environ.setdefault("HF_HOME", str(MODEL_CACHE))
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        settings.embedding_model,
        device="cpu",
        cache_folder=str(MODEL_CACHE),
    )


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    return get_embedding_model().encode(
        texts, normalize_embeddings=True, show_progress_bar=False
    ).tolist()


def embed_query(query: str) -> list[float]:
    if not query.strip():
        raise ValueError("Query cannot be empty.")
    return embed_texts([query])[0]
