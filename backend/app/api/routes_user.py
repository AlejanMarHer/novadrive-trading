"""Perfil, cuestionario de riesgo, límites, parámetros, glosario, "¿Qué hago hoy?" y estado del sistema."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import current_profile, not_found, user_today
from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import CurrentUser, get_current_user
from app.education.content import load
from app.models import AppParameter, InvestorProfile, RiskQuestionnaireResponse, SourceHealth, UserLimits
from app.quant.diagnostics import effective_profile
from app.quant.risk_profile import score_questionnaire
from app.schemas import (
    LimitsIn,
    MeOut,
    ParameterOut,
    ParameterUpdate,
    ProfileOut,
    ProfileUpdate,
    QuestionnaireIn,
    QuestionnaireOut,
)
from app.services.backup_service import storage_ready
from app.services.core import all_parameters, audit, param_value
from app.services.diagnostic_service import latest_questionnaire, profile_context
from app.services.jobs import WORKER_KEY
from app.services.market_service import sources_view
from app.services.practice_service import locks, missing
from app.services.today_service import today_view

router = APIRouter()


@router.get("/me", response_model=MeOut, tags=["perfil"])
def me(user: CurrentUser = Depends(get_current_user), profile: InvestorProfile = Depends(current_profile)):
    return MeOut(email=user.email, mfa=user.aal, profile=ProfileOut.model_validate(profile))


@router.get("/profile", response_model=ProfileOut, tags=["perfil"])
def get_profile(profile: InvestorProfile = Depends(current_profile)):
    return profile


@router.put("/profile", response_model=ProfileOut, tags=["perfil"])
def update_profile(body: ProfileUpdate, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    changes = body.model_dump(exclude_none=True, exclude={"acknowledge_risk_override", "acknowledge_level_change"})
    if changes.get("experience_level") == "intermedio" and profile.experience_level != "intermedio":
        if not body.acknowledge_level_change:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "level_change_needs_ack",
                    "message": "Pasar a nivel intermedio habilita módulos de mayor riesgo. Debes confirmar que lo entiendes.",
                },
            )
        lock = locks(db, profile, user_today(profile))["intermediate"]
        if not lock["open"]:
            raise HTTPException(status_code=409, detail={"code": "level_locked", "message": f"Para pasar a intermedio te falta: {missing(lock)}."})
    lo = changes.get("reference_capital_min", profile.reference_capital_min)
    hi = changes.get("reference_capital_max", profile.reference_capital_max)
    if lo > hi:
        raise HTTPException(status_code=400, detail={"code": "invalid_range", "message": "El mínimo supera al máximo"})
    for k, v in changes.items():
        setattr(profile, k, v)
    if body.acknowledge_risk_override:
        profile.risk_override_acknowledged_at = datetime.now(timezone.utc)
        changes["risk_override_acknowledged"] = True
    audit(db, profile.user_id, "actualizar", "investor_profiles", str(profile.user_id), changes)
    db.commit()
    db.refresh(profile)
    return profile


# ---------- Cuestionario de riesgo ----------
@router.get("/questionnaire", tags=["riesgo"])
def get_questionnaire():
    return load("risk_questionnaire")


def _questionnaire_out(db: Session, row: RiskQuestionnaireResponse, profile: InvestorProfile) -> QuestionnaireOut:
    q = load("risk_questionnaire")
    result = score_questionnaire(q, row.answers)
    eff, _ = effective_profile(profile_context(db, profile))
    return QuestionnaireOut(
        id=row.id,
        created_at=row.created_at,
        score=result.score,
        max_score=result.max_score,
        profile=result.profile,
        profile_description=q["profile_descriptions"][result.profile],
        capped_by=result.capped_by,
        effective_profile=eff,
    )


@router.post("/questionnaire", response_model=QuestionnaireOut, tags=["riesgo"])
def submit_questionnaire(body: QuestionnaireIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    q = load("risk_questionnaire")
    try:
        result = score_questionnaire(q, body.answers)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "invalid_answers", "message": str(exc)}) from exc
    row = RiskQuestionnaireResponse(
        user_id=profile.user_id, questionnaire_version=q["version"], answers=body.answers, score=result.score, profile=result.profile
    )
    db.add(row)
    db.flush()
    audit(db, profile.user_id, "responder", "risk_questionnaire_responses", str(row.id), {"perfil": result.profile})
    db.commit()
    db.refresh(row)
    return _questionnaire_out(db, row, profile)


@router.get("/questionnaire/latest", response_model=QuestionnaireOut | None, tags=["riesgo"])
def latest(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    row = latest_questionnaire(db, profile.user_id)
    return _questionnaire_out(db, row, profile) if row else None


# ---------- Límites personales ----------
LIMIT_KEYS = [
    "max_pct_per_asset",
    "max_pct_per_category",
    "max_per_entity_cop",
    "max_pct_usd",
    "max_pct_speculative",
    "max_hypothetical_loss_pct",
]


@router.get("/limits", tags=["limites"])
def get_limits(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    content = load("limits")
    params = all_parameters(db)
    row = db.get(UserLimits, profile.user_id)
    items = []
    for item in content["limits"]:
        suggested = item.get("suggested")
        if "suggested_from_parameter" in item:
            suggested = param_value(params, item["suggested_from_parameter"])
        current = getattr(row, item["key"]) if row else None
        items.append(
            {
                **{k: item[k] for k in ("key", "title", "unit", "explanation")},
                "min": item.get("min"),
                "max": item.get("max"),
                "suggested": suggested,
                "value": float(current) if current is not None else suggested,
            }
        )
    return {
        "label": content["label"],
        "confirmed": bool(row and row.confirmed_at),
        "confirmed_at": row.confirmed_at if row else None,
        "items": items,
    }


@router.put("/limits", tags=["limites"])
def put_limits(body: LimitsIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    row = db.get(UserLimits, profile.user_id)
    values = body.model_dump(exclude={"confirm"})
    if row is None:
        row = UserLimits(user_id=profile.user_id, **values)
        db.add(row)
    else:
        for k, v in values.items():
            setattr(row, k, v)
    row.confirmed_at = datetime.now(timezone.utc)
    audit(db, profile.user_id, "confirmar", "user_limits", str(profile.user_id), values)
    db.commit()
    return get_limits(profile, db)


# ---------- Parámetros (tasas, tarifas, coberturas) ----------
@router.get("/parameters", response_model=list[ParameterOut], tags=["parametros"])
def list_parameters(_: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    return db.scalars(select(AppParameter).order_by(AppParameter.key)).all()


@router.put("/parameters/{key}", response_model=ParameterOut, tags=["parametros"])
def update_parameter(
    key: str, body: ParameterUpdate, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)
):
    row = db.get(AppParameter, key)
    if row is None:
        raise not_found("Parámetro")
    old = {"value": row.value, "source": row.source, "verified_at": row.verified_at, "status": row.status}
    if isinstance(body.value, float) and row.unit == "fraccion" and not -1 < body.value < 5:
        raise HTTPException(status_code=400, detail={"code": "invalid_value", "message": "Valor fuera de rango"})
    row.value = {"v": body.value}
    row.source = body.source
    row.source_url = body.source_url
    row.verified_at = body.verified_at
    row.status = "verificado" if body.value is not None else "sin_valor"
    audit(db, profile.user_id, "actualizar", "app_parameters", key, {"antes": old, "despues": body.model_dump()})
    db.commit()
    db.refresh(row)
    return row


# ---------- Glosario ----------
@router.get("/glossary", tags=["aprender"])
def glossary():
    return load("glossary")


# ---------- ¿Qué hago hoy? ----------
@router.get("/today", tags=["inicio"])
def today(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    return today_view(db, profile, user_today(profile))


# ---------- Estado del sistema ----------
@router.get("/system/status", tags=["sistema"])
def system_status(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    params = all_parameters(db)
    pending = [k for k, p in params.items() if p.status in ("pendiente_verificar", "sin_valor")]
    today = user_today(profile)
    settings = get_settings()
    worker = db.get(SourceHealth, WORKER_KEY)
    beat = worker.last_success_at if worker else None
    return {
        "database": "ok",
        "phase": 3,
        "external_sources": sources_view(db, today),
        "worker": {
            "last_run_at": beat,
            # Se ejecuta cada 30 minutos: con más de 2 horas sin señal, algo pasa.
            "ok": bool(beat and datetime.now(timezone.utc) - beat < timedelta(hours=2)),
            "last_error": worker.last_error if worker else None,
        },
        "telegram_configured": settings.telegram_ready,
        "backups_configured": bool(settings.backup_encryption_key) and storage_ready(),
        "parameters_pending": pending,
        "fogafin_coverage_cop": param_value(params, "fogafin_coverage_cop"),
        "server_time": datetime.now(timezone.utc).isoformat(),
    }
