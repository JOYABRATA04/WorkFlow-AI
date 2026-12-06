import os
from functools import cached_property, lru_cache
from threading import Lock

from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

from app.config import BASE_DIR, settings

MINILM = "sentence-transformers/all-MiniLM-L6-v2"
model_lock = Lock()


class LocalMiniLM(ONNXMiniLM_L6_V2):
    DOWNLOAD_PATH = BASE_DIR / "storage" / "minilm-onnx"

    @cached_property
    def chunk_tokenizer(self):
        path = self.DOWNLOAD_PATH / self.EXTRACTED_FOLDER_NAME / "tokenizer.json"
        tokenizer = self.Tokenizer.from_file(str(path))
        tokenizer.no_truncation()
        tokenizer.no_padding()
        return tokenizer


@lru_cache(maxsize=1)
def _load_embedding_model():
    if settings.embedding_model == MINILM:
        model = LocalMiniLM(preferred_providers=["CPUExecutionProvider"])
        model(["Initialize local embeddings."])
        # The unpacked model is sufficient for later runs.
        (model.DOWNLOAD_PATH / model.ARCHIVE_FILENAME).unlink(missing_ok=True)
        return model

    # Custom checkpoint installations can opt into the upstream PyTorch runtime.
    os.environ.setdefault("HF_HOME", str(BASE_DIR / "storage" / "models"))
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as error:
        raise RuntimeError("Install sentence-transformers in the project virtual environment for a custom embedding model.") from error
    return SentenceTransformer(settings.embedding_model, device="cpu", cache_folder=os.environ["HF_HOME"])


def get_embedding_model():
    with model_lock:
        return _load_embedding_model()


def token_offsets(text: str) -> list[tuple[int, int]]:
    model = get_embedding_model()
    if isinstance(model, LocalMiniLM):
        return model.chunk_tokenizer.encode(text, add_special_tokens=False).offsets
    return model.tokenizer(
        text, add_special_tokens=False, return_offsets_mapping=True, return_attention_mask=False,
        return_token_type_ids=False, truncation=False, verbose=False,
    )["offset_mapping"]


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    model = get_embedding_model()
    if isinstance(model, LocalMiniLM):
        return [vector.tolist() for vector in model(texts)]
    return model.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()


def embed_query(query: str) -> list[float]:
    if not query.strip():
        raise ValueError("Query cannot be empty.")
    return embed_texts([query])[0]
