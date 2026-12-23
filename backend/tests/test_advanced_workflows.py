import csv
from datetime import date
from io import BytesIO, StringIO

from openpyxl import load_workbook
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import Base
from app.models.core import (
    Brand,
    BrandOperatingRule,
    Employee,
    EmployeeAssignment,
    EmployeePreference,
    EmploymentStatus,
    LeaveRequest,
    LeaveStatus,
    Notification,
    Pod,
    Process,
    ProcessOperatingRule,
    PublicHoliday,
    Role,
    Roster,
    RosterAlternative,
    RosterConflict,
    RosterEntry,
    RosterStatus,
    User,
    WeeklyOff,
)
from app.services.backup_recommendation_service import recommend_backup_employees
from app.services.coverage_validator import validate_roster
from app.services.export_service import build_roster_csv, build_roster_excel
from app.services.notification_service import notify_roster_published
from app.services.roster_alternative_service import generate_roster_alternatives
from app.services.roster_generator import generate_roster
from app.services.weekly_off_fairness_service import weekly_off_distribution


def _employee(code: str, skills: str = "Customer Support") -> Employee:
    return Employee(
        employee_code=code,
        full_name=code,
        email=f"{code.lower()}@example.test",
        phone="",
        joining_date=date(2024, 1, 1),
        employment_status=EmploymentStatus.active,
        designation="Operations Executive",
        weekly_off_preference=6,
        max_working_days=31,
        max_daily_hours=8,
        skills=skills,
    )


def _schedule(db: Session, employees: list[Employee]) -> tuple[Brand, Process]:
    brand = Brand(name="Advanced Test Brand", status="active")
    db.add(brand)
    db.flush()
    db.add(BrandOperatingRule(
        brand_id=brand.id,
        operating_mode="365",
        default_minimum_staffing=1,
    ))
    process = Process(
        name="Customer Support",
        brand_id=brand.id,
        minimum_staffing=1,
        required_hours=8,
        status="active",
    )
    db.add(process)
    db.flush()
    db.add(ProcessOperatingRule(process_id=process.id, operating_mode="365"))
    for employee in employees:
        db.add(employee)
        db.flush()
        db.add(EmployeeAssignment(
            employee_id=employee.id,
            brand_id=brand.id,
            process_id=process.id,
            start_date=date(2025, 1, 1),
            is_active=True,
        ))
    db.flush()
    return brand, process


def _database():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return engine


def test_postgres_connection_strings_use_the_installed_psycopg_driver():
    assert Settings(database_url="postgresql://user:pass@db.example.test/app").database_url == (
        "postgresql+psycopg://user:pass@db.example.test/app"
    )
    assert Settings(database_url="postgres://user:pass@db.example.test/app").database_url == (
        "postgresql+psycopg://user:pass@db.example.test/app"
    )


def test_approved_preferences_influence_schedule_and_unavailability_is_hard():
    engine = _database()
    try:
        with Session(engine) as db:
            preferred_off = _employee("PREFERENCE")
            unavailable = _employee("UNAVAILABLE")
            brand, process = _schedule(db, [preferred_off, unavailable])
            db.add_all([
                EmployeePreference(
                    employee_id=preferred_off.id,
                    preference_type="weekly_off_day",
                    start_date=date(2026, 1, 5),
                    end_date=date(2026, 1, 5),
                    weekday=0,
                    status="approved",
                ),
                EmployeePreference(
                    employee_id=unavailable.id,
                    preference_type="unavailable",
                    start_date=date(2026, 1, 6),
                    end_date=date(2026, 1, 6),
                    status="approved",
                ),
            ])
            db.commit()

            roster = generate_roster(db, 2026, 1, brand_id=brand.id)
            monday = db.scalar(select(RosterEntry).where(
                RosterEntry.roster_id == roster.id,
                RosterEntry.date == date(2026, 1, 5),
                RosterEntry.process_id == process.id,
            ))
            tuesday = db.scalar(select(RosterEntry).where(
                RosterEntry.roster_id == roster.id,
                RosterEntry.date == date(2026, 1, 6),
                RosterEntry.process_id == process.id,
            ))

            assert monday is not None
            assert monday.employee_id == unavailable.id
            assert tuesday is not None
            assert tuesday.employee_id == preferred_off.id
    finally:
        engine.dispose()


