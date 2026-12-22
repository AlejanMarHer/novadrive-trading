"""Operación: copias de seguridad, exportación e historial de tareas."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_profile, not_found
from app.core.config import get_settings
from app.core.db import get_db
from app.models import BackupFile, InvestorProfile, JobRun
from app.services import backup_service
from app.services.core import audit

router = APIRouter(tags=["sistema"])


def _backup_out(b: BackupFile) -> dict:
    return {"id": b.id, "status": b.status, "detail": b.detail, "size_bytes": b.size_bytes, "rows": sum(b.row_counts.values()), "created_at": b.created_at}


@router.get("/backups")
def list_backups(_: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    return [_backup_out(b) for b in db.scalars(select(BackupFile).order_by(BackupFile.created_at.desc()).limit(20))]


@router.post("/backups", status_code=201)
def create_backup(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    row = backup_service.run(db, get_settings())
    if row.status != "ok":
        raise HTTPException(status_code=503, detail={"code": "backup_failed", "message": f"No se pudo hacer la copia: {row.detail}"})
    audit(db, profile.user_id, "crear", "backup_files", str(row.id), {})
    db.commit()
    return _backup_out(row)


@router.get("/backups/{backup_id}/file")
def download_backup(backup_id: uuid.UUID, _: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    """Archivo cifrado, tal como está guardado. Solo se abre con BACKUP_ENCRYPTION_KEY."""
    row = db.get(BackupFile, backup_id)
    if row is None or row.status != "ok":
        raise not_found("Copia")
    try:
        body = backup_service.store_get(row.pathname)
    except Exception as exc:
        raise HTTPException(status_code=503, detail={"code": "storage_down", "message": "El almacén no respondió. Intenta más tarde."}) from exc
    return Response(body, media_type="application/octet-stream", headers={"Cache-Control": "no-store"})


@router.get("/export")
def export_data(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    """Todos tus datos en JSON legible."""
    audit(db, profile.user_id, "exportar", "todos", None, {})
    db.commit()
    return backup_service.snapshot(db)


@router.get("/job-runs")
def job_runs(_: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    rows = db.scalars(select(JobRun).order_by(JobRun.started_at.desc()).limit(30))
    return [{"id": r.id, "kind": r.kind, "status": r.status, "detail": r.detail, "started_at": r.started_at, "finished_at": r.finished_at} for r in rows]
