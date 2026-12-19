import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, get_user_employee, log_audit, require_roles
from app.models.core import ApprovalRequest, Employee, EmployeePreference, Roster, RosterEntry, User
from app.schemas import (
    EmployeePreferenceCreate,
    EmployeePreferenceOut,
    EmployeePreferenceUpdate,
    PreferenceDecision,
)
from app.services.change_management_service import build_change_impact
from app.services.coverage_validator import validate_roster

router = APIRouter(prefix="/preferences", tags=["Employee Preferences"])


def _preference_out(db: Session, preference: EmployeePreference) -> EmployeePreferenceOut:
    employee = db.get(Employee, preference.employee_id)
    return EmployeePreferenceOut(
        id=preference.id,
        employee_id=preference.employee_id,
        preference_type=preference.preference_type,
        start_date=preference.start_date,
        end_date=preference.end_date,
        weekday=preference.weekday,
        shift_start=preference.shift_start,
        shift_end=preference.shift_end,
        priority=preference.priority,
        status=preference.status,
        note=preference.note,
        rejection_reason=preference.rejection_reason,
        reviewed_by=preference.reviewed_by,
        reviewed_at=preference.reviewed_at,
        created_at=preference.created_at,
        employee_name=employee.full_name if employee else None,
    )


def _ensure_employee_scope(db: Session, user: User, employee_id: int) -> None:
    if user.role.value == "employee":
        employee = get_user_employee(db, user)
        if not employee or employee.id != employee_id:
            raise HTTPException(403, "Employees can only manage their own preferences")
    elif user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        employee = db.get(Employee, employee_id)
        if not lead or not employee or employee.pod_id != lead.pod_id:
            raise HTTPException(403, "Pod leads can only manage preferences in their own pod")


