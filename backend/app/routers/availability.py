import calendar
from datetime import date
import json
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, get_user_employee, log_audit, require_roles
from app.models.core import (
    ApprovalRequest, CompOff, Employee, EmployeeAvailability, LeaveRequest, LeaveStatus,
    PublicHoliday, Roster, RosterEntry, RosterStatus, User, WeeklyOff,
)
from app.schemas import (
    AvailabilityCreate, AvailabilityOut, CompOffCreate, CompOffOut,
    HolidayCreate, HolidayOut, LeaveCreate, LeaveOut,
    WeeklyOffCreate, WeeklyOffOut,
)
from app.services.coverage_validator import validate_roster
from app.services.weekly_off_fairness_service import weekly_off_distribution
from app.services.change_management_service import build_change_impact

leaves_router = APIRouter(prefix="/leaves", tags=["Leaves"])
holidays_router = APIRouter(prefix="/holidays", tags=["Holidays"])
comp_off_router = APIRouter(prefix="/comp-offs", tags=["Comp-Offs"])
availability_router = APIRouter(prefix="/availability", tags=["Availability"])
weekly_off_router = APIRouter(prefix="/weekly-offs", tags=["Weekly Offs"])


def _revalidate_rosters_for_employee(db: Session, employee_id: int, start_date: date, end_date: date) -> list[int]:
    roster_ids = list(db.scalars(
        select(RosterEntry.roster_id).distinct()
        .join(Roster, Roster.id == RosterEntry.roster_id)
        .where(
            RosterEntry.employee_id == employee_id,
            RosterEntry.date >= start_date,
            RosterEntry.date <= end_date,
            Roster.status != RosterStatus.archived,
        )
    ))
    for rid in roster_ids:
        validate_roster(db, rid)
    return roster_ids


def _propose_affected_regeneration(
    db: Session,
    user: User,
    roster_ids: list[int],
    employee_id: int,
    start_date: date,
    end_date: date,
    trigger: str,
    weekday: int | None = None,
) -> None:
    created = False
    for roster_id in roster_ids:
        impact = build_change_impact(
            db, roster_id, employee_id, start_date, end_date, weekday=weekday
        )
        if not impact["affected_entries"]:
            continue
        impact["trigger"] = trigger
        request = ApprovalRequest(
            roster_id=roster_id,
            requested_by=user.id,
            change_type="affected_regeneration",
            payload_json=json.dumps(impact),
            status="pending",
        )
        db.add(request)
        db.flush()
        log_audit(
            db,
            user,
            "propose_affected_regeneration",
            "roster",
            roster_id,
            f"Approval request {request.id} triggered by {trigger}",
        )
        created = True
    if created:
        db.commit()


def _emp_map(db: Session) -> dict[int, str]:
    return {e.id: e.full_name for e in db.scalars(select(Employee))}


def _ensure_employee_scope(db: Session, user: User, employee: Employee) -> None:
    if user.role.value == "employee" and employee.email != user.email:
        raise HTTPException(403, "Employees can only manage their own availability")
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead or lead.pod_id != employee.pod_id:
            raise HTTPException(403, "Pod leads can only manage employees in their own pod")


# ── LEAVES ───────────────────────────────────────────────────────────────────

