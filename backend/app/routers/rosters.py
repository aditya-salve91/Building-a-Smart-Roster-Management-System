import json
from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, get_user_employee, log_audit, require_roles
from app.models.core import (
    ApprovalRequest, Brand, Employee, EmployeeAssignment, Pod, Process, Roster, RosterConflict,
    RosterAlternative, RosterApprovalHistory, RosterEntry, RosterStatus,
    RosterVersion, User,
)
from app.schemas import (
    AffectedRegenerationRequest, ApprovalRequestCreate, ApprovalRequestOut,
    ConflictOut, RosterDetail, RosterApprovalAction,
    RosterApprovalHistoryOut, RosterEntryCreate, RosterAlternativeOut,
    RosterEntryOut, RosterEntryUpdate, RosterGenerate, RosterOut,
    RosterValidateRequest, RosterVersionOut,
)
from app.services.coverage_validator import (
    compute_coverage_matrix, find_eligible_backups, validate_roster,
)
from app.services.roster_generator import generate_roster
from app.services.roster_alternative_service import generate_roster_alternatives
from app.services.change_management_service import build_change_impact
from app.services.notification_service import (
    notify_assignment_changes,
    notify_roster_published,
)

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
        approval_status=roster.approval_status,
        generated_at=roster.generated_at, published_at=roster.published_at,
        entries=[_enrich_entry(e, emps, brands, procs, pods) for e in entries],
        conflicts=[_enrich_conflict(c, emps, brands, procs) for c in conflicts],
        required_slots=req_slots,
        satisfied_slots=sat_slots,
        coverage_percentage=cov,
    )


def _scope_roster_detail(db: Session, detail: RosterDetail, user: User) -> RosterDetail:
    if user.role.value in {"admin", "operations_manager"}:
        return detail
    employee = get_user_employee(db, user)
    if not employee:
        detail.entries = []
        detail.conflicts = []
        return detail
    if user.role.value == "employee":
        employee_ids = {employee.id}
    else:
        employee_ids = set(db.scalars(select(Employee.id).where(
            Employee.pod_id == employee.pod_id
        )))
    detail.entries = [
        entry for entry in detail.entries if entry.employee_id in employee_ids
    ]
    pod_slots = set(db.execute(
        select(EmployeeAssignment.brand_id, EmployeeAssignment.process_id)
        .join(Employee, Employee.id == EmployeeAssignment.employee_id)
        .where(Employee.id.in_(employee_ids), EmployeeAssignment.is_active.is_(True))
    ).all())
    detail.conflicts = [
        conflict for conflict in detail.conflicts
        if conflict.employee_id in employee_ids
        or (
            user.role.value == "pod_lead"
            and conflict.employee_id is None
            and (conflict.brand_id, conflict.process_id) in pod_slots
        )
    ]
    return detail


# ── FIXED / NAMED ROUTES (must come before /{roster_id}) ─────────────────────

