from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import (
    Brand, BrandOperatingRule, Employee, EmploymentStatus, LeaveRequest,
    LeaveStatus, Pod, Process, ProcessOperatingRule, PublicHoliday,
    User, Role, EmployeeAssignment, WeeklyOff,
)
from app.security import hash_password


def seed_database(db: Session) -> None:
    existing_admin = db.scalar(select(User).where(User.email == "admin@datastraw.com"))
    if existing_admin:
        pod_lead_user = db.scalar(select(User).where(User.email == "podlead@datastraw.com"))
        pod_lead_employee = db.scalar(select(Employee).where(Employee.email == "lead1@datastraw.com"))
        if pod_lead_user and pod_lead_employee and pod_lead_user.employee_id is None:
            pod_lead_user.employee_id = pod_lead_employee.id
            db.commit()
        return

    users = [
        ("admin@datastraw.com", "admin", Role.admin),
        ("manager@datastraw.com", "manager", Role.operations_manager),
        ("podlead@datastraw.com", "lead", Role.pod_lead),
        ("employee@datastraw.com", "employee", Role.employee),
    ]
    for email, password, role in users:
        db.add(User(email=email, password_hash=hash_password(password), role=role, is_active=True))

    pods = []
    for number in range(1, 5):
        pod = Pod(name=f"Pod {number}", description=f"Operational pod {number}", is_active=True)
        db.add(pod)
        db.flush()
        pods.append(pod)

    pod_leads = []
    for index in range(4):
        lead = Employee(
            employee_code=f"EMP{index + 1:03}",
            full_name=["Aarav Shah", "Maya Iyer", "Rohan Patel", "Neha Rao"][index],
            email=f"lead{index + 1}@datastraw.com",
            phone=f"+91-9000000{100 + index}",
            pod_id=pods[index].id,
            joining_date=date(2023, 1 + index, 10),
            employment_status=EmploymentStatus.active,
            designation="Pod Lead",
            weekly_off_preference=(index + 5) % 7,
            max_working_days=26,
            max_daily_hours=8,
            skills="Customer Support,ACC,Retention",
        )
        db.add(lead)
        db.flush()
        pod_leads.append(lead)
        pods[index].lead_employee_id = lead.id
    pod_lead_user = db.scalar(select(User).where(User.email == "podlead@datastraw.com"))
    if pod_lead_user:
        pod_lead_user.employee_id = pod_leads[0].id

    employees = list(pod_leads)
    for index in range(26):
        pod = pods[index % 4]
        employee = Employee(
            employee_code=f"EMP{index + 5:03}",
            full_name=f"Employee {index + 1:02}",
            email=f"employee{index + 1}@datastraw.com",
            phone=f"+91-9876500{index:03}",
            pod_id=pod.id,
            pod_lead_id=pod_leads[index % 4].id,
            joining_date=date(2024, (index % 12) + 1, 5),
            employment_status=EmploymentStatus.active,
            designation="Operations Executive",
            weekly_off_preference=(index + 6) % 7,
            max_working_days=24 + (index % 3),
            max_daily_hours=8,
            skills="Customer Support,Retention" if index % 3 else "ACC,NDR",
        )
        db.add(employee)
        db.flush()
        employees.append(employee)

    brands = []
    brand_names = [f"Brand {letter}" for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
    for index, name in enumerate(brand_names[:25]):
        brand = Brand(
            name=name,
            description=f"Fictional retail and support brand {index + 1}",
            status="active",
        )
        db.add(brand)
        db.flush()
        brands.append(brand)
        mode = "365" if index < 8 else ("except_holidays" if index < 16 else ("weekends_holidays_off" if index < 22 else "custom"))
        db.add(BrandOperatingRule(
            brand_id=brand.id,
            operating_mode=mode,
            custom_days="0,1,2,3,4" if mode == "custom" else None,
            default_minimum_staffing=1,
        ))

    process_names = ["Customer Support", "Abandoned Cart", "Retention", "NDR"]
    processes = []
    for brand_index, brand in enumerate(brands):
        process_count = 1 if brand_index < 20 else 2
        for process_index in range(process_count):
            name = process_names[(brand_index + process_index) % len(process_names)]
            process = Process(
                name=name,
                description=f"{name} operations for {brand.name}",
                brand_id=brand.id,
                minimum_staffing=1 if brand_index < 20 else 2,
                maximum_staffing=3,
                required_hours=8,
                priority=1 if name == "Customer Support" else 2,
                status="active",
            )
            db.add(process)
            db.flush()
            processes.append(process)
            db.add(ProcessOperatingRule(
                process_id=process.id,
                operating_mode="365" if name == "Customer Support" else "except_holidays",
                custom_days=None,
            ))

    # Assign 20 single-resource brands and 5 multi-resource brands.
    for brand_index, brand in enumerate(brands):
        brand_processes = [p for p in processes if p.brand_id == brand.id]
        if brand_index < 20:
            employee = employees[(brand_index + 4) % len(employees)]
            for process in brand_processes:
                db.add(EmployeeAssignment(
                    employee_id=employee.id,
                    brand_id=brand.id,
                    process_id=process.id,
                    start_date=date(2025, 1, 1),
                    allocation_percentage=100,
                    priority=1,
                    is_active=True,
                ))
        else:
            for process_index, process in enumerate(brand_processes):
                assigned = employees[20:25] if brand_index == 20 else employees[(brand_index - 20) * 5:(brand_index - 19) * 5]
                for employee in assigned[:2]:
                    db.add(EmployeeAssignment(
                        employee_id=employee.id,
                        brand_id=brand.id,
                        process_id=process.id,
                        start_date=date(2025, 1, 1),
                        allocation_percentage=50,
                        priority=2,
                        is_active=True,
                    ))

    rahul = Employee(
        employee_code="EMP-RAHUL",
        full_name="Rahul",
        email="rahul@datastraw.com",
        phone="+91-9999999999",
        pod_id=pods[0].id,
        pod_lead_id=pod_leads[0].id,
        joining_date=date(2024, 1, 1),
        employment_status=EmploymentStatus.active,
        designation="Dedicated Brand Executive",
        weekly_off_preference=0,
        max_working_days=31,
        max_daily_hours=8,
        skills="Customer Support",
    )
    db.add(rahul)
    db.flush()
    alpha = brands[0]
    cs = next(p for p in processes if p.brand_id == alpha.id)
    db.add(EmployeeAssignment(
        employee_id=rahul.id,
        brand_id=alpha.id,
        process_id=cs.id,
        start_date=date(2025, 1, 1),
        allocation_percentage=100,
        priority=1,
        is_active=True,
    ))

    db.add(PublicHoliday(name="Republic Day", date=date(2026, 1, 26), recurring=True))
    db.add(PublicHoliday(name="Independence Day", date=date(2026, 8, 15), recurring=True))
    db.add(PublicHoliday(name="Gandhi Jayanti", date=date(2026, 10, 2), recurring=True))
    db.add(LeaveRequest(
        employee_id=rahul.id,
        leave_type="planned",
        start_date=date(2026, 12, 12),
        end_date=date(2026, 12, 14),
        reason="Family event",
        status=LeaveStatus.approved,
    ))
    db.add(LeaveRequest(
        employee_id=employees[5].id,
        leave_type="planned",
        start_date=date(2026, 12, 20),
        end_date=date(2026, 12, 22),
        reason="Personal leave",
        status=LeaveStatus.pending,
    ))
    for employee in employees[:12]:
        db.add(WeeklyOff(
            employee_id=employee.id,
            year=2026,
            month=12,
            weekday=employee.weekly_off_preference,
        ))

    db.commit()
