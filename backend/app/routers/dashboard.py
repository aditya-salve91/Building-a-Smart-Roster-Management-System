from datetime import date
from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.core import Brand, Employee, EmploymentStatus, LeaveRequest, LeaveStatus, Pod, Process, RosterConflict, RosterEntry, Roster
from app.schemas import DashboardOut

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardOut)
def stats(db: Session = Depends(get_db)):
    today = date.today()
    total_employees = db.scalar(select(func.count()).select_from(Employee)) or 0
    active_employees = db.scalar(select(func.count()).select_from(Employee).where(Employee.employment_status == EmploymentStatus.active)) or 0
    total_brands = db.scalar(select(func.count()).select_from(Brand)) or 0
    total_processes = db.scalar(select(func.count()).select_from(Process)) or 0
    total_pods = db.scalar(select(func.count()).select_from(Pod)) or 0
    pod_leads = db.scalar(select(func.count()).select_from(Pod).where(Pod.lead_employee_id.is_not(None))) or 0
    working_today = db.scalar(select(func.count(func.distinct(RosterEntry.employee_id))).where(RosterEntry.date == today)) or 0
    on_leave = db.scalar(select(func.count(func.distinct(LeaveRequest.employee_id))).where(
        LeaveRequest.status == LeaveStatus.approved,
        LeaveRequest.start_date <= today,
        LeaveRequest.end_date >= today,
    )) or 0
    unresolved = db.scalar(select(func.count()).select_from(RosterConflict).where(RosterConflict.resolution_status == "unresolved")) or 0
    rosters = list(db.scalars(select(Roster).order_by(Roster.generated_at.desc()).limit(1)))
    coverage = 100.0
    if rosters:
        total_conflicts = db.scalar(select(func.count()).select_from(RosterConflict).where(RosterConflict.roster_id == rosters[0].id)) or 0
        entries = db.scalar(select(func.count()).select_from(RosterEntry).where(RosterEntry.roster_id == rosters[0].id)) or 0
        coverage = round(max(0.0, 100 - (total_conflicts * 100 / max(entries, 1))), 2)
    return DashboardOut(
        total_employees=total_employees,
        active_employees=active_employees,
        total_brands=total_brands,
        total_processes=total_processes,
        total_pods=total_pods,
        total_pod_leads=pod_leads,
        employees_working_today=working_today,
        employees_on_leave=on_leave,
        employees_on_weekly_off=0,
        monthly_coverage_percentage=coverage,
        unresolved_conflicts=unresolved,
    )
