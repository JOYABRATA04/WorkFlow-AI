from datetime import date, datetime

from sqlalchemy import Connection, text

from app.business_schemas import LeaveInput, LeaveStatus, LeaveType, TicketInput, TicketStatus

PROFILE_COLUMNS = """
    employee.id, employee.employee_code, employee.name, employee.email,
    employee.department, employee.role,
    manager.name AS manager_name, manager.email AS manager_email
"""
LEAVE_COLUMNS = "id, leave_type, start_date, end_date, total_days, reason, status, created_at"
TICKET_COLUMNS = "id, category, priority, subject, description, status, created_at"


def demo_employees(db: Connection):
    return db.execute(text("""
        SELECT employee_code, name, department FROM employees
        WHERE is_active AND demo_login_enabled ORDER BY employee_code
    """)).mappings().all()


def demo_employee(db: Connection, code: str):
    return db.execute(text(f"""
        SELECT {PROFILE_COLUMNS}
        FROM employees AS employee
        LEFT JOIN employees AS manager ON manager.id = employee.manager_id
        WHERE employee.employee_code = :code AND employee.is_active AND employee.demo_login_enabled
    """), {"code": code}).mappings().one_or_none()


def session_employee(db: Connection, token_hash: bytes):
    return db.execute(text(f"""
        SELECT {PROFILE_COLUMNS}
        FROM employee_sessions AS session
        JOIN employees AS employee ON employee.id = session.employee_id
        LEFT JOIN employees AS manager ON manager.id = employee.manager_id
        WHERE session.token_hash = :token_hash AND session.expires_at > UTC_TIMESTAMP()
            AND employee.is_active AND employee.demo_login_enabled
    """), {"token_hash": token_hash}).mappings().one_or_none()


def add_session(db: Connection, employee_id: int, token_hash: bytes, expires_at: datetime):
    db.execute(text("""
        INSERT INTO employee_sessions (token_hash, employee_id, expires_at)
        VALUES (:token_hash, :employee_id, :expires_at)
    """), {"token_hash": token_hash, "employee_id": employee_id, "expires_at": expires_at})


def delete_session(db: Connection, token_hash: bytes):
    db.execute(text("DELETE FROM employee_sessions WHERE token_hash = :key"), {"key": token_hash})


def lock_active_employee(db: Connection, employee_id: int) -> bool:
    return db.execute(text("""
        SELECT id FROM employees WHERE id = :employee_id AND is_active FOR UPDATE
    """), {"employee_id": employee_id}).scalar_one_or_none() is not None


def leave_balances(db: Connection, employee_id: int, year: int, leave_type: LeaveType | None):
    return db.execute(text("""
        SELECT leave_type, leave_year, total_days, used_days, reserved_days,
               total_days - used_days - reserved_days AS available_days
        FROM leave_balances
        WHERE employee_id = :employee_id AND leave_year = :year
            AND (:leave_type IS NULL OR leave_type = :leave_type)
        ORDER BY leave_type
    """), {"employee_id": employee_id, "year": year, "leave_type": leave_type}).mappings().all()


def available_days(
    db: Connection, employee_id: int, leave_type: LeaveType, year: int, *, lock: bool,
):
    query = """
        SELECT total_days - used_days - reserved_days FROM leave_balances
        WHERE employee_id = :employee_id AND leave_type = :leave_type AND leave_year = :year
    """
    if lock:
        query += " FOR UPDATE"
    return db.execute(text(query), {
        "employee_id": employee_id, "leave_type": leave_type, "year": year,
    }).scalar_one_or_none()


def reserve_leave(db: Connection, employee_id: int, leave_type: LeaveType, year: int, days: int):
    db.execute(text("""
        UPDATE leave_balances SET reserved_days = reserved_days + :days
        WHERE employee_id = :employee_id AND leave_type = :leave_type AND leave_year = :year
    """), {"employee_id": employee_id, "leave_type": leave_type, "year": year, "days": days})


def has_overlapping_leave(db: Connection, employee_id: int, start_date: date, end_date: date):
    return db.execute(text("""
        SELECT id FROM leave_requests
        WHERE employee_id = :employee_id AND status IN ('pending', 'approved')
            AND start_date <= :end_date AND end_date >= :start_date
        LIMIT 1
    """), {
        "employee_id": employee_id, "start_date": start_date, "end_date": end_date,
    }).scalar_one_or_none() is not None


def add_leave_request(db: Connection, employee_id: int, leave: LeaveInput, total_days: int):
    result = db.execute(text("""
        INSERT INTO leave_requests (employee_id, leave_type, start_date, end_date, total_days, reason)
        VALUES (:employee_id, :leave_type, :start_date, :end_date, :total_days, :reason)
    """), {
        "employee_id": employee_id, "leave_type": leave.leave_type, "start_date": leave.start_date,
        "end_date": leave.end_date, "total_days": total_days, "reason": leave.reason,
    })
    return db.execute(text(f"""
        SELECT {LEAVE_COLUMNS} FROM leave_requests WHERE id = :id AND employee_id = :employee_id
    """), {"id": result.lastrowid, "employee_id": employee_id}).mappings().one()


def leave_requests(db: Connection, employee_id: int, status: LeaveStatus | None):
    return db.execute(text(f"""
        SELECT {LEAVE_COLUMNS} FROM leave_requests
        WHERE employee_id = :employee_id AND (:status IS NULL OR status = :status)
        ORDER BY id DESC
    """), {"employee_id": employee_id, "status": status}).mappings().all()


def add_ticket(db: Connection, employee_id: int, ticket: TicketInput):
    result = db.execute(text("""
        INSERT INTO tickets (employee_id, category, priority, subject, description)
        VALUES (:employee_id, :category, :priority, :subject, :description)
    """), {
        "employee_id": employee_id, "category": ticket.category, "priority": ticket.priority,
        "subject": ticket.subject, "description": ticket.description,
    })
    return db.execute(text(f"""
        SELECT {TICKET_COLUMNS} FROM tickets WHERE id = :id AND employee_id = :employee_id
    """), {"id": result.lastrowid, "employee_id": employee_id}).mappings().one()


def tickets(db: Connection, employee_id: int, status: TicketStatus | None):
    return db.execute(text(f"""
        SELECT {TICKET_COLUMNS} FROM tickets
        WHERE employee_id = :employee_id AND (:status IS NULL OR status = :status)
        ORDER BY id DESC
    """), {"employee_id": employee_id, "status": status}).mappings().all()