@router.post("/{roster_id}/submit-approval", response_model=RosterOut)
def submit_roster_for_approval(
    roster_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    roster = db.get(Roster, roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    if roster.status == RosterStatus.published:
        raise HTTPException(409, "Published rosters cannot be resubmitted")
    if roster.approval_status not in {"draft", "changes_requested", "rejected"}:
        raise HTTPException(409, f"Roster is already {roster.approval_status}")
    result = validate_roster(db, roster_id)
    if any(conflict.severity.lower() == "critical" for conflict in result["conflicts"]):
        raise HTTPException(409, "Resolve all critical validation conflicts before approval")
    roster.approval_status = "pending_pod_approval"
    db.add(RosterApprovalHistory(
        roster_id=roster.id,
        stage="workflow",
        action="submitted",
        reviewer_id=user.id,
        pod_id=roster.pod_id,
        comments=None,
    ))
    log_audit(db, user, "submit_roster_for_approval", "roster", roster.id)
    db.commit()
    db.refresh(roster)
    return roster


@router.post("/{roster_id}/pod-approve", response_model=RosterOut)
def pod_approve_roster(
    roster_id: int,
    payload: RosterApprovalAction,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("pod_lead")),
):
    roster = db.get(Roster, roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    employee = get_user_employee(db, user)
    if not employee or not employee.pod_id:
        raise HTTPException(403, "The pod lead is not assigned to a pod")
    if roster.pod_id is not None and roster.pod_id != employee.pod_id:
        raise HTTPException(403, "Pod leads can only review their own pod")
    if roster.approval_status != "pending_pod_approval":
        raise HTTPException(409, f"Roster is {roster.approval_status}, not pending pod approval")
    if payload.action != "approve" and not (payload.comments or "").strip():
        raise HTTPException(422, "A comment is required when rejecting or requesting changes")

    pod_has_entries = db.scalar(select(RosterEntry.id).join(
        Employee, Employee.id == RosterEntry.employee_id
    ).where(
        RosterEntry.roster_id == roster.id,
        Employee.pod_id == employee.pod_id,
    ).limit(1))
    if not pod_has_entries:
        raise HTTPException(403, "This roster has no assignments for the pod lead's pod")

    action_status = {
        "approve": "approved",
        "reject": "rejected",
        "request_changes": "changes_requested",
    }[payload.action]
    db.add(RosterApprovalHistory(
        roster_id=roster.id,
        stage="pod",
        action=payload.action,
        reviewer_id=user.id,
        pod_id=employee.pod_id,
        comments=payload.comments,
    ))
    if payload.action != "approve":
        roster.approval_status = action_status
    else:
        db.flush()
        latest_submission = db.scalar(select(func.max(RosterApprovalHistory.created_at)).where(
            RosterApprovalHistory.roster_id == roster.id,
            RosterApprovalHistory.stage == "workflow",
            RosterApprovalHistory.action == "submitted",
        ))
        required_pods = set(db.scalars(
            select(Employee.pod_id).join(
                RosterEntry, RosterEntry.employee_id == Employee.id
            ).where(
                RosterEntry.roster_id == roster.id,
                Employee.pod_id.is_not(None),
            ).distinct()
        ))
        if roster.pod_id is not None:
            required_pods = {roster.pod_id}
        approved_pods = set(db.scalars(select(RosterApprovalHistory.pod_id).where(
            RosterApprovalHistory.roster_id == roster.id,
            RosterApprovalHistory.stage == "pod",
            RosterApprovalHistory.action == "approve",
            RosterApprovalHistory.created_at >= latest_submission,
            RosterApprovalHistory.pod_id.is_not(None),
        ).distinct()))
        if required_pods.issubset(approved_pods):
            roster.approval_status = "pending_manager_approval"
    log_audit(db, user, f"pod_{payload.action}_roster", "roster", roster.id, payload.comments)
    db.commit()
    db.refresh(roster)
    return roster


@router.post("/{roster_id}/manager-approve", response_model=RosterOut)
def manager_approve_roster(
    roster_id: int,
    payload: RosterApprovalAction,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    roster = db.get(Roster, roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    if roster.approval_status != "pending_manager_approval":
        raise HTTPException(409, f"Roster is {roster.approval_status}, not pending manager approval")
    if payload.action == "approve":
        result = validate_roster(db, roster_id)
        if any(conflict.severity.lower() == "critical" for conflict in result["conflicts"]):
            raise HTTPException(409, "Resolve all critical validation conflicts before approval")
        roster.approval_status = "approved"
    else:
        if not (payload.comments or "").strip():
            raise HTTPException(422, "A comment is required when rejecting or requesting changes")
        roster.approval_status = "rejected" if payload.action == "reject" else "changes_requested"
    db.add(RosterApprovalHistory(
        roster_id=roster.id,
        stage="manager",
        action=payload.action,
        reviewer_id=user.id,
        pod_id=None,
        comments=payload.comments,
    ))
    log_audit(db, user, f"manager_{payload.action}_roster", "roster", roster.id, payload.comments)
    db.commit()
    db.refresh(roster)
    return roster


@router.get("/{roster_id}/approval-history", response_model=list[RosterApprovalHistoryOut])
def roster_approval_history(
    roster_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    if not db.get(Roster, roster_id):
        raise HTTPException(404, "Roster not found")
    query = select(RosterApprovalHistory).where(
        RosterApprovalHistory.roster_id == roster_id,
    )
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead or lead.pod_id is None:
            return []
        query = query.where(or_(
            RosterApprovalHistory.stage == "workflow",
            RosterApprovalHistory.pod_id == lead.pod_id,
        ))
    return list(db.scalars(query.order_by(
        RosterApprovalHistory.created_at,
        RosterApprovalHistory.id,
    )))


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
        _save_version(db, existing.id, user)
        db.query(RosterEntry).filter(RosterEntry.roster_id == existing.id).delete(synchronize_session=False)
        db.query(RosterConflict).filter(RosterConflict.roster_id == existing.id).delete(synchronize_session=False)
        existing.approval_status = "draft"
        db.flush()

    roster = generate_roster(
        db,
        payload.year,
        payload.month,
        payload.pod_id,
        payload.brand_id,
        existing_roster=existing,
    )
    validate_roster(db, roster.id)
    _save_version(db, roster.id, user)
    log_audit(db, user, "generate_roster", "roster", roster.id, f"Generated {payload.year}-{payload.month:02d}")
    db.commit()
    return _build_detail(db, roster)


@router.post("/generate-alternatives")
def generate_alternatives(
    payload: RosterGenerate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    roster, alternatives = generate_roster_alternatives(
        db,
        payload.year,
        payload.month,
        payload.pod_id,
        payload.brand_id,
        user.id,
    )
    log_audit(db, user, "generate_roster_alternatives", "roster", roster.id)
    db.commit()
    return {
        "roster_id": roster.id,
        "alternatives": [
            RosterAlternativeOut.model_validate(alternative)
            for alternative in alternatives
        ],
    }


@router.get("/change-impact")
def roster_change_impact(
    roster_id: int,
    employee_id: int,
    start_date: date,
    end_date: date,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    roster = db.get(Roster, roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    if end_date < start_date:
        raise HTTPException(422, "end_date cannot be before start_date")
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        employee = db.get(Employee, employee_id)
        if not lead or not employee or lead.pod_id != employee.pod_id:
            raise HTTPException(403, "Pod leads can only review employees in their own pod")
    return build_change_impact(db, roster_id, employee_id, start_date, end_date)


@router.post("/regenerate-affected")
def regenerate_affected_roster_entries(
    payload: AffectedRegenerationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    roster = db.get(Roster, payload.roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    if payload.end_date < payload.start_date:
        raise HTTPException(422, "end_date cannot be before start_date")
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        employee = db.get(Employee, payload.employee_id)
        if not lead or not employee or lead.pod_id != employee.pod_id:
            raise HTTPException(403, "Pod leads can only regenerate entries in their own pod")
    impact = build_change_impact(
        db,
        payload.roster_id,
        payload.employee_id,
        payload.start_date,
        payload.end_date,
    )
    if not impact["affected_entries"]:
        raise HTTPException(404, "No roster entries are affected for the selected employee and dates")
    request = ApprovalRequest(
        roster_id=roster.id,
        requested_by=user.id,
        change_type="affected_regeneration",
        payload_json=json.dumps(impact),
        status="pending",
    )
    db.add(request)
    db.flush()
    log_audit(db, user, "propose_affected_regeneration", "roster", roster.id, f"Approval request {request.id}")
    db.commit()
    return {"approval_request_id": request.id, **impact}


@router.get("/alternatives/{alternative_id}", response_model=RosterAlternativeOut)
def get_roster_alternative(
    alternative_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    alternative = db.get(RosterAlternative, alternative_id)
    if not alternative:
        raise HTTPException(404, "Roster alternative not found")
    return alternative


@router.post("/alternatives/{alternative_id}/select")
def select_roster_alternative(
    alternative_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    alternative = db.get(RosterAlternative, alternative_id)
    if not alternative:
        raise HTTPException(404, "Roster alternative not found")
    if alternative.status != "available":
        raise HTTPException(409, f"Alternative is {alternative.status} and cannot be selected")
    roster = db.get(Roster, alternative.roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    selected_entries = json.loads(alternative.snapshot_json)
    if roster.status == RosterStatus.published:
        request = ApprovalRequest(
            roster_id=roster.id,
            requested_by=user.id,
            change_type="alternative_select",
            payload_json=json.dumps({
                "alternative_id": alternative.id,
                "entries": selected_entries,
            }),
            status="pending",
        )
        db.add(request)
        alternative.status = "pending_approval"
        db.flush()
        log_audit(db, user, "request_published_roster_alternative", "roster", roster.id)
        db.commit()
        return {"status": "pending_approval", "approval_request_id": request.id}

    selected_entries = [
        {**entry, "date": date.fromisoformat(entry["date"])}
        for entry in selected_entries
    ]
    _save_version(db, roster.id, user)
    db.query(RosterEntry).filter(RosterEntry.roster_id == roster.id).delete(
        synchronize_session=False
    )
    db.add_all(
        RosterEntry(roster_id=roster.id, **entry)
        for entry in selected_entries
    )
    roster.approval_status = "draft"
    result = validate_roster(db, roster.id, commit=False)
    if any(conflict.severity.lower() == "critical" for conflict in result["conflicts"]):
        db.rollback()
        raise HTTPException(409, "Selected alternative failed mandatory validation")
    _save_version(db, roster.id, user)
    alternative.status = "selected"
    log_audit(db, user, "select_roster_alternative", "roster_alternative", alternative.id)
    db.commit()
    return {"status": "selected", "roster": _build_detail(db, roster)}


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
    user: User = Depends(get_current_user),
):
    query = select(Roster)
    if year:
        query = query.where(Roster.year == year)
    if month:
        query = query.where(Roster.month == month)
    roster = db.scalar(query.order_by(Roster.generated_at.desc()))
    if not roster:
        return {"roster": None, "entries": [], "summary": {"rosters": 0}}
    detail = _scope_roster_detail(db, _build_detail(db, roster), user)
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
    elif user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        target = db.get(Employee, employee_id)
        if not lead or not target or target.pod_id != lead.pod_id:
            raise HTTPException(403, "Pod leads can only view employees in their own pod")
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
    user: User = Depends(get_current_user),
):
    if user.role.value in {"employee", "pod_lead"}:
        own = get_user_employee(db, user)
        if not own or own.pod_id != pod_id:
            raise HTTPException(403, "Users can only view their own pod")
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
    if user.role.value == "employee":
        own = get_user_employee(db, user)
        entries = [entry for entry in entries if own and entry.employee_id == own.id]
    return {"pod_id": pod_id, "roster_id": roster.id, "entries": [_enrich_entry(e, emps, brands, procs, pods) for e in entries]}


@router.get("/brand-view/{brand_id}")
def brand_view(
    brand_id: int,
    year: int | None = None,
    month: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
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
    if user.role.value in {"employee", "pod_lead"}:
        own = get_user_employee(db, user)
        if not own:
            entries = []
        elif user.role.value == "employee":
            entries = [entry for entry in entries if entry.employee_id == own.id]
        else:
            entries = list(db.scalars(
                select(RosterEntry)
                .join(Employee, Employee.id == RosterEntry.employee_id)
                .where(
                    RosterEntry.roster_id == roster.id,
                    RosterEntry.brand_id == brand_id,
                    Employee.pod_id == own.pod_id,
                )
                .order_by(RosterEntry.date)
            ))
    return {"brand_id": brand_id, "roster_id": roster.id, "entries": [_enrich_entry(e, emps, brands, procs, pods) for e in entries]}


@router.get("/process-view/{process_id}")
def process_view(
    process_id: int,
    year: int | None = None,
    month: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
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
    if user.role.value in {"employee", "pod_lead"}:
        own = get_user_employee(db, user)
        if not own:
            entries = []
        elif user.role.value == "employee":
            entries = [entry for entry in entries if entry.employee_id == own.id]
        else:
            entries = list(db.scalars(
                select(RosterEntry)
                .join(Employee, Employee.id == RosterEntry.employee_id)
                .where(
                    RosterEntry.roster_id == roster.id,
                    RosterEntry.process_id == process_id,
                    Employee.pod_id == own.pod_id,
                )
                .order_by(RosterEntry.date)
            ))
    return {"process_id": process_id, "roster_id": roster.id, "entries": [_enrich_entry(e, emps, brands, procs, pods) for e in entries]}


@router.get("/conflicts/all", response_model=list[ConflictOut])
def conflicts_all(
    severity: str | None = None,
    resolution_status: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(RosterConflict)
    if severity:
        query = query.where(func.lower(RosterConflict.severity) == severity.lower())
    if resolution_status:
        query = query.where(func.lower(RosterConflict.resolution_status) == resolution_status.lower())
    if user.role.value == "employee":
        own = get_user_employee(db, user)
        if not own:
            return []
        query = query.where(RosterConflict.employee_id == own.id)
    elif user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead:
            return []
        query = query.join(Employee, Employee.id == RosterConflict.employee_id).where(
            Employee.pod_id == lead.pod_id
        )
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
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        employee = db.get(Employee, conflict.employee_id) if conflict.employee_id else None
        if not lead or (
            employee and employee.pod_id != lead.pod_id
        ):
            raise HTTPException(403, "Pod leads can only resolve conflicts in their own pod")
        if not employee and conflict.brand_id is not None and conflict.process_id is not None:
            assigned_to_pod = db.scalar(select(EmployeeAssignment.id).join(
                Employee, Employee.id == EmployeeAssignment.employee_id
            ).where(
                Employee.pod_id == lead.pod_id,
                EmployeeAssignment.brand_id == conflict.brand_id,
                EmployeeAssignment.process_id == conflict.process_id,
                EmployeeAssignment.is_active.is_(True),
            ).limit(1))
            if not assigned_to_pod:
                raise HTTPException(403, "Pod leads can only resolve conflicts affecting their own pod")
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
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    query = select(ApprovalRequest)
    if roster_id:
        query = query.where(ApprovalRequest.roster_id == roster_id)
    if user.role.value == "pod_lead":
        query = query.where(ApprovalRequest.requested_by == user.id)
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
    changed_employee_ids: set[int] = set()
    assignment_changes: list[dict] = []
    if req.change_type == "entry_replace" and "entry_id" in payload and "employee_id" in payload:
        entry = db.get(RosterEntry, payload["entry_id"])
        if entry:
            candidates = find_eligible_backups(
                db,
                entry.date,
                entry.brand_id,
                entry.process_id,
                exclude_employee_id=entry.employee_id,
                roster_id=req.roster_id,
            )
            if not any(candidate["employee_id"] == payload["employee_id"] for candidate in candidates):
                raise HTTPException(409, "Requested replacement is no longer eligible")
            _save_version(db, req.roster_id, user)
            changed_employee_ids.update({entry.employee_id, payload["employee_id"]})
            assignment_changes.append({
                "date": entry.date.isoformat(),
                "brand_id": entry.brand_id,
                "process_id": entry.process_id,
                "previous_employee_id": entry.employee_id,
                "employee_id": payload["employee_id"],
            })
            entry.employee_id = payload["employee_id"]
    elif req.change_type == "alternative_select":
        roster = db.get(Roster, req.roster_id)
        if not roster or roster.status != RosterStatus.published:
            raise HTTPException(409, "Alternative changes can only be approved on a published roster")
        _save_version(db, roster.id, user)
        before_entries = list(db.scalars(
            select(RosterEntry).where(RosterEntry.roster_id == roster.id)
        ))
        before_by_slot: dict[tuple[str, int, int], set[int]] = {}
        for entry in before_entries:
            before_by_slot.setdefault(
                (entry.date.isoformat(), entry.brand_id, entry.process_id), set()
            ).add(entry.employee_id)
        db.query(RosterEntry).filter(RosterEntry.roster_id == roster.id).delete(
            synchronize_session=False
        )
        entries = [
            {**entry, "date": date.fromisoformat(entry["date"])}
            for entry in payload.get("entries", [])
        ]
        after_by_slot: dict[tuple[str, int, int], set[int]] = {}
        for entry in entries:
            after_by_slot.setdefault(
                (entry["date"].isoformat(), entry["brand_id"], entry["process_id"]), set()
            ).add(entry["employee_id"])
        for slot in set(before_by_slot) | set(after_by_slot):
            previous = before_by_slot.get(slot, set())
            updated = after_by_slot.get(slot, set())
            if previous != updated:
                changed_employee_ids.update(previous | updated)
                assignment_changes.append({
                    "date": slot[0],
                    "brand_id": slot[1],
                    "process_id": slot[2],
                    "previous_employee_ids": sorted(previous),
                    "employee_ids": sorted(updated),
                })
        db.add_all(RosterEntry(roster_id=roster.id, **entry) for entry in entries)
        result = validate_roster(db, roster.id, commit=False)
        if any(conflict.severity.lower() == "critical" for conflict in result["conflicts"]):
            db.rollback()
            raise HTTPException(409, "Proposed alternative failed mandatory validation")
        _save_version(db, roster.id, user)
        alternative = db.get(RosterAlternative, payload.get("alternative_id"))
        if alternative:
            alternative.status = "selected"
    elif req.change_type == "affected_regeneration":
        changes = payload.get("proposed_changes", [])
        reserved: set[tuple[str, int]] = set()
        validated_changes = []
        for change in changes:
            entry = db.get(RosterEntry, change.get("entry_id"))
            if (
                not entry
                or entry.roster_id != req.roster_id
                or entry.employee_id != change.get("previous_employee_id")
            ):
                raise HTTPException(409, "An affected roster entry changed after the proposal was created")
            candidates = find_eligible_backups(
                db,
                entry.date,
                entry.brand_id,
                entry.process_id,
                exclude_employee_id=entry.employee_id,
                roster_id=req.roster_id,
            )
            candidate_id = change.get("employee_id")
            if not any(candidate["employee_id"] == candidate_id for candidate in candidates):
                raise HTTPException(409, "A proposed replacement is no longer eligible")
            reservation = (entry.date.isoformat(), candidate_id)
            if reservation in reserved:
                raise HTTPException(409, "A proposed replacement is duplicated on the same date")
            reserved.add(reservation)
            validated_changes.append((entry, candidate_id))
        _save_version(db, req.roster_id, user)
        for entry, candidate_id in validated_changes:
            changed_employee_ids.update({entry.employee_id, candidate_id})
            assignment_changes.append({
                "date": entry.date.isoformat(),
                "brand_id": entry.brand_id,
                "process_id": entry.process_id,
                "previous_employee_id": entry.employee_id,
                "employee_id": candidate_id,
            })
            entry.employee_id = candidate_id
        result = validate_roster(db, req.roster_id, commit=False)
        if any(conflict.severity.lower() == "critical" for conflict in result["conflicts"]):
            db.rollback()
            raise HTTPException(409, "Proposed regeneration failed mandatory validation")
        _save_version(db, req.roster_id, user)
    req.status = "approved"
    req.reviewed_by = user.id
    req.reviewed_at = datetime.now(timezone.utc)
    if changed_employee_ids:
        notify_assignment_changes(
            db,
            req.roster_id,
            changed_employee_ids,
            "roster_assignment_changed",
            str(req.id),
            assignment_changes,
        )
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


@router.get("/backup-recommendations")
def backup_recommendations(
    employee_id: int,
    process_id: int,
    work_date: date = Query(..., alias="date"),
    roster_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    process = db.get(Process, process_id)
    if not process:
        raise HTTPException(404, "Process not found")
    if roster_id is not None and not db.get(Roster, roster_id):
        raise HTTPException(404, "Roster not found")
    candidates = find_eligible_backups(
        db,
        work_date,
        process.brand_id,
        process_id,
        exclude_employee_id=employee_id,
        roster_id=roster_id,
    )
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead:
            return []
        candidates = [candidate for candidate in candidates if candidate["pod_id"] == lead.pod_id]
    return candidates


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
    return _scope_roster_detail(db, _build_detail(db, roster), user)


@router.get("/{roster_id}/entries", response_model=list[RosterEntryOut])
def roster_entries(
    roster_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not db.get(Roster, roster_id):
        raise HTTPException(404, "Roster not found")
    query = select(RosterEntry).where(RosterEntry.roster_id == roster_id)
    if user.role.value == "employee":
        own = get_user_employee(db, user)
        query = query.where(RosterEntry.employee_id == (own.id if own else -1))
    elif user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead:
            return []
        query = query.join(Employee, Employee.id == RosterEntry.employee_id).where(
            Employee.pod_id == lead.pod_id
        )
    emps, brands, procs, pods = _lookups(db)
    return [
        _enrich_entry(entry, emps, brands, procs, pods)
        for entry in db.scalars(query.order_by(RosterEntry.date))
    ]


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
    if roster.approval_status != "approved":
        raise HTTPException(409, "Roster must complete pod and manager approval before publishing")
    validate_roster(db, roster_id)
    conflicts = list(db.scalars(select(RosterConflict).where(
        RosterConflict.roster_id == roster_id,
        RosterConflict.resolution_status == "unresolved",
        func.lower(RosterConflict.severity) == "critical",
    )))
    if conflicts:
        raise HTTPException(409, f"Resolve {len(conflicts)} critical conflict(s) before publishing")
    roster.status = RosterStatus.published
    roster.approval_status = "published"
    roster.published_at = datetime.now(timezone.utc)
    _save_version(db, roster_id, user)
    notify_roster_published(db, roster_id)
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
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    if not db.get(Roster, roster_id):
        raise HTTPException(404, "Roster not found")
    candidates = find_eligible_backups(
        db, work_date, brand_id, process_id, exclude_employee_id, roster_id
    )
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead:
            return []
        candidates = [candidate for candidate in candidates if candidate["pod_id"] == lead.pod_id]
    return candidates


@router.get("/{roster_id}/versions", response_model=list[RosterVersionOut])
def roster_versions(
    roster_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "operations_manager")),
):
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
    roster = db.get(Roster, roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead or lead.pod_id is None:
            raise HTTPException(403, "The pod lead is not assigned to a pod")
        entry_id = payload.payload.get("entry_id")
        if entry_id is not None:
            entry = db.get(RosterEntry, entry_id)
            employee = db.get(Employee, entry.employee_id) if entry else None
            if (
                not entry
                or entry.roster_id != roster.id
                or not employee
                or employee.pod_id != lead.pod_id
            ):
                raise HTTPException(403, "Pod leads can only request changes for their own pod")
        else:
            pod_has_entries = db.scalar(select(RosterEntry.id).join(
                Employee, Employee.id == RosterEntry.employee_id
            ).where(
                RosterEntry.roster_id == roster.id,
                Employee.pod_id == lead.pod_id,
            ).limit(1))
            if not pod_has_entries:
                raise HTTPException(403, "This roster has no assignments for the pod lead's pod")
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
