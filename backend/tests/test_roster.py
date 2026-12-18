from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models.core import (
    Brand, BrandOperatingRule, Employee, EmploymentStatus, EmployeeAssignment,
    LeaveRequest, LeaveStatus, Process, RosterEntry,
)
from app.services.roster_generator import generate_roster


def test_generate_roster_respects_leave_and_staffing():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        brand = Brand(name="Brand Alpha", description="Test", status="active")
        db.add(brand); db.flush()
        db.add(BrandOperatingRule(brand_id=brand.id, operating_mode="365", default_minimum_staffing=1))
        process = Process(name="Customer Support", brand_id=brand.id, minimum_staffing=1, required_hours=8)
        db.add(process); db.flush()
        rahul = Employee(employee_code="RAHUL", full_name="Rahul", email="rahul@example.com", phone="", pod_id=None,
                         joining_date=date(2024, 1, 1), employment_status=EmploymentStatus.active,
                         designation="Executive", weekly_off_preference=6, max_working_days=31, max_daily_hours=8)
        backup = Employee(employee_code="BACKUP", full_name="Backup", email="backup@example.com", phone="", pod_id=None,
                          joining_date=date(2024, 1, 1), employment_status=EmploymentStatus.active,
                          designation="Executive", weekly_off_preference=6, max_working_days=31, max_daily_hours=8)
        db.add_all([rahul, backup]); db.flush()
        db.add_all([
            EmployeeAssignment(employee_id=rahul.id, brand_id=brand.id, process_id=process.id,
                               start_date=date(2026, 1, 1), is_active=True, priority=1),
            EmployeeAssignment(employee_id=backup.id, brand_id=brand.id, process_id=process.id,
                               start_date=date(2026, 1, 1), is_active=True, priority=2),
        ])
        db.add(LeaveRequest(employee_id=rahul.id, leave_type="planned", start_date=date(2026, 1, 12),
                            end_date=date(2026, 1, 12), status=LeaveStatus.approved))
        db.commit()

        roster = generate_roster(db, 2026, 1)
        entry = db.query(RosterEntry).filter(
            RosterEntry.roster_id == roster.id,
            RosterEntry.date == date(2026, 1, 12),
        ).first()
        assert roster.id is not None
        assert entry is not None
        assert entry.employee_id != rahul.id
