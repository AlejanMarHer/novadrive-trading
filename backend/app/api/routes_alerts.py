"""Alertas, preferencias y Telegram (sección 14)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import current_profile, not_found
from app.core.config import get_settings
from app.core.db import get_db
from app.models import Alert, AlertDelivery, InvestorProfile
from app.schemas import AlertPreferencesIO
from app.services import telegram
from app.services.alerts_service import preferences
from app.services.core import audit

router = APIRouter(tags=["alertas"])


@router.get("/alerts")
def list_alerts(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Alert, AlertDelivery).outerjoin(AlertDelivery, AlertDelivery.alert_id == Alert.id)
        .where(Alert.user_id == profile.user_id).order_by(Alert.created_at.desc()).limit(100)
    ).all()
    unread = db.scalar(select(func.count()).select_from(Alert).where(Alert.user_id == profile.user_id, Alert.read_at.is_(None)))
    return {
        "unread": unread,
        "alerts": [
            {
                "id": a.id, "kind": a.kind, "title": a.title, "body": a.body, "link": a.link, "source": a.source, "data_as_of": a.data_as_of,
                "created_at": a.created_at, "read": a.read_at is not None,
                "delivery": {"status": d.status, "detail": d.detail, "sent_at": d.sent_at} if d else None,
            }
            for a, d in rows
        ],
    }


@router.post("/alerts/read-all")
def read_all(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    db.execute(update(Alert).where(Alert.user_id == profile.user_id, Alert.read_at.is_(None)).values(read_at=datetime.now(timezone.utc)))
    db.commit()
    return {"ok": True}


@router.post("/alerts/{alert_id}/read")
def read_alert(alert_id: uuid.UUID, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    a = db.get(Alert, alert_id)
    if a is None or a.user_id != profile.user_id:
        raise not_found("Alerta")
    a.read_at = a.read_at or datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}


@router.get("/alert-preferences", response_model=AlertPreferencesIO)
def get_preferences(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    return preferences(db, profile.user_id)


@router.put("/alert-preferences", response_model=AlertPreferencesIO)
def put_preferences(body: AlertPreferencesIO, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    row = preferences(db, profile.user_id)
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    audit(db, profile.user_id, "actualizar", "alert_preferences", str(profile.user_id), body.model_dump())
    db.commit()
    db.refresh(row)
    return row


@router.get("/telegram")
def telegram_status():
    s = get_settings()
    return {"token": bool(s.telegram_bot_token), "chat": bool(s.telegram_chat_id)}


def _fail(exc: telegram.TelegramError) -> HTTPException:
    return HTTPException(status_code=400 if exc.permanent else 503, detail={"code": "telegram", "message": str(exc)})


@router.post("/telegram/test")
def telegram_test():
    try:
        telegram.send(get_settings(), "Prueba de Investment Intelligence AI: los avisos llegarán a este chat.")
    except telegram.TelegramError as exc:
        raise _fail(exc) from None
    return {"ok": True}


@router.get("/telegram/chats")
def telegram_chats():
    """Ayuda a encontrar el identificador del chat después de escribirle al bot."""
    try:
        return telegram.find_chats(get_settings())
    except telegram.TelegramError as exc:
        raise _fail(exc) from None
