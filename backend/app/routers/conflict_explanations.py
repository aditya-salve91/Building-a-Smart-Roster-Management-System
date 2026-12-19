from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, get_user_employee, require_roles
from sqlalchemy import select

from app.models.core import Employee, EmployeeAssignment, RosterConflict, User
from app.services.conflict_explanation_service import explain_conflict

router = APIRouter(prefix="/conflicts", tags=["Conflict Explanations"])


@router.post("/{conflict_id}/explain")
def explain(
    conflict_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    conflict = db.get(RosterConflict, conflict_id)
    if not conflict:
        raise HTTPException(404, "Conflict not found")
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        employee = db.get(Employee, conflict.employee_id) if conflict.employee_id else None
        if employee:
            in_scope = lead and lead.pod_id == employee.pod_id
        else:
            in_scope = bool(lead and db.scalar(select(EmployeeAssignment.id).join(
                Employee, Employee.id == EmployeeAssignment.employee_id
            ).where(
                EmployeeAssignment.process_id == conflict.process_id,
                Employee.pod_id == lead.pod_id if lead else False,
            ).limit(1)))
        if not in_scope:
            raise HTTPException(403, "Pod leads can only explain conflicts in their own pod")
    return explain_conflict(db, conflict)
