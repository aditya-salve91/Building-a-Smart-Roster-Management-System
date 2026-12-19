import calendar
from collections import defaultdict
from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import (
    Brand, CompOff, Employee, EmployeeAssignment, EmployeeAvailability, EmployeePreference,
    LeaveRequest, LeaveStatus, Process, Roster, RosterConflict, RosterEntry,
    WeeklyOff,
)
from app.services.roster_generator import (
    employee_availability_reason, is_public_holiday, process_operates,
)
from app.services.backup_recommendation_service import recommend_backup_employees


def find_eligible_backups(
    db: Session,
    work_date: date,
    brand_id: int,
    process_id: int,
    exclude_employee_id: int | None = None,
    roster_id: int | None = None,
) -> list[dict]:
    return recommend_backup_employees(
        db, work_date, brand_id, process_id, exclude_employee_id, roster_id
    )


def compute_coverage_matrix(db: Session, roster_id: int) -> list[dict]:
    roster = db.get(Roster, roster_id)
    if not roster:
        return []
    brand_query = select(Brand).where(Brand.status == "active").order_by(Brand.name)
    if roster.brand_id:
        brand_query = brand_query.where(Brand.id == roster.brand_id)
    brands = list(db.scalars(brand_query))
    entries = list(db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster_id)))
    entry_counts: dict[tuple[date, int, int], int] = defaultdict(int)
    for entry in entries:
        entry_counts[(entry.date, entry.brand_id, entry.process_id)] += 1

    matrix: list[dict] = []
    days_in_month = calendar.monthrange(roster.year, roster.month)[1]
    for brand in brands:
        processes = list(db.scalars(select(Process).where(Process.brand_id == brand.id, Process.status == "active").order_by(Process.name)))
        for process in processes:
            for day in range(1, days_in_month + 1):
                work_date = date(roster.year, roster.month, day)
                operates, _ = process_operates(db, brand, process, work_date)
                actual = entry_counts[(work_date, brand.id, process.id)]
                required = process.minimum_staffing if operates else 0
                if not operates or required == 0:
                    status = "NOT_REQUIRED"
                elif actual >= required:
                    status = "SATISFIED"
                elif actual > 0:
                    status = "PARTIAL"
                else:
                    status = "UNSATISFIED"
                matrix.append({
                    "date": work_date.isoformat(),
                    "brand_id": brand.id,
                    "brand_name": brand.name,
                    "process_id": process.id,
                    "process_name": process.name,
                    "required_staffing": required,
                    "actual_staffing": actual,
                    "coverage_status": status,
                })
    return matrix