def test_alternative_simulation_persists_snapshots_without_temporary_rosters():
    engine = _database()
    try:
        with Session(engine) as db:
            brand, _ = _schedule(db, [_employee("ALTERNATIVE")])
            manager = User(
                email="manager@example.test",
                password_hash="not-used",
                role=Role.operations_manager,
            )
            db.add(manager)
            db.commit()

            roster, alternatives = generate_roster_alternatives(
                db, 2026, 1, None, brand.id, manager.id
            )

            assert len(alternatives) == 3
            assert {alternative.strategy for alternative in alternatives} == {
                "maximum_coverage",
                "fair_distribution",
                "employee_preference",
            }
            assert db.scalar(select(func.count(Roster.id))) == 1
            assert db.scalar(select(func.count(RosterEntry.id))) == 0
            assert db.scalar(select(func.count(RosterAlternative.id))) == 3
            assert roster.status == RosterStatus.draft
    finally:
        engine.dispose()


def test_validation_keeps_resolution_for_conflicts_that_still_exist():
    engine = _database()
    try:
        with Session(engine) as db:
            brand, process = _schedule(db, [_employee("WEEKLYOFF")])
            employee_id = db.scalar(select(Employee.id))
            db.add(WeeklyOff(
                employee_id=employee_id,
                year=2026,
                month=1,
                weekday=0,
            ))
            db.commit()

            roster = generate_roster(db, 2026, 1, brand_id=brand.id)
            validate_roster(db, roster.id)
            conflict = db.scalar(select(RosterConflict).where(
                RosterConflict.roster_id == roster.id,
                RosterConflict.date == date(2026, 1, 5),
                RosterConflict.process_id == process.id,
                RosterConflict.conflict_type == "insufficient_staffing",
            ))
            assert conflict is not None
            conflict.resolution_status = "resolved"
            db.commit()

            validate_roster(db, roster.id)
            updated = db.scalar(select(RosterConflict).where(
                RosterConflict.roster_id == roster.id,
                RosterConflict.date == date(2026, 1, 5),
                RosterConflict.process_id == process.id,
                RosterConflict.conflict_type == "insufficient_staffing",
            ))
            assert updated is not None
            assert updated.resolution_status == "resolved"
    finally:
        engine.dispose()


def test_validation_flags_shifts_outside_the_process_operating_calendar():
    engine = _database()
    try:
        with Session(engine) as db:
            brand, process = _schedule(db, [_employee("CALENDAR")])
            roster = generate_roster(db, 2027, 1, brand_id=brand.id)
            rule = db.scalar(select(ProcessOperatingRule).where(
                ProcessOperatingRule.process_id == process.id
            ))
            rule.operating_mode = "weekends_holidays_off"
            db.commit()

            validate_roster(db, roster.id)
            conflict = db.scalar(select(RosterConflict).where(
                RosterConflict.roster_id == roster.id,
                RosterConflict.date == date(2027, 1, 2),
                RosterConflict.process_id == process.id,
                RosterConflict.conflict_type == "scheduled_outside_operating_calendar",
            ))

            assert conflict is not None
            assert conflict.severity == "critical"
    finally:
        engine.dispose()


def test_validation_flags_scheduled_employee_after_assignment_is_removed():
    engine = _database()
    try:
        with Session(engine) as db:
            brand, process = _schedule(db, [_employee("UNASSIGNED")])
            roster = generate_roster(db, 2026, 1, brand_id=brand.id)
            assignment = db.scalar(select(EmployeeAssignment).where(
                EmployeeAssignment.brand_id == brand.id,
                EmployeeAssignment.process_id == process.id,
            ))
            assert assignment is not None
            db.delete(assignment)
            db.commit()

            validate_roster(db, roster.id)
            conflict = db.scalar(select(RosterConflict).where(
                RosterConflict.roster_id == roster.id,
                RosterConflict.date == date(2026, 1, 1),
                RosterConflict.process_id == process.id,
                RosterConflict.conflict_type == "employee_not_assigned_to_process",
            ))

            assert conflict is not None
            assert conflict.severity == "critical"
    finally:
        engine.dispose()