@leaves_router.get("", response_model=list[LeaveOut])
def list_leaves(
    employee_id: int | None = None,
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(LeaveRequest)
    if user.role.value == "employee":
        emp = get_user_employee(db, user)
        if not emp:
            return []
        query = query.where(LeaveRequest.employee_id == emp.id)
    elif user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead or lead.pod_id is None:
            return []
        query = query.join(Employee, Employee.id == LeaveRequest.employee_id).where(
            Employee.pod_id == lead.pod_id
        )
        if employee_id:
            query = query.where(LeaveRequest.employee_id == employee_id)
    elif employee_id:
        query = query.where(LeaveRequest.employee_id == employee_id)
    if status_filter:
        query = query.where(LeaveRequest.status == LeaveStatus(status_filter.lower()))
    emap = _emp_map(db)
    rows = list(db.scalars(query.order_by(LeaveRequest.start_date.desc())))
    return [
        LeaveOut(
            id=r.id, employee_id=r.employee_id, leave_type=r.leave_type,
            start_date=r.start_date, end_date=r.end_date, reason=r.reason,
            status=r.status.value, approved_by=r.approved_by,
            employee_name=emap.get(r.employee_id),
        )
        for r in rows
    ]


@leaves_router.post("", response_model=LeaveOut, status_code=status.HTTP_201_CREATED)
def create_leave(
    payload: LeaveCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead", "employee")),
):
    if payload.end_date < payload.start_date:
        raise HTTPException(422, "Leave end date cannot be before start date")
    emp = db.get(Employee, payload.employee_id)
    if not emp:
        raise HTTPException(404, "Employee not found")
    _ensure_employee_scope(db, user, emp)
    leave = LeaveRequest(**payload.model_dump(), status=LeaveStatus.pending)
    db.add(leave)
    db.flush()
    log_audit(db, user, "create_leave", "leave_request", leave.id, f"Leave for emp={emp.id} {payload.start_date}..{payload.end_date}")
    db.commit()
    db.refresh(leave)
    return LeaveOut(
        id=leave.id, employee_id=leave.employee_id, leave_type=leave.leave_type,
        start_date=leave.start_date, end_date=leave.end_date, reason=leave.reason,
        status=leave.status.value, approved_by=leave.approved_by, employee_name=emp.full_name,
    )


@leaves_router.post("/{leave_id}/approve", response_model=LeaveOut)
def approve_leave(
    leave_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    leave = db.get(LeaveRequest, leave_id)
    if not leave:
        raise HTTPException(404, "Leave request not found")
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        employee = db.get(Employee, leave.employee_id)
        if not lead or not employee or lead.pod_id != employee.pod_id:
            raise HTTPException(403, "Pod leads can only approve leave in their own pod")
    if leave.status != LeaveStatus.pending:
        raise HTTPException(409, f"Leave request is already {leave.status.value}")
    leave.status = LeaveStatus.approved
    leave.approved_by = user.id
    log_audit(db, user, "approve_leave", "leave_request", leave.id, f"Approved leave {leave.id}")
    db.commit()
    db.refresh(leave)
    affected_rosters = _revalidate_rosters_for_employee(
        db, leave.employee_id, leave.start_date, leave.end_date
    )
    _propose_affected_regeneration(
        db, user, affected_rosters, leave.employee_id, leave.start_date,
        leave.end_date, "approved_leave",
    )
    emp = db.get(Employee, leave.employee_id)
    return LeaveOut(
        id=leave.id, employee_id=leave.employee_id, leave_type=leave.leave_type,
        start_date=leave.start_date, end_date=leave.end_date, reason=leave.reason,
        status=leave.status.value, approved_by=leave.approved_by,
        employee_name=emp.full_name if emp else None,
    )


@leaves_router.post("/{leave_id}/reject", response_model=LeaveOut)
def reject_leave(
    leave_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    leave = db.get(LeaveRequest, leave_id)
    if not leave:
        raise HTTPException(404, "Leave request not found")
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        employee = db.get(Employee, leave.employee_id)
        if not lead or not employee or lead.pod_id != employee.pod_id:
            raise HTTPException(403, "Pod leads can only reject leave in their own pod")
    leave.status = LeaveStatus.rejected
    leave.approved_by = user.id
    log_audit(db, user, "reject_leave", "leave_request", leave.id, f"Rejected leave {leave.id}")
    db.commit()
    db.refresh(leave)
    _revalidate_rosters_for_employee(db, leave.employee_id, leave.start_date, leave.end_date)
    emp = db.get(Employee, leave.employee_id)
    return LeaveOut(
        id=leave.id, employee_id=leave.employee_id, leave_type=leave.leave_type,
        start_date=leave.start_date, end_date=leave.end_date, reason=leave.reason,
        status=leave.status.value, approved_by=leave.approved_by,
        employee_name=emp.full_name if emp else None,
    )


# ── HOLIDAYS ─────────────────────────────────────────────────────────────────

@holidays_router.get("", response_model=list[HolidayOut])
def holidays(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return list(db.scalars(select(PublicHoliday).order_by(PublicHoliday.date)))


@holidays_router.post("", response_model=HolidayOut, status_code=status.HTTP_201_CREATED)
def create_holiday(
    payload: HolidayCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    holiday = PublicHoliday(**payload.model_dump())
    db.add(holiday)
    db.flush()
    log_audit(db, user, "create_holiday", "holiday", holiday.id, f"Created holiday {holiday.name} ({holiday.date})")
    db.commit()
    db.refresh(holiday)
    return holiday


@holidays_router.put("/{holiday_id}", response_model=HolidayOut)
def update_holiday(
    holiday_id: int,
    payload: HolidayCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    holiday = db.get(PublicHoliday, holiday_id)
    if not holiday:
        raise HTTPException(404, "Holiday not found")
    for k, v in payload.model_dump().items():
        setattr(holiday, k, v)
    log_audit(db, user, "update_holiday", "holiday", holiday.id, f"Updated holiday {holiday.name}")
    db.commit()
    db.refresh(holiday)
    return holiday


@holidays_router.delete("/{holiday_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_holiday(
    holiday_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    holiday = db.get(PublicHoliday, holiday_id)
    if not holiday:
        raise HTTPException(404, "Holiday not found")
    log_audit(db, user, "delete_holiday", "holiday", holiday.id, f"Deleted holiday {holiday.name}")
    db.delete(holiday)
    db.commit()


# ── COMP-OFFS ────────────────────────────────────────────────────────────────

@comp_off_router.get("", response_model=list[CompOffOut])
def comp_offs(
    employee_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(CompOff)
    if user.role.value == "employee":
        emp = get_user_employee(db, user)
        if not emp:
            return []
        query = query.where(CompOff.employee_id == emp.id)
    elif user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead or lead.pod_id is None:
            return []
        query = query.join(Employee, Employee.id == CompOff.employee_id).where(
            Employee.pod_id == lead.pod_id
        )
        if employee_id:
            query = query.where(CompOff.employee_id == employee_id)
    elif employee_id:
        query = query.where(CompOff.employee_id == employee_id)
    emap = _emp_map(db)
    return [
        CompOffOut(
            id=c.id, employee_id=c.employee_id, date=c.date, expires_at=c.expires_at,
            reason=c.reason, is_used=c.is_used, employee_name=emap.get(c.employee_id),
        )
        for c in db.scalars(query.order_by(CompOff.date.desc()))
    ]


@comp_off_router.post("", response_model=CompOffOut, status_code=status.HTTP_201_CREATED)
def create_comp_off(
    payload: CompOffCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead", "employee")),
):
    emp = db.get(Employee, payload.employee_id)
    if not emp:
        raise HTTPException(404, "Employee not found")
    _ensure_employee_scope(db, user, emp)
    comp = CompOff(**payload.model_dump())
    db.add(comp)
    db.flush()
    log_audit(db, user, "create_comp_off", "comp_off", comp.id, f"Comp-off for emp={emp.id} on {payload.date}")
    db.commit()
    db.refresh(comp)
    roster_ids = _revalidate_rosters_for_employee(
        db, comp.employee_id, comp.date, comp.date
    )
    _propose_affected_regeneration(
        db, user, roster_ids, comp.employee_id, comp.date, comp.date, "comp_off",
    )
    return CompOffOut(
        id=comp.id, employee_id=comp.employee_id, date=comp.date, expires_at=comp.expires_at,
        reason=comp.reason, is_used=comp.is_used, employee_name=emp.full_name,
    )


@comp_off_router.post("/{comp_off_id}/toggle-used", response_model=CompOffOut)
def toggle_comp_off(
    comp_off_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    comp = db.get(CompOff, comp_off_id)
    if not comp:
        raise HTTPException(404, "Comp-off not found")
    employee = db.get(Employee, comp.employee_id)
    if not employee:
        raise HTTPException(404, "Comp-off employee not found")
    _ensure_employee_scope(db, user, employee)
    comp.is_used = not comp.is_used
    log_audit(db, user, "toggle_comp_off", "comp_off", comp.id, f"is_used={comp.is_used}")
    db.commit()
    db.refresh(comp)
    roster_ids = _revalidate_rosters_for_employee(
        db, comp.employee_id, comp.date, comp.date
    )
    if not comp.is_used:
        _propose_affected_regeneration(
            db, user, roster_ids, comp.employee_id, comp.date, comp.date, "comp_off",
        )
    emp = db.get(Employee, comp.employee_id)
    return CompOffOut(
        id=comp.id, employee_id=comp.employee_id, date=comp.date, expires_at=comp.expires_at,
        reason=comp.reason, is_used=comp.is_used, employee_name=emp.full_name if emp else None,
    )


@comp_off_router.delete("/{comp_off_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comp_off(
    comp_off_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    comp = db.get(CompOff, comp_off_id)
    if not comp:
        raise HTTPException(404, "Comp-off not found")
    emp_id, cdate = comp.employee_id, comp.date
    log_audit(db, user, "delete_comp_off", "comp_off", comp.id)
    db.delete(comp)
    db.commit()
    _revalidate_rosters_for_employee(db, emp_id, cdate, cdate)


# ── AVAILABILITY OVERRIDES ───────────────────────────────────────────────────

@availability_router.get("", response_model=list[AvailabilityOut])
def list_availability(
    employee_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(EmployeeAvailability)
    if user.role.value == "employee":
        emp = get_user_employee(db, user)
        if not emp:
            return []
        query = query.where(EmployeeAvailability.employee_id == emp.id)
    elif user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead or lead.pod_id is None:
            return []
        query = query.join(Employee, Employee.id == EmployeeAvailability.employee_id).where(
            Employee.pod_id == lead.pod_id
        )
        if employee_id:
            query = query.where(EmployeeAvailability.employee_id == employee_id)
    elif employee_id:
        query = query.where(EmployeeAvailability.employee_id == employee_id)
    emap = _emp_map(db)
    return [
        AvailabilityOut(
            id=a.id, employee_id=a.employee_id, date=a.date,
            is_available=a.is_available, reason=a.reason,
            employee_name=emap.get(a.employee_id),
        )
        for a in db.scalars(query.order_by(EmployeeAvailability.date.desc()))
    ]


@availability_router.post("", response_model=AvailabilityOut, status_code=status.HTTP_201_CREATED)
def upsert_availability(
    payload: AvailabilityCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    emp = db.get(Employee, payload.employee_id)
    if not emp:
        raise HTTPException(404, "Employee not found")
    _ensure_employee_scope(db, user, emp)
    existing = db.scalar(select(EmployeeAvailability).where(
        EmployeeAvailability.employee_id == payload.employee_id,
        EmployeeAvailability.date == payload.date,
    ))
    if existing:
        existing.is_available = payload.is_available
        existing.reason = payload.reason
        record = existing
    else:
        record = EmployeeAvailability(**payload.model_dump())
        db.add(record)
    db.flush()
    log_audit(db, user, "set_availability", "availability", record.id, f"emp={emp.id} date={payload.date} available={payload.is_available}")
    db.commit()
    db.refresh(record)
    roster_ids = _revalidate_rosters_for_employee(
        db, record.employee_id, record.date, record.date
    )
    if not record.is_available:
        _propose_affected_regeneration(
            db, user, roster_ids, record.employee_id, record.date, record.date,
            "availability",
        )
    return AvailabilityOut(
        id=record.id, employee_id=record.employee_id, date=record.date,
        is_available=record.is_available, reason=record.reason, employee_name=emp.full_name,
    )


@availability_router.delete("/{availability_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_availability(
    availability_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    record = db.get(EmployeeAvailability, availability_id)
    if not record:
        raise HTTPException(404, "Availability record not found")
    employee = db.get(Employee, record.employee_id)
    if not employee:
        raise HTTPException(404, "Availability employee not found")
    _ensure_employee_scope(db, user, employee)
    emp_id, rdate = record.employee_id, record.date
    db.delete(record)
    db.commit()
    _revalidate_rosters_for_employee(db, emp_id, rdate, rdate)


# ── WEEKLY OFFS ──────────────────────────────────────────────────────────────

@weekly_off_router.get("/fairness")
@weekly_off_router.get("/distribution")
def weekly_off_fairness(
    year: int = Query(..., ge=2024, le=2100),
    month: int = Query(..., ge=1, le=12),
    pod_id: int | None = None,
    exclude_public_holidays: bool = True,
    exclude_approved_leave: bool = True,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead or not lead.pod_id or (pod_id is not None and pod_id != lead.pod_id):
            raise HTTPException(403, "Pod leads can only view their own pod")
        pod_id = lead.pod_id
    return weekly_off_distribution(
        db, year, month, pod_id, exclude_public_holidays, exclude_approved_leave
    )


@weekly_off_router.get("/fairness-report")
def weekly_off_fairness_report(
    year: int = Query(..., ge=2024, le=2100),
    month: int = Query(..., ge=1, le=12),
    pod_id: int | None = None,
    exclude_public_holidays: bool = True,
    exclude_approved_leave: bool = True,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    if user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead or not lead.pod_id or (pod_id is not None and pod_id != lead.pod_id):
            raise HTTPException(403, "Pod leads can only view their own pod")
        pod_id = lead.pod_id
    rows = weekly_off_distribution(
        db, year, month, pod_id, exclude_public_holidays, exclude_approved_leave
    )
    if not rows:
        return {
            "year": year,
            "month": month,
            "employee_count": 0,
            "average_weekly_offs": 0,
            "average_weekend_offs": 0,
            "balanced_count": 0,
            "items": [],
        }
    return {
        "year": year,
        "month": month,
        "employee_count": len(rows),
        "average_weekly_offs": round(sum(row["total_weekly_offs"] for row in rows) / len(rows), 2),
        "average_weekend_offs": round(sum(row["weekend_offs"] for row in rows) / len(rows), 2),
        "balanced_count": sum(row["distribution_status"] == "balanced" for row in rows),
        "items": rows,
    }


@weekly_off_router.get("", response_model=list[WeeklyOffOut])
def list_weekly_offs(
    employee_id: int | None = None,
    year: int | None = None,
    month: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(WeeklyOff)
    if user.role.value == "employee":
        emp = get_user_employee(db, user)
        if not emp:
            return []
        query = query.where(WeeklyOff.employee_id == emp.id)
    elif user.role.value == "pod_lead":
        lead = get_user_employee(db, user)
        if not lead or lead.pod_id is None:
            return []
        query = query.join(Employee, Employee.id == WeeklyOff.employee_id).where(
            Employee.pod_id == lead.pod_id
        )
        if employee_id:
            query = query.where(WeeklyOff.employee_id == employee_id)
    elif employee_id:
        query = query.where(WeeklyOff.employee_id == employee_id)
    if year:
        query = query.where(WeeklyOff.year == year)
    if month:
        query = query.where(WeeklyOff.month == month)
    emap = _emp_map(db)
    return [
        WeeklyOffOut(
            id=w.id, employee_id=w.employee_id, year=w.year, month=w.month,
            weekday=w.weekday, employee_name=emap.get(w.employee_id),
        )
        for w in db.scalars(query.order_by(WeeklyOff.year.desc(), WeeklyOff.month.desc(), WeeklyOff.weekday))
    ]


@weekly_off_router.post("", response_model=WeeklyOffOut, status_code=status.HTTP_201_CREATED)
def create_weekly_off(
    payload: WeeklyOffCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    emp = db.get(Employee, payload.employee_id)
    if not emp:
        raise HTTPException(404, "Employee not found")
    _ensure_employee_scope(db, user, emp)
    existing = db.scalar(select(WeeklyOff).where(
        WeeklyOff.employee_id == payload.employee_id,
        WeeklyOff.year == payload.year,
        WeeklyOff.month == payload.month,
        WeeklyOff.weekday == payload.weekday,
    ))
    if existing:
        raise HTTPException(409, "Weekly off already configured for this employee/month/weekday")
    wo = WeeklyOff(**payload.model_dump())
    db.add(wo)
    db.flush()
    log_audit(db, user, "create_weekly_off", "weekly_off", wo.id, f"emp={emp.id} {payload.year}-{payload.month} weekday={payload.weekday}")
    db.commit()
    db.refresh(wo)
    period_start = date(wo.year, wo.month, 1)
    period_end = date(wo.year, wo.month, calendar.monthrange(wo.year, wo.month)[1])
    roster_ids = _revalidate_rosters_for_employee(
        db, wo.employee_id, period_start, period_end
    )
    _propose_affected_regeneration(
        db, user, roster_ids, wo.employee_id, period_start, period_end,
        "weekly_off", weekday=wo.weekday,
    )
    return WeeklyOffOut(
        id=wo.id, employee_id=wo.employee_id, year=wo.year, month=wo.month,
        weekday=wo.weekday, employee_name=emp.full_name,
    )


@weekly_off_router.delete("/{weekly_off_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_weekly_off(
    weekly_off_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    wo = db.get(WeeklyOff, weekly_off_id)
    if not wo:
        raise HTTPException(404, "Weekly off not found")
    employee = db.get(Employee, wo.employee_id)
    if not employee:
        raise HTTPException(404, "Weekly-off employee not found")
    _ensure_employee_scope(db, user, employee)
    employee_id = wo.employee_id
    period_start = date(wo.year, wo.month, 1)
    period_end = date(wo.year, wo.month, calendar.monthrange(wo.year, wo.month)[1])
    db.delete(wo)
    db.commit()
    _revalidate_rosters_for_employee(db, employee_id, period_start, period_end)
