from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routes.health import router

app = FastAPI(title=settings.app_name, version=settings.app_version)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_methods=["GET"],
)
app.include_router(router)


@app.get("/")
def root():
    return {"application": settings.app_name, "documentation": "/docs", "health": "/api/v1/health"}
