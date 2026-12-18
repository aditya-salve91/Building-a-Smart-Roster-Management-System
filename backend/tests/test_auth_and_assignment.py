from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models.core import Brand, Employee, EmploymentStatus, Process, EmployeeAssignment


def test_employee_assignment_is_persisted():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        employee = Employee(employee_code="E1", full_name="Test Employee", email="test@example.com", phone="",
                            joining_date=date(2024, 1, 1), employment_status=EmploymentStatus.active,
                            designation="Executive", weekly_off_preference=0, max_working_days=26, max_daily_hours=8)
        brand = Brand(name="Test Brand", status="active")
        db.add_all([employee, brand]); db.flush()
        process = Process(name="Test Process", brand_id=brand.id, minimum_staffing=1)
        db.add(process); db.flush()
        assignment = EmployeeAssignment(employee_id=employee.id, brand_id=brand.id, process_id=process.id,
                                        start_date=date(2025, 1, 1), is_active=True)
        db.add(assignment); db.commit()

        persisted = db.get(EmployeeAssignment, assignment.id)
        assert persisted.employee_id == employee.id
        assert persisted.brand_id == brand.id
