"""Laboratorio especulativo (Fase 4): solo simulación y educación. Ninguna ruta mueve dinero ni se conecta a una cuenta."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import current_profile
from app.core.db import get_db
from app.models import InvestorProfile
from app.providers.base import ProviderError
from app.quant.strategies import TIMEFRAMES
from app.schemas import Coin, LabRefreshIn, LabSettingsIn, PracticeIn, PracticeNoteIn
from app.services import lab_data, lab_service, lab_view, practice_service
from app.services.core import audit

router = APIRouter(prefix="/lab", tags=["laboratorio"])
REFRESH_SECONDS = 4.0  # por temporalidad: la historia larga la completa la tarea automática

Timeframe = Literal["5m", "15m", "1h", "4h", "1d"]


def _now() -> datetime:
    return datetime.now(timezone.utc)


@router.get("")
def overview(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    return lab_view.overview(db, profile, _now())


@router.put("/settings")
def settings(body: LabSettingsIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    if body.enabled and not body.acknowledged:
        raise HTTPException(status_code=400, detail={"code": "needs_ack", "message": "Confirma que entiendes que es una simulación para aprender."})
    if body.enabled != (profile.lab_enabled_at is not None):
        profile.lab_enabled_at = _now() if body.enabled else None
        audit(db, profile.user_id, "actualizar", "investor_profiles", str(profile.user_id), {"laboratorio": body.enabled})
        db.commit()
    return {"enabled": profile.lab_enabled_at is not None}


def _need_lab(profile: InvestorProfile = Depends(current_profile)) -> InvestorProfile:
    if profile.lab_enabled_at is None:
        raise practice_service.LabError("lab_disabled", "Activa primero el laboratorio", 409)
    return profile


@router.post("/refresh")
def refresh(body: LabRefreshIn, _: InvestorProfile = Depends(_need_lab), db: Session = Depends(get_db)):
    """Trae las velas que falten de una moneda y revisa las señales y prácticas abiertas."""
    now, stored = _now(), 0
    try:
        for timeframe in TIMEFRAMES:
            if lab_data.pending(db, body.symbol, timeframe, now):
                stored += lab_data.sync(db, body.symbol, timeframe, now, REFRESH_SECONDS)["stored"]
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail={"code": "source_down", "message": f"{exc}. Mostramos el último dato guardado."}) from exc
    return {"stored": stored, "closed": lab_service.follow_up(db, body.symbol)}


@router.get("/chart")
def chart(symbol: Coin = Query(), timeframe: Timeframe = Query(default="1d"), _: InvestorProfile = Depends(_need_lab), db: Session = Depends(get_db)):
    return lab_view.chart(db, symbol, timeframe, _now())


@router.get("/signals")
def signals(_: InvestorProfile = Depends(_need_lab), db: Session = Depends(get_db)):
    return lab_view.signals(db, _now())


@router.get("/backtests")
def backtests(symbol: Coin = Query(), _: InvestorProfile = Depends(_need_lab), db: Session = Depends(get_db)):
    return lab_view.backtests(db, symbol)


@router.get("/practices")
def practices(profile: InvestorProfile = Depends(_need_lab), db: Session = Depends(get_db)):
    return lab_view.practices(db, profile, _now())


@router.post("/practices", status_code=201)
def start_practice(body: PracticeIn, profile: InvestorProfile = Depends(_need_lab), db: Session = Depends(get_db)):
    """Empieza una práctica con dinero ficticio al precio del momento."""
    p = practice_service.open_position(db, profile, now=_now(), **body.model_dump())
    return lab_view.practice_view(p)


@router.post("/practices/{practice_id}/close")
def finish_practice(practice_id: uuid.UUID, profile: InvestorProfile = Depends(_need_lab), db: Session = Depends(get_db)):
    return lab_view.practice_view(practice_service.close_position(db, profile, practice_id, _now()))


@router.put("/practices/{practice_id}/note")
def note_practice(practice_id: uuid.UUID, body: PracticeNoteIn, profile: InvestorProfile = Depends(_need_lab), db: Session = Depends(get_db)):
    return lab_view.practice_view(practice_service.note(db, profile, practice_id, body.lesson))
