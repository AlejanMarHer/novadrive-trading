"""CoinGecko: capitalización, puesto en el mercado y un segundo precio para comprobar el de Binance.

Documentación: https://docs.coingecko.com/reference/coins-markets. Exige mostrar «Data provided by CoinGecko» con enlace.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import httpx

from app.core.config import get_settings
from app.providers.base import ProviderError

URL = "https://api.coingecko.com/api/v3/coins/markets"
INFO_URL = "https://www.coingecko.com"
SOURCE = "CoinGecko"
IDS = {"BTC": "bitcoin", "ETH": "ethereum"}


@dataclass(frozen=True)
class Quote:
    symbol: str
    as_of: datetime
    price: float
    market_cap: float | None
    rank: int | None
    change_24h: float | None  # fracción


def quotes(client: httpx.Client | None = None) -> list[Quote]:
    """Una sola consulta trae las dos monedas."""
    key = get_settings().coingecko_api_key
    params = {"vs_currency": "usd", "ids": ",".join(IDS.values())}
    own = client is None
    client = client or httpx.Client(timeout=12)
    try:
        r = client.get(URL, params=params, headers={"x-cg-demo-api-key": key} if key else {})
    except httpx.HTTPError as exc:
        raise ProviderError(f"CoinGecko no respondió ({type(exc).__name__})") from exc
    finally:
        if own:
            client.close()
    if r.status_code == 429:
        raise ProviderError("CoinGecko está recibiendo demasiadas consultas; se intentará más tarde")
    if r.status_code != 200:
        raise ProviderError(f"CoinGecko respondió {r.status_code}")
    try:
        rows = {x["id"]: x for x in r.json()}
        out = [_quote(symbol, rows[coin]) for symbol, coin in IDS.items() if coin in rows]
    except (KeyError, TypeError, ValueError) as exc:
        raise ProviderError("CoinGecko envió una respuesta que no se entiende") from exc
    if not out:
        raise ProviderError("CoinGecko no envió ningún precio")
    return out


def _quote(symbol: str, x: dict) -> Quote:
    price = float(x["current_price"])
    if price <= 0:
        raise ValueError("precio inválido")
    change = x.get("price_change_percentage_24h")
    return Quote(
        symbol, datetime.fromisoformat(x["last_updated"]), price, float(x["market_cap"]) if x.get("market_cap") else None,
        int(x["market_cap_rank"]) if x.get("market_cap_rank") else None, float(change) / 100 if change is not None else None,
    )
