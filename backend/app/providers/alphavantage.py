"""Precios de ETF y acciones de Estados Unidos: Alpha Vantage (docs/proveedores.md, ADR 0010).

El plan gratuito permite uso personal y no comercial, con 25 consultas al día. Se usan solo funciones gratuitas:
- TIME_SERIES_WEEKLY_ADJUSTED: toda la historia semanal, con dividendos y cierre ajustado, en una sola consulta.
- GLOBAL_QUOTE: último cierre. Sin plan pago se actualiza al terminar cada jornada, así que no trae días a medias.
- SPLITS: divisiones de acciones.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from datetime import date

import httpx

from app.core.config import get_settings
from app.providers.base import ProviderError
from app.quant.etf import Week

LABEL = "Alpha Vantage"
INFO_URL = "https://www.alphavantage.co/documentation/"
URL = "https://www.alphavantage.co/query"
TIMEOUT = httpx.Timeout(25.0, connect=10.0)
MIN_GAP = 1.5  # segundos entre consultas: la fuente rechaza las ráfagas

_lock = threading.Lock()
_last_call = 0.0


class QuotaError(ProviderError):
    """La fuente dice que se acabó el cupo. Se espera varias horas antes de insistir."""

    retry_after = 4 * 3600


@dataclass(frozen=True)
class Bar:
    day: date
    close: float
    volume: int | None


def ready() -> bool:
    return bool(get_settings().alpha_vantage_api_key)


def _wait_turn() -> None:
    global _last_call
    with _lock:
        time.sleep(max(0.0, _last_call + MIN_GAP - time.monotonic()))
        _last_call = time.monotonic()


def _get(function: str, symbol: str, key: str, client: httpx.Client | None = None) -> dict | list:
    """Consulta y devuelve lo que hay bajo `key`. Los avisos de la fuente pueden citar la clave: nunca se copian."""
    api_key = get_settings().alpha_vantage_api_key
    if not api_key:
        raise ProviderError("Falta la clave de Alpha Vantage")
    own = client is None
    client = client or httpx.Client(timeout=TIMEOUT, headers={"User-Agent": "investment-intelligence/1.0"})
    try:
        if own:
            _wait_turn()
        res = client.get(URL, params={"function": function, "symbol": symbol, "apikey": api_key})
    except httpx.HTTPError as exc:
        raise ProviderError(f"Alpha Vantage no responde ({type(exc).__name__})") from None  # la URL lleva la clave
    finally:
        if own:
            client.close()
    if res.status_code == 429:
        raise QuotaError("Alpha Vantage dice que se acabó el cupo por ahora")
    if res.status_code != 200:
        raise ProviderError(f"Alpha Vantage respondió {res.status_code}")
    try:
        data = res.json()
    except ValueError:
        raise ProviderError("Alpha Vantage no devolvió datos en el formato esperado") from None
    if not isinstance(data, dict):
        raise ProviderError("Alpha Vantage no devolvió datos en el formato esperado")
    if data.get(key):
        return data[key]
    notice = str(data.get("Information") or data.get("Note") or "").lower()
    if "rate limit" in notice or "per day" in notice or "per second" in notice or "per minute" in notice:
        raise QuotaError("Alpha Vantage dice que se acabó el cupo por ahora")
    if "premium" in notice:
        raise ProviderError("Alpha Vantage ahora pide un plan pago para esta consulta")
    if notice:
        raise ProviderError("Alpha Vantage rechazó la consulta. Revisa que la clave sea correcta")
    raise ProviderError(f"Alpha Vantage no tiene datos de {symbol}")


def _bad_format() -> ProviderError:
    return ProviderError("Alpha Vantage cambió el formato de sus datos")


def quote(symbol: str, today: date, client: httpx.Client | None = None) -> Bar:
    """Último cierre. `today` es la fecha en Nueva York: nunca se acepta un dato con fecha futura."""
    q = _get("GLOBAL_QUOTE", symbol, "Global Quote", client)
    try:
        bar = Bar(date.fromisoformat(q["07. latest trading day"]), float(q["05. price"]), int(q["06. volume"]))
    except (KeyError, TypeError, ValueError):
        raise _bad_format() from None
    if bar.close <= 0 or bar.day > today:
        raise _bad_format()
    return bar


def weekly(symbol: str, today: date, client: httpx.Client | None = None) -> list[Week]:
    """Cierres semanales del más viejo al más nuevo. La última semana puede ir incompleta (hasta el último cierre)."""
    rows = _get("TIME_SERIES_WEEKLY_ADJUSTED", symbol, "Weekly Adjusted Time Series", client)
    try:
        out = [
            Week(date.fromisoformat(d), float(r["4. close"]), float(r["5. adjusted close"]), int(r["6. volume"]), float(r["7. dividend amount"]))
            for d, r in rows.items()
        ]
    except (AttributeError, KeyError, TypeError, ValueError):
        raise _bad_format() from None
    out = sorted((w for w in out if w.day <= today), key=lambda w: w.day)
    if not out or any(w.close <= 0 or w.adjusted <= 0 for w in out):
        raise _bad_format()
    return out


def splits(symbol: str, since: date, until: date, client: httpx.Client | None = None) -> list[tuple[date, float]]:
    """Divisiones con fecha en (since, until]. La fuente incluye escisiones con factores como 1,046: quien llama decide."""
    rows = _get("SPLITS", symbol, "data", client)
    try:
        found = [(date.fromisoformat(r["effective_date"]), float(r["split_factor"])) for r in rows]
    except (KeyError, TypeError, ValueError):
        raise _bad_format() from None
    return sorted((d, f) for d, f in found if since < d <= until and f > 0)
