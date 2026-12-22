"""Tareas en segundo plano sobre una cola en Postgres. Vercel llama a `tick` cada cierto tiempo (ver ADR 0009).

- Cada tarea tiene una clave única: programarla dos veces no la duplica.
- Se reclaman con FOR UPDATE SKIP LOCKED: dos llamadas simultáneas no toman la misma.
- Una tarea interrumpida (el proceso murió) vuelve a la cola a los 10 minutos.
"""
from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import ApiUsage, Asset, InvestorProfile, Job, JobRun, SourceHealth
from app.providers import alphavantage
from app.providers.official import PROVIDERS
from app.quant.funds import HistoryError
from app.services import alerts_service, backup_service, etf_service, market_service
from app.services.telegram import TelegramError
from app.services.usage_service import BudgetExhausted

log = logging.getLogger("app.jobs")
STUCK_AFTER = timedelta(minutes=10)
KEEP_JOBS = timedelta(days=30)
KEEP_USAGE = timedelta(days=400)
TIME_BUDGET = 35.0  # segundos; la función se corta a los 60
WORKER_KEY = "worker"


def enqueue(db: Session, kind: str, dedupe_key: str, payload: dict | None = None, max_attempts: int = 3) -> bool:
    return db.execute(
        pg_insert(Job).values(kind=kind, dedupe_key=dedupe_key, payload=payload or {}, max_attempts=max_attempts)
        .on_conflict_do_nothing(constraint="uq_job_dedupe").returning(Job.id)
    ).first() is not None


def schedule(db: Session, settings: Settings, now: datetime) -> None:
    """Decide qué toca hacer ahora. Todas las claves llevan fecha, así que es seguro llamarla muchas veces."""
    # Una fuente caída se vuelve a intentar cada 6 horas (con 3 intentos cada vez).
    block = f"{now:%Y-%m-%d}T{now.hour // 6}"
    for key in PROVIDERS:
        if market_service.refreshable(db, key):
            enqueue(db, "fuente", f"fuente:{key}:{block}", {"key": key})
    # Las consultas con cupo se programan una vez por bloque; si no queda cupo, se aplazan solas.
    # Las de precios van una sola vez al día por activo, para no gastar el cupo en festivos.
    session = now.astimezone(ZoneInfo("America/New_York")).date()
    pending = etf_service.due(db, session)
    for kind, assets in pending.items():
        if kind == "reportes" or alphavantage.ready():
            for a in assets:
                enqueue(db, kind, f"{kind}:{a.symbol}:{session}", {"asset_id": str(a.id)}, max_attempts=2)
    for p in db.scalars(select(InvestorProfile)):
        local = now.astimezone(ZoneInfo(p.timezone))
        enqueue(db, "avisos", f"avisos:{p.user_id}:{local:%Y-%m-%dT%H}", {"user_id": str(p.user_id)})
        prefs = alerts_service.preferences(db, p.user_id)
        if prefs.daily_summary and local.hour >= prefs.daily_summary_hour:
            enqueue(db, "resumen", f"resumen:{p.user_id}:{local:%Y-%m-%d}", {"user_id": str(p.user_id)})
    if settings.backup_encryption_key and backup_service.storage_ready():
        year, week, _ = now.isocalendar()
        enqueue(db, "copia", f"copia:{year}-{week:02d}")
    enqueue(db, "limpieza", f"limpieza:{now:%Y-%m-%d}")
    db.commit()


def recover(db: Session, now: datetime) -> int:
    n = db.execute(
        update(Job).where(Job.status == "en_curso", Job.locked_at < now - STUCK_AFTER, Job.attempts < Job.max_attempts)
        .values(status="pendiente", locked_at=None, last_error="Se interrumpió y se volvió a programar")
    ).rowcount
    n += db.execute(
        update(Job).where(Job.status == "en_curso", Job.locked_at < now - STUCK_AFTER)
        .values(status="fallida", finished_at=now, last_error="Se interrumpió demasiadas veces")
    ).rowcount
    db.commit()
    return n


def claim(db: Session, now: datetime) -> Job | None:
    job = db.scalars(
        select(Job).where(Job.status == "pendiente", Job.run_after <= now).order_by(Job.run_after, Job.id).limit(1).with_for_update(skip_locked=True)
    ).first()
    if job:
        job.status, job.locked_at, job.attempts = "en_curso", now, job.attempts + 1
    db.commit()
    return job


