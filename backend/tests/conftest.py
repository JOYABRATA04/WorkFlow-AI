from pathlib import Path

import pytest
from sqlalchemy import text

from app.database import create_mysql_engine

SEED_FILE = Path(__file__).resolve().parents[2] / "database" / "seed.sql"


@pytest.fixture
def seed_database():
    def seed(db):
        for statement in SEED_FILE.read_text().split(";"):
            if statement.strip():
                db.exec_driver_sql(statement)
    return seed


@pytest.fixture
def db_engine(seed_database):
    test_engine = create_mysql_engine("workflow_ai_test")
    try:
        with test_engine.begin() as db:
            assert db.execute(text("SELECT DATABASE()")).scalar_one() == "workflow_ai_test"
            for table in (
                "workflow_actions", "tool_call_logs", "chat_messages", "conversations",
                "document_chunks", "document_versions", "documents",
                "employee_sessions", "tickets", "leave_requests", "leave_balances",
            ):
                db.exec_driver_sql(f"DELETE FROM {table}")
            db.exec_driver_sql("UPDATE employees SET manager_id = NULL")
            db.exec_driver_sql("DELETE FROM employees")
        with test_engine.connect() as db:
            db.exec_driver_sql("SET @seed_year = 2026")
            seed_database(db)
        yield test_engine
    finally:
        test_engine.dispose()
