from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import Process, RosterEntry
from app.services.backup_recommendation_service import recommend_backup_employees


def build_change_impact(
    db: Session,
    roster_id: int,
    employee_id: int,
    start_date: date,
    end_date: date,
    weekday: int | None = None,
) -> dict:
    if end_date < start_date:
        raise ValueError("end_date cannot be before start_date")

    affected = list(db.scalars(select(RosterEntry).where(
        RosterEntry.roster_id == roster_id,
        RosterEntry.employee_id == employee_id,
        RosterEntry.date >= start_date,
        RosterEntry.date <= end_date,
    ).order_by(RosterEntry.date, RosterEntry.id)))
    if weekday is not None:
        affected = [entry for entry in affected if entry.date.weekday() == weekday]
    slot_counts: dict[tuple[date, int, int], int] = defaultdict(int)
    for entry in db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster_id)):
        slot_counts[(entry.date, entry.brand_id, entry.process_id)] += 1

    reserved_by_date: dict[date, set[int]] = defaultdict(set)
    changes = []
    unresolved = []
    for entry in affected:
        candidates = recommend_backup_employees(
            db,
            entry.date,
            entry.brand_id,
            entry.process_id,
            exclude_employee_id=employee_id,
            roster_id=roster_id,
        )
        candidate = next(
            (
                item for item in candidates
                if item["employee_id"] not in reserved_by_date[entry.date]
            ),
            None,
        )
        coverage_before = slot_counts[(entry.date, entry.brand_id, entry.process_id)]
        process = db.get(Process, entry.process_id)
        required_staffing = process.minimum_staffing if process else 1
        if candidate is None:
            unresolved.append({
                "entry_id": entry.id,
                "date": entry.date.isoformat(),
                "brand_id": entry.brand_id,
                "process_id": entry.process_id,
                "required_staffing": required_staffing,
                "coverage_before": coverage_before,
                "coverage_after": max(0, coverage_before - 1),
                "reason": "No eligible backup is available for this date and process.",
            })
            continue
        reserved_by_date[entry.date].add(candidate["employee_id"])
        changes.append({
            "entry_id": entry.id,
            "date": entry.date.isoformat(),
            "brand_id": entry.brand_id,
            "process_id": entry.process_id,
            "previous_employee_id": employee_id,
            "employee_id": candidate["employee_id"],
            "candidate_name": candidate["full_name"],
            "recommendation_reason": candidate["match_reason"],
            "coverage_before": coverage_before,
            "coverage_after": coverage_before,
        })

    return {
        "roster_id": roster_id,
        "affected_employee_id": employee_id,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "affected_entries": len(affected),
        "proposed_changes": changes,
        "unresolved_conflicts": unresolved,
    }
