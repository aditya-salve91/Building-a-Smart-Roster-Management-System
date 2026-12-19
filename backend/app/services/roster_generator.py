import calendar
from collections import defaultdict
from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import (
    Brand, BrandOperatingRule, CompOff, Employee, EmployeeAssignment,
    EmployeeAvailability, EmployeePreference, LeaveRequest, LeaveStatus, Process,
    ProcessOperatingRule, PublicHoliday, Roster, RosterEntry, RosterStatus,
    WeeklyOff,
)
from app.services.preference_service import (
    approved_preferences_by_employee,
    scheduling_preference_score,
)


def is_public_holiday(db: Session, work_date: date) -> PublicHoliday | None:
    exact = db.scalar(select(PublicHoliday).where(PublicHoliday.date == work_date))
    if exact:
        return exact
    recurring = list(db.scalars(select(PublicHoliday).where(PublicHoliday.recurring == True)))
    for h in recurring:
        if h.date.month == work_date.month and h.date.day == work_date.day:
            return h
    return None


def brand_operates(db: Session, brand: Brand, work_date: date) -> bool:
    rule = db.scalar(select(BrandOperatingRule).where(BrandOperatingRule.brand_id == brand.id))
    if not rule:
        return True
    if rule.operating_mode == "365":
        return True
    if rule.operating_mode == "except_holidays":
        return is_public_holiday(db, work_date) is None
    if rule.operating_mode == "weekends_holidays_off":
        return work_date.weekday() < 5 and is_public_holiday(db, work_date) is None
    if rule.operating_mode == "custom":
        days = [d.strip() for d in (rule.custom_days or "").split(",") if d.strip()]
        return str(work_date.weekday()) in days
    return True


def process_operates(db: Session, brand: Brand, process: Process, work_date: date) -> tuple[bool, bool]:
    """Returns (operates, holiday_prohibited)."""
    rule = db.scalar(select(ProcessOperatingRule).where(ProcessOperatingRule.process_id == process.id))
    holiday = is_public_holiday(db, work_date) is not None
    if rule:
        mode = rule.operating_mode
        custom_days = rule.custom_days
    else:
        brand_rule = db.scalar(select(BrandOperatingRule).where(BrandOperatingRule.brand_id == brand.id))
        mode = brand_rule.operating_mode if brand_rule else "365"
        custom_days = brand_rule.custom_days if brand_rule else None

    if mode == "365":
        return True, False
    if mode == "except_holidays":
        return (not holiday), holiday
    if mode == "weekends_holidays_off":
        return (work_date.weekday() < 5 and not holiday), holiday
    if mode == "custom":
        days = [d.strip() for d in (custom_days or "").split(",") if d.strip()]
        return (str(work_date.weekday()) in days), False
    return brand_operates(db, brand, work_date), holiday


def employee_availability_reason(db: Session, employee: Employee, work_date: date, holiday_prohibited: bool = False) -> tuple[bool, str]:
    override = db.scalar(select(EmployeeAvailability).where(
        EmployeeAvailability.employee_id == employee.id,
        EmployeeAvailability.date == work_date,
    ).order_by(EmployeeAvailability.id.desc()))
    if override and not override.is_available:
        return False, "unavailable"

    approved_preference_unavailability = db.scalar(select(EmployeePreference.id).where(
        EmployeePreference.employee_id == employee.id,
        EmployeePreference.preference_type == "unavailable",
        EmployeePreference.status == "approved",
        EmployeePreference.start_date <= work_date,
        EmployeePreference.end_date >= work_date,
    ))
    if approved_preference_unavailability:
        return False, "approved_unavailability"

    weekly_off = db.scalar(select(WeeklyOff).where(
        WeeklyOff.employee_id == employee.id,
        WeeklyOff.year == work_date.year,
        WeeklyOff.month == work_date.month,
        WeeklyOff.weekday == work_date.weekday(),
    ))
    if weekly_off:
        return False, "weekly_off"

    leave = db.scalar(select(LeaveRequest).where(
        LeaveRequest.employee_id == employee.id,
        LeaveRequest.status == LeaveStatus.approved,
        LeaveRequest.start_date <= work_date,
        LeaveRequest.end_date >= work_date,
    ))
    if leave:
        return False, "approved_leave"

    comp_off = db.scalar(select(CompOff).where(
        CompOff.employee_id == employee.id,
        CompOff.date == work_date,
        CompOff.is_used == False,
    ))
    if comp_off:
        return False, "comp_off"

    if holiday_prohibited and is_public_holiday(db, work_date) is not None:
        return False, "public_holiday"

    return True, ""


def _employee_available(db: Session, employee: Employee, work_date: date) -> tuple[bool, str]:
    return employee_availability_reason(db, employee, work_date, holiday_prohibited=True)


