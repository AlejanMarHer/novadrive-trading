"""Práctica con dinero ficticio y candados del laboratorio (secciones 5 y 17). Aquí nada mueve ni representa dinero real."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.education import lessons
from app.education.content import load
from app.models import InvestorProfile, PracticePosition, Signal
from app.providers import binance
from app.quant.backtest import net_result
from app.quant.strategies import Costs
from app.services import lab_service as lab
from app.services.core import all_parameters, audit, param_value

LESSON = "cripto_fraudes"
MAX_OPEN = 10


class LabError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def positions(db: Session, user_id) -> list[PracticePosition]:
    return list(db.scalars(select(PracticePosition).where(PracticePosition.user_id == user_id).order_by(PracticePosition.opened_at.desc())))


def balance(rows: list[PracticePosition], params: dict) -> dict:
    start = Decimal(str(param_value(params, "lab_practice_capital_cop", 1_000_000)))
    won = sum((p.result_cop or Decimal("0") for p in rows), Decimal("0"))
    used = sum((p.amount_cop for p in rows if p.status == "abierta"), Decimal("0"))
    return {"start": int(start), "result": int(won), "in_use": int(used), "free": int(max(start + won - used, Decimal("0")))}


def open_position(
    db: Session, profile: InvestorProfile, *, symbol: str, amount: Decimal, stop: float | None, target: float | None, reason: str, signal_id: uuid.UUID | None, now: datetime,
) -> PracticePosition:
    """Abre una práctica al precio de este momento. Siempre pide por escrito la razón y el punto de salida."""
    if profile.lab_enabled_at is None:
        raise LabError("lab_disabled", "Activa primero el laboratorio", 409)
    params, rows = all_parameters(db), positions(db, profile.user_id)
    if signal_id is not None:
        s = db.get(Signal, signal_id)
        if s is None or s.symbol != symbol:
            raise LabError("not_found", "Señal no encontrada", 404)
        if s.status != "abierta" or now > s.valid_until:
            raise LabError("signal_expired", "Esa señal ya no está vigente. Puedes practicar por tu cuenta escribiendo tu propio punto de salida.", 409)
        stop, target = s.stop, s.target
    if stop is None:
        raise LabError("missing_stop", "Escribe en qué precio aceptarías que te equivocaste y saldrías")
    if amount > balance(rows, params)["free"]:
        raise LabError("no_balance", "No tienes tanto dinero ficticio disponible")
    if sum(p.status == "abierta" for p in rows) >= MAX_OPEN:
        raise LabError("too_many", f"Puedes tener máximo {MAX_OPEN} prácticas abiertas a la vez")
    trm = lab.trm_now(db, now.astimezone(ZoneInfo(profile.timezone)).date())
    if trm is None:
        raise LabError("no_trm", "Falta una TRM vigente para calcular en pesos. Actualízala en Ajustes → Fuentes.", 409)
    price = binance.ticker(symbol)
    if not stop < price:
        raise LabError("bad_stop", "El punto de salida debe estar por debajo del precio actual")
    if target is not None and not target > price:
        raise LabError("bad_target", "El objetivo debe estar por encima del precio actual")
    c = lab.costs(params)
    p = PracticePosition(
        user_id=profile.user_id, symbol=symbol, signal_id=signal_id, opened_at=now, amount_cop=amount, entry_price=price, stop=stop, target=target, trm_open=trm,
        reason=reason, costs={"commission": c.commission, "slippage": c.slippage}, checked_to=now, status="abierta",
    )
    db.add(p)
    db.flush()
    audit(db, profile.user_id, "abrir", "practice_positions", str(p.id), {"simulacion": True})
    db.commit()
    db.refresh(p)
    return p


def _own(db: Session, profile: InvestorProfile, practice_id: uuid.UUID) -> PracticePosition:
    p = db.scalars(select(PracticePosition).where(PracticePosition.id == practice_id).with_for_update()).first()
    if p is None or p.user_id != profile.user_id:
        raise LabError("not_found", "Práctica no encontrada", 404)
    return p


def close_position(db: Session, profile: InvestorProfile, practice_id: uuid.UUID, now: datetime) -> PracticePosition:
    """Termina una práctica a mano. Antes revisa si el precio ya había tocado la salida o el objetivo."""
    p = _own(db, profile, practice_id)
    symbol = p.symbol
    if p.status == "abierta":
        lab.data.sync(db, symbol, lab.FOLLOW, now)
        lab.follow_up(db, symbol)
        p = _own(db, profile, practice_id)
    if p.status != "abierta":
        db.commit()
        return p
    price = binance.ticker(symbol)
    trm = lab.trm_now(db, now.astimezone(ZoneInfo(profile.timezone)).date()) or p.trm_open
    p.status, p.closed_at, p.exit_price, p.checked_to = "manual", now, price, now
    p.result = round(net_result(p.entry_price, price, Costs(**p.costs)), 6)
    lab.settle_practice(p, trm)
    audit(db, profile.user_id, "cerrar", "practice_positions", str(p.id), {"simulacion": True})
    db.commit()
    db.refresh(p)
    return p


def note(db: Session, profile: InvestorProfile, practice_id: uuid.UUID, lesson: str) -> PracticePosition:
    p = _own(db, profile, practice_id)
    if p.status == "abierta":
        raise LabError("still_open", "Anota lo que aprendiste cuando termine la práctica", 409)
    p.lesson = lesson
    db.commit()
    db.refresh(p)
    return p


# ---------- Candados ----------
def _need(ok: bool, key: str, have: int | None = None, need: int | None = None, link: str | None = None) -> dict:
    return {"key": key, "done": ok, "text": load("lab")["locks"][key].format(necesario=need), "have": have, "need": need, "link": link}


def locks(db: Session, profile: InvestorProfile, today: date) -> dict:
    """Qué falta para la guía de criptomonedas y para el nivel intermedio."""
    params, rows = all_parameters(db), positions(db, profile.user_id)
    tz = ZoneInfo(profile.timezone)
    lesson = LESSON in lessons.completed(db, profile.user_id)
    days = (today - min(p.opened_at for p in rows).astimezone(tz).date()).days if rows else 0
    closed = sum(p.status != "abierta" for p in rows)
    history = lab.prospective(db)
    tracked = (today - history["since"].astimezone(tz).date()).days if history["since"] else 0
    need = {k: int(param_value(params, k, d)) for k, d in (("lab_practice_days", 30), ("lab_practice_closed", 5), ("lab_prospective_days", 90), ("lab_prospective_signals", 30))}
    base = [
        _need(lesson, "leccion", link="/aprender"),
        _need(days >= need["lab_practice_days"], "dias_practica", days, need["lab_practice_days"], "/laboratorio#practica"),
        _need(closed >= need["lab_practice_closed"], "practicas_terminadas", closed, need["lab_practice_closed"], "/laboratorio#practica"),
    ]
    level = base + [
        _need(tracked >= need["lab_prospective_days"], "dias_senales", tracked, need["lab_prospective_days"], "/laboratorio#senales"),
        _need(history["closed"] >= need["lab_prospective_signals"], "senales_terminadas", history["closed"], need["lab_prospective_signals"], "/laboratorio#senales"),
    ]
    return {
        "crypto_guide": {"open": all(x["done"] for x in base), "requirements": base},
        "intermediate": {"open": all(x["done"] for x in level), "requirements": level, "current": profile.experience_level == "intermedio"},
    }


def missing(lock: dict) -> str:
    return "; ".join(x["text"] for x in lock["requirements"] if not x["done"])
