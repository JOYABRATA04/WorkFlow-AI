import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app import repositories
from app.business_schemas import LeaveCreate
from app.config import settings
from app.database import create_mysql_engine
from app.main import app
from app.routes import business
from app.services import leave as leave_module
from app.services.errors import RequestConflict
from app.services.leave import LeaveService

pytestmark = pytest.mark.skipif(
    os.getenv("WORKFLOW_RUN_MYSQL_TESTS") != "1",
    reason="Requires the dedicated MySQL workflow_ai_test database.",
)
DATABASE_DIR = Path(__file__).resolve().parents[2] / "database"
TODAY = date(2026, 12, 7)


def seed(db):
    for statement in (DATABASE_DIR / "seed.sql").read_text().split(";"):
        if statement.strip():
            db.exec_driver_sql(statement)


@pytest.fixture
def db_engine():
    test_engine = create_mysql_engine("workflow_ai_test")
    try:
        with test_engine.connect() as db:
            assert db.execute(text("SELECT DATABASE()")).scalar_one() == "workflow_ai_test"
            for table in ("employee_sessions", "tickets", "leave_requests", "leave_balances", "employees"):
                if table == "employees":
                    db.exec_driver_sql("UPDATE employees SET manager_id = NULL")
                db.exec_driver_sql(f"DELETE FROM {table}")
            db.commit()
            db.exec_driver_sql("SET @seed_year = 2026")
            seed(db)
        yield test_engine
    finally:
        test_engine.dispose()


@pytest.fixture
def client(db_engine, monkeypatch):
    monkeypatch.setattr(settings, "demo_login_enabled", True)
    monkeypatch.setattr(leave_module, "company_today", lambda: TODAY)
    monkeypatch.setattr(business, "company_today", lambda: TODAY)
    monkeypatch.setitem(app.dependency_overrides, business.business_engine, lambda: db_engine)
    with TestClient(app) as test_client:
        yield test_client


def login(client, code):
    response = client.post("/api/v1/auth/demo-login", json={"employee_code": code})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def employee_id(db_engine, code):
    with db_engine.connect() as db:
        return repositories.demo_employee(db, code).id


def leave_payload(start="2026-12-10", end="2026-12-11", **changes):
    return {
        "leave_type": "casual", "start_date": start, "end_date": end,
        "reason": "Personal", "confirmed": True, **changes,
    }


def test_login_profile_expiry_logout_and_demo_switch(client, db_engine, monkeypatch):
    assert client.get("/api/v1/employees/me").status_code == 401
    assert len(client.get("/api/v1/auth/demo-employees").json()) == 5
    headers = login(client, " emp001 ")
    assert client.get("/api/v1/employees/me", headers=headers).json()["manager_name"] == "Vikram"

    other_headers = login(client, "EMP002")
    assert client.get("/api/v1/employees/me", headers=other_headers).json()["name"] == "Priya"
    assert client.delete("/api/v1/auth/session", headers=headers).status_code == 204
    assert client.get("/api/v1/employees/me", headers=headers).status_code == 401

    with db_engine.begin() as db:
        db.exec_driver_sql("UPDATE employee_sessions SET expires_at = UTC_TIMESTAMP()")
        db.exec_driver_sql("UPDATE employees SET is_active = FALSE WHERE employee_code = 'EMP003'")
    assert client.get("/api/v1/employees/me", headers=other_headers).status_code == 401
    assert client.post("/api/v1/auth/demo-login", json={"employee_code": "EMP003"}).status_code == 401
    monkeypatch.setattr(settings, "demo_login_enabled", False)
    assert client.get("/api/v1/auth/demo-employees").status_code == 403


