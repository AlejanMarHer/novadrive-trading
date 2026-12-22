"""Punto de entrada del reloj de Vercel. No usa sesión de usuario: exige el secreto CRON_SECRET."""
from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.services import jobs

router = APIRouter()


@router.get("/internal/tick", tags=["interno"], include_in_schema=False)
def tick(authorization: str = Header(default=""), db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.cron_secret:
        raise HTTPException(status_code=503, detail={"code": "not_configured", "message": "Tareas programadas sin configurar"})
    if not hmac.compare_digest(authorization.encode(), f"Bearer {settings.cron_secret}".encode()):
        raise HTTPException(status_code=401, detail={"code": "unauthorized", "message": "No autorizado"})
    return jobs.tick(db, settings)
