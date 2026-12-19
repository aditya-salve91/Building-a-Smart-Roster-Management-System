from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import log_audit, require_roles
from app.models.core import ExportHistory, Roster, User
from app.services.export_service import build_roster_csv, build_roster_excel

router = APIRouter(tags=["Roster Exports"])


def _get_roster(db: Session, roster_id: int) -> Roster:
    roster = db.get(Roster, roster_id)
    if not roster:
        raise HTTPException(404, "Roster not found")
    return roster


def _record_export(db: Session, roster_id: int, user: User, export_format: str) -> ExportHistory:
    record = ExportHistory(
        roster_id=roster_id,
        requested_by=user.id,
        export_format=export_format,
        status="completed",
    )
    db.add(record)
    log_audit(db, user, "export_roster", "roster", roster_id, export_format)
    db.commit()
    db.refresh(record)
    return record


@router.get("/rosters/{roster_id}/export/csv")
def export_roster_csv(
    roster_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    roster = _get_roster(db, roster_id)
    content = build_roster_csv(db, roster)
    _record_export(db, roster.id, user, "csv")
    filename = f"roster-{roster.year}-{roster.month:02d}.csv"
    return StreamingResponse(
        BytesIO(content),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/rosters/{roster_id}/export/excel")
def export_roster_excel(
    roster_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    roster = _get_roster(db, roster_id)
    content = build_roster_excel(db, roster)
    _record_export(db, roster.id, user, "excel")
    filename = f"roster-{roster.year}-{roster.month:02d}.xlsx"
    return StreamingResponse(
        BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/rosters/{roster_id}/export/google-sheets")
def export_roster_google_sheets(
    roster_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    _get_roster(db, roster_id)
    record = ExportHistory(
        roster_id=roster_id,
        requested_by=user.id,
        export_format="google_sheets",
        status="disabled",
        error_message="Google Sheets export is disabled to prevent roster data being sent to a third party.",
    )
    db.add(record)
    db.commit()
    raise HTTPException(
        501,
        "Google Sheets export is disabled. Configure an approved data-sharing integration before enabling it.",
    )


@router.get("/exports/{export_id}/status")
def export_status(
    export_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "operations_manager")),
):
    record = db.get(ExportHistory, export_id)
    if not record:
        raise HTTPException(404, "Export record not found")
    return {
        "id": record.id,
        "roster_id": record.roster_id,
        "format": record.export_format,
        "status": record.status,
        "spreadsheet_url": record.spreadsheet_url,
        "error_message": record.error_message,
        "created_at": record.created_at,
    }
