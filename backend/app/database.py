from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from app.config import settings

engine = create_engine(
    URL.create(
        "mysql+pymysql",
        username=settings.mysql_user,
        password=settings.mysql_password.get_secret_value(),
        host=settings.mysql_host,
        port=settings.mysql_port,
        database=settings.mysql_database,
        query={"charset": "utf8mb4"},
    ),
    pool_pre_ping=True,
    pool_recycle=1800,
    connect_args={"connect_timeout": 3, "read_timeout": 5, "write_timeout": 5},
)


def check_database() -> dict:
    with engine.connect() as connection:
        schema_version = connection.execute(
            text("SELECT meta_value FROM system_metadata WHERE meta_key = :key"),
            {"key": "schema_version"},
        ).scalar_one_or_none()
    if schema_version is None:
        raise RuntimeError("Apply database/schema.sql before starting the app.")
    return {"status": "connected", "schema_version": schema_version}