def _handle(db: Session, job: Job, settings: Settings, now: datetime) -> str | None:
    if job.kind == "fuente":
        r = market_service.refresh_source(db, job.payload["key"], now.astimezone(ZoneInfo("America/Bogota")).date())
        return f"{r['key']}: datos del {r['as_of']}, {r['stored']} registros"
    if job.kind in ("precio", "evaluacion", "reportes"):
        asset = db.get(Asset, uuid.UUID(job.payload["asset_id"]))
        if asset is None or not asset.active:
            return None
        today = now.astimezone(ZoneInfo("America/New_York")).date()
        try:
            if job.kind == "precio":
                r = etf_service.refresh_prices(db, asset, today)
            else:
                r = etf_service.evaluate(db, asset, today) if job.kind == "evaluacion" else etf_service.refresh_fundamentals(db, asset)
        except HistoryError as exc:  # no es una falla: ese activo no se puede evaluar
            return f"{asset.symbol}: {exc}"
        return f"{r['symbol']}: datos del {r['as_of']}"
    if job.kind in ("avisos", "resumen"):
        profile = db.get(InvestorProfile, uuid.UUID(job.payload["user_id"]))
        if profile is None:
            return None
        ids = alerts_service.generate(db, profile, now) if job.kind == "avisos" else [alerts_service.daily_summary(db, profile, now)]
        for alert_id in filter(None, ids):
            enqueue(db, "enviar", f"enviar:{alert_id}", {"alert_id": str(alert_id)})
        db.commit()
        return f"{sum(1 for i in ids if i)} aviso(s) nuevo(s)"
    if job.kind == "enviar":
        return alerts_service.deliver(db, uuid.UUID(job.payload["alert_id"]), settings, now)
    if job.kind == "copia":
        row = backup_service.run(db, settings)
        if row.status != "ok":
            raise RuntimeError(row.detail)
        return f"{row.size_bytes} bytes"
    if job.kind == "limpieza":
        old = now - KEEP_JOBS
        db.execute(delete(Job).where(Job.finished_at < old))
        db.execute(delete(JobRun).where(JobRun.started_at < old))
        db.execute(delete(ApiUsage).where(ApiUsage.created_at < now - KEEP_USAGE))
        db.commit()
        return None
    raise RuntimeError("Tipo de tarea desconocido")


def run_one(db: Session, job: Job, settings: Settings, now: datetime) -> bool:
    job_id, kind, attempts, limit = job.id, job.kind, job.attempts, job.max_attempts
    started = datetime.now(timezone.utc)
    error, detail, wait = None, None, None
    try:
        detail = _handle(db, job, settings, now)
    except BudgetExhausted as exc:  # sin cupo: espera su turno y no cuenta como intento
        db.rollback()
        job = db.get(Job, job_id)
        job.status, job.locked_at, job.attempts = "pendiente", None, attempts - 1
        job.run_after, job.last_error = datetime.now(timezone.utc) + timedelta(seconds=exc.retry_after), str(exc)
        db.commit()
        return True
    except Exception as exc:
        db.rollback()
        # Solo se muestra el mensaje de los errores propios; de los demás, el tipo.
        known = isinstance(exc, (market_service.ProviderError, TelegramError, RuntimeError))
        error = str(exc)[:500] if known else type(exc).__name__
        wait = getattr(exc, "retry_after", None)
        log.warning("Tarea %s (%s) falló: %s", job_id, kind, error)
    finished = datetime.now(timezone.utc)
    job = db.get(Job, job_id)
    job.locked_at, job.last_error = None, error
    if error is None:
        job.status, job.finished_at = "hecha", finished
    elif attempts >= limit:
        job.status, job.finished_at = "fallida", finished
    else:
        job.status = "pendiente"
        job.run_after = finished + timedelta(seconds=max(wait or 0, 300 * 3 ** (attempts - 1)))
    db.add(JobRun(job_id=job_id, kind=kind, status="fallida" if error else "hecha", detail=error or detail, started_at=started, finished_at=finished))
    db.commit()
    return error is None


def heartbeat(db: Session, now: datetime, detail: str | None) -> None:
    values = {"last_attempt_at": now, "last_success_at": now, "last_error": detail}
    db.execute(pg_insert(SourceHealth).values(key=WORKER_KEY, **values).on_conflict_do_update(index_elements=["key"], set_=values))
    db.commit()


def tick(db: Session, settings: Settings, now: datetime | None = None, budget: float = TIME_BUDGET) -> dict:
    """Una pasada: recupera, programa y ejecuta tareas hasta agotar el tiempo disponible."""
    clock, fixed = time.monotonic(), now is not None
    now = now or datetime.now(timezone.utc)
    recovered = recover(db, now)
    schedule(db, settings, now)
    done = failed = 0
    while time.monotonic() - clock < budget:
        job = claim(db, now if fixed else datetime.now(timezone.utc))
        if job is None:
            break
        if run_one(db, job, settings, now):
            done += 1
        else:
            failed += 1
    heartbeat(db, now, f"{failed} tarea(s) con error" if failed else None)
    return {"done": done, "failed": failed, "recovered": recovered}
