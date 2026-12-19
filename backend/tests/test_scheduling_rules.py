from datetime import date

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models.core import (
    Brand, BrandOperatingRule, Employee, EmployeeAssignment, EmploymentStatus,
    Process, ProcessOperatingRule, PublicHoliday, RosterConflict, RosterEntry,
    WeeklyOff,
)
from app.services.coverage_validator import validate_roster
from app.services.roster_generator import generate_roster, process_operates


def _setup():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return engine


def _employee(db: Session, code: str, weekly_off: int = 6, max_hours: float = 8):
    employee = Employee(
        employee_code=code,
        full_name=code,
        email=f"{code.lower()}@example.com",
        phone="",
        joining_date=date(2024, 1, 1),
        employment_status=EmploymentStatus.active,
        designation="Operations Executive",
        weekly_off_preference=weekly_off,
        max_working_days=31,
        max_daily_hours=max_hours,
    )
    db.add(employee)
    db.flush()
    return employee


def test_process_operating_rule_overrides_brand_calendar_and_holiday():
    engine = _setup()
    with Session(engine) as db:
        brand = Brand(name="Alpha", status="active")
        db.add(brand)
        db.flush()
        db.add(BrandOperatingRule(brand_id=brand.id, operating_mode="weekends_holidays_off"))
        process = Process(name="Customer Support", brand_id=brand.id, minimum_staffing=1)
        db.add(process)
        db.flush()
        rule = ProcessOperatingRule(process_id=process.id, operating_mode="365")
        db.add(rule)
        db.add(PublicHoliday(name="Test Holiday", date=date(2026, 1, 4)))
        db.commit()

        assert process_operates(db, brand, process, date(2026, 1, 4)) == (True, False)

        rule.operating_mode = "weekends_holidays_off"
        db.commit()
        assert process_operates(db, brand, process, date(2026, 1, 4)) == (False, True)


def test_roster_does_not_exceed_employee_daily_hours():
    engine = _setup()
    with Session(engine) as db:
        brand = Brand(name="Hours Brand", status="active")
        db.add(brand)
        db.flush()
        db.add(BrandOperatingRule(brand_id=brand.id, operating_mode="365"))
        process = Process(name="Customer Support", brand_id=brand.id, minimum_staffing=1, required_hours=8)
        db.add(process)
        db.flush()
        employee = _employee(db, "LIMITED", max_hours=4)
        db.add(EmployeeAssignment(
            employee_id=employee.id,
            brand_id=brand.id,
            process_id=process.id,
            start_date=date(2026, 1, 1),
            is_active=True,
        ))
        db.commit()

        roster = generate_roster(db, 2026, 1, brand_id=brand.id)
        validate_roster(db, roster.id)
        entries = list(db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster.id)))
        gaps = list(db.scalars(select(RosterConflict).where(
            RosterConflict.roster_id == roster.id,
            RosterConflict.conflict_type == "insufficient_staffing",
        )))

        assert entries == []
        assert gaps
        assert all(gap.actual_staffing == 0 for gap in gaps)


def test_roster_shift_length_matches_process_hours():
    engine = _setup()
    with Session(engine) as db:
        brand = Brand(name="Part Shift Brand", status="active")
        db.add(brand)
        db.flush()
        db.add(BrandOperatingRule(brand_id=brand.id, operating_mode="365"))
        process = Process(name="Short Shift Process", brand_id=brand.id, minimum_staffing=1, required_hours=4)
        db.add(process)
        db.flush()
        employee = _employee(db, "PARTSHIFT", max_hours=8)
        db.add(EmployeeAssignment(
            employee_id=employee.id,
            brand_id=brand.id,
            process_id=process.id,
            start_date=date(2026, 1, 1),
            is_active=True,
        ))
        db.commit()

        roster = generate_roster(db, 2026, 1, brand_id=brand.id)
        entry = db.scalar(select(RosterEntry).where(
            RosterEntry.roster_id == roster.id,
            RosterEntry.date == date(2026, 1, 6),
        ))

        assert entry is not None
        assert entry.shift_start == "09:00"
        assert entry.shift_end == "13:00"


