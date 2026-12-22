"""Portafolio registrado manualmente y diario de decisiones.

La app NO ejecuta operaciones: el usuario invierte fuera de la app y aquí solo registra lo que hizo.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_profile, not_found, user_today
from app.core.db import get_db
from app.models import DecisionJournalEntry, InvestorProfile, PortfolioPosition, UserLimits
from app.quant.diagnostics import add_months
from app.quant.portfolio import PositionLite, summarize
from app.schemas import JournalIn, JournalOut, JournalReviewIn, PositionIn, PositionOut
from app.services.core import all_parameters, audit, param_value
from app.services.market_service import current_trm
from app.services.offers_service import position_value, speculative_falls

router = APIRouter()


def _validate_position(body: PositionIn) -> None:
    if body.maturity_date and body.maturity_date < body.start_date:
        raise HTTPException(status_code=400, detail={"code": "invalid_dates", "message": "El vencimiento es anterior a la fecha de inicio"})


def _own_position(db: Session, profile: InvestorProfile, position_id: uuid.UUID) -> PortfolioPosition:
    row = db.get(PortfolioPosition, position_id)
    if row is None or row.user_id != profile.user_id:
        raise not_found("Posición")
    return row


@router.get("/portfolio/positions", response_model=list[PositionOut], tags=["portafolio"])
def list_positions(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    return db.scalars(
        select(PortfolioPosition).where(PortfolioPosition.user_id == profile.user_id).order_by(PortfolioPosition.start_date.desc())
    ).all()


@router.post("/portfolio/positions", response_model=PositionOut, status_code=201, tags=["portafolio"])
def register_position(body: PositionIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    _validate_position(body)
    row = PortfolioPosition(user_id=profile.user_id, **body.model_dump())
    db.add(row)
    db.flush()
    audit(db, profile.user_id, "registrar", "portfolio_positions", str(row.id), {"tipo": body.product_type})
    db.commit()
    db.refresh(row)
    return row


@router.put("/portfolio/positions/{position_id}", response_model=PositionOut, tags=["portafolio"])
def update_position(position_id: uuid.UUID, body: PositionIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    _validate_position(body)
    row = _own_position(db, profile, position_id)
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    audit(db, profile.user_id, "actualizar", "portfolio_positions", str(row.id), {})
    db.commit()
    db.refresh(row)
    return row


@router.delete("/portfolio/positions/{position_id}", status_code=204, tags=["portafolio"])
def delete_position(position_id: uuid.UUID, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    row = _own_position(db, profile, position_id)
    db.delete(row)
    audit(db, profile.user_id, "eliminar", "portfolio_positions", str(position_id), {})
    db.commit()
    return Response(status_code=204)


def _original_plans(db: Session, profile: InvestorProfile, params: dict) -> list[dict]:
    """Ante una caída fuerte en cripto se muestra el plan escrito al empezar. Nunca se sugiere poner más dinero."""
    falls = {p.id: p for p in speculative_falls(db, profile.user_id, params)}
    entries = db.scalars(select(DecisionJournalEntry).where(DecisionJournalEntry.position_id.in_(falls)).order_by(DecisionJournalEntry.created_at.desc())) if falls else ()
    plans = {e.position_id: e for e in entries}
    return [
        {
            "position_id": str(p.id), "name": p.name, "change": round(float(position_value(p) / p.amount_invested) - 1, 4),
            "why": plans[k].why if k in plans else None, "exit_condition": plans[k].exit_condition if k in plans else None,
        }
        for k, p in falls.items()
    ]


@router.get("/portfolio/summary", tags=["portafolio"])
def portfolio_summary(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(PortfolioPosition).where(PortfolioPosition.user_id == profile.user_id, PortfolioPosition.status == "activa")
    ).all()
    params = all_parameters(db)
    coverage = param_value(params, "fogafin_coverage_cop")
    limits = db.get(UserLimits, profile.user_id)
    lites = [
        PositionLite(str(r.id), r.product_type, r.name, r.entity, r.currency, r.amount_invested, r.current_value, r.maturity_date, r.asset_id is not None)
        for r in rows
    ]
    today = user_today(profile)
    trm = current_trm(db, today)
    confirmed = limits if limits and limits.confirmed_at else None
    out = summarize(
        lites,
        today,
        Decimal(str(coverage)) if coverage is not None else None,
        confirmed.max_pct_per_asset if confirmed else None,
        Decimal(str(trm["value"])) if trm and trm["status"] == "vigente" else None,
        confirmed.max_pct_usd if confirmed else None,
    )
    out["trm"] = trm
    out["speculative_plans"] = _original_plans(db, profile, params)
    return out


# ---------- Diario de decisiones ----------
def _journal_out(e: DecisionJournalEntry) -> dict:
    out = JournalOut.model_validate(e).model_dump(mode="json")
    out["review_dates"] = {m: add_months(e.decision_date, m).isoformat() for m in (3, 6, 12)}
    return out


@router.get("/journal", tags=["diario"])
def list_journal(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(DecisionJournalEntry)
        .where(DecisionJournalEntry.user_id == profile.user_id)
        .order_by(DecisionJournalEntry.decision_date.desc())
    ).all()
    return [_journal_out(e) for e in rows]


@router.post("/journal", status_code=201, tags=["diario"])
def create_journal(body: JournalIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    if body.position_id:
        _own_position(db, profile, body.position_id)
    row = DecisionJournalEntry(user_id=profile.user_id, reviews=[], **body.model_dump())
    db.add(row)
    db.flush()
    audit(db, profile.user_id, "registrar", "decision_journal", str(row.id), {})
    db.commit()
    db.refresh(row)
    return _journal_out(row)


@router.post("/journal/{entry_id}/reviews", tags=["diario"])
def add_review(entry_id: uuid.UUID, body: JournalReviewIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    """Lo registrado al decidir no se modifica; solo se agregan revisiones a los 3, 6 y 12 meses."""
    row = db.get(DecisionJournalEntry, entry_id)
    if row is None or row.user_id != profile.user_id:
        raise not_found("Entrada del diario")
    if any(r.get("milestone_months") == body.milestone_months for r in row.reviews):
        raise HTTPException(status_code=409, detail={"code": "review_exists", "message": "Ya registraste esa revisión"})
    if add_months(row.decision_date, body.milestone_months) > user_today(profile):
        raise HTTPException(status_code=400, detail={"code": "too_early", "message": "Aún no llega la fecha de esa revisión"})
    review = {**body.model_dump(), "recorded_at": datetime.now(timezone.utc).isoformat()}
    row.reviews = [*row.reviews, review]
    audit(db, profile.user_id, "revisar", "decision_journal", str(row.id), {"hito": body.milestone_months})
    db.commit()
    db.refresh(row)
    return _journal_out(row)