@router.get("", response_model=list[EmployeePreferenceOut])
def list_preferences(
    employee_id: int | None = None,
    preference_status: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(EmployeePreference)
    if user.role.value == "employee":
        employee = get_user_employee(db, user)
        if not employee:
            return []
        query = query.where(EmployeePreference.employee_id == employee.id)
    elif user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead or not lead.pod_id:
            return []
        query = query.join(Employee).where(Employee.pod_id == lead.pod_id)
        if employee_id is not None:
            query = query.where(EmployeePreference.employee_id == employee_id)
    elif employee_id is not None:
        query = query.where(EmployeePreference.employee_id == employee_id)
    if preference_status:
        if preference_status not in {"pending", "approved", "rejected"}:
            raise HTTPException(422, "Invalid preference status")
        query = query.where(EmployeePreference.status == preference_status)
    rows = db.scalars(query.order_by(EmployeePreference.created_at.desc()))
    return [_preference_out(db, row) for row in rows]


@router.post("", response_model=EmployeePreferenceOut, status_code=status.HTTP_201_CREATED)
def create_preference(
    payload: EmployeePreferenceCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = get_user_employee(db, user) if user.role.value == "employee" else None
    employee_id = employee.id if employee else payload.employee_id
    if employee_id is None:
        raise HTTPException(422, "employee_id is required for manager-submitted preferences")
    _ensure_employee_scope(db, user, employee_id)
    if payload.end_date < payload.start_date:
        raise HTTPException(422, "Preference end date cannot be before start date")
    if payload.preference_type in {"weekly_off_day", "working_day"} and payload.weekday is None:
        raise HTTPException(422, "A weekday is required for weekly scheduling preferences")
    if payload.preference_type == "shift" and not payload.shift_start:
        raise HTTPException(422, "A start time is required for shift preferences")
    row = EmployeePreference(
        employee_id=employee_id,
        preference_type=payload.preference_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
        weekday=payload.weekday,
        shift_start=payload.shift_start,
        shift_end=payload.shift_end,
        priority=payload.priority,
        note=payload.note,
        status="pending",
    )
    db.add(row)
    db.flush()
    log_audit(db, user, "create_employee_preference", "employee_preference", row.id, row.preference_type)
    db.commit()
    db.refresh(row)
    return _preference_out(db, row)


@router.put("/{preference_id}", response_model=EmployeePreferenceOut)
def update_preference(
    preference_id: int,
    payload: EmployeePreferenceUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = db.get(EmployeePreference, preference_id)
    if not row:
        raise HTTPException(404, "Preference not found")
    _ensure_employee_scope(db, user, row.employee_id)
    if user.role.value == "employee" and row.status != "pending":
        raise HTTPException(409, "Only pending preferences can be edited by employees")
    if user.role.value == "employee" and payload.priority is not None:
        raise HTTPException(403, "Only managers can configure preference priority")
    if payload.priority is not None:
        row.priority = payload.priority
    if payload.rejection_reason is not None and user.role.value != "employee":
        row.rejection_reason = payload.rejection_reason
    log_audit(db, user, "update_employee_preference", "employee_preference", row.id)
    db.commit()
    db.refresh(row)
    return _preference_out(db, row)


@router.post("/{preference_id}/approve", response_model=EmployeePreferenceOut)
def approve_preference(
    preference_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    row = db.get(EmployeePreference, preference_id)
    if not row:
        raise HTTPException(404, "Preference not found")
    _ensure_employee_scope(db, user, row.employee_id)
    if row.status != "pending":
        raise HTTPException(409, f"Preference is already {row.status}")
    row.status = "approved"
    row.reviewed_by = user.id
    row.reviewed_at = datetime.now(timezone.utc)
    log_audit(db, user, "approve_employee_preference", "employee_preference", row.id)
    db.commit()
    roster_ids = _revalidate_employee_rosters(
        db, row.employee_id, row.start_date, row.end_date
    )
    if row.preference_type == "unavailable":
        for roster_id in roster_ids:
            impact = build_change_impact(
                db, roster_id, row.employee_id, row.start_date, row.end_date
            )
            if impact["affected_entries"]:
                impact["trigger"] = "approved_unavailability"
                db.add(ApprovalRequest(
                    roster_id=roster_id,
                    requested_by=user.id,
                    change_type="affected_regeneration",
                    payload_json=json.dumps(impact),
                    status="pending",
                ))
        db.commit()
    db.refresh(row)
    return _preference_out(db, row)


@router.post("/{preference_id}/reject", response_model=EmployeePreferenceOut)
def reject_preference(
    preference_id: int,
    payload: PreferenceDecision,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    row = db.get(EmployeePreference, preference_id)
    if not row:
        raise HTTPException(404, "Preference not found")
    _ensure_employee_scope(db, user, row.employee_id)
    if row.status != "pending":
        raise HTTPException(409, f"Preference is already {row.status}")
    row.status = "rejected"
    row.rejection_reason = payload.rejection_reason
    row.reviewed_by = user.id
    row.reviewed_at = datetime.now(timezone.utc)
    log_audit(db, user, "reject_employee_preference", "employee_preference", row.id)
    db.commit()
    db.refresh(row)
    return _preference_out(db, row)


@router.delete("/{preference_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_preference(
    preference_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = db.get(EmployeePreference, preference_id)
    if not row:
        raise HTTPException(404, "Preference not found")
    _ensure_employee_scope(db, user, row.employee_id)
    if user.role.value == "employee" and row.status != "pending":
        raise HTTPException(409, "Only pending preferences can be deleted by employees")
    log_audit(db, user, "delete_employee_preference", "employee_preference", row.id)
    db.delete(row)
    db.commit()


def _revalidate_employee_rosters(
    db: Session,
    employee_id: int,
    start_date,
    end_date,
) -> list[int]:
    roster_ids = set(db.scalars(
        select(RosterEntry.roster_id)
        .join(Roster, Roster.id == RosterEntry.roster_id)
        .where(
            RosterEntry.employee_id == employee_id,
            RosterEntry.date >= start_date,
            RosterEntry.date <= end_date,
        )
    ))
    for roster_id in roster_ids:
        validate_roster(db, roster_id)
    return list(roster_ids)
