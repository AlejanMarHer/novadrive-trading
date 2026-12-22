"""Comparación justa entre ETF que nacieron en años distintos. Funciones puras.

La rentabilidad se mide en los años que todos comparten. El riesgo se mide en un período, también igual para todos,
que incluye la crisis de 2008; quien no la vivió completa toma las cifras de un ETF más antiguo y parecido.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.quant.funds import _quantile, max_drawdown

CRISIS_START = date(2007, 10, 31)  # la bolsa de Estados Unidos llegó a su punto más alto en octubre de 2007
WINDOW_MONTHS = 60


@dataclass(frozen=True)
class Peer:
    symbol: str
    category: str
    broad: bool
    start: date  # primer dato de su historia completa
    worst_fall: float  # mayor caída de su historia completa, con cierres semanales
    chart: list[tuple[date, float]]  # un punto por mes, en pesos y con dividendos


@dataclass(frozen=True)
class Compared:
    since: date  # desde cuándo se compara la rentabilidad
    risk_since: date
    years: float
    base: float  # resultado del medio a cinco años
    losing_share: float
    max_drawdown: float
    reference: Peer | None  # ETF del que se tomó el riesgo, si el propio no vivió la crisis


def lived_crisis(start: date) -> bool:
    return start <= CRISIS_START


def _since(chart: list[tuple[date, float]], start: date) -> list[tuple[date, float]]:
    return [(d, v) for d, v in chart if (d.year, d.month) >= (start.year, start.month)]


def _five_years(chart: list[tuple[date, float]]) -> list[float]:
    return sorted(b / a - 1 for (_, a), (_, b) in zip(chart, chart[WINDOW_MONTHS:]))


def reference_for(p: Peer, peers: list[Peer]) -> Peer | None:
    """El ETF amplio que más cayó entre los que sí vivieron la crisis: primero de su misma categoría; si no hay, de todos."""
    old = [x for x in peers if x.broad and lived_crisis(x.start)]
    same = [x for x in old if x.category == p.category]
    return min(same or old, key=lambda x: x.worst_fall, default=None)


def compare(peers: list[Peer]) -> dict[str, Compared]:
    """Por símbolo. Sin ningún ETF que haya vivido la crisis no hay con qué medir el riesgo y no se compara."""
    old = [p for p in peers if lived_crisis(p.start)]
    if not any(p.broad for p in old):
        return {}
    since, risk_since = max(p.start for p in peers), max(p.start for p in old)
    out = {}
    for p in peers:
        ref = None if lived_crisis(p.start) else reference_for(p, peers)
        shared, risk = _since(p.chart, since), _since((ref or p).chart, risk_since)
        gains, falls = _five_years(shared), _five_years(risk)
        if not gains or not falls:
            continue
        out[p.symbol] = Compared(
            since=since, risk_since=risk_since, years=round((shared[-1][0] - shared[0][0]).days / 365.25, 1), base=round(_quantile(gains, 0.5), 6),
            losing_share=round(sum(g < 0 for g in falls) / len(falls), 4), max_drawdown=round(max_drawdown(risk)["depth"], 6), reference=ref,
        )
    return out
