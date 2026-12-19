import json
from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, get_user_employee, log_audit, require_roles
from app.models.core import (
    ApprovalRequest, Brand, Employee, Pod, Process, Roster, RosterConflict,
    RosterEntry, RosterStatus, RosterVersion, User,
)
from app.schemas import (
    ApprovalRequestCreate, ApprovalRequestOut, ConflictOut, RosterDetail,
    RosterEntryCreate, RosterEntryOut, RosterEntryUpdate, RosterGenerate,
    RosterOut, RosterValidateRequest, RosterVersionOut,
)
from app.services.coverage_validator import (
    compute_coverage_matrix, find_eligible_backups, validate_roster,
)
from app.services.roster_generator import generate_roster

router = APIRouter(prefix="/rosters", tags=["Rosters"])


def _lookups(db: Session):
    emps = {e.id: e for e in db.scalars(select(Employee))}
    brands = {b.id: b.name for b in db.scalars(select(Brand))}
    procs = {p.id: p.name for p in db.scalars(select(Process))}
    pods = {p.id: p.name for p in db.scalars(select(Pod))}
    return emps, brands, procs, pods


def _enrich_entry(e: RosterEntry, emps, brands, procs, pods) -> RosterEntryOut:
    emp = emps.get(e.employee_id)
    pod_id = emp.pod_id if emp else None
    return RosterEntryOut(
        id=e.id, roster_id=e.roster_id, date=e.date, employee_id=e.employee_id,
        brand_id=e.brand_id, process_id=e.process_id, shift_start=e.shift_start,
        shift_end=e.shift_end, status=e.status,
        employee_name=emp.full_name if emp else None,
        brand_name=brands.get(e.brand_id),
        process_name=procs.get(e.process_id),
        pod_id=pod_id,
        pod_name=pods.get(pod_id) if pod_id else None,
    )


def _enrich_conflict(c: RosterConflict, emps, brands, procs) -> ConflictOut:
    emp = emps.get(c.employee_id) if c.employee_id else None
    return ConflictOut(
        id=c.id, roster_id=c.roster_id, date=c.date, employee_id=c.employee_id,
        brand_id=c.brand_id, process_id=c.process_id, conflict_type=c.conflict_type,
        severity=c.severity, required_staffing=c.required_staffing,
        available_staffing=c.available_staffing, actual_staffing=c.actual_staffing,
        explanation=c.explanation, suggested_resolution=c.suggested_resolution,
        resolution_status=c.resolution_status,
        employee_name=emp.full_name if emp else None,
        brand_name=brands.get(c.brand_id) if c.brand_id else None,
        process_name=procs.get(c.process_id) if c.process_id else None,
    )


def _save_version(db: Session, roster_id: int, user: User | None) -> RosterVersion:
    entries = list(db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster_id)))
    last_ver = db.scalar(select(func.max(RosterVersion.version_number)).where(RosterVersion.roster_id == roster_id)) or 0
    snapshot = json.dumps([
        {
            "date": str(e.date), "employee_id": e.employee_id, "brand_id": e.brand_id,
            "process_id": e.process_id, "shift_start": e.shift_start, "shift_end": e.shift_end,
            "status": e.status,
        }
        for e in entries
    ])
    ver = RosterVersion(
        roster_id=roster_id,
        version_number=last_ver + 1,
        snapshot_json=snapshot,
        created_by=user.id if user else None,
    )
    db.add(ver)
    return ver


def _build_detail(db: Session, roster: Roster) -> RosterDetail:
    emps, brands, procs, pods = _lookups(db)
    entries = list(db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster.id).order_by(RosterEntry.date, RosterEntry.id)))
    conflicts = list(db.scalars(select(RosterConflict).where(RosterConflict.roster_id == roster.id).order_by(RosterConflict.date, RosterConflict.id)))
    matrix = compute_coverage_matrix(db, roster.id)
    req_slots = sum(m["required_staffing"] for m in matrix if m["coverage_status"] != "NOT_REQUIRED")
    sat_slots = sum(min(m["actual_staffing"], m["required_staffing"]) for m in matrix if m["coverage_status"] != "NOT_REQUIRED")
    cov = round((sat_slots / req_slots * 100) if req_slots else 100.0, 2)
    return RosterDetail(
        id=roster.id, year=roster.year, month=roster.month,
        pod_id=roster.pod_id, brand_id=roster.brand_id, status=roster.status.value,
        generated_at=roster.generated_at, published_at=roster.published_at,
        entries=[_enrich_entry(e, emps, brands, procs, pods) for e in entries],
        conflicts=[_enrich_conflict(c, emps, brands, procs) for c in conflicts],
        required_slots=req_slots,
        satisfied_slots=sat_slots,
        coverage_percentage=cov,
    )


