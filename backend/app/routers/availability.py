from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models.core import CompOff, Employee, LeaveRequest, LeaveStatus, PublicHoliday
from app.schemas import LeaveCreate, LeaveOut, HolidayCreate, HolidayOut

leaves_router = APIRouter(prefix="/api/leaves", tags=["Leaves"])
holidays_router = APIRouter(prefix="/api/holidays", tags=["Holidays"])
comp_off_router = APIRouter(prefix="/api/comp-offs", tags=["Comp-Offs"])


@leaves_router.get("", response_model=list[LeaveOut])
def list_leaves(db: Session = Depends(get_db), employee_id: int | None = None, status_filter: str | None = None):
    query = select(LeaveRequest)
    if employee_id:
        query = query.where(LeaveRequest.employee_id == employee_id)
    if status_filter:
        query = query.where(LeaveRequest.status == LeaveStatus(status_filter))
    return list(db.scalars(query.order_by(LeaveRequest.start_date.desc())))


@leaves_router.post("", response_model=LeaveOut, status_code=status.HTTP_201_CREATED)
def create_leave(payload: LeaveCreate, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager", "employee"))):
    if payload.end_date < payload.start_date:
        raise HTTPException(422, "Leave end date cannot be before start date")
    if not db.get(Employee, payload.employee_id):
        raise HTTPException(404, "Employee not found")
    leave = LeaveRequest(**payload.model_dump(), status=LeaveStatus.pending)
    db.add(leave); db.commit(); db.refresh(leave)
    return leave


@leaves_router.post("/{leave_id}/approve", response_model=LeaveOut)
def approve_leave(leave_id: int, db: Session = Depends(get_db), user=Depends(require_roles("admin", "operations_manager", "pod_lead"))):
    leave = db.get(LeaveRequest, leave_id)
    if not leave:
        raise HTTPException(404, "Leave request not found")
    leave.status = LeaveStatus.approved
    leave.approved_by = user.id
    db.commit(); db.refresh(leave)
    return leave


@leaves_router.post("/{leave_id}/reject", response_model=LeaveOut)
def reject_leave(leave_id: int, db: Session = Depends(get_db), user=Depends(require_roles("admin", "operations_manager", "pod_lead"))):
    leave = db.get(LeaveRequest, leave_id)
    if not leave:
        raise HTTPException(404, "Leave request not found")
    leave.status = LeaveStatus.rejected
    leave.approved_by = user.id
    db.commit(); db.refresh(leave)
    return leave


@holidays_router.get("", response_model=list[HolidayOut])
def holidays(db: Session = Depends(get_db)):
    return list(db.scalars(select(PublicHoliday).order_by(PublicHoliday.date)))

@holidays_router.post("", response_model=HolidayOut, status_code=status.HTTP_201_CREATED)
def create_holiday(payload: HolidayCreate, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager"))):
    holiday = PublicHoliday(**payload.model_dump())
    db.add(holiday); db.commit(); db.refresh(holiday)
    return holiday


@comp_off_router.get("")
def comp_offs(db: Session = Depends(get_db), employee_id: int | None = None):
    query = select(CompOff)
    if employee_id:
        query = query.where(CompOff.employee_id == employee_id)
    return list(db.scalars(query))
