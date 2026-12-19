from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, log_audit, require_roles
from app.models.core import Brand, Employee, Process, RosterConflict, User
from app.schemas import ConflictOut

router = APIRouter(prefix="/conflicts", tags=["Conflicts"])


def _enrich(db: Session, rows: list[RosterConflict]) -> list[ConflictOut]:
    emps = {e.id: e.full_name for e in db.scalars(select(Employee))}
    brands = {b.id: b.name for b in db.scalars(select(Brand))}
    procs = {p.id: p.name for p in db.scalars(select(Process))}
    return [
        ConflictOut(
            id=c.id, roster_id=c.roster_id, date=c.date, employee_id=c.employee_id,
            brand_id=c.brand_id, process_id=c.process_id, conflict_type=c.conflict_type,
            severity=c.severity, required_staffing=c.required_staffing,
            available_staffing=c.available_staffing, actual_staffing=c.actual_staffing,
            explanation=c.explanation, suggested_resolution=c.suggested_resolution,
            resolution_status=c.resolution_status,
            employee_name=emps.get(c.employee_id) if c.employee_id else None,
            brand_name=brands.get(c.brand_id) if c.brand_id else None,
            process_name=procs.get(c.process_id) if c.process_id else None,
        )
        for c in rows
    ]


@router.get("")
def list_conflicts(
    roster_id: int | None = None,
    severity: str | None = None,
    resolution_status: str | None = None,
    brand_id: int | None = None,
    process_id: int | None = None,
    conflict_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    query = select(RosterConflict)
    count_query = select(func.count()).select_from(RosterConflict)
    if roster_id:
        query = query.where(RosterConflict.roster_id == roster_id)
        count_query = count_query.where(RosterConflict.roster_id == roster_id)
    if severity:
        query = query.where(func.lower(RosterConflict.severity) == severity.lower())
        count_query = count_query.where(func.lower(RosterConflict.severity) == severity.lower())
    if resolution_status:
        query = query.where(func.lower(RosterConflict.resolution_status) == resolution_status.lower())
        count_query = count_query.where(func.lower(RosterConflict.resolution_status) == resolution_status.lower())
    if brand_id:
        query = query.where(RosterConflict.brand_id == brand_id)
        count_query = count_query.where(RosterConflict.brand_id == brand_id)
    if process_id:
        query = query.where(RosterConflict.process_id == process_id)
        count_query = count_query.where(RosterConflict.process_id == process_id)
    if conflict_type:
        query = query.where(RosterConflict.conflict_type == conflict_type)
        count_query = count_query.where(RosterConflict.conflict_type == conflict_type)

    total = db.scalar(count_query) or 0
    rows = list(db.scalars(query.order_by(RosterConflict.date, RosterConflict.id).offset((page - 1) * page_size).limit(page_size)))
    return {"items": _enrich(db, rows), "page": page, "page_size": page_size, "total": total}


@router.post("/{conflict_id}/resolve", response_model=ConflictOut)
def resolve_conflict(
    conflict_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    conflict = db.get(RosterConflict, conflict_id)
    if not conflict:
        raise HTTPException(404, "Conflict not found")
    conflict.resolution_status = "resolved"
    log_audit(db, user, "resolve_conflict", "roster_conflict", conflict.id, f"Resolved conflict {conflict.id}")
    db.commit()
    db.refresh(conflict)
    return _enrich(db, [conflict])[0]
