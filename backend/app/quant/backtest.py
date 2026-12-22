"""Simulador, medidas y validación walk-forward del laboratorio. Las mismas reglas de salida sirven para la prueba
con historia y para evaluar hacia adelante las señales y las prácticas.

Reglas conservadoras: se entra en la apertura siguiente; si en una misma vela se tocan la salida y el objetivo, cuenta
la salida; si el precio abre más abajo de la salida, se sale a ese precio peor. Siempre se cobran comisión y deslizamiento.
"""
from __future__ import annotations

import math
from bisect import bisect_left
from dataclasses import dataclass

from app.quant.strategies import TIMEFRAMES, WARMUP, Bars, Costs, Params, Setup, Strategy, find_setups

YEAR = 365 * 86_400
# Días de entrenamiento y de prueba en cada tramo.
WINDOWS = {"1h": (365, 90), "4h": (730, 180), "1d": (1095, 180)}
MIN_TRAIN_TRADES = 5
MIN_TRADES = 30  # con menos operaciones no se concluye nada
CURVE_POINTS = 160


@dataclass(frozen=True)
class Exit:
    price: float
    reason: str  # salida | objetivo | tiempo | fin


@dataclass(frozen=True)
class Trade:
    entry_index: int
    exit_index: int
    entry: float
    exit: float
    reason: str
    result: float  # fracción después de costos


def check_exit(o: float, h: float, lo: float, stop: float, target: float | None) -> Exit | None:
    """¿Esta vela habría cerrado la posición?"""
    if lo <= stop:
        return Exit(min(o, stop), "salida")
    if target is not None and h >= target:
        return Exit(target, "objetivo")
    return None


def net_result(entry: float, exit_price: float, costs: Costs) -> float:
    """Ganancia o pérdida después de comisión y deslizamiento al entrar y al salir."""
    paid = entry * (1 + costs.slippage) * (1 + costs.commission)
    received = exit_price * (1 - costs.slippage) * (1 - costs.commission)
    return received / paid - 1


def simulate(b: Bars, setups: dict[int, Setup], costs: Costs, max_bars: int, start: int, end: int) -> tuple[list[Trade], list[float]]:
    """Opera entre las velas [start, end) con todo el capital simulado y una sola posición a la vez.
    Devuelve las operaciones y el valor del capital al cierre de cada vela (empieza en 1)."""
    trades: list[Trade] = []
    equity: list[float] = []
    capital, i = 1.0, start
    while i < end:
        s = setups.get(i - 1)
        # Si abre por fuera del plan, no hay entrada.
        if s is None or not s.stop < b.o[i] < s.target:
            equity.append(capital)
            i += 1
            continue
        entry, first = b.o[i], i
        while True:
            out = check_exit(b.o[i], b.h[i], b.l[i], s.stop, s.target)
            if out is None and i - first + 1 >= max_bars:
                out = Exit(b.c[i], "tiempo")
            if out is None and i == end - 1:
                out = Exit(b.c[i], "fin")
            if out:
                break
            equity.append(capital * (1 + net_result(entry, b.c[i], costs)))
            i += 1
        result = net_result(entry, out.price, costs)
        capital *= 1 + result
        equity.append(capital)
        trades.append(Trade(first, i, entry, out.price, out.reason, result))
        i += 1
    return trades, equity


def drawdown(equity: list[float]) -> float:
    """Mayor caída desde un máximo, contando el capital inicial (1)."""
    peak, worst = 1.0, 0.0
    for v in equity:
        peak = max(peak, v)
        worst = max(worst, 1 - v / peak)
    return worst


def performance(equity: list[float], seconds: int) -> dict:
    """Medidas de una curva que empieza en 1. Sharpe y Sortino no descuentan una tasa libre de riesgo."""
    moves = [b / a - 1 for a, b in zip([1.0, *equity], equity)]
    per_year, n = YEAR / seconds, len(moves)
    total = equity[-1] - 1
    mean = sum(moves) / n
    sd = math.sqrt(sum((m - mean) ** 2 for m in moves) / (n - 1)) if n > 1 else 0.0
    down = math.sqrt(sum(min(m, 0.0) ** 2 for m in moves) / n)
    return {
        "total_return": round(total, 6), "cagr": round((1 + total) ** (per_year / n) - 1, 6) if total > -1 else -1.0,
        "volatility": round(sd * math.sqrt(per_year), 6), "sharpe": round(mean / sd * math.sqrt(per_year), 3) if sd else None,
        "sortino": round(mean / down * math.sqrt(per_year), 3) if down else None, "max_drawdown": round(drawdown(equity), 6),
    }


