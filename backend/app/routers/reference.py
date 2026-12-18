from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models.core import Brand, EmployeeAssignment, Pod, Process

router = APIRouter(tags=["Reference Data"])

pod_router = APIRouter(prefix="/api/pods", tags=["Pods"])
brand_router = APIRouter(prefix="/api/brands", tags=["Brands"])
process_router = APIRouter(prefix="/api/processes", tags=["Processes"])
assignment_router = APIRouter(prefix="/api/assignments", tags=["Assignments"])


@pod_router.get("")
def pods(db: Session = Depends(get_db)):
    return list(db.scalars(select(Pod).order_by(Pod.name)))

@pod_router.post("", status_code=status.HTTP_201_CREATED)
def create_pod(payload: dict, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager"))):
    pod = Pod(name=payload["name"], description=payload.get("description"), lead_employee_id=payload.get("lead_employee_id"), is_active=payload.get("is_active", True))
    db.add(pod); db.commit(); db.refresh(pod)
    return pod


@brand_router.get("")
def brands(db: Session = Depends(get_db)):
    return list(db.scalars(select(Brand).order_by(Brand.name)))

@brand_router.post("", status_code=status.HTTP_201_CREATED)
def create_brand(payload: dict, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager"))):
    brand = Brand(name=payload["name"], description=payload.get("description"), status=payload.get("status", "active"))
    db.add(brand); db.commit(); db.refresh(brand)
    return brand


@process_router.get("")
def processes(db: Session = Depends(get_db), brand_id: int | None = None):
    query = select(Process)
    if brand_id:
        query = query.where(Process.brand_id == brand_id)
    return list(db.scalars(query.order_by(Process.name)))

@process_router.post("", status_code=status.HTTP_201_CREATED)
def create_process(payload: dict, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager"))):
    process = Process(**payload)
    db.add(process); db.commit(); db.refresh(process)
    return process


@assignment_router.get("")
def assignments(db: Session = Depends(get_db), employee_id: int | None = None, brand_id: int | None = None):
    query = select(EmployeeAssignment)
    if employee_id:
        query = query.where(EmployeeAssignment.employee_id == employee_id)
    if brand_id:
        query = query.where(EmployeeAssignment.brand_id == brand_id)
    return list(db.scalars(query))

@assignment_router.post("", status_code=status.HTTP_201_CREATED)
def create_assignment(payload: dict, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager"))):
    assignment = EmployeeAssignment(**payload)
    db.add(assignment)
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(409, "Assignment already exists or references invalid records") from exc
    db.refresh(assignment)
    return assignment
