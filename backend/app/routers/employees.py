from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, log_audit, require_roles
from app.models.core import Employee, EmploymentStatus, Pod, User
from app.schemas import EmployeeCreate, EmployeeOut, EmployeeUpdate, Paginated

router = APIRouter(prefix="/employees", tags=["Employees"])


def _enrich_employee(db: Session, emp: Employee, pod_map: dict[int, str] | None = None) -> EmployeeOut:
    pod_name = None
    if emp.pod_id:
        if pod_map is not None:
            pod_name = pod_map.get(emp.pod_id)
        else:
            pod = db.get(Pod, emp.pod_id)
            pod_name = pod.name if pod else None
    return EmployeeOut(
        id=emp.id,
        employee_code=emp.employee_code,
        full_name=emp.full_name,
        email=emp.email,
        phone=emp.phone,
        pod_id=emp.pod_id,
        pod_lead_id=emp.pod_lead_id,
        joining_date=emp.joining_date,
        employment_status=emp.employment_status.value,
        designation=emp.designation,
        weekly_off_preference=emp.weekly_off_preference,
        max_working_days=emp.max_working_days,
        max_daily_hours=float(emp.max_daily_hours),
        skills=emp.skills,
        pod_name=pod_name,
    )


@router.get("", response_model=Paginated[EmployeeOut])
def list_employees(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = None,
    pod_id: int | None = None,
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    query = select(Employee)
    count_query = select(func.count()).select_from(Employee)
    if search:
        term = f"%{search}%"
        cond = (Employee.full_name.ilike(term)) | (Employee.employee_code.ilike(term)) | (Employee.email.ilike(term))
        query = query.where(cond)
        count_query = count_query.where(cond)
    if pod_id:
        query = query.where(Employee.pod_id == pod_id)
        count_query = count_query.where(Employee.pod_id == pod_id)
    if status_filter:
        try:
            emp_status = EmploymentStatus(status_filter.lower())
        except ValueError:
            raise HTTPException(422, f"Invalid employment status: {status_filter}")
        query = query.where(Employee.employment_status == emp_status)
        count_query = count_query.where(Employee.employment_status == emp_status)
    total = db.scalar(count_query) or 0
    rows = list(db.scalars(query.order_by(Employee.full_name).offset((page - 1) * page_size).limit(page_size)))
    pod_map = {p.id: p.name for p in db.scalars(select(Pod))}
    return Paginated(items=[_enrich_employee(db, e, pod_map) for e in rows], total=total, page=page, page_size=page_size)


@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = db.get(Employee, employee_id)
    if not employee:
        raise HTTPException(404, "Employee not found")
    if user.role.value == "employee" and employee.email != user.email:
        raise HTTPException(403, "Employees can only view their own profile")
    return _enrich_employee(db, employee)


@router.post("", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    if db.scalar(select(Employee).where((Employee.employee_code == payload.employee_code) | (Employee.email == str(payload.email)))):
        raise HTTPException(409, "Employee code or email already exists")
    if payload.pod_id is not None and not db.get(Pod, payload.pod_id):
        raise HTTPException(404, "Referenced pod not found")
    data = payload.model_dump()
    data["employment_status"] = EmploymentStatus(data["employment_status"])
    employee = Employee(**data)
    db.add(employee)
    db.flush()
    log_audit(db, user, "create_employee", "employee", employee.id, f"Created {employee.employee_code} ({employee.full_name})")
    db.commit()
    db.refresh(employee)
    return _enrich_employee(db, employee)


@router.put("/{employee_id}", response_model=EmployeeOut)
def update_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    employee = db.get(Employee, employee_id)
    if not employee:
        raise HTTPException(404, "Employee not found")
    data = payload.model_dump(exclude_unset=True)
    if "employee_code" in data and data["employee_code"] != employee.employee_code:
        if db.scalar(select(Employee).where(Employee.employee_code == data["employee_code"], Employee.id != employee_id)):
            raise HTTPException(409, "Employee code already exists")
    if "email" in data and str(data["email"]) != employee.email:
        if db.scalar(select(Employee).where(Employee.email == str(data["email"]), Employee.id != employee_id)):
            raise HTTPException(409, "Email already exists")
    if "pod_id" in data and data["pod_id"] is not None and not db.get(Pod, data["pod_id"]):
        raise HTTPException(404, "Referenced pod not found")
    if "employment_status" in data and data["employment_status"] is not None:
        data["employment_status"] = EmploymentStatus(data["employment_status"])
    for key, value in data.items():
        setattr(employee, key, value)
    log_audit(db, user, "update_employee", "employee", employee.id, f"Updated fields: {', '.join(data.keys())}")
    db.commit()
    db.refresh(employee)
    return _enrich_employee(db, employee)


@router.delete("/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    employee = db.get(Employee, employee_id)
    if not employee:
        raise HTTPException(404, "Employee not found")
    employee.employment_status = EmploymentStatus.inactive
    log_audit(db, user, "deactivate_employee", "employee", employee.id, f"Deactivated {employee.employee_code}")
    db.commit()
