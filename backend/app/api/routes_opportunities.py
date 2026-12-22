"""Oportunidades, ETF y acciones, lecciones y «Explícamelo simple» (Fase 3)."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import current_profile, not_found, user_today
from app.core.config import get_settings
from app.core.db import get_db
from app.education import lessons
from app.models import InvestorProfile
from app.providers.base import ProviderError
from app.schemas import AiSettingsIn, ExplainIn, LessonAnswersIn, StockIn
from app.services import etf_service as etf
from app.services import explain_service, usage_service
from app.services.core import all_parameters, audit

router = APIRouter()


def _bad(code: str, message: str, status: int = 400) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


@router.get("/opportunities", tags=["oportunidades"])
def opportunities(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    return etf.opportunities(db, profile, user_today(profile))


@router.get("/assets/{symbol}", tags=["oportunidades"])
def asset_detail(
    symbol: str = Path(max_length=12), amount: Decimal | None = Query(default=None, gt=0, le=Decimal("1e13")),
    profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db),
):
    asset = etf.by_symbol(db, symbol)
    if asset is None:
        raise not_found("Activo")
    return etf.detail(db, profile, asset, amount, user_today(profile))


@router.post("/assets", status_code=201, tags=["oportunidades"])
def follow_stock(body: StockIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    try:
        asset = etf.add_stock(db, profile.user_id, body.symbol)
    except ProviderError as exc:
        raise _bad("source_down", f"No pudimos comprobar el símbolo ({exc}). Intenta más tarde.", 503) from exc
    except ValueError as exc:
        raise _bad("invalid_symbol", str(exc)) from exc
    return {"symbol": asset.symbol, "name": asset.name}


@router.delete("/assets/{symbol}", status_code=204, tags=["oportunidades"])
def unfollow_stock(symbol: str = Path(max_length=12), profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    asset = etf.by_symbol(db, symbol)
    if asset is None or asset.origin != "usuario":
        raise not_found("Acción")
    asset.active = False
    audit(db, profile.user_id, "quitar", "assets", asset.symbol, {})
    db.commit()
    return Response(status_code=204)


# ---------- Lecciones ----------
@router.get("/lessons", tags=["aprender"])
def list_lessons(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    return lessons.view(db, profile)


@router.post("/lessons/{key}/answers", tags=["aprender"])
def answer_lesson(body: LessonAnswersIn, key: str = Path(max_length=60), profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    result = lessons.submit(db, profile, key, body.answers)
    if result is None:
        raise not_found("Lección")
    return result


# ---------- IA ----------
@router.post("/explain", tags=["ia"])
def explain(body: ExplainIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    try:
        return explain_service.explain(db, get_settings(), profile, body.kind, body.ref, user_today(profile))
    except explain_service.ExplainError as exc:
        raise _bad("no_data", str(exc), 409) from exc


@router.put("/ai-settings", tags=["ia"])
def ai_settings(body: AiSettingsIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    if body.enabled and not body.paid_project:
        raise _bad("needs_ack", "Confirma que tu clave es de un proyecto con facturación: en el nivel gratuito Google puede usar los datos para mejorar sus productos.")
    profile.ai_enabled_at = datetime.now(timezone.utc) if body.enabled else None
    audit(db, profile.user_id, "actualizar", "investor_profiles", str(profile.user_id), {"ia": body.enabled})
    db.commit()
    return usage(profile, db)


@router.get("/usage", tags=["sistema"])
def usage(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    params, settings = all_parameters(db), get_settings()
    out = usage_service.summary(db, params)
    out["market"]["configured"] = bool(settings.alpha_vantage_api_key)
    out["reports"] = {"configured": bool(settings.sec_edgar_user_agent.strip())}
    out["ai"] |= {"state": explain_service.ai_state(settings, params, profile), "enabled": profile.ai_enabled_at is not None, "model": settings.gemini_model}
    return out
