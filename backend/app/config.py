from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8")

    app_name: str = "WorkFlow AI"
    app_version: str = "0.1.0"
    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_user: str = "workflow_user"
    mysql_password: SecretStr = SecretStr("")
    mysql_database: str = "workflow_ai"
    demo_login_enabled: bool = True
    gemini_api_key: SecretStr = SecretStr("")
    llm_model: str = "gemini-3.5-flash-lite"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    chroma_db_path: Path = Path("storage/chroma_db")
    chroma_collection: str = "company_knowledge"
    rag_max_distance: float = Field(default=0.60, ge=0, le=2)
    frontend_url: str = "http://localhost:5173"

    @property
    def chroma_path(self) -> Path:
        return BASE_DIR / self.chroma_db_path


settings = Settings()
