import json

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.core import Employee, Notification, Pod, Role, Roster, RosterEntry, User


def _employee_user_ids(db: Session, employee_ids: set[int]) -> set[int]:
    if not employee_ids:
        return set()
    employees = list(db.scalars(select(Employee).where(Employee.id.in_(employee_ids))))
    pod_ids = {employee.pod_id for employee in employees if employee.pod_id is not None}
    lead_ids = set(db.scalars(
        select(Pod.lead_employee_id).where(
            Pod.id.in_(pod_ids),
            Pod.lead_employee_id.is_not(None),
        )
    ))
    linked_employee_ids = employee_ids | lead_ids
    linked_emails = set(db.scalars(select(Employee.email).where(
        Employee.id.in_(linked_employee_ids)
    )))
    return set(db.scalars(select(User.id).where(
        User.is_active.is_(True),
        or_(
            User.employee_id.in_(linked_employee_ids),
            User.email.in_(linked_emails),
        ),
    )))


def create_notification(
    db: Session,
    user_id: int,
    event_type: str,
    message: str,
    metadata: dict,
    dedupe_key: str,
) -> Notification:
    existing = db.scalar(select(Notification).where(Notification.dedupe_key == dedupe_key))
    if existing:
        return existing
    notification = Notification(
        user_id=user_id,
        event_type=event_type,
        message=message,
        metadata_json=json.dumps(metadata),
        dedupe_key=dedupe_key,
        is_read=False,
    )
    db.add(notification)
    return notification


def notify_roster_published(db: Session, roster_id: int) -> None:
    roster = db.get(Roster, roster_id)
    if not roster:
        return
    employees = list(db.scalars(
        select(Employee).join(RosterEntry, RosterEntry.employee_id == Employee.id)
        .where(RosterEntry.roster_id == roster_id)
        .distinct()
    ))
    employee_user_ids = _employee_user_ids(db, {employee.id for employee in employees})
    user_ids = set(db.scalars(select(User.id).where(
        User.role.in_([Role.admin, Role.operations_manager]),
        User.is_active.is_(True),
    )))
    user_ids.update(employee_user_ids)
    for user_id in user_ids:
        create_notification(
            db,
            user_id,
            "roster_published",
            f"The {roster.year}-{roster.month:02d} roster has been published.",
            {"roster_id": roster_id, "year": roster.year, "month": roster.month},
            f"roster-published:{roster_id}:{user_id}",
        )


def notify_assignment_changes(
    db: Session,
    roster_id: int,
    employee_ids: set[int],
    event_type: str,
    dedupe_suffix: str,
    changes: list[dict] | None = None,
) -> None:
    user_ids = _employee_user_ids(db, employee_ids)
    managers = db.scalars(select(User.id).where(
        User.role.in_([Role.admin, Role.operations_manager]),
        User.is_active.is_(True),
    ))
    user_ids.update(managers)
    change_rows = changes or []
    change_dates = sorted({item["date"] for item in change_rows if item.get("date")})
    date_summary = ", ".join(change_dates[:3])
    if len(change_dates) > 3:
        date_summary += f" and {len(change_dates) - 3} more"
    message = "Roster assignments changed."
    if date_summary:
        message = f"Roster assignments changed for {date_summary}."
    for user_id in user_ids:
        create_notification(
            db,
            user_id,
            event_type,
            message,
            {"roster_id": roster_id, "changes": change_rows},
            f"{event_type}:{roster_id}:{dedupe_suffix}:{user_id}",
        )
