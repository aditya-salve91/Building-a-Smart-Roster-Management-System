from sqlalchemy.orm import Session

from app.models.core import Brand, Employee, Process, RosterConflict
from app.services.backup_recommendation_service import recommend_backup_employees


def explain_conflict(db: Session, conflict: RosterConflict) -> dict:
    employee = db.get(Employee, conflict.employee_id) if conflict.employee_id else None
    process = db.get(Process, conflict.process_id) if conflict.process_id else None
    brand = db.get(Brand, process.brand_id if process else conflict.brand_id)
    process_name = process.name if process else "the process"
    brand_name = brand.name if brand else "the brand"
    date_text = conflict.date.isoformat()

    if conflict.conflict_type == "insufficient_staffing":
        cause = (
            f"{brand_name} / {process_name} requires {conflict.required_staffing} "
            f"employee(s) on {date_text}, but {conflict.actual_staffing} are scheduled "
            f"and {conflict.available_staffing} eligible assigned employee(s) are available."
        )
        impact = (
            f"Coverage is short by {max(0, conflict.required_staffing - conflict.actual_staffing)} "
            f"staffing slot(s) for {date_text}."
        )
    elif conflict.conflict_type in {"employee_unavailable", "scheduled_during_approved_leave"}:
        cause = (
            f"{employee.full_name if employee else 'The scheduled employee'} cannot work on "
            f"{date_text} because an approved availability or leave rule applies."
        )
        impact = f"The assignment for {process_name} may not be valid on {date_text}."
    elif conflict.conflict_type in {"scheduled_on_weekly_off", "weekly_off_preference"}:
        cause = (
            f"{employee.full_name if employee else 'The scheduled employee'} has a weekly-off "
            f"rule or preference that conflicts with the assignment on {date_text}."
        )
        impact = "Changing the assignment may affect fairness; coverage remains the hard constraint."
    elif conflict.conflict_type == "overlapping_assignment":
        cause = (
            f"{employee.full_name if employee else 'The employee'} has more than one assignment "
            f"on {date_text}."
        )
        impact = "At least one assignment needs a different eligible employee to avoid double-booking."
    elif conflict.conflict_type in {"scheduled_on_comp_off", "scheduled_on_public_holiday"}:
        cause = f"The assignment conflicts with a comp-off or public-holiday rule on {date_text}."
        impact = f"Confirm the operating rule or replace the employee for {process_name}."
    else:
        cause = conflict.explanation
        impact = f"This conflict may affect coverage for {date_text}."

    options = []
    if conflict.brand_id and conflict.process_id:
        candidates = recommend_backup_employees(
            db,
            conflict.date,
            conflict.brand_id,
            conflict.process_id,
            exclude_employee_id=conflict.employee_id,
            roster_id=conflict.roster_id,
        )
        options = [
            {
                "employee_id": candidate["employee_id"],
                "employee_name": candidate["full_name"],
                "reason": candidate["match_reason"],
                "ranking_score": candidate["recommendation_score"],
                "limitations": candidate["limitations"],
            }
            for candidate in candidates[:5]
        ]
    if not options:
        options = [{
            "action": "Review process staffing, assignment eligibility, or approved availability rules.",
            "reason": "No eligible backup was found using current assignments, skills, availability, and workload.",
        }]

    return {
        "conflict_id": conflict.id,
        "conflict_summary": conflict.explanation,
        "cause": cause,
        "impact": impact,
        "eligible_resolution_options": options,
        "explanation_source": "rule_based_fallback",
        "ai_used": False,
    }
