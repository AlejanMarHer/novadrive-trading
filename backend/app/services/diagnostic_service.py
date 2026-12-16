"""Une los datos guardados con el motor del diagnóstico y genera los textos en lenguaje simple."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.education.content import load, render, render_action
from app.models import Debt, FinancialDiagnostic, Goal, InvestorProfile, RiskQuestionnaireResponse
from app.quant import diagnostics as engine
from app.services.core import all_parameters, audit, param_value


def latest_questionnaire(db: Session, user_id: uuid.UUID) -> RiskQuestionnaireResponse | None:
    return db.scalars(
        select(RiskQuestionnaireResponse)
        .where(RiskQuestionnaireResponse.user_id == user_id)
        .order_by(RiskQuestionnaireResponse.created_at.desc())
        .limit(1)
    ).first()


def latest_diagnostic(db: Session, user_id: uuid.UUID) -> FinancialDiagnostic | None:
    return db.scalars(
        select(FinancialDiagnostic)
        .where(FinancialDiagnostic.user_id == user_id)
        .order_by(FinancialDiagnostic.created_at.desc())
        .limit(1)
    ).first()


def profile_context(db: Session, profile: InvestorProfile) -> engine.ProfileContext:
    q = latest_questionnaire(db, profile.user_id)
    ack = bool(
        profile.risk_override_acknowledged_at and q and profile.risk_override_acknowledged_at >= q.created_at
    )
    return engine.ProfileContext(
        configured_profile=profile.configured_risk_profile,
        questionnaire_profile=q.profile if q else None,
        override_acknowledged=ack,
        experience_level=profile.experience_level,
    )


def engine_params(db: Session) -> engine.EngineParams:
    params = all_parameters(db)
    ranges_raw = param_value(params, "etf_ranges_by_profile", {}) or {}
    ref = param_value(params, "cdt_reference_rate_ea")
    return engine.EngineParams(
        cdt_reference_rate_ea=float(ref) if ref is not None else None,
        debt_priority_margin=float(param_value(params, "debt_priority_margin", 0.02)),
        etf_ranges={k: (float(v[0]), float(v[1])) for k, v in ranges_raw.items()},
        starter_fund_months=int(param_value(params, "starter_fund_months", 1)),
    )


def _to_engine_input(inputs: dict, emergency_months: int) -> engine.DiagnosticInput:
    return engine.DiagnosticInput(
        income_monthly_net=Decimal(str(inputs["income_monthly_net"])),
        income_stability=inputs["income_stability"],
        essential_expenses_monthly=Decimal(str(inputs["essential_expenses_monthly"])),
        emergency_fund_current=Decimal(str(inputs["emergency_fund_current"])),
        available_savings=Decimal(str(inputs["available_savings"])),
        upcoming_expenses=[
            engine.UpcomingExpense(e["description"], Decimal(str(e["amount"])), date.fromisoformat(str(e["date"])))
            for e in inputs.get("upcoming_expenses", [])
        ],
        emergency_months=emergency_months,
    )


def run_engine(db: Session, profile: InvestorProfile, inputs: dict, today: date) -> dict:
    debts = db.scalars(select(Debt).where(Debt.user_id == profile.user_id)).all()
    goals = db.scalars(select(Goal).where(Goal.user_id == profile.user_id)).all()
    return engine.compute_diagnostic(
        _to_engine_input(inputs, profile.emergency_months),
        [engine.DebtIn(str(d.id), d.name, d.kind, d.balance, float(d.rate_ea), d.monthly_payment) for d in debts],
        [engine.GoalIn(str(g.id), g.name, g.target_amount, g.target_date, g.priority, g.current_saved) for g in goals],
        engine_params(db),
        profile_context(db, profile),
        today,
        review_months=profile.diagnostic_review_months,
    )


def texts_for(result: dict) -> dict:
    """Textos en lenguaje simple para cada código del resultado (plantillas en content/messages.yaml)."""
    msgs = load("messages")
    light = result["traffic_light"]
    return {
        "traffic_light": msgs["traffic_light"][light],
        "reasons": [render("reasons", r["code"], r["params"]) for r in result["reasons"]],
        "warnings": [render("warnings", w["code"], w["params"]) for w in result["warnings"]],
        "waterfall": {w["code"]: msgs["waterfall"][w["code"]] for w in result["waterfall"]},
        "vehicles": {k: msgs["vehicles"][v["vehicle"]] for k, v in result["buckets"].items()},
        "primary_action": render_action(result["primary_action"]["code"], result["primary_action"]["params"]),
        "profile_description": load("risk_questionnaire")["profile_descriptions"][result["profile"]["effective"]],
    }


def save_diagnostic(db: Session, profile: InvestorProfile, inputs: dict, today: date) -> FinancialDiagnostic:
    result = run_engine(db, profile, inputs, today)
    row = FinancialDiagnostic(
        user_id=profile.user_id,
        inputs=inputs,
        result=result,
        traffic_light=result["traffic_light"],
        investable_capital=Decimal(result["investable_capital"]),
    )
    db.add(row)
    db.flush()
    audit(db, profile.user_id, "calcular", "financial_diagnostics", str(row.id), {"semaforo": result["traffic_light"]})
    db.commit()
    db.refresh(row)
    return row
