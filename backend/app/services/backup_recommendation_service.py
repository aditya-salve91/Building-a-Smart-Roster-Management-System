from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import (
    Brand,
    Employee,
    EmployeeAssignment,
    EmploymentStatus,
    Pod,
    Process,
    RosterEntry,
)
from app.services.preference_service import (
    approved_preferences_by_employee,
    scheduling_preference_score,
)
from app.services.roster_generator import employee_availability_reason, process_operates


def recommend_backup_employees(
    db: Session,
    work_date: date,
    brand_id: int,
    process_id: int,
    exclude_employee_id: int | None = None,
    roster_id: int | None = None,
) -> list[dict]:
    brand = db.get(Brand, brand_id)
    process = db.get(Process, process_id)
    if not brand or not process or process.brand_id != brand_id:
        return []

    operates, holiday_prohibited = process_operates(db, brand, process, work_date)
    if not operates:
        return []

    assignments = list(db.scalars(select(EmployeeAssignment).where(
        EmployeeAssignment.brand_id == brand_id,
        EmployeeAssignment.process_id == process_id,
        EmployeeAssignment.is_active.is_(True),
        EmployeeAssignment.start_date <= work_date,
        (EmployeeAssignment.end_date.is_(None)) | (EmployeeAssignment.end_date >= work_date),
    )))
    assigned_ids = {assignment.employee_id for assignment in assignments}
    busy_ids: set[int] = set()
    monthly_workdays: dict[int, set[date]] = defaultdict(set)
    if roster_id is not None:
        for entry in db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster_id)):
            monthly_workdays[entry.employee_id].add(entry.date)
            if entry.date == work_date:
                busy_ids.add(entry.employee_id)

    preferences = approved_preferences_by_employee(db, work_date, work_date)
    pod_names = {pod.id: pod.name for pod in db.scalars(select(Pod))}
    candidates = []
    employees = db.scalars(select(Employee).where(
        Employee.employment_status == EmploymentStatus.active
    ).order_by(Employee.full_name))
    for employee in employees:
        if employee.id == exclude_employee_id or employee.id in busy_ids:
            continue
        is_assigned = employee.id in assigned_ids
        skills = (employee.skills or "").casefold()
        skill_match = bool(
            process.name.casefold() in skills
            or (process.name.casefold() in {"abandoned cart", "abandoned cart conversions"} and "acc" in skills)
        )
        if not is_assigned and not skill_match:
            continue
        available, reason = employee_availability_reason(
            db, employee, work_date, holiday_prohibited=holiday_prohibited
        )
        if not available:
            continue
        workload = len(monthly_workdays[employee.id])
        if workload >= employee.max_working_days:
            continue
        if float(process.required_hours) > float(employee.max_daily_hours):
            continue

        pref_score = scheduling_preference_score(
            preferences.get(employee.id, []), work_date, "09:00", "17:00"
        )
        score = (
            (100 if is_assigned else 0)
            + (50 if skill_match else 0)
            + max(0, 25 - workload * 2)
            + pref_score
        )
        reason_parts = []
        if is_assigned:
            reason_parts.append("Assigned to this brand/process")
        else:
            reason_parts.append("Qualified by process skill")
        reason_parts.append(f"Workload {workload}/{employee.max_working_days} days")
        if pref_score > 0:
            reason_parts.append("Matches approved scheduling preferences")
        candidates.append({
            "employee_id": employee.id,
            "employee_code": employee.employee_code,
            "full_name": employee.full_name,
            "designation": employee.designation,
            "pod_id": employee.pod_id,
            "pod_name": pod_names.get(employee.pod_id),
            "is_assigned_backup": is_assigned,
            "skill_match": skill_match,
            "eligibility_status": "eligible",
            "current_month_days": workload,
            "current_workload": workload,
            "max_working_days": employee.max_working_days,
            "recommendation_score": score,
            "match_reason": "; ".join(reason_parts),
            "limitations": [],
        })

    candidates.sort(key=lambda candidate: (
        -candidate["recommendation_score"],
        candidate["current_workload"],
        candidate["full_name"],
    ))
    return candidates[:25]