def trade_stats(results: list[float]) -> dict:
    won, lost = [r for r in results if r > 0], [r for r in results if r <= 0]
    return {
        "trades": len(results), "win_rate": round(len(won) / len(results), 4) if results else None,
        "average_win": round(sum(won) / len(won), 6) if won else None, "average_loss": round(sum(lost) / len(lost), 6) if lost else None,
        "expectancy": round(sum(results) / len(results), 6) if results else None,
        "profit_factor": round(sum(won) / -sum(lost), 3) if lost and sum(lost) else None,
    }


def _score(trades: list[Trade], equity: list[float]) -> float:
    """Para escoger parámetros en el entrenamiento: ganancia por cada punto de caída."""
    if len(trades) < MIN_TRAIN_TRADES:
        return -math.inf
    return math.log(max(equity[-1], 1e-9)) / max(drawdown(equity), 0.05)


def verdict(metrics: dict, hold: dict) -> str:
    if metrics["trades"] < MIN_TRADES:
        return "insuficiente"
    if metrics["total_return"] <= 0:
        return "perdio"
    if metrics["total_return"] < hold["total_return"] and (metrics["sharpe"] or 0) <= (hold["sharpe"] or 0):
        return "peor_que_mantener"
    return "gano_menos_con_menos_susto" if metrics["total_return"] < hold["total_return"] else "gano_mas"


def walk_forward(b: Bars, strategy: Strategy, timeframe: str, costs: Costs) -> dict | None:
    """Escoge parámetros con un tramo del pasado y los prueba en el tramo siguiente, que nunca vio. Solo cuentan esos tramos.
    `None` si la historia no alcanza para al menos dos."""
    seconds = TIMEFRAMES[timeframe]
    train, test = (days * 86_400 // seconds for days in WINDOWS[timeframe])
    grid = [(p, find_setups(b, strategy, p, costs)) for p in strategy.grid()]

    def best(end: int) -> tuple[Params, dict[int, Setup]]:
        return max(grid, key=lambda g: _score(*simulate(b, g[1], costs, strategy.max_bars, end - train, end)))

    first = WARMUP + train
    folds, trades, equity = [], [], []
    start = first
    while start + test // 2 <= len(b):  # el último tramo puede ir por la mitad
        end = min(start + test, len(b))
        params, setups = best(start)
        t, e = simulate(b, setups, costs, strategy.max_bars, start, end)
        base = equity[-1] if equity else 1.0
        equity += [base * v for v in e]
        trades += t
        folds.append({"from": b.t[start], "to": b.t[end - 1], "params": params, "return": round(e[-1] - 1, 6), "trades": len(t)})
        start = end
    if len(folds) < 2:
        return None
    last = first + len(equity)
    entry = b.o[first]
    held = [1 + net_result(entry, c, costs) for c in b.c[first:last]]
    metrics = performance(equity, seconds) | trade_stats([t.result for t in trades])
    metrics["exposure"] = round(sum(t.exit_index - t.entry_index + 1 for t in trades) / len(equity), 4)
    metrics["worst_trade"] = round(min((t.result for t in trades), default=0.0), 6)
    hold = performance(held, seconds)
    marks = sorted({round(k * (len(equity) - 1) / (CURVE_POINTS - 1)) for k in range(CURVE_POINTS)})
    return {
        "from": b.t[first], "to": b.t[last - 1], "metrics": metrics, "hold": hold, "verdict": verdict(metrics, hold), "folds": folds,
        "positive_folds": sum(f["return"] > 0 for f in folds), "params": best(len(b))[0],
        "curve": [[b.t[first + k], round(equity[k], 5), round(held[k], 5)] for k in marks],
    }


def follow(b: Bars, since: int, entry: float, stop: float, target: float | None, costs: Costs, until: int | None = None) -> dict | None:
    """Recorre las velas que abrieron en `since` o después y dice cómo terminó una posición. `None` si sigue abierta.
    `until` es el momento en que se cierra por tiempo."""
    for i in range(bisect_left(b.t, since), len(b)):
        if until is not None and b.t[i] >= until:
            return {"at": b.t[i], "price": b.o[i], "reason": "tiempo", "result": net_result(entry, b.o[i], costs)}
        out = check_exit(b.o[i], b.h[i], b.l[i], stop, target)
        if out:
            return {"at": b.t[i], "price": out.price, "reason": out.reason, "result": net_result(entry, out.price, costs)}
    return None
