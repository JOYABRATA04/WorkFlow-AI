from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.routes.admin import router as admin_router
from app.routes.business import handle_business_error, handle_database_error
from app.routes.business import router as business_router
from app.routes.chat import router as chat_router
from app.routes.documents import router as documents_router
from app.routes.health import router as health_router
from app.routes.workflow import router as workflow_router
from app.services.errors import BusinessError

app = FastAPI(title=settings.app_name, version=settings.app_version)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_exception_handler(BusinessError, handle_business_error)
app.add_exception_handler(SQLAlchemyError, handle_database_error)
app.include_router(health_router)
app.include_router(business_router)
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(workflow_router)
app.include_router(admin_router)


@app.get("/")
def root():
    return {"application": settings.app_name, "documentation": "/docs", "health": "/api/v1/health"}
