from datetime import date
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.core import (
    Brand, Employee, EmployeeAssignment, EmploymentStatus, LeaveRequest,
    LeaveStatus, Pod, Process, PublicHoliday, Roster, RosterConflict,
    RosterEntry, User, WeeklyOff,
)
from app.schemas import DashboardOut, HolidayOut
from app.services.coverage_validator import compute_coverage_matrix

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardOut)
def stats(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    today = date.today()
    total_employees = db.scalar(select(func.count()).select_from(Employee)) or 0
    active_employees = db.scalar(select(func.count()).select_from(Employee).where(Employee.employment_status == EmploymentStatus.active)) or 0
    total_brands = db.scalar(select(func.count()).select_from(Brand)) or 0
    total_processes = db.scalar(select(func.count()).select_from(Process)) or 0
    total_pods = db.scalar(select(func.count()).select_from(Pod)) or 0
    pod_leads = db.scalar(select(func.count()).select_from(Pod).where(Pod.lead_employee_id.is_not(None))) or 0
    assigned_employees = db.scalar(select(func.count(func.distinct(EmployeeAssignment.employee_id))).where(EmployeeAssignment.is_active == True)) or 0
    working_today = db.scalar(select(func.count(func.distinct(RosterEntry.employee_id))).where(RosterEntry.date == today)) or 0
    on_leave = db.scalar(select(func.count(func.distinct(LeaveRequest.employee_id))).where(
        LeaveRequest.status == LeaveStatus.approved,
        LeaveRequest.start_date <= today,
        LeaveRequest.end_date >= today,
    )) or 0
    on_weekly_off = db.scalar(select(func.count(func.distinct(WeeklyOff.employee_id))).where(
        WeeklyOff.year == today.year,
        WeeklyOff.month == today.month,
        WeeklyOff.weekday == today.weekday(),
    )) or 0
    pending_leaves = db.scalar(select(func.count()).select_from(LeaveRequest).where(LeaveRequest.status == LeaveStatus.pending)) or 0
    upcoming_holidays = list(db.scalars(
        select(PublicHoliday).where(PublicHoliday.date >= today).order_by(PublicHoliday.date).limit(5)
    ))
    if not upcoming_holidays:
        upcoming_holidays = list(db.scalars(select(PublicHoliday).order_by(PublicHoliday.date).limit(5)))

    unresolved = db.scalar(select(func.count()).select_from(RosterConflict).where(func.lower(RosterConflict.resolution_status) == "unresolved")) or 0
    total_conflicts = db.scalar(select(func.count()).select_from(RosterConflict)) or 0
    critical_conflicts = db.scalar(select(func.count()).select_from(RosterConflict).where(
        func.lower(RosterConflict.severity) == "critical",
        func.lower(RosterConflict.resolution_status) == "unresolved",
    )) or 0

    latest_roster = db.scalar(select(Roster).order_by(Roster.generated_at.desc()))
    coverage = 0.0
    completion = 0.0
    if latest_roster:
        matrix = compute_coverage_matrix(db, latest_roster.id)
        req_slots = sum(m["required_staffing"] for m in matrix if m["coverage_status"] != "NOT_REQUIRED")
        sat_slots = sum(min(m["actual_staffing"], m["required_staffing"]) for m in matrix if m["coverage_status"] != "NOT_REQUIRED")
        coverage = round((sat_slots / req_slots * 100) if req_slots else 100.0, 2)
        satisfied_days = len([m for m in matrix if m["coverage_status"] == "SATISFIED"])
        required_days = len([m for m in matrix if m["coverage_status"] != "NOT_REQUIRED"])
        completion = round((satisfied_days / required_days * 100) if required_days else 100.0, 2)

    return DashboardOut(
        total_employees=total_employees,
        active_employees=active_employees,
        total_brands=total_brands,
        total_processes=total_processes,
        total_pods=total_pods,
        total_pod_leads=pod_leads,
        assigned_employees=assigned_employees,
        employees_working_today=working_today,
        employees_on_leave=on_leave,
        employees_on_weekly_off=on_weekly_off,
        monthly_coverage_percentage=coverage,
        monthly_roster_completion=completion,
        unresolved_conflicts=unresolved,
        total_conflicts=total_conflicts,
        critical_conflicts=critical_conflicts,
        pending_leave_requests=pending_leaves,
        upcoming_holidays=[HolidayOut.model_validate(h) for h in upcoming_holidays],
    )


@router.get("/summary", response_model=DashboardOut)
def summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return stats(db, user)


@router.get("/brand-coverage")
def brand_coverage(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    brands = list(db.scalars(select(Brand).order_by(Brand.name)))
    result = []
    for brand in brands:
        conflict_count = db.scalar(select(func.count()).select_from(RosterConflict).where(
            RosterConflict.brand_id == brand.id,
            func.lower(RosterConflict.resolution_status) == "unresolved",
        )) or 0
        process_count = db.scalar(select(func.count()).select_from(Process).where(Process.brand_id == brand.id)) or 0
        assigned_count = db.scalar(select(func.count(func.distinct(EmployeeAssignment.employee_id))).where(
            EmployeeAssignment.brand_id == brand.id,
            EmployeeAssignment.is_active == True,
        )) or 0
        result.append({
            "brand_id": brand.id,
            "brand_name": brand.name,
            "process_count": process_count,
            "assigned_employees": assigned_count,
            "conflict_count": conflict_count,
        })
    return result


@router.get("/pod-distribution")
def pod_distribution(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    pods = list(db.scalars(select(Pod).order_by(Pod.name)))
    return [
        {
            "pod_id": pod.id,
            "pod_name": pod.name,
            "employee_count": db.scalar(select(func.count()).select_from(Employee).where(Employee.pod_id == pod.id)) or 0,
        }
        for pod in pods
    ]


@router.get("/process-stats")
def process_stats(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    processes = list(db.scalars(select(Process).order_by(Process.name)))
    brands = {b.id: b.name for b in db.scalars(select(Brand))}
    return [
        {
            "process_id": process.id,
            "process_name": process.name,
            "brand_id": process.brand_id,
            "brand_name": brands.get(process.brand_id),
            "minimum_staffing": process.minimum_staffing,
            "conflict_count": db.scalar(select(func.count()).select_from(RosterConflict).where(
                RosterConflict.process_id == process.id,
                func.lower(RosterConflict.resolution_status) == "unresolved",
            )) or 0,
        }
        for process in processes
    ]


@router.get("/recent-activities")
def recent_activities(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rosters = list(db.scalars(select(Roster).order_by(Roster.generated_at.desc()).limit(10)))
    return [
        {
            "type": "roster",
            "roster_id": roster.id,
            "status": roster.status.value,
            "month": roster.month,
            "year": roster.year,
            "created_at": roster.generated_at.isoformat(),
        }
        for roster in rosters
    ]
