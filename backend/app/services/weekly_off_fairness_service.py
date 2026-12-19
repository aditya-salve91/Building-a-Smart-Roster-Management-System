import calendar
from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import (
    Employee,
    EmploymentStatus,
    LeaveRequest,
    LeaveStatus,
    Pod,
    PublicHoliday,
    Roster,
    RosterEntry,
    RosterStatus,
    WeeklyOff,
)


def _off_dates(year: int, month: int, weekdays: set[int]) -> list[date]:
    days_in_month = calendar.monthrange(year, month)[1]
    return [
        date(year, month, day)
        for day in range(1, days_in_month + 1)
        if date(year, month, day).weekday() in weekdays
    ]


def weekly_off_distribution(
    db: Session,
    year: int,
    month: int,
    pod_id: int | None = None,
    exclude_public_holidays: bool = True,
    exclude_approved_leave: bool = True,
) -> list[dict]:
    employee_query = select(Employee).where(
        Employee.employment_status == EmploymentStatus.active
    )
    if pod_id is not None:
        employee_query = employee_query.where(Employee.pod_id == pod_id)
    employees = list(db.scalars(employee_query.order_by(Employee.full_name)))
    if not employees:
        return []

    employee_ids = [employee.id for employee in employees]
    pod_names = {
        pod.id: pod.name
        for pod in db.scalars(select(Pod).where(Pod.id.in_(
            {employee.pod_id for employee in employees if employee.pod_id is not None}
        )))
    }
    configured = list(db.scalars(select(WeeklyOff).where(
        WeeklyOff.employee_id.in_(employee_ids),
        WeeklyOff.year == year,
        WeeklyOff.month == month,
    )))
    weekdays_by_employee: dict[int, set[int]] = defaultdict(set)
    for row in configured:
        weekdays_by_employee[row.employee_id].add(row.weekday)

    historical_weekend_offs: dict[int, int] = defaultdict(int)
    previous_months = []
    current_year, current_month = year, month
    for _ in range(3):
        current_month -= 1
        if current_month == 0:
            current_year -= 1
            current_month = 12
        previous_months.append((current_year, current_month))
    for row in db.scalars(select(WeeklyOff).where(
        WeeklyOff.employee_id.in_(employee_ids),
        WeeklyOff.year.in_({item[0] for item in previous_months}),
    )):
        if (row.year, row.month) not in previous_months:
            continue
        historical_weekend_offs[row.employee_id] += sum(
            1 for off_date in _off_dates(row.year, row.month, {row.weekday})
            if off_date.weekday() >= 5
        )

    period_start = date(year, month, 1)
    period_end = date(year, month, calendar.monthrange(year, month)[1])
    leaves_by_employee: dict[int, set[date]] = defaultdict(set)
    if exclude_approved_leave:
        for leave in db.scalars(select(LeaveRequest).where(
            LeaveRequest.employee_id.in_(employee_ids),
            LeaveRequest.status == LeaveStatus.approved,
            LeaveRequest.start_date <= period_end,
            LeaveRequest.end_date >= period_start,
        )):
            cursor = max(leave.start_date, period_start)
            final_date = min(leave.end_date, period_end)
            while cursor <= final_date:
                leaves_by_employee[leave.employee_id].add(cursor)
                cursor = date.fromordinal(cursor.toordinal() + 1)

    holidays = set()
    if exclude_public_holidays:
        for holiday in db.scalars(select(PublicHoliday)):
            if holiday.date.year == year and holiday.date.month == month:
                holidays.add(holiday.date)
            elif holiday.recurring and (holiday.date.month, holiday.date.day) in {
                (month, day)
                for day in range(1, calendar.monthrange(year, month)[1] + 1)
            }:
                holidays.add(date(year, holiday.date.month, holiday.date.day))

    roster = db.scalar(select(Roster).where(
        Roster.year == year,
        Roster.month == month,
        Roster.status != RosterStatus.archived,
    ).order_by(Roster.generated_at.desc()))
    workload: dict[int, int] = defaultdict(int)
    if roster:
        for employee_id, work_date in db.execute(
            select(RosterEntry.employee_id, RosterEntry.date).where(
                RosterEntry.roster_id == roster.id,
                RosterEntry.employee_id.in_(employee_ids),
            )
        ):
            workload[employee_id] += 1

    rows = []
    for employee in employees:
        weekdays = weekdays_by_employee[employee.id]
        configured_dates = _off_dates(year, month, weekdays)
        off_dates = [
            off_date for off_date in configured_dates
            if off_date not in holidays and off_date not in leaves_by_employee[employee.id]
        ]
        rows.append({
            "employee_id": employee.id,
            "employee_name": employee.full_name,
            "pod_id": employee.pod_id,
            "pod_name": pod_names.get(employee.pod_id),
            "total_weekly_offs": len(off_dates),
            "configured_weekly_offs": len(configured_dates),
            "holiday_overlap_offs": sum(off_date in holidays for off_date in configured_dates),
            "leave_overlap_offs": sum(
                off_date in leaves_by_employee[employee.id] for off_date in configured_dates
            ),
            "weekend_offs": sum(1 for off_date in off_dates if off_date.weekday() >= 5),
            "historical_weekend_offs": historical_weekend_offs[employee.id],
            "scheduled_workdays": workload[employee.id],
            "configured": bool(weekdays),
            "preferred_weekday_match": sum(
                1 for off_date in off_dates
                if off_date.weekday() == employee.weekly_off_preference
            ),
        })

    pod_groups: dict[int | None, list[dict]] = defaultdict(list)
    for row in rows:
        pod_groups[row["pod_id"]].append(row)
    for row in rows:
        group = pod_groups[row["pod_id"]]
        average_offs = sum(item["total_weekly_offs"] for item in group) / len(group)
        average_weekend_offs = sum(item["weekend_offs"] for item in group) / len(group)
        average_workload = sum(item["scheduled_workdays"] for item in group) / len(group)
        average_history = sum(item["historical_weekend_offs"] for item in group) / len(group)
        score = 100
        score -= 12 * abs(row["total_weekly_offs"] - average_offs)
        score -= 10 * abs(row["weekend_offs"] - average_weekend_offs)
        score -= 4 * abs(row["historical_weekend_offs"] - average_history)
        score -= min(20, abs(row["scheduled_workdays"] - average_workload))
        if row["configured"]:
            score += min(5, row["preferred_weekday_match"] * 2)
        row["fairness_score"] = round(max(0, min(100, score)), 2)
        if not row["configured"]:
            row["distribution_status"] = "not_configured"
        elif abs(row["total_weekly_offs"] - average_offs) <= 1 and abs(
            row["weekend_offs"] - average_weekend_offs
        ) <= 1:
            row["distribution_status"] = "balanced"
        elif row["total_weekly_offs"] > average_offs:
            row["distribution_status"] = "above_average"
        else:
            row["distribution_status"] = "below_average"
    return rows
