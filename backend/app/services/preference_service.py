from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import EmployeePreference


def approved_preferences_by_employee(
    db: Session,
    start_date: date,
    end_date: date,
) -> dict[int, list[EmployeePreference]]:
    result: dict[int, list[EmployeePreference]] = defaultdict(list)
    preferences = db.scalars(
        select(EmployeePreference).where(
            EmployeePreference.status == "approved",
            EmployeePreference.start_date <= end_date,
            EmployeePreference.end_date >= start_date,
        )
    )
    for preference in preferences:
        result[preference.employee_id].append(preference)
    return result


def is_approved_unavailable(
    preferences: list[EmployeePreference],
    work_date: date,
) -> bool:
    return any(
        preference.preference_type == "unavailable"
        and preference.start_date <= work_date <= preference.end_date
        for preference in preferences
    )


def scheduling_preference_score(
    preferences: list[EmployeePreference],
    work_date: date,
    shift_start: str,
    shift_end: str,
) -> int:
    score = 0
    for preference in preferences:
        if not preference.start_date <= work_date <= preference.end_date:
            continue
        if preference.weekday is not None and preference.weekday != work_date.weekday():
            continue
        if preference.preference_type == "working_day":
            score += preference.priority * 10
        elif preference.preference_type == "weekly_off_day":
            score -= preference.priority * 10
        elif preference.preference_type == "leave_date":
            score -= preference.priority * 8
        elif preference.preference_type == "shift":
            if (
                preference.shift_start == shift_start
                and preference.shift_end == shift_end
            ):
                score += preference.priority * 10
            else:
                score -= preference.priority * 5
    return score
