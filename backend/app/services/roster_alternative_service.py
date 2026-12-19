import calendar
import json
from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import (
    Employee,
    EmployeeAssignment,
    EmploymentStatus,
    EmployeePreference,
    Roster,
    RosterAlternative,
    RosterEntry,
    RosterStatus,
)
from app.services.coverage_validator import validate_roster
from app.services.roster_generator import generate_roster


STRATEGIES = (
    "maximum_coverage",
    "fair_distribution",
    "employee_preference",
)


def _snapshot_entries(db: Session, roster_id: int) -> list[dict]:
    return [
        {
            "date": entry.date.isoformat(),
            "employee_id": entry.employee_id,
            "brand_id": entry.brand_id,
            "process_id": entry.process_id,
            "shift_start": entry.shift_start,
            "shift_end": entry.shift_end,
            "status": entry.status,
        }
        for entry in db.scalars(select(RosterEntry).where(
            RosterEntry.roster_id == roster_id
        ).order_by(RosterEntry.date, RosterEntry.employee_id))
    ]


def _preference_metrics(
    db: Session,
    year: int,
    month: int,
    entries: list[dict],
    employee_ids: set[int],
) -> tuple[int, int]:
    start = date(year, month, 1)
    end = date(year, month, calendar.monthrange(year, month)[1])
    preferences = list(db.scalars(select(EmployeePreference).where(
        EmployeePreference.employee_id.in_(employee_ids),
        EmployeePreference.status == "approved",
        EmployeePreference.start_date <= end,
        EmployeePreference.end_date >= start,
    )))
    entries_by_employee_date = defaultdict(list)
    for entry in entries:
        entries_by_employee_date[(entry["employee_id"], entry["date"])].append(entry)

    applicable = 0
    satisfied = 0
    for preference in preferences:
        if preference.preference_type not in {"working_day", "weekly_off_day", "shift"}:
            continue
        first = max(start, preference.start_date)
        last = min(end, preference.end_date)
        for day_number in range((last - first).days + 1):
            work_date = date.fromordinal(first.toordinal() + day_number)
            if preference.weekday is not None and work_date.weekday() != preference.weekday:
                continue
            applicable += 1
            scheduled = entries_by_employee_date[(preference.employee_id, work_date.isoformat())]
            if preference.preference_type == "working_day" and scheduled:
                satisfied += 1
            elif preference.preference_type == "weekly_off_day" and not scheduled:
                satisfied += 1
            elif preference.preference_type == "shift" and any(
                entry["shift_start"] == preference.shift_start
                and entry["shift_end"] == preference.shift_end
                for entry in scheduled
            ):
                satisfied += 1
    return applicable, satisfied


def _metrics(db: Session, roster_id: int, year: int, month: int, validation: dict) -> dict:
    snapshot = _snapshot_entries(db, roster_id)
    workdays = defaultdict(set)
    for entry in snapshot:
        workdays[entry["employee_id"]].add(entry["date"])
    roster = db.get(Roster, roster_id)
    employee_query = select(Employee).where(
        Employee.employment_status == EmploymentStatus.active
    )
    if roster and roster.pod_id is not None:
        employee_query = employee_query.where(Employee.pod_id == roster.pod_id)
        if roster.brand_id is not None:
            employee_query = employee_query.join(
                EmployeeAssignment, EmployeeAssignment.employee_id == Employee.id
            ).where(
                EmployeeAssignment.brand_id == roster.brand_id,
                EmployeeAssignment.is_active.is_(True),
            ).distinct()
    else:
        period_start = date(year, month, 1)
        period_end = date(year, month, calendar.monthrange(year, month)[1])
        employee_query = employee_query.join(
            EmployeeAssignment, EmployeeAssignment.employee_id == Employee.id
        ).where(
            EmployeeAssignment.is_active.is_(True),
            EmployeeAssignment.start_date <= period_end,
            (EmployeeAssignment.end_date.is_(None)) | (EmployeeAssignment.end_date >= period_start),
        )
        if roster and roster.brand_id is not None:
            employee_query = employee_query.where(EmployeeAssignment.brand_id == roster.brand_id)
        employee_query = employee_query.distinct()
    employees = list(db.scalars(employee_query))
    day_counts = [len(workdays[employee.id]) for employee in employees]
    imbalance = max(day_counts, default=0) - min(day_counts, default=0)
    preference_total, preference_satisfied = _preference_metrics(
        db, year, month, snapshot, {employee.id for employee in employees}
    )
    preference_satisfaction = (
        round(preference_satisfied / preference_total * 100, 2)
        if preference_total else 100.0
    )
    conflicts = validation["conflicts"]
    hard_violations = sum(conflict.severity.lower() == "critical" for conflict in conflicts)
    soft_violations = sum(
        conflict.conflict_type == "weekly_off_preference" for conflict in conflicts
    ) + max(0, preference_total - preference_satisfied)
    fairness_score = round(max(0, 100 - imbalance * 5), 2)
    return {
        "coverage_percentage": validation["coverage_percentage"],
        "unfilled_slots": validation["required_slots"] - validation["satisfied_slots"],
        "hard_constraint_violations": hard_violations,
        "soft_preference_violations": soft_violations,
        "weekly_off_fairness_score": fairness_score,
        "workload_imbalance": imbalance,
        "employee_preference_satisfaction": preference_satisfaction,
        "total_conflicts": validation["conflict_count"],
        "is_valid": hard_violations == 0,
    }, snapshot


def generate_roster_alternatives(
    db: Session,
    year: int,
    month: int,
    pod_id: int | None,
    brand_id: int | None,
    created_by: int,
) -> tuple[Roster, list[RosterAlternative]]:
    alternatives_data = []
    for strategy in STRATEGIES:
        temporary_roster = generate_roster(
            db,
            year,
            month,
            pod_id,
            brand_id,
            strategy=strategy,
            commit=False,
        )
        validation = validate_roster(db, temporary_roster.id, commit=False)
        metrics, snapshot = _metrics(db, temporary_roster.id, year, month, validation)
        alternatives_data.append((strategy, metrics, snapshot))
        db.rollback()

    roster = db.scalar(select(Roster).where(
        Roster.year == year,
        Roster.month == month,
        Roster.pod_id == pod_id,
        Roster.brand_id == brand_id,
    ).order_by(Roster.generated_at.desc()))
    if not roster:
        roster = Roster(
            year=year,
            month=month,
            pod_id=pod_id,
            brand_id=brand_id,
            status=RosterStatus.draft,
            approval_status="draft",
        )
        db.add(roster)
        db.flush()

    records = [
        RosterAlternative(
            roster_id=roster.id,
            strategy=strategy,
            status="available" if metrics["is_valid"] else "invalid",
            metrics_json=json.dumps(metrics),
            snapshot_json=json.dumps(snapshot),
            created_by=created_by,
        )
        for strategy, metrics, snapshot in alternatives_data
    ]
    db.add_all(records)
    db.commit()
    for record in records:
        db.refresh(record)
    return roster, records
