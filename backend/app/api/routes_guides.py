"""Guía de Decisión Paso a Paso (sección 5)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_profile, not_found, user_today
from app.core.db import get_db
from app.models import DecisionGuide, InvestorProfile
from app.schemas import GuideAnswerIn, GuideIn, GuideRefreshIn, GuideRegisterIn, GuideStepIn
from app.services import guide_service as guides
from app.services.core import audit

router = APIRouter(tags=["guía"])


def _context(guide_id: uuid.UUID, profile: InvestorProfile, db: Session) -> guides.Context:
    # Bloquea la fila: dos toques seguidos no avanzan dos pasos ni registran dos inversiones.
    g = db.scalars(select(DecisionGuide).where(DecisionGuide.id == guide_id).with_for_update()).first()
    if g is None or g.user_id != profile.user_id:
        raise not_found("Guía")
    return guides.Context(db, profile, g, guides.utcnow(), user_today(profile))


def _view(c: guides.Context) -> dict:
    # Contexto nuevo: los datos pudieron cambiar con la acción.
    return guides.view(guides.Context(c.db, c.profile, c.guide, c.now, c.today))


@router.get("/guides")
def list_guides(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    rows = db.scalars(select(DecisionGuide).where(DecisionGuide.user_id == profile.user_id).order_by(DecisionGuide.updated_at.desc()).limit(50))
    return [guides.summary(g) for g in rows]


@router.post("/guides", status_code=201)
def start_guide(body: GuideIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    g = guides.create(
        db, profile, body.product_type, body.amount, offer_id=body.offer_id, fund_id=body.fund_id, goal_id=body.goal_id, horizon_days=body.horizon_days,
        asset_id=body.asset_id, entity_id=body.entity_id, platform=body.platform, costs=body.costs.model_dump() if body.costs else None,
    )
    return guides.view(guides.Context(db, profile, g, guides.utcnow(), user_today(profile)))


@router.get("/guides/{guide_id}")
def get_guide(guide_id: uuid.UUID, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    return guides.view(_context(guide_id, profile, db))


@router.post("/guides/{guide_id}/steps/{step}")
def complete_step(
    guide_id: uuid.UUID, body: GuideStepIn, step: int = Path(ge=1, le=10),
    profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db),
):
    c = _context(guide_id, profile, db)
    guides.complete_step(c, step, body.confirmed)
    return _view(c)


@router.post("/guides/{guide_id}/quiz")
def answer_question(guide_id: uuid.UUID, body: GuideAnswerIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    return guides.answer(_context(guide_id, profile, db), body.question, body.option)


@router.post("/guides/{guide_id}/refresh")
def refresh_guide(guide_id: uuid.UUID, body: GuideRefreshIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    c = _context(guide_id, profile, db)
    guides.refresh(c, body.amount, body.offer_id, body.entity_id, body.costs.model_dump() if body.costs else None)
    return _view(c)


@router.post("/guides/{guide_id}/register", status_code=201)
def register_investment(guide_id: uuid.UUID, body: GuideRegisterIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    """Registra lo que la persona ya hizo por su cuenta. La app no mueve dinero."""
    c = _context(guide_id, profile, db)
    guides.register(c, **body.model_dump())
    return _view(c)


@router.post("/guides/{guide_id}/close")
def close_guide(guide_id: uuid.UUID, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    c = _context(guide_id, profile, db)
    if c.guide.status == "en_curso":
        c.guide.status = "cerrada"
        audit(db, profile.user_id, "cerrar", "decision_guides", str(guide_id), {"paso": c.guide.current_step})
        db.commit()
        db.refresh(c.guide)
    return guides.summary(c.guide)
