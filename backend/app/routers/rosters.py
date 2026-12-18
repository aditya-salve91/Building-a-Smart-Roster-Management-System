from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models.core import Roster, RosterConflict, RosterEntry, RosterStatus, RosterVersion
from app.schemas import RosterGenerate, RosterOut, RosterEntryOut, RosterDetail, ConflictOut
from app.services.coverage_validator import validate_roster
from app.services.roster_generator import generate_roster

router = APIRouter(prefix="/api/rosters", tags=["Rosters"])


@router.post("/generate", response_model=RosterDetail)
def generate(payload: RosterGenerate, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager"))):
    existing = db.scalar(select(Roster).where(Roster.year == payload.year, Roster.month == payload.month, Roster.pod_id == payload.pod_id, Roster.brand_id == payload.brand_id))
    if existing and existing.status == RosterStatus.published:
        raise HTTPException(409, "Published roster is protected; create an authorised change request")
    if existing:
        db.query(RosterEntry).filter(RosterEntry.roster_id == existing.id).delete(synchronize_session=False)
        db.query(RosterConflict).filter(RosterConflict.roster_id == existing.id).delete(synchronize_session=False)
        db.delete(existing)
        db.commit()
    roster = generate_roster(db, payload.year, payload.month, payload.pod_id, payload.brand_id)

    validate_roster(db, roster.id)
    entries = list(db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster.id)))
    conflicts = list(db.scalars(select(RosterConflict).where(RosterConflict.roster_id == roster.id)))
    return RosterDetail.model_validate({**roster.__dict__, "entries": entries, "conflicts": conflicts})


@router.get("", response_model=list[RosterOut])
def list_rosters(db: Session = Depends(get_db), year: int | None = None, month: int | None = None):
    query = select(Roster)
    if year:
        query = query.where(Roster.year == year)
    if month:
        query = query.where(Roster.month == month)
    return list(db.scalars(query.order_by(Roster.generated_at.desc())))


@router.get("/{roster_id}", response_model=RosterDetail)
def get_roster(roster_id: int, db: Session = Depends(get_db)):
    roster = db.get(Roster, roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    entries = list(db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster_id)))
    conflicts = list(db.scalars(select(RosterConflict).where(RosterConflict.roster_id == roster_id)))
    return RosterDetail.model_validate({**roster.__dict__, "entries": entries, "conflicts": conflicts})


@router.put("/entries/{entry_id}", response_model=RosterEntryOut)
def edit_entry(entry_id: int, payload: dict, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager"))):
    entry = db.get(RosterEntry, entry_id)
    if not entry:
        raise HTTPException(404, "Roster entry not found")
    roster = db.get(Roster, entry.roster_id)
    if roster.status == RosterStatus.published:
        raise HTTPException(409, "Published roster changes require approval")
    for key in ("employee_id", "brand_id", "process_id", "shift_start", "shift_end", "status"):
        if key in payload:
            setattr(entry, key, payload[key])
    db.commit(); db.refresh(entry)
    validate_roster(db, entry.roster_id)
    return entry


@router.post("/{roster_id}/validate")
def validate(roster_id: int, db: Session = Depends(get_db)):
    conflicts = validate_roster(db, roster_id)
    return {"roster_id": roster_id, "conflict_count": len(conflicts), "conflicts": conflicts}


@router.post("/{roster_id}/publish", response_model=RosterOut)
def publish(roster_id: int, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager"))):
    roster = db.get(Roster, roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    conflicts = list(db.scalars(select(RosterConflict).where(
        RosterConflict.roster_id == roster_id,
        RosterConflict.resolution_status == "unresolved",
        RosterConflict.severity == "critical",
    )))
    if conflicts:
        raise HTTPException(409, "Resolve critical conflicts before publishing")
    roster.status = RosterStatus.published
    roster.published_at = datetime.utcnow()
    snapshot_entries = list(db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster_id)))
    import json
    snapshot = json.dumps([{"date": str(e.date), "employee_id": e.employee_id, "brand_id": e.brand_id, "process_id": e.process_id} for e in snapshot_entries])
    db.add(RosterVersion(roster_id=roster_id, version_number=1, snapshot_json=snapshot))
    db.commit(); db.refresh(roster)
    return roster


@router.get("/conflicts/all", response_model=list[ConflictOut])
def conflicts(db: Session = Depends(get_db), severity: str | None = None, resolution_status: str | None = None):
    query = select(RosterConflict)
    if severity:
        query = query.where(RosterConflict.severity == severity)
    if resolution_status:
        query = query.where(RosterConflict.resolution_status == resolution_status)
    return list(db.scalars(query.order_by(RosterConflict.date)))


@router.post("/conflicts/{conflict_id}/resolve", response_model=ConflictOut)
def resolve_conflict(conflict_id: int, db: Session = Depends(get_db), _: object = Depends(require_roles("admin", "operations_manager"))):
    conflict = db.get(RosterConflict, conflict_id)
    if not conflict:
        raise HTTPException(404, "Conflict not found")
    conflict.resolution_status = "resolved"
    db.commit(); db.refresh(conflict)
    return conflict
