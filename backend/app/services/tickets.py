from datetime import UTC

from sqlalchemy import Connection, Engine

from app import repositories
from app.business_schemas import Ticket, TicketCreate, TicketInput, TicketStatus
from app.services.errors import AuthenticationRequired, InvalidRequest


class TicketService:
    def __init__(self, engine: Engine):
        self.engine = engine

    def create(self, employee_id: int, ticket: TicketCreate) -> Ticket:
        if not ticket.confirmed:
            raise InvalidRequest("Confirm the ticket before submitting it.")
        with self.engine.begin() as db:
            return self.submit(db, employee_id, ticket)

    def submit(self, db: Connection, employee_id: int, ticket: TicketInput) -> Ticket:
        if not repositories.lock_active_employee(db, employee_id):
            raise AuthenticationRequired("The employee is no longer active.")
        row = repositories.add_ticket(db, employee_id, ticket)
        return Ticket.model_validate({**row, "created_at": row.created_at.replace(tzinfo=UTC)})

    def list(self, employee_id: int, status: TicketStatus | None = None) -> list[Ticket]:
        with self.engine.connect() as db:
            rows = repositories.tickets(db, employee_id, status)
        return [Ticket.model_validate({**row, "created_at": row.created_at.replace(tzinfo=UTC)}) for row in rows]
