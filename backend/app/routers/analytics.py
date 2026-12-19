import calendar
from collections import Counter, defaultdict
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.core import (
    Brand,
    BrandOperatingRule,
    CompOff,
    Employee,
    EmployeeAssignment,
    EmployeeAvailability,
    EmploymentStatus,
    LeaveRequest,
    LeaveStatus,
    Pod,
    Process,
    ProcessOperatingRule,
    PublicHoliday,
    Roster,
    RosterConflict,
    RosterEntry,
    User,
    WeeklyOff,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def _process_operates(
    process: Process,
    brand_rules: dict[int, BrandOperatingRule],
    process_rules: dict[int, ProcessOperatingRule],
    holiday_dates: set[date],
    recurring_holidays: set[tuple[int, int]],
    work_date: date,
) -> bool:
    rule = process_rules.get(process.id)
    brand_rule = brand_rules.get(process.brand_id)
    mode = rule.operating_mode if rule else (brand_rule.operating_mode if brand_rule else "365")
    custom_days = rule.custom_days if rule else (brand_rule.custom_days if brand_rule else None)
    if mode not in {"365", "except_holidays", "weekends_holidays_off", "custom"}:
        mode = brand_rule.operating_mode if brand_rule else "365"
        custom_days = brand_rule.custom_days if brand_rule else None
    is_holiday = work_date in holiday_dates or (work_date.month, work_date.day) in recurring_holidays

    if mode == "365":
        return True
    if mode == "except_holidays":
        return not is_holiday
    if mode == "weekends_holidays_off":
        return work_date.weekday() < 5 and not is_holiday
    if mode == "custom":
        return str(work_date.weekday()) in {
            day.strip() for day in (custom_days or "").split(",") if day.strip()
        }
    return True


@router.get("/dashboard")
def analytics_dashboard(
    year: int = Query(default_factory=lambda: date.today().year, ge=2000, le=2100),
    month: int = Query(default_factory=lambda: date.today().month, ge=1, le=12),
    pod_id: int | None = None,
    brand_id: int | None = None,
    process_id: int | None = None,
    employee_id: int | None = None,
    conflict_type: str | None = None,
    resolution_status: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    month_start = date(year, month, 1)
    month_end = date(year, month, calendar.monthrange(year, month)[1])
    year_start = date(year, 1, 1)
    year_end = date(year, 12, 31)

    employee_query = select(Employee).order_by(Employee.full_name)
    if pod_id is not None:
        employee_query = employee_query.where(Employee.pod_id == pod_id)
    if employee_id is not None:
        employee_query = employee_query.where(Employee.id == employee_id)

    if brand_id is not None or process_id is not None:
        assigned_employee_ids = select(EmployeeAssignment.employee_id).where(
            EmployeeAssignment.is_active.is_(True),
            EmployeeAssignment.start_date <= month_end,
            or_(EmployeeAssignment.end_date.is_(None), EmployeeAssignment.end_date >= month_start),
        )
        if brand_id is not None:
            assigned_employee_ids = assigned_employee_ids.where(EmployeeAssignment.brand_id == brand_id)
        if process_id is not None:
            assigned_employee_ids = assigned_employee_ids.where(EmployeeAssignment.process_id == process_id)
        employee_query = employee_query.where(Employee.id.in_(assigned_employee_ids))

    employees = list(db.scalars(employee_query))
    employee_ids = {employee.id for employee in employees}
    active_employee_ids = {
        employee.id for employee in employees
        if employee.employment_status == EmploymentStatus.active
    }

    pods = list(db.scalars(select(Pod).order_by(Pod.name)))
    if pod_id is not None:
        pods = [pod for pod in pods if pod.id == pod_id]
    brands = list(db.scalars(select(Brand).where(Brand.status == "active").order_by(Brand.name)))
    if brand_id is not None:
        brands = [brand for brand in brands if brand.id == brand_id]
    processes = list(db.scalars(select(Process).where(Process.status == "active").order_by(Process.name)))
    if brand_id is not None:
        processes = [process for process in processes if process.brand_id == brand_id]
    if process_id is not None:
        processes = [process for process in processes if process.id == process_id]
        selected_process = next(iter(processes), None)
        if selected_process:
            brands = [brand for brand in brands if brand.id == selected_process.brand_id]
    brand_ids = {brand.id for brand in brands}
    process_ids = {process.id for process in processes}

    assignment_rows = []
    if employee_ids and brand_ids and process_ids:
        assignment_rows = db.execute(
            select(
                EmployeeAssignment.employee_id,
                EmployeeAssignment.brand_id,
                EmployeeAssignment.process_id,
            )
            .join(Employee, Employee.id == EmployeeAssignment.employee_id)
            .join(Brand, Brand.id == EmployeeAssignment.brand_id)
            .join(Process, Process.id == EmployeeAssignment.process_id)
            .where(
                EmployeeAssignment.is_active.is_(True),
                EmployeeAssignment.start_date <= month_end,
                or_(EmployeeAssignment.end_date.is_(None), EmployeeAssignment.end_date >= month_start),
                Employee.employment_status == EmploymentStatus.active,
                Employee.id.in_(employee_ids),
                Brand.status == "active",
                Process.status == "active",
                EmployeeAssignment.brand_id.in_(brand_ids),
                EmployeeAssignment.process_id.in_(process_ids),
            )
            .distinct()
        ).all()

    brands_by_id = {brand.id: brand for brand in brands}
    brand_employees: dict[int, set[int]] = defaultdict(set)
    process_employees: dict[int, set[int]] = defaultdict(set)
    employee_processes: dict[int, set[int]] = defaultdict(set)
    for assigned_employee_id, assigned_brand_id, assigned_process_id in assignment_rows:
        brand_employees[assigned_brand_id].add(assigned_employee_id)
        process_employees[assigned_process_id].add(assigned_employee_id)
        employee_processes[assigned_employee_id].add(assigned_process_id)

    employees_per_pod = Counter(employee.pod_id for employee in employees)
    employee_statuses = Counter(employee.employment_status.value for employee in employees)
    employee_by_pod = [
        {
            "pod_id": pod.id,
            "pod_name": pod.name,
            "lead_name": pod.lead.full_name if pod.lead else None,
            "employee_count": employees_per_pod[pod.id],
        }
        for pod in pods
    ]
    if pod_id is None and employees_per_pod[None]:
        employee_by_pod.append({
            "pod_id": None,
            "pod_name": "Unassigned",
            "lead_name": None,
            "employee_count": employees_per_pod[None],
        })
    employee_status_distribution = [
        {"status": status, "count": count}
        for status, count in sorted(employee_statuses.items())
    ]
    brand_allocation = [
        {
            "brand_id": brand.id,
            "brand_name": brand.name,
            "employee_count": len(brand_employees[brand.id]),
            "staffing_pattern": (
                "unassigned" if not brand_employees[brand.id]
                else "single_employee" if len(brand_employees[brand.id]) == 1
                else "multiple_employees"
            ),
        }
        for brand in brands
    ]
    process_distribution = [
        {
            "process_id": process.id,
            "process_name": process.name,
            "brand_id": process.brand_id,
            "brand_name": brands_by_id[process.brand_id].name,
            "employee_count": len(process_employees[process.id]),
        }
        for process in processes
        if process.brand_id in brands_by_id
    ]

    roster_query = select(Roster).where(Roster.year == year, Roster.month == month)
    if pod_id is not None:
        roster_query = roster_query.where(or_(Roster.pod_id == pod_id, Roster.pod_id.is_(None)))
    if brand_id is not None:
        roster_query = roster_query.where(or_(Roster.brand_id == brand_id, Roster.brand_id.is_(None)))
    candidate_rosters = list(db.scalars(roster_query.order_by(Roster.generated_at.desc())))
    roster = next(
        (
            candidate for candidate in candidate_rosters
            if (pod_id is None or candidate.pod_id == pod_id)
            and (brand_id is None or candidate.brand_id == brand_id)
        ),
        candidate_rosters[0] if candidate_rosters else None,
    )
    coverage_brands = brands
    coverage_processes = processes
    if roster and roster.brand_id is not None and brand_id is None:
        coverage_brands = [brand for brand in brands if brand.id == roster.brand_id]
        coverage_processes = [
            process for process in processes if process.brand_id == roster.brand_id
        ]

    entries = []
    if roster:
        entry_query = (
            select(RosterEntry)
            .where(
                RosterEntry.roster_id == roster.id,
                RosterEntry.date >= month_start,
                RosterEntry.date <= month_end,
            )
            .order_by(RosterEntry.date)
        )
        if brand_id is not None:
            entry_query = entry_query.where(RosterEntry.brand_id == brand_id)
        if process_id is not None:
            entry_query = entry_query.where(RosterEntry.process_id == process_id)
        if employee_ids:
            entry_query = entry_query.where(RosterEntry.employee_id.in_(employee_ids))
        else:
            entry_query = entry_query.where(False)
        if pod_id is not None:
            entry_query = entry_query.join(Employee, Employee.id == RosterEntry.employee_id).where(
                Employee.pod_id == pod_id
            )
        entries = list(db.scalars(entry_query))

    entries_by_slot: dict[tuple[date, int, int], set[int]] = defaultdict(set)
    working_by_date: dict[date, set[int]] = defaultdict(set)
    for entry in entries:
        entries_by_slot[(entry.date, entry.brand_id, entry.process_id)].add(entry.employee_id)
        working_by_date[entry.date].add(entry.employee_id)

    brand_rules = {
        rule.brand_id: rule
        for rule in db.scalars(select(BrandOperatingRule).where(BrandOperatingRule.brand_id.in_(brand_ids)))
    } if brand_ids else {}
    process_rules = {
        rule.process_id: rule
        for rule in db.scalars(select(ProcessOperatingRule).where(ProcessOperatingRule.process_id.in_(process_ids)))
    } if process_ids else {}
    holiday_rows = list(db.scalars(
        select(PublicHoliday).where(
            or_(
                and_(PublicHoliday.date >= month_start, PublicHoliday.date <= month_end),
                PublicHoliday.recurring.is_(True),
            )
        )
    ))
    holiday_dates = {holiday.date for holiday in holiday_rows if month_start <= holiday.date <= month_end}
    recurring_holidays = {
        (holiday.date.month, holiday.date.day)
        for holiday in holiday_rows
        if holiday.recurring
    }

    operating_by_process: dict[int, set[date]] = {}
    for process in processes:
        operating_by_process[process.id] = {
            date(year, month, day)
            for day in range(1, calendar.monthrange(year, month)[1] + 1)
            if _process_operates(
                process, brand_rules, process_rules, holiday_dates, recurring_holidays,
                date(year, month, day),
            )
        }

    required_by_date: Counter[date] = Counter()
    filled_by_date: Counter[date] = Counter()
    required_by_brand: Counter[int] = Counter()
    filled_by_brand: Counter[int] = Counter()
    required_by_process: Counter[int] = Counter()
    filled_by_process: Counter[int] = Counter()
    daily_coverage = []
    weekly_totals: dict[int, dict[str, int]] = defaultdict(
        lambda: {"required_slots": 0, "filled_slots": 0}
    )
    for day in range(1, calendar.monthrange(year, month)[1] + 1):
        work_date = date(year, month, day)
        week = (day - 1) // 7 + 1
        for process in coverage_processes:
            required = max(process.minimum_staffing, 0) if work_date in operating_by_process[process.id] else 0
            actual = len(entries_by_slot[(work_date, process.brand_id, process.id)])
            filled = min(actual, required)
            required_by_date[work_date] += required
            filled_by_date[work_date] += filled
            required_by_brand[process.brand_id] += required
            filled_by_brand[process.brand_id] += filled
            required_by_process[process.id] += required
            filled_by_process[process.id] += filled
            weekly_totals[week]["required_slots"] += required
            weekly_totals[week]["filled_slots"] += filled
        required_slots = required_by_date[work_date]
        filled_slots = filled_by_date[work_date]
        daily_coverage.append({
            "date": work_date.isoformat(),
            "required_slots": required_slots,
            "filled_slots": filled_slots,
            "unfilled_slots": max(required_slots - filled_slots, 0),
            "coverage_percentage": round(filled_slots / required_slots * 100, 2) if required_slots else None,
            "working_employees": len(working_by_date[work_date]),
        })

    total_required_slots = sum(required_by_date.values())
    total_filled_slots = sum(filled_by_date.values())
    coverage_process_ids = {process.id for process in coverage_processes}
    coverage_percentage = (
        round(total_filled_slots / total_required_slots * 100, 2)
        if roster and total_required_slots else None
    )
    weekly_comparison = [
        {
            "week": week,
            "required_slots": totals["required_slots"],
            "filled_slots": totals["filled_slots"],
            "unfilled_slots": max(totals["required_slots"] - totals["filled_slots"], 0),
        }
        for week, totals in sorted(weekly_totals.items())
    ] if roster else []

    roster_active_employee_ids = set(active_employee_ids)
    if roster and pod_id is None and roster.pod_id is not None:
        roster_active_employee_ids = {
            employee.id for employee in employees
            if employee.employment_status == EmploymentStatus.active
            and employee.pod_id == roster.pod_id
        }
    if roster and brand_id is None and roster.brand_id is not None:
        roster_active_employee_ids.intersection_update(brand_employees[roster.brand_id])

    daily_status = []
    if roster:
        approved_leaves = list(db.scalars(
            select(LeaveRequest).where(
                LeaveRequest.status == LeaveStatus.approved,
                LeaveRequest.employee_id.in_(roster_active_employee_ids),
                LeaveRequest.start_date <= month_end,
                LeaveRequest.end_date >= month_start,
            )
        )) if roster_active_employee_ids else []
        leave_dates: dict[int, set[date]] = defaultdict(set)
        for leave in approved_leaves:
            current = max(leave.start_date, month_start)
            last_day = min(leave.end_date, month_end)
            while current <= last_day:
                leave_dates[leave.employee_id].add(current)
                current = date.fromordinal(current.toordinal() + 1)

        weekly_offs = list(db.scalars(
            select(WeeklyOff).where(
                WeeklyOff.employee_id.in_(roster_active_employee_ids),
                WeeklyOff.year == year,
                WeeklyOff.month == month,
            )
        )) if roster_active_employee_ids else []
        weekly_off_weekdays: dict[int, set[int]] = defaultdict(set)
        for weekly_off in weekly_offs:
            weekly_off_weekdays[weekly_off.employee_id].add(weekly_off.weekday)

        comp_offs = list(db.scalars(
            select(CompOff).where(
                CompOff.employee_id.in_(roster_active_employee_ids),
                CompOff.date >= month_start,
                CompOff.date <= month_end,
                CompOff.is_used.is_(False),
            )
        )) if roster_active_employee_ids else []
        comp_off_dates: dict[int, set[date]] = defaultdict(set)
        for comp_off in comp_offs:
            comp_off_dates[comp_off.employee_id].add(comp_off.date)

        availability = list(db.scalars(
            select(EmployeeAvailability).where(
                EmployeeAvailability.employee_id.in_(roster_active_employee_ids),
                EmployeeAvailability.date >= month_start,
                EmployeeAvailability.date <= month_end,
                EmployeeAvailability.is_available.is_(False),
            )
        )) if roster_active_employee_ids else []
        unavailable_dates: dict[int, set[date]] = defaultdict(set)
        for override in availability:
            unavailable_dates[override.employee_id].add(override.date)

        statuses = ("working", "approved_leave", "weekly_off", "comp_off", "public_holiday", "unavailable", "unassigned")
        for day in range(1, calendar.monthrange(year, month)[1] + 1):
            work_date = date(year, month, day)
            counts = Counter()
            scheduled = working_by_date[work_date]
            for current_employee_id in roster_active_employee_ids:
                assigned_process_ids = employee_processes[current_employee_id].intersection(coverage_process_ids)
                if current_employee_id in scheduled:
                    status = "working"
                elif work_date in leave_dates[current_employee_id]:
                    status = "approved_leave"
                elif work_date.weekday() in weekly_off_weekdays[current_employee_id]:
                    status = "weekly_off"
                elif work_date in comp_off_dates[current_employee_id]:
                    status = "comp_off"
                elif (
                    (work_date in holiday_dates or (work_date.month, work_date.day) in recurring_holidays)
                    and assigned_process_ids
                    and not any(
                        work_date in operating_by_process.get(assigned_process_id, set())
                        for assigned_process_id in assigned_process_ids
                    )
                ):
                    status = "public_holiday"
                elif work_date in unavailable_dates[current_employee_id]:
                    status = "unavailable"
                else:
                    status = "unassigned"
                counts[status] += 1
            daily_status.append({
                "date": work_date.isoformat(),
                **{status: counts[status] for status in statuses},
            })

    leave_query = (
        select(LeaveRequest, Employee.pod_id)
        .join(Employee, Employee.id == LeaveRequest.employee_id)
        .where(
            LeaveRequest.status == LeaveStatus.approved,
            LeaveRequest.start_date <= year_end,
            LeaveRequest.end_date >= year_start,
        )
    )
    if employee_ids:
        leave_query = leave_query.where(Employee.id.in_(employee_ids))
    else:
        leave_query = leave_query.where(False)
    leaves = db.execute(leave_query).all()
    leave_monthly_requests = Counter()
    leave_monthly_days = Counter()
    leave_by_type: dict[str, dict[str, int]] = defaultdict(lambda: {"requests": 0, "leave_days": 0})
    leave_by_pod: dict[int | None, dict[str, int]] = defaultdict(lambda: {"requests": 0, "leave_days": 0})
    pod_names = {pod.id: pod.name for pod in pods}
    for leave, leave_pod_id in leaves:
        if year_start <= leave.start_date <= year_end:
            leave_monthly_requests[leave.start_date.month] += 1
        current = max(leave.start_date, year_start)
        last_day = min(leave.end_date, year_end)
        days_in_year = (last_day - current).days + 1
        leave_by_type[leave.leave_type]["requests"] += 1
        leave_by_type[leave.leave_type]["leave_days"] += days_in_year
        leave_by_pod[leave_pod_id]["requests"] += 1
        leave_by_pod[leave_pod_id]["leave_days"] += days_in_year
        while current <= last_day:
            leave_monthly_days[current.month] += 1
            current = date.fromordinal(current.toordinal() + 1)

    conflict_query = (
        select(RosterConflict)
        .join(Roster, Roster.id == RosterConflict.roster_id)
        .where(Roster.year == year, Roster.month == month)
    )
    if roster:
        conflict_query = conflict_query.where(RosterConflict.roster_id == roster.id)
    if brand_id is not None:
        conflict_query = conflict_query.where(RosterConflict.brand_id == brand_id)
    if process_id is not None:
        conflict_query = conflict_query.where(RosterConflict.process_id == process_id)
    if employee_id is not None:
        conflict_query = conflict_query.where(RosterConflict.employee_id == employee_id)
    if pod_id is not None:
        scoped_employee_ids = select(Employee.id).where(Employee.pod_id == pod_id)
        conflict_query = conflict_query.where(
            or_(
                Roster.pod_id == pod_id,
                and_(
                    Roster.pod_id.is_(None),
                    RosterConflict.employee_id.in_(scoped_employee_ids),
                ),
            )
        )
    if conflict_type:
        conflict_query = conflict_query.where(RosterConflict.conflict_type == conflict_type)
    if resolution_status:
        conflict_query = conflict_query.where(RosterConflict.resolution_status == resolution_status)
    conflicts = list(db.scalars(conflict_query))

    conflict_distribution = Counter(conflict.conflict_type for conflict in conflicts)
    conflict_severity = Counter(conflict.severity for conflict in conflicts)
    conflict_by_brand = Counter(
        conflict.brand_id for conflict in conflicts
        if conflict.brand_id is not None
        and conflict.resolution_status.lower() == "unresolved"
        and (brand_id is None or conflict.brand_id == brand_id)
    )

    yearly_conflict_query = (
        select(RosterConflict)
        .join(Roster, Roster.id == RosterConflict.roster_id)
        .where(Roster.year == year)
    )
    if brand_id is not None:
        yearly_conflict_query = yearly_conflict_query.where(RosterConflict.brand_id == brand_id)
    if process_id is not None:
        yearly_conflict_query = yearly_conflict_query.where(RosterConflict.process_id == process_id)
    if employee_id is not None:
        yearly_conflict_query = yearly_conflict_query.where(RosterConflict.employee_id == employee_id)
    if pod_id is not None:
        scoped_employee_ids = select(Employee.id).where(Employee.pod_id == pod_id)
        yearly_conflict_query = yearly_conflict_query.where(
            or_(
                Roster.pod_id == pod_id,
                and_(
                    Roster.pod_id.is_(None),
                    RosterConflict.employee_id.in_(scoped_employee_ids),
                ),
            )
        )
    if conflict_type:
        yearly_conflict_query = yearly_conflict_query.where(RosterConflict.conflict_type == conflict_type)
    if resolution_status:
        yearly_conflict_query = yearly_conflict_query.where(RosterConflict.resolution_status == resolution_status)
    yearly_conflicts = db.execute(
        select(Roster.month, RosterConflict.conflict_type)
        .select_from(RosterConflict)
        .join(Roster, Roster.id == RosterConflict.roster_id)
        .where(yearly_conflict_query.whereclause)
    ).all()
    conflicts_by_month = Counter(month_number for month_number, _ in yearly_conflicts)
    conflict_types = list(db.scalars(
        select(RosterConflict.conflict_type).distinct().order_by(RosterConflict.conflict_type)
    ))
    resolution_statuses = list(db.scalars(
        select(RosterConflict.resolution_status).distinct().order_by(RosterConflict.resolution_status)
    ))

    workload_query = select(
        Employee.id,
        func.count(func.distinct(EmployeeAssignment.brand_id)),
        func.count(func.distinct(EmployeeAssignment.process_id)),
    ).join(EmployeeAssignment, EmployeeAssignment.employee_id == Employee.id).where(
        Employee.id.in_(active_employee_ids),
        EmployeeAssignment.is_active.is_(True),
        EmployeeAssignment.start_date <= month_end,
        or_(EmployeeAssignment.end_date.is_(None), EmployeeAssignment.end_date >= month_start),
        EmployeeAssignment.brand_id.in_(brand_ids),
        EmployeeAssignment.process_id.in_(process_ids),
    ).group_by(Employee.id) if active_employee_ids else None
    workload_counts = {
        row[0]: {"assigned_brands": row[1], "assigned_processes": row[2]}
        for row in db.execute(workload_query).all()
    } if workload_query is not None else {}
    scheduled_days: dict[int, set[date]] = defaultdict(set)
    for entry in entries:
        scheduled_days[entry.employee_id].add(entry.date)
    workload = [
        {
            "employee_id": current_employee.id,
            "employee_name": current_employee.full_name,
            "pod_id": current_employee.pod_id,
            "assigned_brands": workload_counts.get(current_employee.id, {}).get("assigned_brands", 0),
            "assigned_processes": workload_counts.get(current_employee.id, {}).get("assigned_processes", 0),
            "scheduled_days": len(scheduled_days[current_employee.id]),
        }
        for current_employee in employees
        if current_employee.employment_status == EmploymentStatus.active
    ]
    workload.sort(key=lambda item: (-item["assigned_brands"], -item["assigned_processes"], item["employee_name"]))

    return {
        "filters": {
            "year": year,
            "month": month,
            "pod_id": pod_id,
            "brand_id": brand_id,
            "process_id": process_id,
            "employee_id": employee_id,
            "conflict_type": conflict_type,
            "resolution_status": resolution_status,
        },
        "options": {
            "pods": [{"id": pod.id, "name": pod.name} for pod in db.scalars(select(Pod).order_by(Pod.name))],
            "brands": [{"id": brand.id, "name": brand.name} for brand in db.scalars(select(Brand).order_by(Brand.name))],
            "processes": [
                {"id": process.id, "name": process.name, "brand_id": process.brand_id}
                for process in db.scalars(select(Process).order_by(Process.name))
            ],
            "employees": [
                {"id": employee.id, "name": employee.full_name, "pod_id": employee.pod_id}
                for employee in db.scalars(select(Employee).order_by(Employee.full_name))
            ],
            "conflict_types": conflict_types,
            "resolution_statuses": resolution_statuses,
        },
        "summary": {
            "total_employees": len(employees),
            "active_employees": len(active_employee_ids),
            "assigned_employees": len({row[0] for row in assignment_rows}),
            "total_brands": len(brands),
            "total_processes": len(processes),
            "total_pods": len(pods),
            "scheduled_employees": len({entry.employee_id for entry in entries}),
            "monthly_coverage_percentage": coverage_percentage,
            "required_slots": total_required_slots,
            "filled_slots": total_filled_slots,
            "total_conflicts": len(conflicts),
            "unresolved_conflicts": sum(
                conflict.resolution_status.lower() == "unresolved" for conflict in conflicts
            ),
        },
        "employees": {
            "by_pod": employee_by_pod,
            "statuses": employee_status_distribution,
            "workload": workload,
        },
        "brands": {
            "allocation": brand_allocation,
            "coverage": [
                {
                    "brand_id": brand.id,
                    "brand_name": brand.name,
                    "required_slots": required_by_brand[brand.id],
                    "filled_slots": filled_by_brand[brand.id],
                    "coverage_percentage": (
                        round(filled_by_brand[brand.id] / required_by_brand[brand.id] * 100, 2)
                        if roster and required_by_brand[brand.id] else None
                    ),
                    "assigned_employees": len(brand_employees[brand.id]),
                }
                for brand in coverage_brands
            ],
        },
        "processes": {
            "distribution": process_distribution,
            "coverage": [
                {
                    "process_id": process.id,
                    "process_name": process.name,
                    "brand_name": brands_by_id[process.brand_id].name,
                    "required_slots": required_by_process[process.id],
                    "filled_slots": filled_by_process[process.id],
                    "unfilled_slots": max(
                        required_by_process[process.id] - filled_by_process[process.id], 0
                    ),
                }
                for process in coverage_processes
                if process.brand_id in brands_by_id
            ],
        },
        "roster": {
            "roster_id": roster.id if roster else None,
            "active_employee_count": len(roster_active_employee_ids) if roster else 0,
            "daily_status": daily_status,
            "coverage_trend": daily_coverage if roster else [],
            "weekly_comparison": weekly_comparison,
        },
        "leaves": {
            "monthly_trend": [
                {
                    "month": month_number,
                    "month_name": calendar.month_abbr[month_number],
                    "approved_requests": leave_monthly_requests[month_number],
                    "approved_leave_days": leave_monthly_days[month_number],
                }
                for month_number in range(1, 13)
            ],
            "by_type": [
                {"leave_type": leave_type, **values}
                for leave_type, values in sorted(leave_by_type.items())
            ],
            "by_pod": [
                {
                    "pod_id": leave_pod_id,
                    "pod_name": pod_names.get(leave_pod_id, "Unassigned"),
                    **values,
                }
                for leave_pod_id, values in sorted(
                    leave_by_pod.items(),
                    key=lambda item: pod_names.get(item[0], "Unassigned"),
                )
            ],
        },
        "conflicts": {
            "distribution": [
                {"conflict_type": conflict_name, "count": count}
                for conflict_name, count in sorted(conflict_distribution.items())
            ],
            "severity": [
                {"severity": severity, "count": count}
                for severity, count in sorted(conflict_severity.items())
            ],
            "by_brand": [
                {
                    "brand_id": brand.id,
                    "brand_name": brand.name,
                    "unresolved_conflicts": conflict_by_brand[brand.id],
                }
                for brand in brands
            ],
            "monthly_trend": [
                {
                    "month": month_number,
                    "month_name": calendar.month_abbr[month_number],
                    "conflicts": conflicts_by_month[month_number],
                }
                for month_number in range(1, 13)
            ],
        },
    }