# ── FIXED / NAMED ROUTES (must come before /{roster_id}) ─────────────────────

@router.post("/generate", response_model=RosterDetail)
def generate(
    payload: RosterGenerate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    existing = db.scalar(select(Roster).where(
        Roster.year == payload.year,
        Roster.month == payload.month,
        Roster.pod_id == payload.pod_id,
        Roster.brand_id == payload.brand_id,
    ))
    if existing and existing.status == RosterStatus.published:
        raise HTTPException(409, "Published roster is protected; create an authorised change request")
    if existing:
        db.query(ApprovalRequest).filter(ApprovalRequest.roster_id == existing.id).delete(synchronize_session=False)
        db.query(RosterVersion).filter(RosterVersion.roster_id == existing.id).delete(synchronize_session=False)
        db.query(RosterEntry).filter(RosterEntry.roster_id == existing.id).delete(synchronize_session=False)
        db.query(RosterConflict).filter(RosterConflict.roster_id == existing.id).delete(synchronize_session=False)
        db.delete(existing)
        db.commit()

    roster = generate_roster(db, payload.year, payload.month, payload.pod_id, payload.brand_id)
    validate_roster(db, roster.id)
    _save_version(db, roster.id, user)
    log_audit(db, user, "generate_roster", "roster", roster.id, f"Generated {payload.year}-{payload.month:02d}")
    db.commit()
    return _build_detail(db, roster)


@router.post("/validate")
def validate_by_body(
    payload: RosterValidateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    roster = None
    if payload.roster_id:
        roster = db.get(Roster, payload.roster_id)
    elif payload.year and payload.month:
        roster = db.scalar(select(Roster).where(Roster.year == payload.year, Roster.month == payload.month).order_by(Roster.generated_at.desc()))
    else:
        roster = db.scalar(select(Roster).order_by(Roster.generated_at.desc()))
    if not roster:
        raise HTTPException(404, "No matching roster found to validate")
    result = validate_roster(db, roster.id)
    emps, brands, procs, _ = _lookups(db)
    return {
        "roster_id": roster.id,
        "conflict_count": result["conflict_count"],
        "coverage_percentage": result["coverage_percentage"],
        "required_slots": result["required_slots"],
        "satisfied_slots": result["satisfied_slots"],
        "conflicts": [_enrich_conflict(c, emps, brands, procs) for c in result["conflicts"]],
    }


@router.get("/company-view")
def company_view(
    year: int | None = None,
    month: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    query = select(Roster)
    if year:
        query = query.where(Roster.year == year)
    if month:
        query = query.where(Roster.month == month)
    roster = db.scalar(query.order_by(Roster.generated_at.desc()))
    if not roster:
        return {"roster": None, "entries": [], "summary": {"rosters": 0}}
    detail = _build_detail(db, roster)
    return {"roster": RosterOut.model_validate(roster), "entries": detail.entries, "conflicts": detail.conflicts, "coverage_percentage": detail.coverage_percentage}


@router.get("/employee-view/{employee_id}", response_model=list[RosterEntryOut])
def employee_view(
    employee_id: int,
    year: int | None = None,
    month: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role.value == "employee":
        own = get_user_employee(db, user)
        if not own or own.id != employee_id:
            raise HTTPException(403, "Employees can only view their own roster")
    query = select(RosterEntry).where(RosterEntry.employee_id == employee_id)
    if year or month:
        query = query.join(Roster, Roster.id == RosterEntry.roster_id)
        if year:
            query = query.where(Roster.year == year)
        if month:
            query = query.where(Roster.month == month)
    emps, brands, procs, pods = _lookups(db)
    return [_enrich_entry(e, emps, brands, procs, pods) for e in db.scalars(query.order_by(RosterEntry.date))]


@router.get("/pod-view/{pod_id}")
def pod_view(
    pod_id: int,
    year: int | None = None,
    month: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    query = select(Roster)
    if year:
        query = query.where(Roster.year == year)
    if month:
        query = query.where(Roster.month == month)
    roster = db.scalar(query.order_by(Roster.generated_at.desc()))
    if not roster:
        return {"pod_id": pod_id, "entries": []}
    emps, brands, procs, pods = _lookups(db)
    entries = list(db.scalars(
        select(RosterEntry)
        .join(Employee, RosterEntry.employee_id == Employee.id)
        .where(RosterEntry.roster_id == roster.id, Employee.pod_id == pod_id)
        .order_by(RosterEntry.date)
    ))
    return {"pod_id": pod_id, "roster_id": roster.id, "entries": [_enrich_entry(e, emps, brands, procs, pods) for e in entries]}


@router.get("/brand-view/{brand_id}")
def brand_view(
    brand_id: int,
    year: int | None = None,
    month: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    query = select(Roster)
    if year:
        query = query.where(Roster.year == year)
    if month:
        query = query.where(Roster.month == month)
    roster = db.scalar(query.order_by(Roster.generated_at.desc()))
    if not roster:
        return {"brand_id": brand_id, "entries": []}
    emps, brands, procs, pods = _lookups(db)
    entries = list(db.scalars(
        select(RosterEntry)
        .where(RosterEntry.roster_id == roster.id, RosterEntry.brand_id == brand_id)
        .order_by(RosterEntry.date)
    ))
    return {"brand_id": brand_id, "roster_id": roster.id, "entries": [_enrich_entry(e, emps, brands, procs, pods) for e in entries]}


@router.get("/process-view/{process_id}")
def process_view(
    process_id: int,
    year: int | None = None,
    month: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    query = select(Roster)
    if year:
        query = query.where(Roster.year == year)
    if month:
        query = query.where(Roster.month == month)
    roster = db.scalar(query.order_by(Roster.generated_at.desc()))
    if not roster:
        return {"process_id": process_id, "entries": []}
    emps, brands, procs, pods = _lookups(db)
    entries = list(db.scalars(
        select(RosterEntry)
        .where(RosterEntry.roster_id == roster.id, RosterEntry.process_id == process_id)
        .order_by(RosterEntry.date)
    ))
    return {"process_id": process_id, "roster_id": roster.id, "entries": [_enrich_entry(e, emps, brands, procs, pods) for e in entries]}


@router.get("/conflicts/all", response_model=list[ConflictOut])
def conflicts_all(
    severity: str | None = None,
    resolution_status: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    query = select(RosterConflict)
    if severity:
        query = query.where(func.lower(RosterConflict.severity) == severity.lower())
    if resolution_status:
        query = query.where(func.lower(RosterConflict.resolution_status) == resolution_status.lower())
    emps, brands, procs, _ = _lookups(db)
    return [_enrich_conflict(c, emps, brands, procs) for c in db.scalars(query.order_by(RosterConflict.date))]


@router.post("/conflicts/{conflict_id}/resolve", response_model=ConflictOut)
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
    emps, brands, procs, _ = _lookups(db)
    return _enrich_conflict(conflict, emps, brands, procs)


@router.put("/entries/{entry_id}", response_model=RosterEntryOut)
def edit_entry(
    entry_id: int,
    payload: RosterEntryUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    entry = db.get(RosterEntry, entry_id)
    if not entry:
        raise HTTPException(404, "Roster entry not found")
    roster = db.get(Roster, entry.roster_id)
    if roster and roster.status == RosterStatus.published:
        raise HTTPException(409, "Published roster changes require an approval request")
    _save_version(db, entry.roster_id, user)
    data = payload.model_dump(exclude_unset=True)
    if "employee_id" in data and data["employee_id"] is not None and not db.get(Employee, data["employee_id"]):
        raise HTTPException(404, "Employee not found")
    for key, value in data.items():
        setattr(entry, key, value)
    log_audit(db, user, "edit_roster_entry", "roster_entry", entry.id, f"Updated fields: {', '.join(data.keys())}")
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(409, "Duplicate roster entry for employee/brand/process/date") from exc
    db.refresh(entry)
    validate_roster(db, entry.roster_id)
    emps, brands, procs, pods = _lookups(db)
    return _enrich_entry(entry, emps, brands, procs, pods)


@router.delete("/entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_entry(
    entry_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    entry = db.get(RosterEntry, entry_id)
    if not entry:
        raise HTTPException(404, "Roster entry not found")
    roster = db.get(Roster, entry.roster_id)
    if roster and roster.status == RosterStatus.published:
        raise HTTPException(409, "Published roster changes require an approval request")
    roster_id = entry.roster_id
    _save_version(db, roster_id, user)
    log_audit(db, user, "delete_roster_entry", "roster_entry", entry.id, f"Removed entry on {entry.date}")
    db.delete(entry)
    db.commit()
    validate_roster(db, roster_id)


@router.get("/approval-requests", response_model=list[ApprovalRequestOut])
def list_approval_requests(
    roster_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    query = select(ApprovalRequest)
    if roster_id:
        query = query.where(ApprovalRequest.roster_id == roster_id)
    return list(db.scalars(query.order_by(ApprovalRequest.id.desc())))


@router.post("/approval-requests/{request_id}/approve", response_model=ApprovalRequestOut)
def approve_change_request(
    request_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    req = db.get(ApprovalRequest, request_id)
    if not req:
        raise HTTPException(404, "Approval request not found")
    if req.status != "pending":
        raise HTTPException(409, f"Request is already {req.status}")
    payload = json.loads(req.payload_json)
    if req.change_type == "entry_replace" and "entry_id" in payload and "employee_id" in payload:
        entry = db.get(RosterEntry, payload["entry_id"])
        if entry:
            _save_version(db, req.roster_id, user)
            entry.employee_id = payload["employee_id"]
    req.status = "approved"
    req.reviewed_by = user.id
    req.reviewed_at = datetime.now(timezone.utc)
    log_audit(db, user, "approve_change_request", "approval_request", req.id, f"Approved change on roster {req.roster_id}")
    db.commit()
    db.refresh(req)
    validate_roster(db, req.roster_id)
    return req


@router.post("/approval-requests/{request_id}/reject", response_model=ApprovalRequestOut)
def reject_change_request(
    request_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    req = db.get(ApprovalRequest, request_id)
    if not req:
        raise HTTPException(404, "Approval request not found")
    if req.status != "pending":
        raise HTTPException(409, f"Request is already {req.status}")
    req.status = "rejected"
    req.reviewed_by = user.id
    req.reviewed_at = datetime.now(timezone.utc)
    log_audit(db, user, "reject_change_request", "approval_request", req.id, f"Rejected change on roster {req.roster_id}")
    db.commit()
    db.refresh(req)
    return req


# ── LIST & ROSTER-ID ROUTES ──────────────────────────────────────────────────

@router.get("", response_model=list[RosterOut])
def list_rosters(
    year: int | None = None,
    month: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    query = select(Roster)
    if year:
        query = query.where(Roster.year == year)
    if month:
        query = query.where(Roster.month == month)
    return list(db.scalars(query.order_by(Roster.generated_at.desc())))


@router.get("/{roster_id}", response_model=RosterDetail)
def get_roster(roster_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    roster = db.get(Roster, roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    detail = _build_detail(db, roster)
    if user.role.value == "employee":
        own = get_user_employee(db, user)
        detail.entries = [e for e in detail.entries if own and e.employee_id == own.id]
        detail.conflicts = [c for c in detail.conflicts if own and c.employee_id == own.id]
    return detail


@router.get("/{roster_id}/entries", response_model=list[RosterEntryOut])
def roster_entries(roster_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not db.get(Roster, roster_id):
        raise HTTPException(404, "Roster not found")
    emps, brands, procs, pods = _lookups(db)
    return [_enrich_entry(e, emps, brands, procs, pods) for e in db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster_id).order_by(RosterEntry.date))]


@router.post("/{roster_id}/entries", response_model=RosterEntryOut, status_code=status.HTTP_201_CREATED)
def add_entry(
    roster_id: int,
    payload: RosterEntryCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    roster = db.get(Roster, roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    if roster.status == RosterStatus.published:
        raise HTTPException(409, "Published roster changes require an approval request")
    if not db.get(Employee, payload.employee_id):
        raise HTTPException(404, "Employee not found")
    _save_version(db, roster_id, user)
    entry = RosterEntry(roster_id=roster_id, **payload.model_dump())
    db.add(entry)
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(409, "Entry already exists for this employee/brand/process/date") from exc
    db.refresh(entry)
    validate_roster(db, roster_id)
    emps, brands, procs, pods = _lookups(db)
    return _enrich_entry(entry, emps, brands, procs, pods)


@router.post("/{roster_id}/validate")
def validate(roster_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not db.get(Roster, roster_id):
        raise HTTPException(404, "Roster not found")
    result = validate_roster(db, roster_id)
    emps, brands, procs, _ = _lookups(db)
    return {
        "roster_id": roster_id,
        "conflict_count": result["conflict_count"],
        "coverage_percentage": result["coverage_percentage"],
        "required_slots": result["required_slots"],
        "satisfied_slots": result["satisfied_slots"],
        "conflicts": [_enrich_conflict(c, emps, brands, procs) for c in result["conflicts"]],
    }


@router.post("/{roster_id}/publish", response_model=RosterOut)
def publish(
    roster_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    roster = db.get(Roster, roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    validate_roster(db, roster_id)
    conflicts = list(db.scalars(select(RosterConflict).where(
        RosterConflict.roster_id == roster_id,
        RosterConflict.resolution_status == "unresolved",
        func.lower(RosterConflict.severity) == "critical",
    )))
    if conflicts:
        raise HTTPException(409, f"Resolve {len(conflicts)} critical conflict(s) before publishing")
    roster.status = RosterStatus.published
    roster.published_at = datetime.now(timezone.utc)
    _save_version(db, roster_id, user)
    log_audit(db, user, "publish_roster", "roster", roster.id, f"Published roster {roster.year}-{roster.month:02d}")
    db.commit()
    db.refresh(roster)
    return roster


@router.get("/{roster_id}/coverage")
def coverage_matrix(
    roster_id: int,
    brand_id: int | None = None,
    process_id: int | None = None,
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if not db.get(Roster, roster_id):
        raise HTTPException(404, "Roster not found")
    matrix = compute_coverage_matrix(db, roster_id)
    if brand_id:
        matrix = [m for m in matrix if m["brand_id"] == brand_id]
    if process_id:
        matrix = [m for m in matrix if m["process_id"] == process_id]
    if status_filter:
        matrix = [m for m in matrix if m["coverage_status"] == status_filter.upper()]
    return {"roster_id": roster_id, "items": matrix, "total": len(matrix)}


@router.get("/{roster_id}/eligible-backups")
def eligible_backups(
    roster_id: int,
    work_date: date = Query(..., alias="date"),
    brand_id: int = Query(...),
    process_id: int = Query(...),
    exclude_employee_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if not db.get(Roster, roster_id):
        raise HTTPException(404, "Roster not found")
    return find_eligible_backups(db, work_date, brand_id, process_id, exclude_employee_id, roster_id)


@router.get("/{roster_id}/versions", response_model=list[RosterVersionOut])
def roster_versions(roster_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not db.get(Roster, roster_id):
        raise HTTPException(404, "Roster not found")
    return list(db.scalars(select(RosterVersion).where(RosterVersion.roster_id == roster_id).order_by(RosterVersion.version_number.desc())))


@router.post("/{roster_id}/approval-requests", response_model=ApprovalRequestOut, status_code=status.HTTP_201_CREATED)
def create_approval_request(
    roster_id: int,
    payload: ApprovalRequestCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    if not db.get(Roster, roster_id):
        raise HTTPException(404, "Roster not found")
    req = ApprovalRequest(
        roster_id=roster_id,
        requested_by=user.id,
        change_type=payload.change_type,
        payload_json=json.dumps(payload.payload),
        status="pending",
    )
    db.add(req)
    db.flush()
    log_audit(db, user, "create_approval_request", "approval_request", req.id, f"Requested {payload.change_type} on roster {roster_id}")
    db.commit()
    db.refresh(req)
    return req
