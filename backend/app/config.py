from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", populate_by_name=True)

    app_name: str = "WorkFlow AI"
    app_version: str = "0.1.0"
    mysql_engine: Literal["mysql+pymysql"] = Field(
        default="mysql+pymysql", validation_alias=AliasChoices("MYSQL_ENGINE", "ENGINE"),
    )
    mysql_host: str = Field(default="127.0.0.1", validation_alias=AliasChoices("MYSQL_HOST", "HOST"))
    mysql_port: int = Field(default=3306, ge=1, le=65535, validation_alias=AliasChoices("MYSQL_PORT", "PORT"))
    mysql_user: str = Field(default="workflow_user", validation_alias=AliasChoices("MYSQL_USER", "USER"))
    mysql_password: SecretStr = Field(
        default=SecretStr(""), validation_alias=AliasChoices("MYSQL_PASSWORD", "PASSWORD"),
    )
    mysql_database: str = Field(default="workflow_ai", validation_alias=AliasChoices("MYSQL_DATABASE", "NAME"))
    demo_login_enabled: bool = True
    gemini_api_key: SecretStr = SecretStr("")
    llm_model: str = "gemini-3.5-flash-lite"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    chroma_db_path: Path = Path("storage/chroma_db")
    chroma_collection: str = "company_knowledge"
    rag_max_distance: float = Field(default=0.60, ge=0, le=2)
    frontend_url: str = "http://localhost:5173"

    @field_validator("mysql_engine", mode="before")
    @classmethod
    def normalize_mysql_engine(cls, value):
        if isinstance(value, str) and value.lower().strip() in {"mysql", "mysql+pymysql", "django.db.backends.mysql"}:
            return "mysql+pymysql"
        return value

    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings,
    ):
        # The short database keys belong to backend/.env, not the macOS shell environment.
        for name in ("engine", "name", "user", "password", "host", "port"):
            env_settings.env_vars.pop(name, None)
        return init_settings, env_settings, dotenv_settings, file_secret_settings

    @property
    def chroma_path(self) -> Path:
        return BASE_DIR / self.chroma_db_path


settings = Settings()