def test_confirmed_leave_reserves_leave_and_blocks_duplicates(client, db_engine):
    headers = login(client, "EMP001")
    other_headers = login(client, "EMP002")
    balance_url = "/api/v1/leave/balance?leave_type=casual"
    request_url = "/api/v1/leave/requests"

    assert client.get(balance_url, headers=headers).json()[0]["available_days"] == 8
    earned = client.get("/api/v1/leave/balance?leave_type=earned", headers=headers).json()[0]
    assert earned["carry_forward_days"] == 5
    assert client.post(request_url, headers=headers, json=leave_payload(confirmed=False)).status_code == 400
    assert client.post(request_url, headers=headers, json=leave_payload("2026-12-04")).status_code == 400
    assert client.get(request_url, headers=headers).json() == []

    response = client.post(request_url, headers=headers, json=leave_payload())
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "pending"
    assert response.json()["total_days"] == 2
    assert client.post(request_url, headers=headers, json=leave_payload()).status_code == 409
    assert client.post(
        request_url, headers=headers,
        json=leave_payload("2026-12-11", "2026-12-11", leave_type="sick"),
    ).status_code == 409
    assert client.post(
        request_url, headers=headers, json=leave_payload("2026-12-14", "2026-12-23"),
    ).status_code == 409
    assert client.get(request_url + "?status=approved", headers=headers).json() == []
    assert client.get(request_url + "?status=pending", headers=headers).json() == [response.json()]
    assert client.get(request_url, headers=other_headers).json() == []

    with db_engine.connect() as db:
        seed(db)
    balance = client.get(balance_url, headers=headers).json()[0]
    assert (balance["used_days"], balance["reserved_days"], balance["available_days"]) == (4, 2, 6)
    assert client.get(balance_url, headers=other_headers).json()[0]["available_days"] == 4


def test_ticket_requires_confirmation_and_stays_user_scoped(client):
    headers = login(client, "EMP003")
    url = "/api/v1/tickets"
    payload = {
        "category": "it", "priority": "high", "subject": "Laptop charger",
        "description": "The laptop has stopped charging.", "confirmed": True,
    }
    assert client.post(url, headers=headers, json={**payload, "confirmed": False}).status_code == 400
    assert client.post(url, headers=headers, json={**payload, "priority": "emergency"}).status_code == 422
    assert client.post(url, headers=headers, json={**payload, "employee_id": 2}).status_code == 422
    assert client.get(url, headers=headers).json() == []

    result = client.post(url, headers=headers, json=payload)
    assert result.status_code == 201, result.text
    assert result.json()["status"] == "open"
    assert client.get(url + "?status=closed", headers=headers).json() == []
    assert client.get(url + "?status=open", headers=headers).json() == [result.json()]
    assert client.get(url, headers=login(client, "EMP001")).json() == []


def test_year_boundary_reserves_each_year_atomically(db_engine):
    service = LeaveService(db_engine)
    user = employee_id(db_engine, "EMP001")
    request = LeaveCreate.model_validate(leave_payload("2026-12-31", "2027-01-04"))
    with pytest.raises(RequestConflict, match="configured for 2027"):
        service.create(user, request, today=TODAY)
    assert service.balances(user, 2026, "casual")[0].reserved_days == 0

    with db_engine.begin() as db:
        db.execute(text("""
            INSERT INTO leave_balances (employee_id, leave_type, leave_year, total_days)
            VALUES (:user, 'casual', 2027, 12)
        """), {"user": user})
    assert service.create(user, request, today=TODAY).total_days == 3
    assert service.balances(user, 2026, "casual")[0].reserved_days == 1
    assert service.balances(user, 2027, "casual")[0].reserved_days == 2


def test_failed_insert_rolls_back_the_reservation(client, monkeypatch):
    def fail_insert(*args):
        raise OperationalError("private statement", {}, RuntimeError("private database error"))

    monkeypatch.setattr(repositories, "add_leave_request", fail_insert)
    headers = login(client, "EMP001")
    response = client.post("/api/v1/leave/requests", headers=headers, json=leave_payload())
    assert response.status_code == 503
    assert "private" not in response.text
    assert client.get("/api/v1/leave/requests", headers=headers).json() == []
    assert client.get("/api/v1/leave/balance?leave_type=casual", headers=headers).json()[0]["reserved_days"] == 0


def test_concurrent_requests_cannot_overdraw_leave(db_engine):
    user = employee_id(db_engine, "EMP003")
    service = LeaveService(db_engine)
    start_together = Barrier(2, timeout=5)

    def reserve(start, end):
        start_together.wait()
        data = LeaveCreate.model_validate(leave_payload(start, end))
        try:
            service.create(user, data, today=TODAY)
        except RequestConflict as error:
            assert "Only 0 casual" in str(error)
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(reserve, "2026-12-10", "2026-12-11"),
            executor.submit(reserve, "2026-12-14", "2026-12-15"),
        ]
        assert sorted(future.result() for future in futures) == [False, True]
    assert service.balances(user, 2026, "casual")[0].reserved_days == 2
    assert len(service.requests(user)) == 1
