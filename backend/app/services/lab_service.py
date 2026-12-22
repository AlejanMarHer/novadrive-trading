"""Señales en simulación, su historial hacia adelante y las pruebas con historia (sección 17).

Una señal se guarda al emitirse, con el precio de ese momento, y después solo se anota cómo terminó. Se evalúa con velas
que abrieron DESPUÉS de emitirla, así que nunca aprovecha información del futuro.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import BacktestResult, PracticePosition, Signal
from app.providers import binance
from app.providers.base import VIGENTE, ProviderError
from app.quant import backtest as bt
from app.quant.etf import to_cop
from app.quant.strategies import STRATEGIES, TIMEFRAMES, VALID_BARS, VERSION, WARMUP, Costs, default_params, reading, setup_at
from app.services import etf_service as etf
from app.services import lab_data as data
from app.services import market_service as market
from app.services.core import all_parameters, param_value

RECENT = 1000  # velas con las que se leen los indicadores: suficientes para que las medias largas se estabilicen
FOLLOW = "5m"  # con estas velas se revisa cómo termina cada señal
MAX_DELAY = 2700  # segundos: el reloj corre cada 30 minutos
ZONE_ATR = 0.25
MAX_MOVE_ATR = 0.5


def utc(seconds: int | float) -> datetime:
    return datetime.fromtimestamp(seconds, timezone.utc)


def costs(params: dict) -> Costs:
    return Costs(float(param_value(params, "lab_commission", 0.001)), float(param_value(params, "lab_slippage", 0.0005)))


# ---------- Pruebas con historia ----------
def latest_backtests(db: Session) -> dict[tuple[str, str, str], BacktestResult]:
    b = BacktestResult
    rows = db.scalars(select(b).distinct(b.symbol, b.timeframe, b.strategy).where(b.version == VERSION).order_by(b.symbol, b.timeframe, b.strategy, b.data_to.desc()))
    return {(r.symbol, r.timeframe, r.strategy): r for r in rows}



def _in_pesos(result: dict, trm: list, cdt: dict | None) -> dict | None:
    """Convierte el resultado a pesos y lo compara con haber dejado el dinero en CDT. Es una aproximación: usa la tasa de hoy."""
    ends = [utc(result[k]).date() for k in ("from", "to")]
    rates = dict(to_cop([(d, 1.0) for d in ends], trm))
    if len(rates) < 2:
        return None
    change, years = rates[ends[1]] / rates[ends[0]], (ends[1] - ends[0]).days / 365.25
    return {
        "strategy": round((1 + result["metrics"]["total_return"]) * change - 1, 6), "hold": round((1 + result["hold"]["total_return"]) * change - 1, 6),
        "cdt": round((1 + cdt["rate_ea"]) ** years - 1, 6) if cdt else None, "cdt_rate": cdt["rate_ea"] if cdt else None, "cdt_as_of": cdt["as_of"] if cdt else None,
        "years": round(years, 1),
    }


def run_backtests(db: Session, symbol: str, timeframe: str, now: datetime) -> dict:
    """Valida las tres estrategias en esta moneda y temporalidad con toda la historia guardada."""
    params = all_parameters(db)
    charge, bars = costs(params), data.load(db, symbol, timeframe)
    cdt = market.reference_for(db, 360, now.date())
    try:
        trm = etf.trm_history()
    except ProviderError:
        trm = []  # sin TRM se muestra solo en dólares
    done = 0
    for s in STRATEGIES.values():
        r = bt.walk_forward(bars, s, timeframe, charge)
        if r is None:
            continue
        r["cop"] = _in_pesos(r, trm, cdt)
        r["costs"] = {"commission": charge.commission, "slippage": charge.slippage}
        db.execute(
            pg_insert(BacktestResult)
            .values(symbol=symbol, timeframe=timeframe, strategy=s.key, version=VERSION, data_to=utc(r["to"]), params=r["params"], result=r, source=binance.SOURCE)
            .on_conflict_do_nothing(constraint="uq_backtest")
        )
        done += 1
    db.commit()
    return {"symbol": symbol, "timeframe": timeframe, "strategies": done}


# ---------- Señales ----------
def _open_signals(db: Session, symbol: str | None = None) -> list[Signal]:
    q = select(Signal).where(Signal.status == "abierta")
    return list(db.scalars(q.where(Signal.symbol == symbol) if symbol else q))


def emit(db: Session, symbol: str, now: datetime) -> list[Signal]:
    """Revisa la última vela cerrada de cada temporalidad. Con datos viejos, precios que no coinciden o costos muy altos no emite nada."""
    params = all_parameters(db)
    check = data.cross_check(db, symbol, now, float(param_value(params, "lab_max_divergence", 0.02)))
    if check == "difiere":
        return []
    charge, tested, live, new = costs(params), latest_backtests(db), None, []
    busy = {(s.timeframe, s.strategy) for s in _open_signals(db, symbol)}
    for timeframe, step in TIMEFRAMES.items():
        bars = data.load(db, symbol, timeframe, RECENT)
        i = len(bars) - 1
        if i < WARMUP or not 0 <= now.timestamp() - (bars.t[i] + step) <= min(step, max(MAX_DELAY, step // 6)):
            continue
        for s in STRATEGIES.values():
            if (timeframe, s.key) in busy:
                continue
            r = tested.get((symbol, timeframe, s.key))
            p = r.params if r else default_params(s.key)
            setup = setup_at(bars, i, s, p, charge)
            if setup is None:
                continue
            live = live or binance.ticker(symbol)
            atr = bars.get("atr")[i]
            if abs(live - setup.price) > MAX_MOVE_ATR * atr:
                continue  # el precio ya se alejó de la zona de entrada
            context = {
                "reading": reading(bars), "cross_check": check, "reward_risk": round((setup.target - live) / (live - setup.stop), 2), "first_target": live + (live - setup.stop),
                "round_trip": charge.round_trip, "costs": {"commission": charge.commission, "slippage": charge.slippage},
                "backtest": {"verdict": r.result["verdict"], "trades": r.result["metrics"]["trades"], "total_return": r.result["metrics"]["total_return"]} if r else None,
            }
            row = {
                "symbol": symbol, "timeframe": timeframe, "strategy": s.key, "version": VERSION, "params": p, "candle_time": utc(bars.t[i]), "emitted_at": now, "price": live,
                "zone_low": max(setup.price - ZONE_ATR * atr, setup.stop), "zone_high": setup.price + ZONE_ATR * atr, "stop": setup.stop, "target": setup.target,
                "valid_until": utc(bars.t[i] + step * (1 + VALID_BARS)), "expires_at": now + timedelta(seconds=step * s.max_bars), "context": context,
                "source": binance.SOURCE, "checked_to": now,
            }
            new += db.scalars(pg_insert(Signal).values(**row).on_conflict_do_nothing(constraint="uq_signal").returning(Signal))
    db.commit()
    return new


def follow_up(db: Session, symbol: str) -> int:
    """Revisa con las velas nuevas si alguna señal o práctica abierta terminó."""
    signals = _open_signals(db, symbol)
    practices = list(db.scalars(select(PracticePosition).where(PracticePosition.status == "abierta", PracticePosition.symbol == symbol)))
    rows = [*signals, *practices]
    if not rows:
        return 0
    bars = data.load(db, symbol, FOLLOW, since=min(r.checked_to for r in rows))
    if not len(bars):
        return 0
    closed, trm = 0, market.latest_indicator(db, "trm")
    for r in rows:
        signal = isinstance(r, Signal)
        charge = Costs(**(r.context["costs"] if signal else r.costs))
        end = bt.follow(bars, math.ceil(r.checked_to.timestamp()), r.price if signal else r.entry_price, r.stop, r.target, charge, int(r.expires_at.timestamp()) if signal else None)
        if end is None:
            r.checked_to = max(r.checked_to, utc(bars.t[-1] + TIMEFRAMES[FOLLOW]))
            continue
        r.status, r.closed_at, r.exit_price, r.result, r.checked_to = end["reason"], utc(end["at"]), end["price"], round(end["result"], 6), utc(end["at"])
        if not signal:
            settle_practice(r, float(trm.value) if trm else r.trm_open)
        closed += 1
    db.commit()
    return closed


def settle_practice(p: PracticePosition, trm: float) -> None:
    """Lo ganado o perdido en pesos ficticios incluye el cambio del dólar."""
    p.trm_close = trm
    p.result_cop = round(float(p.amount_cop) * ((1 + p.result) * trm / p.trm_open - 1))


def prospective(db: Session) -> dict:
    """Historial hacia adelante: solo señales emitidas en vivo por la versión actual de las reglas."""
    first = db.scalar(select(func.min(Signal.emitted_at)).where(Signal.version == VERSION))
    closed = list(db.execute(select(Signal.symbol, Signal.timeframe, Signal.strategy, Signal.result).where(Signal.version == VERSION, Signal.status != "abierta")))
    groups: dict[str, list[float]] = {k: [] for k in STRATEGIES}
    for r in closed:
        groups[r.strategy].append(r.result)
    return {"since": first, "closed": len(closed), "strategies": {k: bt.trade_stats(v) for k, v in groups.items()}, "total": bt.trade_stats([r.result for r in closed])}


def tick(db: Session, symbol: str, now: datetime) -> str:
    closed = follow_up(db, symbol)
    new = emit(db, symbol, now)
    return f"{symbol}: {len(new)} señal(es) nueva(s), {closed} terminada(s)"


def trm_now(db: Session, today) -> float | None:
    t = market.current_trm(db, today)
    return float(t["value"]) if t and t["status"] == VIGENTE else None
