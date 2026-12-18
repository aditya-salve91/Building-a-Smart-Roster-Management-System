from collections import defaultdict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import Roster, RosterConflict, RosterEntry


def validate_roster(db: Session, roster_id: int) -> list[RosterConflict]:
    db.query(RosterConflict).filter(RosterConflict.roster_id == roster_id).delete(synchronize_session=False)

    entries = list(db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster_id)))
    per_day_employee: dict[tuple, list[RosterEntry]] = defaultdict(list)
    for entry in entries:
        per_day_employee[(entry.date, entry.employee_id)].append(entry)

    conflicts: list[RosterConflict] = []
    for key, assigned_entries in per_day_employee.items():
        work_date, employee_id = key
        if len(assigned_entries) > 1:
            conflicts.append(RosterConflict(
                roster_id=roster_id,
                date=work_date,
                employee_id=employee_id,
                conflict_type="overlapping_assignment",
                severity="critical",
                required_staffing=1,
                available_staffing=1,
                actual_staffing=len(assigned_entries),
                explanation="Employee is allocated to multiple processes or brands on the same date.",
                suggested_resolution="Split the responsibility or move one assignment to another eligible employee.",
                resolution_status="unresolved",
            ))

    for conflict in conflicts:
        db.add(conflict)
    db.commit()
    return conflicts
