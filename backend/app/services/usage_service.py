"""Presupuesto de las APIs con cupo: consultas de Alpha Vantage y gasto de la IA.

El cupo se reserva en la base ANTES de llamar y bajo un candado, así dos procesos a la vez no se pasan del tope.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ApiUsage
from app.services.core import param_value

MARKET, AI = "alphavantage", "ia"
# Ritmo propio, prudente: la fuente publica un tope de 25 al día y rechaza las ráfagas (docs/proveedores.md).
MARKET_PER_MINUTE = 5


class BudgetExhausted(Exception):
    """No queda cupo. `retry_after` son los segundos hasta poder intentarlo otra vez."""

    def __init__(self, message: str, retry_after: float):
        super().__init__(message)
        self.retry_after = retry_after


def _lock(db: Session, provider: str) -> None:
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"uso:{provider}"))))


def _sum(db: Session, column, provider: str, since: datetime):
    return db.scalar(select(func.coalesce(func.sum(column), 0)).where(ApiUsage.provider == provider, ApiUsage.created_at >= since))


def _day(now: datetime) -> datetime:
    return now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def _month(now: datetime) -> datetime:
    return _day(now).replace(day=1)


def reserve_market(db: Session, params: dict, operation: str, credits: int) -> ApiUsage:
    now = datetime.now(timezone.utc)
    _lock(db, MARKET)
    cap = int(param_value(params, "market_daily_credits", 22))
    if _sum(db, ApiUsage.credits, MARKET, _day(now)) + credits > cap:
        db.rollback()
        raise BudgetExhausted("Se alcanzó el tope diario de consultas de precios", (_day(now) + timedelta(days=1, minutes=5) - now).total_seconds())
    if _sum(db, ApiUsage.credits, MARKET, now - timedelta(seconds=62)) + credits > MARKET_PER_MINUTE:
        db.rollback()
        raise BudgetExhausted("Se alcanzó el tope por minuto de consultas de precios", 65)
    return _reserve(db, ApiUsage(provider=MARKET, operation=operation[:40], credits=credits, status="reservado"))


def reserve_ai(db: Session, params: dict, operation: str, worst_cost: Decimal) -> ApiUsage:
    """Reserva el costo máximo posible de la llamada; al terminar se corrige con el real."""
    now = datetime.now(timezone.utc)
    _lock(db, AI)
    cap = Decimal(str(param_value(params, "ai_monthly_cap_usd", 5)))
    if _sum(db, ApiUsage.cost_usd, AI, _month(now)) + worst_cost > cap:
        db.rollback()
        raise BudgetExhausted("Se alcanzó el tope de gasto de IA de este mes", 3600)
    calls = db.scalar(select(func.count()).select_from(ApiUsage).where(ApiUsage.provider == AI, ApiUsage.created_at >= _day(now)))
    if calls >= int(param_value(params, "ai_daily_calls", 40)):
        db.rollback()
        raise BudgetExhausted("Se alcanzó el máximo de explicaciones con IA de hoy", 3600)
    return _reserve(db, ApiUsage(provider=AI, operation=operation[:40], credits=0, cost_usd=worst_cost, status="reservado"))


def _reserve(db: Session, row: ApiUsage) -> ApiUsage:
    db.add(row)
    db.commit()  # suelta el candado y deja la reserva a la vista de los demás
    return row


def settle(db: Session, row: ApiUsage, status: str, detail: str | None = None, **real) -> None:
    row.status, row.detail = status, detail[:500] if detail else None
    for k, v in real.items():
        setattr(row, k, v)
    db.commit()


def summary(db: Session, params: dict) -> dict:
    now = datetime.now(timezone.utc)
    calls, tokens_in, tokens_out = db.execute(
        select(func.count(), func.coalesce(func.sum(ApiUsage.tokens_in), 0), func.coalesce(func.sum(ApiUsage.tokens_out), 0))
        .where(ApiUsage.provider == AI, ApiUsage.created_at >= _month(now))
    ).one()
    return {
        "market": {"used_today": int(_sum(db, ApiUsage.credits, MARKET, _day(now))), "daily_cap": int(param_value(params, "market_daily_credits", 22))},
        "ai": {
            "spent_month_usd": float(_sum(db, ApiUsage.cost_usd, AI, _month(now))), "monthly_cap_usd": float(param_value(params, "ai_monthly_cap_usd", 5)),
            "calls_month": calls, "tokens_in": int(tokens_in), "tokens_out": int(tokens_out),
        },
    }
