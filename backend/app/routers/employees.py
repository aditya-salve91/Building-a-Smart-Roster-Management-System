from math import ceil
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models.core import Employee, EmployeeAssignment, EmploymentStatus, Pod
from app.schemas import EmployeeCreate, EmployeeOut, Paginated

router = APIRouter(prefix="/api/employees", tags=["Employees"])


@router.get("", response_model=Paginated[EmployeeOut])
def list_employees(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = None,
    pod_id: int | None = None,
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    _: object = Depends(require_roles("admin", "operations_manager", "pod_lead")),
):
    query = select(Employee)
    count_query = select(func.count()).select_from(Employee)
    if search:
        term = f"%{search}%"
        query = query.where((Employee.full_name.ilike(term)) | (Employee.employee_code.ilike(term)))
        count_query = count_query.where((Employee.full_name.ilike(term)) | (Employee.employee_code.ilike(term)))
    if pod_id:
        query = query.where(Employee.pod_id == pod_id)
        count_query = count_query.where(Employee.pod_id == pod_id)
    if status_filter:
        query = query.where(Employee.employment_status == EmploymentStatus(status_filter))
        count_query = count_query.where(Employee.employment_status == EmploymentStatus(status_filter))
    total = db.scalar(count_query) or 0
    items = list(db.scalars(query.order_by(Employee.full_name).offset((page - 1) * page_size).limit(page_size)))
    return Paginated(items=items, total=total, page=page, page_size=page_size)


@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(employee_id: int, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager", "pod_lead", "employee"))):
    employee = db.get(Employee, employee_id)
    if not employee:
        raise HTTPException(404, "Employee not found")
    return employee


@router.post("", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
def create_employee(payload: EmployeeCreate, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager"))):
    if db.scalar(select(Employee).where((Employee.employee_code == payload.employee_code) | (Employee.email == payload.email))):
        raise HTTPException(409, "Employee code or email already exists")
    employee = Employee(**payload.model_dump())
    db.add(employee)
    db.flush()
    db.commit()
    db.refresh(employee)
    return employee


@router.put("/{employee_id}", response_model=EmployeeOut)
def update_employee(employee_id: int, payload: EmployeeCreate, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager"))):
    employee = db.get(Employee, employee_id)
    if not employee:
        raise HTTPException(404, "Employee not found")
    for key, value in payload.model_dump().items():
        setattr(employee, key, value)
    db.commit()
    db.refresh(employee)
    return employee


@router.delete("/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_employee(employee_id: int, db: Session = Depends(get_db), _: object = Depends(require_roles("admin"))):
    employee = db.get(Employee, employee_id)
    if not employee:
        raise HTTPException(404, "Employee not found")
    employee.employment_status = EmploymentStatus.inactive
    db.commit()
