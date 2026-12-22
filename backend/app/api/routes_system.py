"""Operación: copias de seguridad, exportación e historial de tareas."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_profile, not_found, user_today
from app.core.config import get_settings
from app.core.db import get_db
from app.models import AuditLog, BackupFile, InvestorProfile, JobRun
from app.services import backup_service, health_service
from app.services.core import audit

router = APIRouter(tags=["sistema"])


def _backup_out(b: BackupFile) -> dict:
    return {"id": b.id, "status": b.status, "detail": b.detail, "size_bytes": b.size_bytes, "rows": sum(b.row_counts.values()), "created_at": b.created_at,
            "restore": {"status": b.restore_status, "detail": b.restore_detail, "tested_at": b.restore_tested_at} if b.restore_tested_at else None}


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


@router.post("/backups/{backup_id}/test")
def test_backup(backup_id: uuid.UUID, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    """Ensaya la restauración de una copia en tablas temporales. No cambia ningún dato de la app."""
    row = db.get(BackupFile, backup_id)
    if row is None or row.status != "ok":
        raise not_found("Copia")
    row = backup_service.test_restore(db, get_settings(), row)
    audit(db, profile.user_id, "probar", "backup_files", str(row.id), {"resultado": row.restore_status})
    db.commit()
    return _backup_out(row)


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


@router.get("/system/health")
def system_health(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    """Revisión completa: qué funciona, qué falta y qué hacer."""
    return health_service.review(db, get_settings(), datetime.now(timezone.utc), user_today(profile))


@router.get("/activity")
def activity(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    """Últimos cambios registrados en la auditoría, sin su detalle."""
    rows = db.scalars(select(AuditLog).where(AuditLog.user_id == profile.user_id).order_by(AuditLog.id.desc()).limit(20))
    return [{"id": r.id, "action": r.action, "entity": r.entity, "created_at": r.created_at} for r in rows]