def test_generator_prefers_backup_over_weekly_off_preference():
    engine = _setup()
    with Session(engine) as db:
        brand = Brand(name="Preference Brand", status="active")
        db.add(brand)
        db.flush()
        db.add(BrandOperatingRule(brand_id=brand.id, operating_mode="365"))
        process = Process(name="Customer Support", brand_id=brand.id, minimum_staffing=1, required_hours=8)
        db.add(process)
        db.flush()
        preferred_off_employee = _employee(db, "PREF", weekly_off=0)
        backup = _employee(db, "BACKUP", weekly_off=6)
        for employee in (preferred_off_employee, backup):
            db.add(EmployeeAssignment(
                employee_id=employee.id,
                brand_id=brand.id,
                process_id=process.id,
                start_date=date(2026, 1, 1),
                is_active=True,
            ))
        db.commit()

        roster = generate_roster(db, 2026, 1, brand_id=brand.id)
        monday_entry = db.scalar(select(RosterEntry).where(
            RosterEntry.roster_id == roster.id,
            RosterEntry.date == date(2026, 1, 5),
        ))

        assert monday_entry is not None
        assert monday_entry.employee_id == backup.id


def test_unavoidable_preference_violation_is_warning_not_critical():
    engine = _setup()
    with Session(engine) as db:
        brand = Brand(name="Preference Warning Brand", status="active")
        db.add(brand)
        db.flush()
        db.add(BrandOperatingRule(brand_id=brand.id, operating_mode="365"))
        process = Process(name="Customer Support", brand_id=brand.id, minimum_staffing=1, required_hours=8)
        db.add(process)
        db.flush()
        employee = _employee(db, "ONLY", weekly_off=0)
        db.add(EmployeeAssignment(
            employee_id=employee.id,
            brand_id=brand.id,
            process_id=process.id,
            start_date=date(2026, 1, 1),
            is_active=True,
        ))
        db.commit()

        roster = generate_roster(db, 2026, 1, brand_id=brand.id)
        validate_roster(db, roster.id)
        preference_conflict = db.scalar(select(RosterConflict).where(
            RosterConflict.roster_id == roster.id,
            RosterConflict.date == date(2026, 1, 5),
            RosterConflict.conflict_type == "weekly_off_preference",
        ))

        assert preference_conflict is not None
        assert preference_conflict.severity == "warning"


def test_explicit_weekly_off_is_not_scheduled_and_reports_gap():
    engine = _setup()
    with Session(engine) as db:
        brand = Brand(name="Weekly Off Brand", status="active")
        db.add(brand)
        db.flush()
        db.add(BrandOperatingRule(brand_id=brand.id, operating_mode="365"))
        process = Process(name="Customer Support", brand_id=brand.id, minimum_staffing=1, required_hours=8)
        db.add(process)
        db.flush()
        employee = _employee(db, "WEEKLY")
        db.add(EmployeeAssignment(
            employee_id=employee.id,
            brand_id=brand.id,
            process_id=process.id,
            start_date=date(2026, 1, 1),
            is_active=True,
        ))
        db.add(WeeklyOff(employee_id=employee.id, year=2026, month=1, weekday=0))
        db.commit()

        roster = generate_roster(db, 2026, 1, brand_id=brand.id)
        validate_roster(db, roster.id)
        off_date_entry = db.scalar(select(RosterEntry).where(
            RosterEntry.roster_id == roster.id,
            RosterEntry.date == date(2026, 1, 5),
        ))
        off_date_gap = db.scalar(select(RosterConflict).where(
            RosterConflict.roster_id == roster.id,
            RosterConflict.date == date(2026, 1, 5),
            RosterConflict.conflict_type == "insufficient_staffing",
        ))

        assert off_date_entry is None
        assert off_date_gap is not None