def test_backup_recommendations_exclude_unqualified_employees_and_exports_are_readable():
    engine = _database()
    try:
        with Session(engine) as db:
            assigned, _ = _schedule(db, [_employee("ASSIGNED")])
            process = db.scalar(select(Process).where(Process.brand_id == assigned.id))
            qualified = _employee("QUALIFIED")
            unrelated = _employee("UNRELATED", skills="NDR")
            db.add_all([qualified, unrelated])
            db.flush()
            db.add(EmployeeAssignment(
                employee_id=qualified.id,
                brand_id=assigned.id,
                process_id=process.id,
                start_date=date(2025, 1, 1),
                is_active=True,
            ))
            roster = Roster(year=2026, month=1, brand_id=assigned.id)
            db.add(roster)
            db.flush()
            entry = RosterEntry(
                roster_id=roster.id,
                date=date(2026, 1, 1),
                employee_id=db.scalar(select(Employee.id).where(Employee.employee_code == "ASSIGNED")),
                brand_id=assigned.id,
                process_id=process.id,
                shift_start="09:00",
                shift_end="17:00",
                status="WORKING",
            )
            db.add(entry)
            db.commit()

            recommendations = recommend_backup_employees(
                db, date(2026, 1, 2), assigned.id, process.id
            )
            recommended_ids = {row["employee_id"] for row in recommendations}
            assert qualified.id in recommended_ids
            assert unrelated.id not in recommended_ids

            csv_rows = list(csv.reader(StringIO(
                build_roster_csv(db, roster).decode("utf-8-sig")
            )))
            workbook = load_workbook(BytesIO(build_roster_excel(db, roster)))
            assert csv_rows[0][0:2] == ["Employee name", "Employee ID"]
            assert len(csv_rows) == 2
            assert {
                "Monthly Roster",
                "Employee Summary",
                "Brand Summary",
                "Process Summary",
                "Coverage Report",
                "Conflict Report",
            }.issubset(set(workbook.sheetnames))
    finally:
        engine.dispose()


def test_fairness_report_excludes_holiday_and_approved_leave_overlap():
    engine = _database()
    try:
        with Session(engine) as db:
            pod = Pod(name="Fairness Pod")
            db.add(pod)
            db.flush()
            employee = _employee("FAIRNESS")
            employee.pod_id = pod.id
            db.add(employee)
            db.flush()
            db.add_all([
                WeeklyOff(
                    employee_id=employee.id,
                    year=2026,
                    month=1,
                    weekday=0,
                ),
                PublicHoliday(name="Test Holiday", date=date(2026, 1, 5)),
                LeaveRequest(
                    employee_id=employee.id,
                    leave_type="planned",
                    start_date=date(2026, 1, 12),
                    end_date=date(2026, 1, 12),
                    status=LeaveStatus.approved,
                ),
            ])
            db.commit()

            [report] = weekly_off_distribution(db, 2026, 1, pod_id=pod.id)

            assert report["configured_weekly_offs"] == 4
            assert report["holiday_overlap_offs"] == 1
            assert report["leave_overlap_offs"] == 1
            assert report["total_weekly_offs"] == 2
    finally:
        engine.dispose()


def test_roster_publish_notifications_include_staff_pod_lead_and_managers_once():
    engine = _database()
    try:
        with Session(engine) as db:
            pod = Pod(name="Notification Pod")
            db.add(pod)
            db.flush()
            lead = _employee("PODLEAD")
            lead.pod_id = pod.id
            staff = _employee("ROSTERSTAFF")
            staff.pod_id = pod.id
            db.add_all([lead, staff])
            db.flush()
            pod.lead_employee_id = lead.id
            brand, process = _schedule(db, [staff])
            roster = Roster(year=2026, month=1, brand_id=brand.id)
            db.add(roster)
            db.flush()
            db.add(RosterEntry(
                roster_id=roster.id,
                date=date(2026, 1, 1),
                employee_id=staff.id,
                brand_id=brand.id,
                process_id=process.id,
                shift_start="09:00",
                shift_end="17:00",
                status="WORKING",
            ))
            staff_user = User(
                email=staff.email,
                employee_id=staff.id,
                password_hash="not-used",
                role=Role.employee,
            )
            lead_user = User(
                email="podlead-login@example.test",
                employee_id=lead.id,
                password_hash="not-used",
                role=Role.pod_lead,
            )
            manager_user = User(
                email="manager-notifications@example.test",
                password_hash="not-used",
                role=Role.operations_manager,
            )
            db.add_all([staff_user, lead_user, manager_user])
            db.commit()

            notify_roster_published(db, roster.id)
            db.commit()
            first_count = db.scalar(select(func.count(Notification.id)))
            notified_user_ids = set(db.scalars(select(Notification.user_id)))

            notify_roster_published(db, roster.id)
            db.commit()

            assert {staff_user.id, lead_user.id, manager_user.id}.issubset(notified_user_ids)
            assert db.scalar(select(func.count(Notification.id))) == first_count
    finally:
        engine.dispose()