def validate_roster(db: Session, roster_id: int, commit: bool = True) -> dict:
    roster = db.get(Roster, roster_id)
    if not roster:
        return {
            "coverage_percentage": 0.0,
            "required_slots": 0,
            "satisfied_slots": 0,
            "conflict_count": 0,
            "conflicts": [],
        }

    previous_statuses = {
        (
            conflict.date,
            conflict.employee_id,
            conflict.brand_id,
            conflict.process_id,
            conflict.conflict_type,
        ): conflict.resolution_status
        for conflict in db.scalars(select(RosterConflict).where(
            RosterConflict.roster_id == roster_id
        ))
    }
    db.query(RosterConflict).filter(
        RosterConflict.roster_id == roster_id
    ).delete(synchronize_session="fetch")

    entries = list(db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster_id)))
    per_day_employee: dict[tuple, list[RosterEntry]] = defaultdict(list)
    per_slot_entries: dict[tuple[date, int, int], list[RosterEntry]] = defaultdict(list)
    for entry in entries:
        per_day_employee[(entry.date, entry.employee_id)].append(entry)
        per_slot_entries[(entry.date, entry.brand_id, entry.process_id)].append(entry)

    conflicts: list[RosterConflict] = []

    # 1. Overlapping / double-booked employee assignments on same date
    for (work_date, employee_id), assigned_entries in per_day_employee.items():
        if len(assigned_entries) > 1:
            emp = db.get(Employee, employee_id)
            emp_name = emp.full_name if emp else f"Employee #{employee_id}"
            conflicts.append(RosterConflict(
                roster_id=roster_id,
                date=work_date,
                employee_id=employee_id,
                brand_id=assigned_entries[0].brand_id,
                process_id=assigned_entries[0].process_id,
                conflict_type="overlapping_assignment",
                severity="critical",
                required_staffing=1,
                available_staffing=1,
                actual_staffing=len(assigned_entries),
                explanation=f"{emp_name} is allocated to {len(assigned_entries)} processes/brands on {work_date}.",
                suggested_resolution="Reassign one shift to an eligible backup employee.",
                resolution_status="unresolved",
            ))

    # 2. Per-entry constraint checks
    for entry in entries:
        employee = db.get(Employee, entry.employee_id)
        if not employee:
            continue
        brand = db.get(Brand, entry.brand_id)
        process = db.get(Process, entry.process_id)
        process_name = process.name if process else f"process #{entry.process_id}"
        operates = True
        holiday_prohibited = False
        if brand and process:
            operates, holiday_prohibited = process_operates(db, brand, process, entry.date)

        if (
            brand
            and process
            and not operates
            and is_public_holiday(db, entry.date) is None
        ):
            conflicts.append(RosterConflict(
                roster_id=roster_id,
                date=entry.date,
                employee_id=employee.id,
                brand_id=entry.brand_id,
                process_id=entry.process_id,
                conflict_type="scheduled_outside_operating_calendar",
                severity="critical",
                required_staffing=0,
                available_staffing=0,
                actual_staffing=1,
                explanation=(
                    f"{employee.full_name} is assigned to {process.name} on "
                    f"{entry.date}, when {brand.name} does not operate this process."
                ),
                suggested_resolution="Remove the shift or restore the applicable operating day.",
                resolution_status="unresolved",
            ))

        if not db.scalar(select(EmployeeAssignment.id).where(
            EmployeeAssignment.employee_id == employee.id,
            EmployeeAssignment.brand_id == entry.brand_id,
            EmployeeAssignment.process_id == entry.process_id,
            EmployeeAssignment.is_active.is_(True),
            EmployeeAssignment.start_date <= entry.date,
            (EmployeeAssignment.end_date.is_(None))
            | (EmployeeAssignment.end_date >= entry.date),
        ).limit(1)):
            conflicts.append(RosterConflict(
                roster_id=roster_id,
                date=entry.date,
                employee_id=employee.id,
                brand_id=entry.brand_id,
                process_id=entry.process_id,
                conflict_type="employee_not_assigned_to_process",
                severity="critical",
                required_staffing=1,
                available_staffing=0,
                actual_staffing=1,
                explanation=(
                    f"{employee.full_name} is scheduled for "
                    f"{process_name} on {entry.date} without an active "
                    "brand/process assignment."
                ),
                suggested_resolution="Assign the employee to this process or replace the shift.",
                resolution_status="unresolved",
            ))

        override = db.scalar(select(EmployeeAvailability).where(
            EmployeeAvailability.employee_id == employee.id,
            EmployeeAvailability.date == entry.date,
        ).order_by(EmployeeAvailability.id.desc()))
        if override and not override.is_available:
            conflicts.append(RosterConflict(
                roster_id=roster_id, date=entry.date, employee_id=employee.id,
                brand_id=entry.brand_id, process_id=entry.process_id,
                conflict_type="employee_unavailable", severity="critical",
                required_staffing=1, available_staffing=0, actual_staffing=1,
                explanation=f"{employee.full_name} is marked unavailable on {entry.date}: {override.reason or 'No reason provided'}.",
                suggested_resolution="Replace this employee with an eligible backup.",
                resolution_status="unresolved",
            ))

        approved_unavailability = db.scalar(select(EmployeePreference.id).where(
            EmployeePreference.employee_id == employee.id,
            EmployeePreference.preference_type == "unavailable",
            EmployeePreference.status == "approved",
            EmployeePreference.start_date <= entry.date,
            EmployeePreference.end_date >= entry.date,
        ))
        if approved_unavailability:
            conflicts.append(RosterConflict(
                roster_id=roster_id, date=entry.date, employee_id=employee.id,
                brand_id=entry.brand_id, process_id=entry.process_id,
                conflict_type="employee_unavailable", severity="critical",
                required_staffing=1, available_staffing=0, actual_staffing=1,
                explanation=f"{employee.full_name} has an approved unavailability preference on {entry.date}.",
                suggested_resolution="Replace this employee with an eligible backup.",
                resolution_status="unresolved",
            ))

        if db.scalar(select(WeeklyOff).where(
            WeeklyOff.employee_id == employee.id,
            WeeklyOff.year == entry.date.year,
            WeeklyOff.month == entry.date.month,
            WeeklyOff.weekday == entry.date.weekday(),
        )):
            conflicts.append(RosterConflict(
                roster_id=roster_id, date=entry.date, employee_id=employee.id,
                brand_id=entry.brand_id, process_id=entry.process_id,
                conflict_type="scheduled_on_weekly_off", severity="critical",
                required_staffing=1, available_staffing=0, actual_staffing=1,
                explanation=f"{employee.full_name} is assigned on a configured weekly off ({entry.date}).",
                suggested_resolution="Replace this employee with an eligible backup.",
                resolution_status="unresolved",
            ))

        configured_off = db.scalar(select(WeeklyOff).where(
            WeeklyOff.employee_id == employee.id,
            WeeklyOff.year == entry.date.year,
            WeeklyOff.month == entry.date.month,
            WeeklyOff.weekday == entry.date.weekday(),
        ))
        if not configured_off and employee.weekly_off_preference == entry.date.weekday():
            conflicts.append(RosterConflict(
                roster_id=roster_id, date=entry.date, employee_id=employee.id,
                brand_id=entry.brand_id, process_id=entry.process_id,
                conflict_type="weekly_off_preference",
                severity="warning",
                required_staffing=1,
                available_staffing=1,
                actual_staffing=1,
                explanation=f"{employee.full_name} is scheduled on their preferred weekly-off weekday.",
                suggested_resolution="Move this shift to an eligible employee if coverage permits.",
                resolution_status="unresolved",
            ))

        if db.scalar(select(LeaveRequest).where(
            LeaveRequest.employee_id == employee.id,
            LeaveRequest.status == LeaveStatus.approved,
            LeaveRequest.start_date <= entry.date,
            LeaveRequest.end_date >= entry.date,
        )):
            conflicts.append(RosterConflict(
                roster_id=roster_id, date=entry.date, employee_id=employee.id,
                brand_id=entry.brand_id, process_id=entry.process_id,
                conflict_type="scheduled_during_approved_leave", severity="critical",
                required_staffing=1, available_staffing=0, actual_staffing=1,
                explanation=f"{employee.full_name} is assigned during approved leave ({entry.date}).",
                suggested_resolution="Replace this employee and revalidate all affected requirements.",
                resolution_status="unresolved",
            ))

        if db.scalar(select(CompOff).where(
            CompOff.employee_id == employee.id,
            CompOff.date == entry.date,
            CompOff.is_used == False,
        )):
            conflicts.append(RosterConflict(
                roster_id=roster_id, date=entry.date, employee_id=employee.id,
                brand_id=entry.brand_id, process_id=entry.process_id,
                conflict_type="scheduled_on_comp_off", severity="warning",
                required_staffing=1, available_staffing=0, actual_staffing=1,
                explanation=f"{employee.full_name} is assigned on a comp-off day ({entry.date}).",
                suggested_resolution="Assign an eligible backup or reschedule the comp-off.",
                resolution_status="unresolved",
            ))

        holiday = is_public_holiday(db, entry.date)
        if holiday:
            conflicts.append(RosterConflict(
                roster_id=roster_id, date=entry.date, employee_id=employee.id,
                brand_id=entry.brand_id, process_id=entry.process_id,
                conflict_type="scheduled_on_public_holiday",
                severity="critical" if holiday_prohibited else "warning",
                required_staffing=1, available_staffing=0 if holiday_prohibited else 1, actual_staffing=1,
                explanation=f"{employee.full_name} is assigned on public holiday '{holiday.name}' ({entry.date}).",
                suggested_resolution="Remove assignment if holiday is off, or confirm 365 holiday coverage.",
                resolution_status="unresolved",
            ))

    # 3. Minimum staffing / coverage gaps across all active operating brand-process-dates
    brand_query = select(Brand).where(Brand.status == "active").order_by(Brand.name)
    if roster.brand_id:
        brand_query = brand_query.where(Brand.id == roster.brand_id)
    brands = list(db.scalars(brand_query))
    required_slots = 0
    satisfied_slots = 0
    days_in_month = calendar.monthrange(roster.year, roster.month)[1]

    for day in range(1, days_in_month + 1):
        work_date = date(roster.year, roster.month, day)
        for brand in brands:
            processes = list(db.scalars(select(Process).where(
                Process.brand_id == brand.id,
                Process.status == "active",
            )))
            for process in processes:
                operates, holiday_prohibited = process_operates(db, brand, process, work_date)
                if not operates or process.minimum_staffing <= 0:
                    continue
                required = process.minimum_staffing
                actual = len(per_slot_entries[(work_date, brand.id, process.id)])
                required_slots += required
                satisfied_slots += min(actual, required)
                if actual < required:
                    # Count eligible available assigned employees
                    assignments = list(db.scalars(select(EmployeeAssignment).where(
                        EmployeeAssignment.brand_id == brand.id,
                        EmployeeAssignment.process_id == process.id,
                        EmployeeAssignment.is_active == True,
                        EmployeeAssignment.start_date <= work_date,
                        (EmployeeAssignment.end_date.is_(None)) | (EmployeeAssignment.end_date >= work_date),
                    )))
                    available_employee_ids: set[int] = set()
                    scheduled_in_slot = {
                        e.employee_id for e in per_slot_entries[(work_date, brand.id, process.id)]
                    }
                    busy_elsewhere = {
                        employee_id
                        for assigned_date, employee_id in per_day_employee
                        if assigned_date == work_date and employee_id not in scheduled_in_slot
                    }
                    for a in assignments:
                        emp = db.get(Employee, a.employee_id)
                        if emp and emp.employment_status.value == "active":
                            if roster.pod_id and emp.pod_id != roster.pod_id:
                                continue
                            if float(process.required_hours) > float(emp.max_daily_hours):
                                continue
                            if a.employee_id in busy_elsewhere:
                                continue
                            employee_workdays = {
                                e.date for e in entries if e.employee_id == a.employee_id
                            }
                            if work_date not in employee_workdays and len(employee_workdays) >= emp.max_working_days:
                                continue
                            ok, _ = employee_availability_reason(db, emp, work_date, holiday_prohibited=holiday_prohibited)
                            if ok:
                                available_employee_ids.add(a.employee_id)
                    available_count = len(available_employee_ids)
                    gap = required - actual
                    conflicts.append(RosterConflict(
                        roster_id=roster_id,
                        date=work_date,
                        employee_id=None,
                        brand_id=brand.id,
                        process_id=process.id,
                        conflict_type="insufficient_staffing",
                        severity="critical",
                        required_staffing=required,
                        available_staffing=available_count,
                        actual_staffing=actual,
                        explanation=f"{brand.name} / {process.name} has {actual}/{required} staff on {work_date} ({gap} short).",
                        suggested_resolution="Assign an eligible backup employee or approve a temporary availability exception.",
                        resolution_status="unresolved",
                    ))

    for conflict in conflicts:
        key = (
            conflict.date,
            conflict.employee_id,
            conflict.brand_id,
            conflict.process_id,
            conflict.conflict_type,
        )
        if key in previous_statuses:
            conflict.resolution_status = previous_statuses[key]
        db.add(conflict)
    if commit:
        db.commit()
    else:
        db.flush()
    coverage_percentage = round((satisfied_slots / required_slots * 100) if required_slots else 100.0, 2)
    return {
        "coverage_percentage": coverage_percentage,
        "required_slots": required_slots,
        "satisfied_slots": satisfied_slots,
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
    }
