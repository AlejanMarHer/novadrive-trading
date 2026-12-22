"""Historia de un fondo a partir del valor diario de su unidad. Funciones puras; no pronostican nada."""
from __future__ import annotations

from datetime import date, timedelta

MIN_DAYS = 365  # con menos historia no se calculan escenarios
MAX_DAILY_JUMP = 0.10  # un salto diario mayor es un cambio de unidad o un error de la fuente, no un rendimiento


class HistoryError(ValueError):
    pass


def _quantile(sorted_values: list[float], q: float) -> float:
    pos = (len(sorted_values) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def rolling_returns(series: list[tuple[date, float]], days: int) -> list[float]:
    """Rendimiento de haber invertido en cada fecha y retirado `days` días después (con tolerancia de 5 días)."""
    out, j = [], 0
    for i, (d0, v0) in enumerate(series):
        target = d0 + timedelta(days=days)
        j = max(j, i)
        while j < len(series) and series[j][0] < target:
            j += 1
        if j == len(series):
            break
        if (series[j][0] - target).days <= 5:
            out.append(series[j][1] / v0 - 1)
    return out


def max_drawdown(series: list[tuple[date, float]]) -> dict:
    """Mayor caída desde un máximo anterior. `depth` es negativa o cero."""
    peak_day, peak = series[0]
    worst = {"depth": 0.0, "from": peak_day, "to": peak_day}
    for d, v in series:
        if v > peak:
            peak_day, peak = d, v
        drop = v / peak - 1
        if drop < worst["depth"]:
            worst = {"depth": drop, "from": peak_day, "to": d}
    return worst


def fund_stats(series: list[tuple[date, float]], horizon_days: int) -> dict:
    """Escenarios históricos para el horizonte: percentiles 5, 50 y 95 de lo que efectivamente pasó."""
    if len(series) < 2 or (series[-1][0] - series[0][0]).days < MIN_DAYS:
        raise HistoryError("El fondo tiene menos de un año de historia pública")
    for (_, a), (_, b) in zip(series, series[1:]):
        if abs(b / a - 1) > MAX_DAILY_JUMP:
            raise HistoryError("La historia publicada tiene saltos que no parecen rendimientos")
    returns = sorted(rolling_returns(series, horizon_days))
    if len(returns) < 60:
        raise HistoryError("No hay suficiente historia para ese plazo")
    dd = max_drawdown(series)
    monthly = rolling_returns(series, 30)
    return {
        "from": series[0][0].isoformat(), "to": series[-1][0].isoformat(), "days": len(series), "horizon_days": horizon_days,
        "pessimistic": round(_quantile(returns, 0.05), 6), "base": round(_quantile(returns, 0.5), 6),
        "optimistic": round(_quantile(returns, 0.95), 6),
        "max_drawdown": round(dd["depth"], 6), "drawdown_from": dd["from"].isoformat(), "drawdown_to": dd["to"].isoformat(),
        "worst_month": round(min(monthly), 6), "negative_months_share": round(sum(r < 0 for r in monthly) / len(monthly), 4),
    }