def _shift_end(required_hours: float) -> str:
    start_minutes = 9 * 60 if required_hours <= 15 else 0
    end_minutes = (start_minutes + round(required_hours * 60)) % (24 * 60)
    return f"{end_minutes // 60:02d}:{end_minutes % 60:02d}"


def generate_roster(
    db: Session,
    year: int,
    month: int,
    pod_id: int | None = None,
    brand_id: int | None = None,
    strategy: str = "maximum_coverage",
    commit: bool = True,
    existing_roster: Roster | None = None,
) -> Roster:
    if strategy not in {"maximum_coverage", "fair_distribution", "employee_preference"}:
        raise ValueError(f"Unknown roster generation strategy: {strategy}")
    roster = existing_roster or Roster(
        year=year,
        month=month,
        pod_id=pod_id,
        brand_id=brand_id,
        status=RosterStatus.draft,
    )
    if existing_roster is None:
        db.add(roster)
        db.flush()

    period_start = date(year, month, 1)
    period_end = date(year, month, calendar.monthrange(year, month)[1])
    preferences = approved_preferences_by_employee(db, period_start, period_end)
    brand_query = select(Brand).where(Brand.status == "active").order_by(Brand.name)
    if brand_id:
        brand_query = brand_query.where(Brand.id == brand_id)
    brands = list(db.scalars(brand_query))
    workload: dict[int, int] = defaultdict(int)
    weekend_workload: dict[int, int] = defaultdict(int)
    daily_assigned: dict[tuple[date, int], int] = defaultdict(int)

    for day in range(1, calendar.monthrange(year, month)[1] + 1):
        work_date = date(year, month, day)
        for brand in brands:
            processes = list(db.scalars(select(Process).where(
                Process.brand_id == brand.id,
                Process.status == "active",
            ).order_by(Process.priority, Process.name)))
            for process in processes:
                operates, holiday_prohibited = process_operates(db, brand, process, work_date)
                if not operates:
                    continue

                assignments = list(db.scalars(select(EmployeeAssignment).where(
                    EmployeeAssignment.brand_id == brand.id,
                    EmployeeAssignment.process_id == process.id,
                    EmployeeAssignment.is_active == True,
                    EmployeeAssignment.start_date <= work_date,
                    (EmployeeAssignment.end_date.is_(None)) | (EmployeeAssignment.end_date >= work_date),
                ).order_by(EmployeeAssignment.priority, EmployeeAssignment.employee_id)))

                eligible: list[tuple[int, Employee]] = []
                seen: set[int] = set()
                for assignment in assignments:
                    employee = db.get(Employee, assignment.employee_id)
                    if not employee or employee.id in seen or employee.employment_status.value != "active":
                        continue
                    if pod_id and employee.pod_id != pod_id:
                        continue
                    available, _ = employee_availability_reason(db, employee, work_date, holiday_prohibited=holiday_prohibited)
                    if not available:
                        continue
                    if workload[employee.id] >= employee.max_working_days:
                        continue
                    if float(process.required_hours) > float(employee.max_daily_hours):
                        continue
                    # Avoid double-booking the same employee across two different brand/processes on the same day when others are free
                    seen.add(employee.id)
                    eligible.append((assignment.priority, employee))

                def candidate_order(item: tuple[int, Employee]) -> tuple:
                    priority, employee = item
                    preference_score = scheduling_preference_score(
                        preferences.get(employee.id, []),
                        work_date,
                        "09:00",
                        _shift_end(float(process.required_hours)),
                    )
                    is_preferred_off = employee.weekly_off_preference == work_date.weekday()
                    if strategy == "fair_distribution":
                        return (
                            workload[employee.id] / max(1, employee.max_working_days),
                            weekend_workload[employee.id],
                            daily_assigned[(work_date, employee.id)],
                            priority,
                            employee.id,
                        )
                    if strategy == "employee_preference":
                        return (
                            -preference_score,
                            is_preferred_off,
                            daily_assigned[(work_date, employee.id)],
                            workload[employee.id],
                            priority,
                            employee.id,
                        )
                    return (
                        -preference_score,
                        is_preferred_off,
                        daily_assigned[(work_date, employee.id)],
                        workload[employee.id],
                        priority,
                        employee.id,
                    )

                eligible.sort(key=candidate_order)
                required = process.minimum_staffing
                chosen = [emp for _, emp in eligible if daily_assigned[(work_date, emp.id)] == 0][:required]
                for employee in chosen:
                    db.add(RosterEntry(
                        roster_id=roster.id,
                        date=work_date,
                        employee_id=employee.id,
                        brand_id=brand.id,
                        process_id=process.id,
                        shift_start="09:00",
                        shift_end=_shift_end(float(process.required_hours)),
                        status="WORKING",
                    ))
                    workload[employee.id] += 1
                    if work_date.weekday() >= 5:
                        weekend_workload[employee.id] += 1
                    daily_assigned[(work_date, employee.id)] += 1

    if commit:
        db.commit()
    else:
        db.flush()
    db.refresh(roster)
    return roster
