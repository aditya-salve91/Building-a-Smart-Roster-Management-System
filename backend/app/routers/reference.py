from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, log_audit, require_roles
from app.models.core import (
    Brand, BrandOperatingRule, Employee, EmployeeAssignment, Pod, Process,
    ProcessOperatingRule, User,
)
from app.schemas import (
    AssignmentCreate, AssignmentOut, AssignmentUpdate,
    BrandCreate, BrandOut, BrandRuleOut, BrandRulePayload, BrandUpdate,
    PodCreate, PodOut, PodUpdate,
    ProcessCreate, ProcessOut, ProcessRuleOut, ProcessRulePayload, ProcessUpdate,
)

pod_router = APIRouter(prefix="/pods", tags=["Pods"])
brand_router = APIRouter(prefix="/brands", tags=["Brands"])
process_router = APIRouter(prefix="/processes", tags=["Processes"])
assignment_router = APIRouter(prefix="/assignments", tags=["Assignments"])


def _enrich_pod(db: Session, pod: Pod) -> PodOut:
    lead = db.get(Employee, pod.lead_employee_id) if pod.lead_employee_id else None
    emp_count = db.scalar(select(func.count()).select_from(Employee).where(Employee.pod_id == pod.id)) or 0
    return PodOut(
        id=pod.id,
        name=pod.name,
        description=pod.description,
        lead_employee_id=pod.lead_employee_id,
        is_active=pod.is_active,
        lead_name=lead.full_name if lead else None,
        employee_count=emp_count,
    )


def _enrich_brand(db: Session, brand: Brand) -> BrandOut:
    process_count = db.scalar(select(func.count()).select_from(Process).where(Process.brand_id == brand.id)) or 0
    rule = db.scalar(select(BrandOperatingRule).where(BrandOperatingRule.brand_id == brand.id))
    return BrandOut(
        id=brand.id,
        name=brand.name,
        description=brand.description,
        status=brand.status,
        process_count=process_count,
        operating_mode=rule.operating_mode if rule else "365",
        default_minimum_staffing=rule.default_minimum_staffing if rule else 1,
        custom_days=rule.custom_days if rule else None,
    )


def _enrich_process(db: Session, process: Process, brand_map: dict[int, str] | None = None) -> ProcessOut:
    brand_name = brand_map.get(process.brand_id) if brand_map is not None else None
    if brand_name is None:
        brand = db.get(Brand, process.brand_id)
        brand_name = brand.name if brand else None
    rule = db.scalar(select(ProcessOperatingRule).where(ProcessOperatingRule.process_id == process.id))
    return ProcessOut(
        id=process.id,
        name=process.name,
        description=process.description,
        brand_id=process.brand_id,
        minimum_staffing=process.minimum_staffing,
        maximum_staffing=process.maximum_staffing,
        required_hours=float(process.required_hours),
        priority=process.priority,
        status=process.status,
        brand_name=brand_name,
        operating_mode=rule.operating_mode if rule else None,
        custom_days=rule.custom_days if rule else None,
    )


def _enrich_assignment(
    db: Session,
    a: EmployeeAssignment,
    emp_map: dict[int, tuple[str, str]] | None = None,
    brand_map: dict[int, str] | None = None,
    proc_map: dict[int, str] | None = None,
) -> AssignmentOut:
    if emp_map is not None and a.employee_id in emp_map:
        emp_name, emp_code = emp_map[a.employee_id]
    else:
        emp = db.get(Employee, a.employee_id)
        emp_name, emp_code = (emp.full_name, emp.employee_code) if emp else (None, None)
    b_name = brand_map.get(a.brand_id) if brand_map is not None else (db.get(Brand, a.brand_id).name if db.get(Brand, a.brand_id) else None)
    p_name = proc_map.get(a.process_id) if proc_map is not None else (db.get(Process, a.process_id).name if db.get(Process, a.process_id) else None)
    return AssignmentOut(
        id=a.id,
        employee_id=a.employee_id,
        brand_id=a.brand_id,
        process_id=a.process_id,
        start_date=a.start_date,
        end_date=a.end_date,
        allocation_percentage=a.allocation_percentage,
        priority=a.priority,
        is_active=a.is_active,
        employee_name=emp_name,
        employee_code=emp_code,
        brand_name=b_name,
        process_name=p_name,
    )


