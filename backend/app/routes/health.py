import logging
from collections.abc import Callable

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import check_database
from app.rag.vector_store import check_vector_store

router = APIRouter(prefix="/api/v1", tags=["Health"])
logger = logging.getLogger(__name__)


def probe(name: str, check: Callable[[], dict]) -> dict:
    try:
        return check()
    except Exception:
        logger.exception("%s readiness check failed", name)
        return {"status": "disconnected"}


@router.get("/health", responses={503: {"description": "A storage dependency is unavailable"}})
def health_check():
    mysql = probe("MySQL", check_database)
    chroma = probe("ChromaDB", check_vector_store)
    ready = mysql["status"] == chroma["status"] == "connected"
    has_key = bool(settings.gemini_api_key.get_secret_value().strip())
    return JSONResponse(
        status_code=200 if ready else 503,
        headers={"Cache-Control": "no-store"},
        content={
            "application": settings.app_name,
            "version": settings.app_version,
            "status": "healthy" if ready else "degraded",
            "services": {
                "backend": {"status": "running"},
                "mysql": mysql,
                "chromadb": chroma,
                "gemini": {
                    "status": "configured" if has_key else "not_configured",
                    "model": settings.llm_model,
                },
                "embeddings": {"status": "configured", "model": settings.embedding_model},
            },
        },
    )
