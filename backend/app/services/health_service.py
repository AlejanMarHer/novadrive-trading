"""Revisión de salud: reúne en un solo lugar qué funciona, qué falta y qué hacer en cada caso.

Estados: ok | aviso (conviene mirarlo) | problema (algo dejó de funcionar) | opcional (no está configurado y no hace falta).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import AlertDelivery, BackupFile, Job, SourceHealth
from app.services import backup_service, lab_data, market_service

WORKER_KEY = "worker"
WORKER_LATE = timedelta(hours=2)  # el reloj corre cada 30 minutos
BACKUP_LATE = timedelta(days=9)  # las copias son semanales
RESTORE_LATE = timedelta(days=45)  # la prueba de restauración es mensual
SOURCE_LATE = timedelta(days=3)
DB_LIMIT = 500 * 1024 * 1024  # plan gratuito de Supabase (docs/costos.md)
LEVELS = ("ok", "opcional", "aviso", "problema")


def heartbeat_ok(db: Session, now: datetime) -> tuple[bool, datetime | None]:
    row = db.get(SourceHealth, WORKER_KEY)
    beat = row.last_success_at if row else None
    return bool(beat and now - beat < WORKER_LATE), beat


def _check(key: str, label: str, status: str, message: str, link: str | None = None) -> dict:
    return {"key": key, "label": label, "status": status, "message": message, "link": link}


def _worker(db: Session, now: datetime) -> dict:
    ok, beat = heartbeat_ok(db, now)
    label = "Tareas automáticas"
    if ok:
        return _check("tareas", label, "ok", "Corren cada 30 minutos.")
    if beat is None:
        return _check("tareas", label, "aviso", "Todavía no ha corrido ninguna. La primera llega en unos 30 minutos.")
    return _check("tareas", label, "problema", "Hace más de 2 horas que no corren: los datos y los avisos pueden estar atrasados. Revisa en Vercel el proyecto de la API.")


def _failures(db: Session, now: datetime) -> dict:
    n = db.scalar(select(func.count()).select_from(Job).where(Job.status == "fallida", Job.finished_at > now - timedelta(days=2)))
    if n:
        return _check("fallas", "Tareas con error", "aviso", f"{n} tarea(s) no se pudieron completar en los últimos 2 días. Mira el detalle en «Ver últimas tareas».")
    return _check("fallas", "Tareas con error", "ok", "Ninguna en los últimos 2 días.")


def _sources(db: Session, now: datetime, today: date) -> dict:
    views = [s for s in market_service.sources_view(db, today) if s["key"] != "banrep"]  # esa se carga a mano
    down = [s["label"] for s in views if s["failures"] and (s["last_success_at"] is None or now - s["last_success_at"] > SOURCE_LATE)]
    late = [s["label"] for s in views if s["status"] != "vigente" and s["label"] not in down]
    if down:
        return _check("fuentes", "Fuentes oficiales", "problema", f"Sin respuesta hace varios días: {'; '.join(down)}. La app sigue con el último dato guardado y su fecha.", "#fuentes")
    if late:
        return _check("fuentes", "Fuentes oficiales", "aviso", f"Con datos por actualizar: {'; '.join(late)}.", "#fuentes")
    return _check("fuentes", "Fuentes oficiales", "ok", "Todas al día.")


def _lab(db: Session, now: datetime) -> dict | None:
    if not lab_data.enabled(db):
        return None
    late = [s for s in lab_data.SYMBOLS if lab_data.freshness(lab_data.last_open(db, s, "5m"), now) in ("desactualizada", "sin_datos")]
    if late:
        return _check("laboratorio", "Precios del laboratorio", "aviso", f"Sin precios recientes de {' y '.join(late)}. No se emiten señales hasta que vuelvan.")
    return _check("laboratorio", "Precios del laboratorio", "ok", "Bitcoin y Ethereum al día.")


def _backups(db: Session, settings: Settings, now: datetime) -> list[dict]:
    copy, test = "Copias de seguridad", "Prueba de restauración"
    if not (settings.backup_encryption_key and backup_service.storage_ready()):
        return [_check("copias", copy, "aviso", "No están configuradas. Mientras tanto, descarga tus datos de vez en cuando.", "#copias")]
    last = db.scalar(select(func.max(BackupFile.created_at)).where(BackupFile.status == "ok"))
    if last is None:
        return [_check("copias", copy, "aviso", "Todavía no hay ninguna. Se hace una por semana, o puedes hacerla ahora.", "#copias")]
    out = [
        _check("copias", copy, "ok", "La última tiene menos de 9 días.") if now - last < BACKUP_LATE
        else _check("copias", copy, "problema", "Hace más de 9 días que no se guarda una copia. Haz una ahora y mira qué error aparece.", "#copias")
    ]
    tested = db.scalars(select(BackupFile).where(BackupFile.restore_tested_at.is_not(None)).order_by(BackupFile.restore_tested_at.desc()).limit(1)).first()
    if tested is None:
        out.append(_check("restauracion", test, "aviso", "Aún no se ha probado abrir una copia. Se hace sola una vez al mes, o puedes probarla ahora.", "#copias"))
    elif tested.restore_status != "ok":
        out.append(_check("restauracion", test, "problema", f"La última prueba falló: {tested.restore_detail}.", "#copias"))
    elif now - tested.restore_tested_at > RESTORE_LATE:
        out.append(_check("restauracion", test, "aviso", "Hace más de 45 días que no se prueba una copia.", "#copias"))
    else:
        out.append(_check("restauracion", test, "ok", "La última copia probada se pudo restaurar completa."))
    return out


def _space(db: Session) -> dict:
    share = db.scalar(select(func.pg_database_size(func.current_database()))) / DB_LIMIT
    text = f"Usas el {max(1, round(share * 100))} % de los 500 MB gratuitos de Supabase."
    if share >= 0.9:
        return _check("espacio", "Espacio de la base", "problema", f"{text} Al llenarse, la app dejaría de guardar. Pasa a un plan mayor o apaga el laboratorio.")
    return _check("espacio", "Espacio de la base", "aviso" if share >= 0.7 else "ok", text)


def _telegram(db: Session, settings: Settings, now: datetime) -> dict:
    if not settings.telegram_ready:
        return _check("telegram", "Telegram", "opcional", "Sin conectar. Los avisos quedan en la app.", "#telegram")
    failed = db.scalar(select(func.count()).select_from(AlertDelivery).where(AlertDelivery.status == "error", AlertDelivery.created_at > now - timedelta(days=7)))
    if failed:
        return _check("telegram", "Telegram", "aviso", f"{failed} mensaje(s) no se pudieron enviar esta semana. Envía uno de prueba para ver el motivo.", "#telegram")
    return _check("telegram", "Telegram", "ok", "Conectado.")


def review(db: Session, settings: Settings, now: datetime, today: date) -> dict:
    checks = [_worker(db, now), _failures(db, now), _sources(db, now, today), _lab(db, now), *_backups(db, settings, now), _space(db), _telegram(db, settings, now)]
    checks = [c for c in checks if c]
    worst = max((c["status"] for c in checks), key=LEVELS.index)
    return {"status": "ok" if worst == "opcional" else worst, "checks": checks}