# ── PODS ─────────────────────────────────────────────────────────────────────

@pod_router.get("", response_model=list[PodOut])
def pods(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [_enrich_pod(db, p) for p in db.scalars(select(Pod).order_by(Pod.name))]


@pod_router.get("/{pod_id}", response_model=PodOut)
def get_pod(pod_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    pod = db.get(Pod, pod_id)
    if not pod:
        raise HTTPException(404, "Pod not found")
    return _enrich_pod(db, pod)


@pod_router.post("", response_model=PodOut, status_code=status.HTTP_201_CREATED)
def create_pod(
    payload: PodCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    if db.scalar(select(Pod).where(Pod.name == payload.name)):
        raise HTTPException(409, "Pod name already exists")
    if payload.lead_employee_id and not db.get(Employee, payload.lead_employee_id):
        raise HTTPException(404, "Lead employee not found")
    pod = Pod(**payload.model_dump())
    db.add(pod)
    db.flush()
    log_audit(db, user, "create_pod", "pod", pod.id, f"Created pod {pod.name}")
    db.commit()
    db.refresh(pod)
    return _enrich_pod(db, pod)


@pod_router.put("/{pod_id}", response_model=PodOut)
def update_pod(
    pod_id: int,
    payload: PodUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    pod = db.get(Pod, pod_id)
    if not pod:
        raise HTTPException(404, "Pod not found")
    data = payload.model_dump(exclude_unset=True)
    if "lead_employee_id" in data and data["lead_employee_id"] is not None and not db.get(Employee, data["lead_employee_id"]):
        raise HTTPException(404, "Lead employee not found")
    for key, value in data.items():
        setattr(pod, key, value)
    log_audit(db, user, "update_pod", "pod", pod.id, f"Updated pod {pod.name}")
    db.commit()
    db.refresh(pod)
    return _enrich_pod(db, pod)


@pod_router.delete("/{pod_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pod(
    pod_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    pod = db.get(Pod, pod_id)
    if not pod:
        raise HTTPException(404, "Pod not found")
    pod.is_active = False
    log_audit(db, user, "deactivate_pod", "pod", pod.id, f"Deactivated pod {pod.name}")
    db.commit()


# ── BRANDS ───────────────────────────────────────────────────────────────────

@brand_router.get("", response_model=list[BrandOut])
def brands(search: str | None = None, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    query = select(Brand).order_by(Brand.name)
    if search:
        query = query.where(Brand.name.ilike(f"%{search}%"))
    return [_enrich_brand(db, b) for b in db.scalars(query)]


@brand_router.get("/{brand_id}", response_model=BrandOut)
def get_brand(brand_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    brand = db.get(Brand, brand_id)
    if not brand:
        raise HTTPException(404, "Brand not found")
    return _enrich_brand(db, brand)


@brand_router.post("", response_model=BrandOut, status_code=status.HTTP_201_CREATED)
def create_brand(
    payload: BrandCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    if db.scalar(select(Brand).where(Brand.name == payload.name)):
        raise HTTPException(409, "Brand name already exists")
    brand = Brand(**payload.model_dump())
    db.add(brand)
    db.flush()
    db.add(BrandOperatingRule(brand_id=brand.id, operating_mode="365", default_minimum_staffing=1))
    log_audit(db, user, "create_brand", "brand", brand.id, f"Created brand {brand.name}")
    db.commit()
    db.refresh(brand)
    return _enrich_brand(db, brand)


@brand_router.put("/{brand_id}", response_model=BrandOut)
def update_brand(
    brand_id: int,
    payload: BrandUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    brand = db.get(Brand, brand_id)
    if not brand:
        raise HTTPException(404, "Brand not found")
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] != brand.name:
        if db.scalar(select(Brand).where(Brand.name == data["name"], Brand.id != brand_id)):
            raise HTTPException(409, "Brand name already exists")
    for key, value in data.items():
        setattr(brand, key, value)
    log_audit(db, user, "update_brand", "brand", brand.id, f"Updated brand {brand.name}")
    db.commit()
    db.refresh(brand)
    return _enrich_brand(db, brand)


@brand_router.delete("/{brand_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_brand(
    brand_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    brand = db.get(Brand, brand_id)
    if not brand:
        raise HTTPException(404, "Brand not found")
    brand.status = "inactive"
    log_audit(db, user, "deactivate_brand", "brand", brand.id, f"Deactivated brand {brand.name}")
    db.commit()


@brand_router.get("/{brand_id}/rules", response_model=BrandRuleOut)
def get_brand_rule(brand_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    brand = db.get(Brand, brand_id)
    if not brand:
        raise HTTPException(404, "Brand not found")
    rule = db.scalar(select(BrandOperatingRule).where(BrandOperatingRule.brand_id == brand_id))
    if not rule:
        rule = BrandOperatingRule(brand_id=brand_id, operating_mode="365", default_minimum_staffing=1)
        db.add(rule)
        db.commit()
        db.refresh(rule)
    return rule


@brand_router.put("/{brand_id}/rules", response_model=BrandRuleOut)
def update_brand_rule(
    brand_id: int,
    payload: BrandRulePayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    brand = db.get(Brand, brand_id)
    if not brand:
        raise HTTPException(404, "Brand not found")
    rule = db.scalar(select(BrandOperatingRule).where(BrandOperatingRule.brand_id == brand_id))
    if not rule:
        rule = BrandOperatingRule(brand_id=brand_id, **payload.model_dump())
        db.add(rule)
    else:
        for key, value in payload.model_dump().items():
            setattr(rule, key, value)
    log_audit(db, user, "update_brand_rule", "brand", brand_id, f"Set mode={payload.operating_mode}")
    db.commit()
    db.refresh(rule)
    return rule


# ── PROCESSES ────────────────────────────────────────────────────────────────

@process_router.get("", response_model=list[ProcessOut])
def processes(brand_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    query = select(Process).order_by(Process.name)
    if brand_id:
        query = query.where(Process.brand_id == brand_id)
    brand_map = {b.id: b.name for b in db.scalars(select(Brand))}
    return [_enrich_process(db, p, brand_map) for p in db.scalars(query)]


@process_router.get("/{process_id}", response_model=ProcessOut)
def get_process(process_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    process = db.get(Process, process_id)
    if not process:
        raise HTTPException(404, "Process not found")
    return _enrich_process(db, process)


@process_router.post("", response_model=ProcessOut, status_code=status.HTTP_201_CREATED)
def create_process(
    payload: ProcessCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    if not db.get(Brand, payload.brand_id):
        raise HTTPException(404, "Referenced brand not found")
    process = Process(**payload.model_dump())
    db.add(process)
    db.flush()
    db.add(ProcessOperatingRule(process_id=process.id, operating_mode="365", custom_days=None))
    log_audit(db, user, "create_process", "process", process.id, f"Created process {process.name}")
    db.commit()
    db.refresh(process)
    return _enrich_process(db, process)


@process_router.put("/{process_id}", response_model=ProcessOut)
def update_process(
    process_id: int,
    payload: ProcessUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    process = db.get(Process, process_id)
    if not process:
        raise HTTPException(404, "Process not found")
    data = payload.model_dump(exclude_unset=True)
    if "brand_id" in data and data["brand_id"] is not None and not db.get(Brand, data["brand_id"]):
        raise HTTPException(404, "Referenced brand not found")
    for key, value in data.items():
        setattr(process, key, value)
    log_audit(db, user, "update_process", "process", process.id, f"Updated process {process.name}")
    db.commit()
    db.refresh(process)
    return _enrich_process(db, process)


@process_router.delete("/{process_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_process(
    process_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    process = db.get(Process, process_id)
    if not process:
        raise HTTPException(404, "Process not found")
    process.status = "inactive"
    log_audit(db, user, "deactivate_process", "process", process.id, f"Deactivated process {process.name}")
    db.commit()


@process_router.get("/{process_id}/rules", response_model=ProcessRuleOut)
def get_process_rule(process_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    process = db.get(Process, process_id)
    if not process:
        raise HTTPException(404, "Process not found")
    rule = db.scalar(select(ProcessOperatingRule).where(ProcessOperatingRule.process_id == process_id))
    if not rule:
        rule = ProcessOperatingRule(process_id=process_id, operating_mode="365", custom_days=None)
        db.add(rule)
        db.commit()
        db.refresh(rule)
    return rule


@process_router.put("/{process_id}/rules", response_model=ProcessRuleOut)
def update_process_rule(
    process_id: int,
    payload: ProcessRulePayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    process = db.get(Process, process_id)
    if not process:
        raise HTTPException(404, "Process not found")
    rule = db.scalar(select(ProcessOperatingRule).where(ProcessOperatingRule.process_id == process_id))
    if not rule:
        rule = ProcessOperatingRule(process_id=process_id, **payload.model_dump())
        db.add(rule)
    else:
        for key, value in payload.model_dump().items():
            setattr(rule, key, value)
    log_audit(db, user, "update_process_rule", "process", process_id, f"Set mode={payload.operating_mode}")
    db.commit()
    db.refresh(rule)
    return rule


# ── ASSIGNMENTS ──────────────────────────────────────────────────────────────

@assignment_router.get("", response_model=list[AssignmentOut])
def assignments(
    employee_id: int | None = None,
    brand_id: int | None = None,
    process_id: int | None = None,
    active_only: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    query = select(EmployeeAssignment)
    if employee_id:
        query = query.where(EmployeeAssignment.employee_id == employee_id)
    if brand_id:
        query = query.where(EmployeeAssignment.brand_id == brand_id)
    if process_id:
        query = query.where(EmployeeAssignment.process_id == process_id)
    if active_only:
        query = query.where(EmployeeAssignment.is_active == True)
    emp_map = {e.id: (e.full_name, e.employee_code) for e in db.scalars(select(Employee))}
    brand_map = {b.id: b.name for b in db.scalars(select(Brand))}
    proc_map = {p.id: p.name for p in db.scalars(select(Process))}
    return [_enrich_assignment(db, a, emp_map, brand_map, proc_map) for a in db.scalars(query.order_by(EmployeeAssignment.priority, EmployeeAssignment.start_date.desc()))]


@assignment_router.post("", response_model=AssignmentOut, status_code=status.HTTP_201_CREATED)
def create_assignment(
    payload: AssignmentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    if not db.get(Employee, payload.employee_id):
        raise HTTPException(404, "Employee not found")
    if not db.get(Brand, payload.brand_id):
        raise HTTPException(404, "Brand not found")
    process = db.get(Process, payload.process_id)
    if not process:
        raise HTTPException(404, "Process not found")
    if process.brand_id != payload.brand_id:
        raise HTTPException(422, "Selected process does not belong to the selected brand")
    if payload.end_date and payload.end_date < payload.start_date:
        raise HTTPException(422, "End date cannot be before start date")
    assignment = EmployeeAssignment(**payload.model_dump())
    db.add(assignment)
    try:
        db.flush()
    except Exception as exc:
        db.rollback()
        raise HTTPException(409, "Assignment already exists or references invalid records") from exc
    log_audit(db, user, "create_assignment", "assignment", assignment.id, f"Assigned emp={payload.employee_id} to brand={payload.brand_id}/proc={payload.process_id}")
    db.commit()
    db.refresh(assignment)
    return _enrich_assignment(db, assignment)


@assignment_router.put("/{assignment_id}", response_model=AssignmentOut)
def update_assignment(
    assignment_id: int,
    payload: AssignmentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    assignment = db.get(EmployeeAssignment, assignment_id)
    if not assignment:
        raise HTTPException(404, "Assignment not found")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(assignment, key, value)
    if assignment.end_date and assignment.end_date < assignment.start_date:
        raise HTTPException(422, "End date cannot be before start date")
    log_audit(db, user, "update_assignment", "assignment", assignment.id, f"Updated assignment {assignment.id}")
    db.commit()
    db.refresh(assignment)
    return _enrich_assignment(db, assignment)


@assignment_router.delete("/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    assignment = db.get(EmployeeAssignment, assignment_id)
    if not assignment:
        raise HTTPException(404, "Assignment not found")
    log_audit(db, user, "delete_assignment", "assignment", assignment.id, f"Deleted assignment {assignment.id}")
    db.delete(assignment)
    db.commit()
