"""Medidas de un ETF o acción a partir de su historia real, vistas en pesos. Funciones puras; no pronostican nada."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from app.quant.funds import HistoryError, _quantile, max_drawdown

Series = list[tuple[date, float]]
WINDOW_YEARS = 5
WINDOW_WEEKS = 261  # cinco años
YEAR_WEEKS = 52
MIN_WINDOWS = 100
MAX_GAP_DAYS = 21  # un hueco mayor es historia incompleta
MODEL_VERSION = 1


@dataclass(frozen=True)
class Week:
    """Una semana de mercado. `adjusted` incluye dividendos reinvertidos y divisiones; `close` es el precio tal como se negoció."""

    day: date
    close: float
    adjusted: float
    volume: int
    dividend: float


def to_cop(usd: Series, trm: Series) -> Series:
    """Convierte cada día con la TRM que regía ese día (la última publicada)."""
    out, j, rate = [], 0, None
    for d, v in usd:
        while j < len(trm) and trm[j][0] <= d:
            rate = trm[j][1]
            j += 1
        if rate is not None:
            out.append((d, v * rate))
    return out


def annualized(total: float, years: float) -> float:
    return (1 + total) ** (1 / years) - 1 if total > -1 else -1.0


def volatility(series: Series) -> float:
    """Desviación anual de los cambios semanales."""
    logs = [math.log(b / a) for (_, a), (_, b) in zip(series, series[1:])]
    if len(logs) < 2:
        return 0.0
    mean = sum(logs) / len(logs)
    return math.sqrt(sum((x - mean) ** 2 for x in logs) / (len(logs) - 1) * YEAR_WEEKS)


def _windows(series: Series, weeks: int) -> list[float]:
    """Resultado de haber entrado en cada semana y salido `weeks` semanas después."""
    return [b / a - 1 for (_, a), (_, b) in zip(series, series[weeks:])]


def _change(series: Series, weeks: int) -> float | None:
    return series[-1][1] / series[-1 - weeks][1] - 1 if len(series) > weeks else None


def last_split(history: list[Week]) -> date | None:
    """Última semana en que el precio negociado saltó y el ajustado no: una división (o agrupación) de acciones."""
    found = None
    for a, b in zip(history, history[1:]):
        jump = (b.adjusted / a.adjusted) / ((b.close + b.dividend) / a.close)
        if jump > 1.4 or jump < 0.7:
            found = b.day
    return found


def etf_metrics(history: list[Week], trm: Series, min_years: float) -> dict:
    """`history`: semanas del más viejo al más nuevo; `trm`: pesos por dólar. Todo se mide con cierres semanales."""
    total = [(w.day, w.adjusted) for w in history]
    cop = to_cop(total, trm)
    if len(cop) < 2:
        raise HistoryError("No hay historia suficiente")
    if any((b - a).days > MAX_GAP_DAYS for (a, _), (b, _) in zip(cop, cop[1:])):
        raise HistoryError("La historia publicada tiene huecos")
    years = (cop[-1][0] - cop[0][0]).days / 365.25
    if years < min_years:
        raise HistoryError(f"Tiene {years:.0f} años de historia y pedimos al menos {min_years:.0f}")
    windows, year = sorted(_windows(cop, WINDOW_WEEKS)), _windows(cop, YEAR_WEEKS)
    if len(windows) < MIN_WINDOWS:
        raise HistoryError("No hay suficientes períodos de cinco años para comparar")
    in_cop, in_usd = max_drawdown(cop), max_drawdown(total)
    recent = history[-WINDOW_WEEKS:]
    dividend = sum(w.dividend / w.close for w in recent) / (len(recent) / YEAR_WEEKS)
    average = sum(v for _, v in total[-40:]) / len(total[-40:])
    # La última semana puede ir incompleta: no se usa para el volumen.
    traded = [w.close * w.volume / 5 for w in history[-13:-1] if w.volume]
    split = last_split(history)
    return {
        "from": cop[0][0].isoformat(), "to": cop[-1][0].isoformat(), "years": round(years, 1), "window_years": WINDOW_YEARS, "windows": len(windows),
        "pessimistic": round(_quantile(windows, 0.05), 6), "base": round(_quantile(windows, 0.5), 6), "optimistic": round(_quantile(windows, 0.95), 6),
        "worst_window": round(windows[0], 6), "losing_share": round(sum(w < 0 for w in windows) / len(windows), 4),
        "max_drawdown": round(in_cop["depth"], 6), "drawdown_from": in_cop["from"].isoformat(), "drawdown_to": in_cop["to"].isoformat(),
        "max_drawdown_usd": round(in_usd["depth"], 6), "current_drawdown": round(cop[-1][1] / max(v for _, v in cop) - 1, 6), "worst_year": round(min(year), 6), "volatility": round(volatility(cop), 6),
        "return_1y": _r(_change(cop, YEAR_WEEKS)), "return_1y_usd": _r(_change(total, YEAR_WEEKS)), "above_average_200": total[-1][1] >= average,
        "dividend_yield": round(dividend, 6), "traded_usd": round(sum(traded) / len(traded)) if traded else None,
        "last_split": split.isoformat() if split else None,
    }


def _r(x: float | None) -> float | None:
    return None if x is None else round(x, 6)


@dataclass(frozen=True)
class Costs:
    """Fracciones. Los costos que la persona consultó en su plataforma."""

    commission: float = 0.0  # al comprar y al vender
    fx_spread: float = 0.0  # diferencia entre el dólar de la plataforma y la TRM, al entrar y al salir
    custody_year: float = 0.0


@dataclass(frozen=True)
class EtfOutcome:
    capital: float
    gross_gain: float  # lo que habría ganado el ETF antes de costos e impuestos
    costs: float
    taxes: float
    final_amount: float
    net_gain: float
    net_ea: float
    real_gain: float | None


def etf_outcome(
    amount: float, total_return: float, costs: Costs, dividend_yield: float, dividend_withholding: float, gains_tax: float,
    inflation: float | None, years: int = WINDOW_YEARS,
) -> EtfOutcome:
    """Resultado neto de mantener `years` años. El costo anual del propio ETF ya viene descontado en su precio."""
    side = (1 - costs.commission) * (1 - costs.fx_spread)
    growth = 1 + total_return
    no_tax = amount * side * growth * (1 - costs.custody_year) ** years * side
    before_gains_tax = no_tax * (1 - dividend_yield * dividend_withholding) ** years
    gains = max(before_gains_tax - amount, 0.0) * gains_tax
    final = before_gains_tax - gains
    real = final / (1 + inflation) ** years - amount if inflation is not None else None
    return EtfOutcome(
        capital=amount, gross_gain=amount * total_return, costs=amount * growth - no_tax, taxes=no_tax - before_gains_tax + gains,
        final_amount=final, net_gain=final - amount, net_ea=annualized(final / amount - 1, years), real_gain=real,
    )
