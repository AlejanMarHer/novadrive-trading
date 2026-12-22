"""Puntuación de oportunidades (sección 11). Ordena opciones de la misma clase; NO es una probabilidad de ganar.

Cada criterio da de 0 a 100 o `None` cuando no aplica o falta el dato. Lo que falta no se inventa: su peso se
reparte entre los demás y baja la «confianza en la evidencia».
"""
from __future__ import annotations

from dataclasses import dataclass

WEIGHTS = {
    "rentabilidad": 20, "riesgo": 25, "fundamentales": 15, "tendencia": 10, "liquidez": 10, "costos": 10, "fuentes": 10,
}
CATEGORIES = ((85, "prioritaria"), (70, "interesante"), (55, "en_observacion"), (0, "no_prioritaria"))


def scale(x: float, points: list[tuple[float, float]]) -> float:
    """Interpolación lineal entre puntos (valor, puntos), con topes en los extremos."""
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


@dataclass(frozen=True)
class Score:
    total: int
    category: str
    confidence: str  # alta | media | baja
    criteria: list[dict]


def combine(values: dict[str, float | None], strong_evidence: bool = True) -> Score:
    known = {k: v for k, v in values.items() if v is not None}
    weight = sum(WEIGHTS[k] for k in known)
    if weight == 0:
        raise ValueError("Sin datos para puntuar")
    total = round(sum(WEIGHTS[k] * v for k, v in known.items()) / weight)
    category = next(name for floor, name in CATEGORIES if total >= floor)
    confidence = "alta" if weight >= 80 and strong_evidence else "media" if weight >= 60 else "baja"
    rows = [{"key": k, "weight": w, "points": round(values[k]) if values.get(k) is not None else None} for k, w in WEIGHTS.items()]
    return Score(total, category, confidence, rows)


REAL_RETURN = [(-0.02, 0), (0.0, 30), (0.03, 60), (0.06, 85), (0.09, 100)]


def score_market_asset(m: dict, real_ea: float | None, expense_ratio: float | None, fresh: bool, fundamentals: float | None, kind: str, lived_crisis: bool = True) -> Score:
    """ETF y acciones. `m` son las medidas de `etf_metrics`; en los ETF, las que se comparan vienen de `comparison`."""
    drop = scale(m["max_drawdown"], [(-0.7, 0), (-0.55, 20), (-0.4, 45), (-0.25, 75), (-0.1, 100)])
    losing = scale(m["losing_share"], [(0.0, 100), (0.1, 60), (0.3, 0)])
    trend = 50.0 * bool(m["above_average_200"]) + 50.0 * ((m["return_1y"] or 0) > 0)
    values = {
        "rentabilidad": scale(real_ea, REAL_RETURN) if real_ea is not None else None,
        "riesgo": (drop + losing) / 2,
        "fundamentales": fundamentals if kind == "accion" else None,  # un índice amplio no tiene un balance propio
        "tendencia": trend,
        "liquidez": scale(m["traded_usd"], [(1e6, 0), (1e7, 50), (1e8, 80), (1e9, 100)]) if m.get("traded_usd") else None,
        # Una acción no cobra administración: el criterio no aplica.
        "costos": scale(expense_ratio, [(0.0003, 100), (0.002, 80), (0.005, 50), (0.01, 10)]) if expense_ratio is not None else None,
        "fuentes": (50 if fresh else 0) + scale(m["years"], [(5, 0), (15, 50)]),
    }
    return combine(values, strong_evidence=m["years"] >= 15 and lived_crisis)


def score_cdt(real_ea: float | None, excess: int | None, supervised: bool | None, insured: bool | None, term_days: int, cost_share: float, fresh: bool) -> Score:
    risk = None if supervised is None or insured is None or excess is None else 0.0 if not (supervised and insured) else 40.0 if excess > 0 else 100.0
    return combine(
        {
            "rentabilidad": scale(real_ea, [(-0.02, 0), (0.0, 40), (0.02, 70), (0.04, 90), (0.06, 100)]) if real_ea is not None else None,
            "riesgo": risk,
            "fundamentales": None, "tendencia": None,  # una tasa fija no tiene ni una cosa ni la otra
            "liquidez": scale(term_days, [(30, 80), (90, 70), (180, 55), (360, 40), (720, 20)]),
            "costos": scale(cost_share, [(0.0, 100), (0.1, 75), (0.3, 20)]),
            "fuentes": 100.0 if fresh else 0.0,
        }
    )


def score_fundamentals(f: dict, price_to_earnings: float | None) -> float | None:
    """Promedio de lo que se pueda medir con los reportes. Con menos de tres medidas no se puntúa."""
    parts = []
    if f.get("revenue_growth_3y") is not None:
        parts.append(scale(f["revenue_growth_3y"], [(-0.05, 0), (0.0, 35), (0.05, 65), (0.15, 100)]))
    if f.get("net_margin") is not None:
        parts.append(scale(f["net_margin"], [(0.0, 0), (0.05, 45), (0.15, 80), (0.25, 100)]))
    if f.get("free_cash_flow") is not None and f.get("revenue"):
        parts.append(scale(f["free_cash_flow"] / f["revenue"], [(0.0, 0), (0.05, 50), (0.2, 100)]))
    if f.get("debt_to_equity") is not None:
        parts.append(scale(f["debt_to_equity"], [(0.3, 100), (1.0, 65), (2.0, 30), (4.0, 0)]))
    if price_to_earnings is not None:
        parts.append(scale(price_to_earnings, [(10, 100), (20, 70), (35, 30), (60, 0)]) if price_to_earnings > 0 else 0.0)
    return sum(parts) / len(parts) if len(parts) >= 3 else None
