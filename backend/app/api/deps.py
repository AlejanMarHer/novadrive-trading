from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import CurrentUser, get_current_user
from app.models import InvestorProfile
from app.services.core import get_or_create_profile


def current_profile(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)) -> InvestorProfile:
    return get_or_create_profile(db, user.id)


def user_today(profile: InvestorProfile) -> date:
    return datetime.now(ZoneInfo(profile.timezone)).date()


def not_found(what: str = "Registro") -> HTTPException:
    return HTTPException(status_code=404, detail={"code": "not_found", "message": f"{what} no encontrado"})
