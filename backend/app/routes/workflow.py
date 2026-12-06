from uuid import UUID

from fastapi import APIRouter

from app.business_schemas import EmployeeProfile
from app.routes.business import Database, Employee, EmployeeID
from app.services.workflow import WorkflowService
from app.workflow_schemas import ActionDecision, ActionProposal

router = APIRouter(prefix="/api/v1/actions", tags=["Workflow actions"])


@router.get("/{action_id}")
def action_detail(action_id: UUID, db: Database, employee_id: EmployeeID) -> ActionProposal:
    return WorkflowService(db).get(employee_id, action_id)


@router.post("/{action_id}/confirm")
def confirm_action(
    action_id: UUID, db: Database, employee: Employee, _decision: ActionDecision | None = None,
) -> ActionProposal:
    return WorkflowService(db).confirm(employee.id, EmployeeProfile.model_validate(employee), action_id)


@router.post("/{action_id}/cancel")
def cancel_action(
    action_id: UUID, db: Database, employee_id: EmployeeID, _decision: ActionDecision | None = None,
) -> ActionProposal:
    return WorkflowService(db).cancel(employee_id, action_id)
