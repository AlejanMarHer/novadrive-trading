"""Binance, solo datos públicos de mercado (https://data-api.binance.vision). Sin clave y sin ninguna función de cuenta.

Documentación: https://github.com/binance/binance-spot-api-docs (rest-api.md y faqs/market_data_only.md).
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

import httpx

from app.providers.base import ProviderError
from app.quant.strategies import TIMEFRAMES, Bars

BASE = "https://data-api.binance.vision/api/v3"
INFO_URL = "https://github.com/binance/binance-spot-api-docs/blob/master/faqs/market_data_only.md"
SOURCE = "Binance (datos públicos)"
PAIRS = {"BTC": "BTCUSDT", "ETH": "ETHUSDT"}
PAGE = 1000  # velas por consulta
WEIGHT_LIMIT = 3000  # el límite publicado es 6000 por minuto e IP; la IP del servidor es compartida


class RegionBlocked(ProviderError):
    """HTTP 451: Binance no atiende desde el país donde corre el servidor."""


class Throttled(ProviderError):
    def __init__(self, retry_after: int):
        super().__init__("Binance pidió esperar antes de seguir consultando")
        self.retry_after = retry_after


def _get(path: str, params: dict, client: httpx.Client | None):
    own = client is None
    client = client or httpx.Client(timeout=12)
    try:
        r = client.get(f"{BASE}/{path}", params=params)
    except httpx.HTTPError as exc:
        raise ProviderError(f"Binance no respondió ({type(exc).__name__})") from exc
    finally:
        if own:
            client.close()
    if r.status_code == 451:
        raise RegionBlocked("Binance no permite consultas desde la región del servidor (451)")
    if r.status_code in (418, 429):
        raise Throttled(int(r.headers.get("retry-after") or 60))
    if r.status_code != 200:
        raise ProviderError(f"Binance respondió {r.status_code}")
    used = r.headers.get("x-mbx-used-weight-1m", "")
    if used.isdigit() and int(used) > WEIGHT_LIMIT:
        raise Throttled(60)
    try:
        return r.json()
    except ValueError as exc:
        raise ProviderError("Binance envió una respuesta que no se entiende") from exc


def ticker(symbol: str, client: httpx.Client | None = None) -> float:
    """Último precio negociado, en USDT."""
    data = _get("ticker/price", {"symbol": PAIRS[symbol]}, client)
    try:
        price = float(data["price"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ProviderError("Binance envió un precio que no se entiende") from exc
    if price <= 0:
        raise ProviderError("Binance envió un precio inválido")
    return price


def candles(symbol: str, timeframe: str, since: int, now: int | None = None, client: httpx.Client | None = None) -> Bars:
    """Hasta 1000 velas CERRADAS que abrieron en `since` (segundos UTC) o después. La vela en curso se descarta."""
    now = now or int(time.time())
    step = TIMEFRAMES[timeframe]
    rows = _get("klines", {"symbol": PAIRS[symbol], "interval": timeframe, "startTime": since * 1000, "limit": PAGE}, client)
    out = Bars([], [], [], [], [], [])
    try:
        for r in rows:
            t, (o, h, lo, c, v) = int(r[0]) // 1000, map(float, r[1:6])
            if t + step > now:
                break
            if not (0 < lo <= min(o, c) and max(o, c) <= h and v >= 0) or t % step or (out.t and t <= out.t[-1]):
                raise ProviderError(f"Binance envió una vela incoherente ({datetime.fromtimestamp(t, timezone.utc):%Y-%m-%d %H:%M})")
            for column, value in zip((out.t, out.o, out.h, out.l, out.c, out.v), (t, o, h, lo, c, v)):
                column.append(value)
    except (TypeError, ValueError, IndexError) as exc:
        raise ProviderError("Binance envió velas que no se entienden") from exc
    return out
