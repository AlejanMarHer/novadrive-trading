"""Servicios compartidos: perfil, parámetros y auditoría."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import AppParameter, AuditLog, InvestorProfile


def get_or_create_profile(db: Session, user_id: uuid.UUID) -> InvestorProfile:
    profile = db.get(InvestorProfile, user_id)
    if profile is None:
        # INSERT ... ON CONFLICT: la primera visita dispara varias peticiones a la vez y no deben chocar.
        created = db.execute(
            pg_insert(InvestorProfile).values(user_id=user_id).on_conflict_do_nothing().returning(InvestorProfile.user_id)
        ).first()
        if created:
            audit(db, user_id, "crear", "investor_profiles", str(user_id), {})
        db.commit()
        profile = db.get(InvestorProfile, user_id)
    return profile


def audit(db: Session, user_id: uuid.UUID | None, action: str, entity: str, entity_id: str | None, details: dict) -> None:
    """Registro de auditoría (append-only). `details` nunca debe incluir datos personales sensibles."""
    db.add(AuditLog(user_id=user_id, action=action, entity=entity, entity_id=entity_id, details=_jsonable(details)))


def _jsonable(obj):
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (date, uuid.UUID)):
        return str(obj)
    return obj


def all_parameters(db: Session) -> dict[str, AppParameter]:
    return {p.key: p for p in db.scalars(select(AppParameter))}


def param_value(params: dict[str, AppParameter], key: str, default=None):
    p = params.get(key)
    if p is None or p.value is None:
        return default
    v = p.value.get("v")
    return default if v is None else v
