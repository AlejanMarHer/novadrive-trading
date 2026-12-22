"""Pantalla "¿Qué hago hoy?": UNA sola acción principal (sección 4.3).

Prioridad (de mayor a menor):
1. Sin diagnóstico → completarlo.
2. Vencimiento de una inversión registrada dentro del plazo de recordatorio.
3. Acción del diagnóstico que pide construir la base (presupuesto, fondo, deudas caras).
4. Diagnóstico vencido (más antiguo que el plazo de revisión).
5. Límites personales sin confirmar.
6. Guía paso a paso en curso (salvo durante el período de reflexión).
7. Revisión pendiente del diario de decisiones (3, 6 y 12 meses).
8. Comparar renta fija si hay dinero disponible y todavía no se ha registrado ninguna inversión.
9. Resto de acciones del diagnóstico (cuestionario, propuesta) o "Hoy no hay nada que hacer".
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.education.content import render_action
from app.models import DecisionGuide, DecisionJournalEntry, InvestorProfile, PortfolioPosition, UserLimits
from app.quant.diagnostics import add_months, months_between
from app.services.core import all_parameters, param_value
from app.services.diagnostic_service import latest_diagnostic

BASE_ACTIONS = {"revisar_presupuesto", "fondo_inicial", "pagar_deuda_cara", "completar_fondo"}


def pending_journal_review(entries: list[DecisionJournalEntry], today: date) -> tuple[DecisionJournalEntry, int] | None:
    for e in sorted(entries, key=lambda e: e.decision_date):
        done = {r.get("milestone_months") for r in (e.reviews or [])}
        for m in (3, 6, 12):
            if m not in done and add_months(e.decision_date, m) <= today:
                return e, m
    return None


def open_guide(db: Session, user_id: uuid.UUID) -> DecisionGuide | None:
    return db.scalars(
        select(DecisionGuide)
        .where(DecisionGuide.user_id == user_id, DecisionGuide.status == "en_curso")
        .order_by(DecisionGuide.updated_at.desc())
        .limit(1)
    ).first()


def any_position(db: Session, user_id: uuid.UUID) -> bool:
    return db.scalars(select(PortfolioPosition.id).where(PortfolioPosition.user_id == user_id).limit(1)).first() is not None


def today_view(db: Session, profile: InvestorProfile, today: date) -> dict:
    user_id: uuid.UUID = profile.user_id
    params = all_parameters(db)
    diag = latest_diagnostic(db, user_id)
    summary = {
        "traffic_light": diag.traffic_light if diag else None,
        "investable_capital": int(diag.investable_capital) if diag else None,
        "diagnostic_date": diag.created_at.date().isoformat() if diag else None,
    }

    def out(code: str, p: dict | None = None) -> dict:
        return {"primary_action": render_action(code, p), "summary": summary}

    if diag is None:
        return out("completar_diagnostico")

    reminder_days = int(param_value(params, "maturity_reminder_days", 15))
    positions = db.scalars(
        select(PortfolioPosition).where(
            PortfolioPosition.user_id == user_id,
            PortfolioPosition.status == "activa",
            PortfolioPosition.maturity_date.is_not(None),
        )
    ).all()
    upcoming = sorted(
        (p for p in positions if 0 <= (p.maturity_date - today).days <= reminder_days), key=lambda p: p.maturity_date
    )
    if upcoming:
        p = upcoming[0]
        return out("vencimiento_proximo", {"nombre": p.name, "dias": (p.maturity_date - today).days})

    diag_action = diag.result.get("primary_action", {})
    if diag_action.get("code") in BASE_ACTIONS:
        return out(diag_action["code"], diag_action.get("params"))

    age_months = months_between(diag.created_at.date(), today)
    if age_months >= profile.diagnostic_review_months:
        return out("repetir_diagnostico", {"meses": age_months})

    limits = db.get(UserLimits, user_id)
    if limits is None or limits.confirmed_at is None:
        return out("confirmar_limites")

    guide = open_guide(db, user_id)
    if guide:
        if guide.current_step != 8:
            return out("guia_pendiente", {"titulo": guide.title, "paso": guide.current_step, "guia": str(guide.id)})
        if guide.reflection_until and guide.reflection_until <= datetime.now(timezone.utc):
            return out("guia_lista", {"titulo": guide.title, "guia": str(guide.id)})

    entries = db.scalars(select(DecisionJournalEntry).where(DecisionJournalEntry.user_id == user_id)).all()
    pending = pending_journal_review(list(entries), today)
    if pending:
        entry, months = pending
        return out("revisar_diario", {"meses": months, "titulo": entry.title})

    if diag_action.get("code") == "revisar_propuesta" and not any_position(db, user_id):
        return out("comparar_cdt", {"invertible": int(diag.investable_capital)})
    if diag_action.get("code"):
        return out(diag_action["code"], diag_action.get("params"))
    return out("plan_en_orden")
