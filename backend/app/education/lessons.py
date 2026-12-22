"""Ruta de aprendizaje: lecciones con ejemplos calculados sobre los montos de la propia persona."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.education.content import fill, load
from app.models import InvestorProfile, LearningProgress, UserLimits
from app.quant.fixed_income import cdt_outcome, round_cop
from app.services.core import all_parameters, audit, param_value
from app.services.diagnostic_service import latest_diagnostic

PREFIX = "leccion:"
ETF_REQUIRED = ("etf", "riesgo")
# Cifras ilustrativas para quien aún no tiene diagnóstico o cuando falta un dato. Se avisa en pantalla.
SAMPLE_EXPENSES, SAMPLE_RATE, SAMPLE_INFLATION, SAMPLE_SPECULATIVE = 2_000_000, 0.10, 0.05, 0.05


def _by_key() -> dict[str, dict]:
    return {x["key"]: x for x in load("lessons")["lessons"]}


def completed(db: Session, user_id) -> dict[str, datetime]:
    rows = db.scalars(select(LearningProgress).where(LearningProgress.user_id == user_id, LearningProgress.item_key.startswith(PREFIX)))
    return {r.item_key.removeprefix(PREFIX): r.completed_at for r in rows}


def missing_for_etf(db: Session, user_id) -> list[str]:
    done, lessons = completed(db, user_id), _by_key()
    return [lessons[k]["title"] for k in ETF_REQUIRED if k not in done]


def example_values(db: Session, profile: InvestorProfile) -> tuple[dict, bool]:
    """Valores de los ejemplos y si alguno es ilustrativo (porque la persona aún no lo ha registrado)."""
    params = all_parameters(db)
    diag = latest_diagnostic(db, profile.user_id)
    inputs = diag.inputs if diag else {}
    expenses = float(inputs.get("essential_expenses_monthly") or 0)
    amount = float(diag.investable_capital) if diag else 0
    if amount <= 0:
        amount = float(profile.reference_capital_min)
    rate, inflation = param_value(params, "cdt_reference_rate_ea"), param_value(params, "inflation_12m")
    coverage = param_value(params, "fogafin_coverage_cop")
    limits = db.get(UserLimits, profile.user_id)
    spec_pct = float(limits.max_pct_speculative) if limits and limits.confirmed_at else SAMPLE_SPECULATIVE
    sample = not expenses or rate is None or inflation is None
    expenses, rate, inflation = expenses or SAMPLE_EXPENSES, float(rate or SAMPLE_RATE), float(SAMPLE_INFLATION if inflation is None else inflation)
    net = cdt_outcome(Decimal(str(amount)), rate, 360, float(param_value(params, "withholding_rate_cdt", 0)), 0, False, None, "vencimiento").net_gain
    cop = {
        "gastos": expenses, "meta": expenses * profile.emergency_months, "monto": amount, "ganancia": net,
        "en1": amount * (1 + rate), "en5": amount * (1 + rate) ** 5, "en10": amount * (1 + rate) ** 10, "real5": amount / (1 + inflation) ** 5,
        "baja": amount * 0.005, "queda": amount * 0.7, "queda_dolar": amount * 0.7 * 0.9, "todo": amount * 0.5, "parte": amount * 0.1,
        "especulativo": amount * spec_pct, "cobertura": coverage or 0,
    }
    return {k: int(round_cop(v)) for k, v in cop.items()} | {"meses": profile.emergency_months, "tasa": rate, "inflacion": inflation}, sample


def view(db: Session, profile: InvestorProfile) -> dict:
    values, sample = example_values(db, profile)
    done = completed(db, profile.user_id)
    lessons = []
    for x in load("lessons")["lessons"]:
        v = values | ({"queda": int(values["especulativo"] * 0.2)} if x["key"] == "cripto_fraudes" else {})
        lessons.append(
            {
                "key": x["key"], "title": x["title"], "summary": x["summary"], "glossary": x["glossary"], "unlocks": x.get("unlocks"),
                "paragraphs": [fill(p, v) for p in x["paragraphs"]], "example": fill(x["example"], v), "completed_at": done.get(x["key"]),
                "quiz": [{"key": q["key"], "text": q["text"], "options": [{"key": k, "text": t} for k, t in q["options"].items()]} for q in x["quiz"]],
            }
        )
    return {"lessons": lessons, "done": len(done), "illustrative": sample}


def submit(db: Session, profile: InvestorProfile, key: str, answers: dict[str, str]) -> dict | None:
    """Revisa las respuestas. La lección se completa cuando todas son correctas; se puede repetir sin penalización."""
    lesson = _by_key().get(key)
    if lesson is None:
        return None
    results = [{"key": q["key"], "correct": answers.get(q["key"]) == q["correct"], "explanation": q["explain"]} for q in lesson["quiz"]]
    ok = all(r["correct"] for r in results)
    if ok:
        new = db.execute(
            pg_insert(LearningProgress).values(user_id=profile.user_id, item_key=PREFIX + key, completed_at=datetime.now(timezone.utc))
            .on_conflict_do_nothing().returning(LearningProgress.item_key)
        ).first()
        if new:
            audit(db, profile.user_id, "completar", "learning_progress", key, {})
        db.commit()
    return {"completed": ok, "results": results}
