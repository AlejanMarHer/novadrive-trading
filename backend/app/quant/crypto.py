"""Historia de una criptomoneda vista en pesos, para la guía. Describe lo que pasó; no pronostica nada."""
from __future__ import annotations

from datetime import date

from app.quant.etf import Series, to_cop
from app.quant.funds import HistoryError, _quantile, max_drawdown

WINDOW_DAYS = 365
MIN_DAYS = 3 * 365
MAX_GAP_DAYS = 7


def crypto_metrics(daily: Series, trm: Series) -> dict:
    """`daily`: cierres diarios en dólares; `trm`: pesos por dólar. Los escenarios son períodos de un año que ya pasaron."""
    cop = to_cop(daily, trm)
    if len(cop) < MIN_DAYS:
        raise HistoryError("No hay historia suficiente")
    if any((b - a).days > MAX_GAP_DAYS for (a, _), (b, _) in zip(cop, cop[1:])):
        raise HistoryError("La historia publicada tiene huecos")
    windows = sorted(b / a - 1 for (_, a), (_, b) in zip(cop, cop[WINDOW_DAYS:]))
    worst = max_drawdown(cop)
    top = max(v for _, v in cop)
    return {
        "from": cop[0][0].isoformat(), "to": cop[-1][0].isoformat(), "years": round(len(cop) / 365.25, 1), "window_years": 1, "windows": len(windows),
        "pessimistic": round(_quantile(windows, 0.05), 6), "base": round(_quantile(windows, 0.5), 6), "optimistic": round(_quantile(windows, 0.95), 6),
        "worst_window": round(windows[0], 6), "losing_share": round(sum(w < 0 for w in windows) / len(windows), 4),
        "max_drawdown": round(worst["depth"], 6), "drawdown_from": worst["from"].isoformat(), "drawdown_to": worst["to"].isoformat(),
        "current_drawdown": round(cop[-1][1] / top - 1, 6), "dividend_yield": 0.0, "last_split": None, "traded_usd": None,
        "chart": _monthly_chart(cop),
    }


def _monthly_chart(cop: Series) -> list[dict]:
    last_of_month: dict[str, tuple[date, float]] = {d.strftime("%Y-%m"): (d, v) for d, v in cop}
    return [{"d": d.isoformat(), "v": round(v / cop[0][1] * 1_000_000)} for d, v in last_of_month.values()]
