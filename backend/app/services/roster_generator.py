import calendar
from collections import defaultdict
from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import (
    Brand, BrandOperatingRule, CompOff, Employee, EmployeeAssignment,
    LeaveRequest, LeaveStatus, Process, PublicHoliday, Roster,
    RosterEntry, RosterConflict, RosterStatus, WeeklyOff,
)


def _employee_available(db: Session, employee: Employee, work_date: date) -> tuple[bool, str]:
    weekly_off = db.scalar(select(WeeklyOff).where(
        WeeklyOff.employee_id == employee.id,
        WeeklyOff.year == work_date.year,
        WeeklyOff.month == work_date.month,
        WeeklyOff.weekday == work_date.weekday(),
    ))
    if weekly_off:
        return False, "weekly_off"

    leave = db.scalar(select(LeaveRequest).where(
        LeaveRequest.employee_id == employee.id,
        LeaveRequest.status == LeaveStatus.approved,
        LeaveRequest.start_date <= work_date,
        LeaveRequest.end_date >= work_date,
    ))
    if leave:
        return False, "approved_leave"

    holiday = db.scalar(select(PublicHoliday).where(PublicHoliday.date == work_date))
    if holiday:
        return False, "public_holiday"

    return True, ""


def _brand_operates(db: Session, brand: Brand, work_date: date) -> bool:
    rule = db.scalar(select(BrandOperatingRule).where(BrandOperatingRule.brand_id == brand.id))
    if not rule:
        return True
    if rule.operating_mode == "365":
        return True
    if rule.operating_mode == "except_holidays":
        return db.scalar(select(PublicHoliday).where(PublicHoliday.date == work_date)) is None
    if rule.operating_mode == "weekends_holidays_off":
        return work_date.weekday() < 5 and db.scalar(select(PublicHoliday).where(PublicHoliday.date == work_date)) is None
    if rule.operating_mode == "custom":
        return str(work_date.weekday()) in (rule.custom_days or "").split(",")
    return True


def generate_roster(db: Session, year: int, month: int, pod_id: int | None = None, brand_id: int | None = None) -> Roster:
    roster = Roster(year=year, month=month, pod_id=pod_id, brand_id=brand_id, status=RosterStatus.draft)
    db.add(roster)
    db.flush()

    brand_query = select(Brand)
    if brand_id:
        brand_query = brand_query.where(Brand.id == brand_id)
    brands = list(db.scalars(brand_query))
    workload = defaultdict(int)

    for day in range(1, calendar.monthrange(year, month)[1] + 1):
        work_date = date(year, month, day)
        for brand in brands:
            if not _brand_operates(db, brand, work_date):
                continue
            processes = list(db.scalars(select(Process).where(
                Process.brand_id == brand.id,
                Process.status == "active",
            )))
            for process in processes:
                assignments = list(db.scalars(select(EmployeeAssignment).where(
                    EmployeeAssignment.brand_id == brand.id,
                    EmployeeAssignment.process_id == process.id,
                    EmployeeAssignment.is_active == True,
                    EmployeeAssignment.start_date <= work_date,
                    (EmployeeAssignment.end_date.is_(None)) | (EmployeeAssignment.end_date >= work_date),
                ).order_by(EmployeeAssignment.priority, EmployeeAssignment.employee_id)))
                eligible: list[Employee] = []
                seen = set()
                for assignment in assignments:
                    employee = db.get(Employee, assignment.employee_id)
                    if not employee or employee.id in seen or employee.employment_status.value != "active":
                        continue
                    if pod_id and employee.pod_id != pod_id:
                        continue
                    available, reason = _employee_available(db, employee, work_date)
                    if not available:
                        continue
                    if workload[employee.id] >= employee.max_working_days:
                        continue
                    seen.add(employee.id)
                    eligible.append(employee)

                eligible.sort(key=lambda employee: (workload[employee.id], employee.id))
                required = process.minimum_staffing
                chosen = eligible[:required]
                for employee in chosen:
                    db.add(RosterEntry(
                        roster_id=roster.id,
                        date=work_date,
                        employee_id=employee.id,
                        brand_id=brand.id,
                        process_id=process.id,
                        status="scheduled",
                    ))
                    workload[employee.id] += 1

                actual = len(chosen)
                if actual < required:
                    db.add(RosterConflict(
                        roster_id=roster.id,
                        date=work_date,
                        employee_id=None,
                        brand_id=brand.id,
                        process_id=process.id,
                        conflict_type="insufficient_staffing",
                        severity="critical",
                        required_staffing=required,
                        available_staffing=len(eligible),
                        actual_staffing=actual,
                        explanation=f"{brand.name} / {process.name} has {actual} assigned employee(s), below the required {required}.",
                        suggested_resolution="Assign an eligible backup employee or approve a temporary availability exception.",
                        resolution_status="unresolved",
                    ))

    db.commit()
    db.refresh(roster)
    return roster

