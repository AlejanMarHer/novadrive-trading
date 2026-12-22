"""Datos del laboratorio: velas de Binance, comprobación con CoinGecko e historia en pesos para la guía."""
from __future__ import annotations

import time
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import httpx
from sqlalchemy import BigInteger, cast, delete, func, select, text
from sqlalchemy.orm import Session

from app.models import Asset, Candle, Evaluation, InvestorProfile, MarketQuote, PriceHistory
from app.providers import binance, coingecko
from app.quant.crypto import crypto_metrics
from app.quant.etf import MODEL_VERSION
from app.quant.strategies import TIMEFRAMES, Bars
from app.services import etf_service as etf
from app.services import market_service as market

SYMBOLS = tuple(binance.PAIRS)
FIRST = 1_502_928_000  # 17/08/2017: primera vela de estos pares en Binance
DAY = 86_400
# Días que se guardan. Las de 4 horas y diarias se guardan completas: pesan poco y sirven para las pruebas con historia.
RETENTION = {"5m": 30, "15m": 60, "1h": 1130, "4h": None, "1d": None}
SYNC_SECONDS = 12.0  # tope por tarea; lo que falte sigue en la próxima
LIVE_SECONDS, LATE_SECONDS = 900, 3600
QUOTE_EVERY = timedelta(hours=2)
CHECK_MAX_AGE = timedelta(hours=24)


def enabled(db: Session) -> bool:
    """Solo se consultan datos si alguien activó el laboratorio."""
    return db.scalar(select(func.count()).select_from(InvestorProfile).where(InvestorProfile.lab_enabled_at.is_not(None))) > 0


def _start(timeframe: str, now: int) -> int:
    days, step = RETENTION[timeframe], TIMEFRAMES[timeframe]
    return FIRST if days is None else max(FIRST, now - days * DAY) // step * step


def _open(now: int, timeframe: str) -> int:
    """Apertura de la última vela que ya cerró."""
    step = TIMEFRAMES[timeframe]
    return now // step * step - step


def last_open(db: Session, symbol: str, timeframe: str) -> int | None:
    at = db.scalar(select(func.max(Candle.open_time)).where(Candle.symbol == symbol, Candle.timeframe == timeframe))
    return int(at.timestamp()) if at else None


def pending(db: Session, symbol: str, timeframe: str, now: datetime) -> bool:
    last = last_open(db, symbol, timeframe)
    return last is None or last < _open(int(now.timestamp()), timeframe)


def load(db: Session, symbol: str, timeframe: str, limit: int | None = None, since: datetime | None = None) -> Bars:
    """Velas guardadas, de la más vieja a la más nueva. `limit` trae solo las últimas."""
    seconds = cast(func.extract("epoch", Candle.open_time), BigInteger)
    q = select(seconds, Candle.open, Candle.high, Candle.low, Candle.close, Candle.volume).where(Candle.symbol == symbol, Candle.timeframe == timeframe)
    if since is not None:
        q = q.where(Candle.open_time >= since)
    rows = db.execute(q.order_by(Candle.open_time.desc()).limit(limit)).all()[::-1]
    return Bars(*map(list, zip(*rows))) if rows else Bars([], [], [], [], [], [])


_INSERT = text(
    "INSERT INTO candles (symbol, timeframe, open_time, open, high, low, close, volume) "
    "SELECT :symbol, :timeframe, to_timestamp(x.t), x.o, x.h, x.l, x.c, x.v FROM unnest(CAST(:t AS bigint[]), CAST(:o AS float8[]), CAST(:h AS float8[]), "
    "CAST(:l AS float8[]), CAST(:c AS float8[]), CAST(:v AS float8[])) AS x(t, o, h, l, c, v) ON CONFLICT DO NOTHING"
)


def store(db: Session, symbol: str, timeframe: str, b: Bars) -> int:
    if not len(b):
        return 0
    n = db.execute(_INSERT, {"symbol": symbol, "timeframe": timeframe, "t": b.t, "o": b.o, "h": b.h, "l": b.l, "c": b.c, "v": b.v}).rowcount
    if timeframe == "1d":
        _store_closes(db, symbol, b)
    return n


def _store_closes(db: Session, symbol: str, b: Bars) -> None:
    """Los cierres diarios también van al historial de precios: con ellos se valora en pesos lo que registres."""
    a = asset(db, symbol)
    market._insert_ignore(
        db, PriceHistory,
        [
            {"asset_id": a.id, "series": 1, "as_of": datetime.fromtimestamp(t, timezone.utc).date(), "close": Decimal(str(c)), "volume": None, "source": binance.SOURCE}
            for t, c in zip(b.t, b.c)
        ],
    )
    etf.value_positions(db, a, datetime.now(timezone.utc).date())


def sync(db: Session, symbol: str, timeframe: str, now: datetime | None = None, seconds: float = SYNC_SECONDS, client: httpx.Client | None = None) -> dict:
    """Completa las velas desde la última guardada, sin dejar huecos. Guarda cada página: si se corta, sigue donde iba."""
    clock, stamp = time.monotonic(), int((now or datetime.now(timezone.utc)).timestamp())
    last, stored, done = last_open(db, symbol, timeframe), 0, False
    since = last + TIMEFRAMES[timeframe] if last is not None else _start(timeframe, stamp)
    own = client is None
    client = client or httpx.Client(timeout=12)
    try:
        while not done and since <= _open(stamp, timeframe) and (not stored or time.monotonic() - clock < seconds):
            b = binance.candles(symbol, timeframe, since, stamp, client)
            stored += store(db, symbol, timeframe, b)
            db.commit()
            done = len(b) < binance.PAGE
            since = b.t[-1] + TIMEFRAMES[timeframe] if len(b) else since
    finally:
        if own:
            client.close()
    return {"symbol": symbol, "timeframe": timeframe, "stored": stored, "complete": done or since > _open(stamp, timeframe)}


def freshness(last: int | None, now: datetime) -> str:
    """Se mide con las velas de 5 minutos: casi_en_vivo | retrasada | desactualizada | sin_datos."""
    if last is None:
        return "sin_datos"
    age = now.timestamp() - (last + TIMEFRAMES["5m"])
    return "casi_en_vivo" if age <= LIVE_SECONDS else "retrasada" if age <= LATE_SECONDS else "desactualizada"


# ---------- Segunda fuente ----------
def latest_quote(db: Session, symbol: str) -> MarketQuote | None:
    return db.scalars(select(MarketQuote).where(MarketQuote.symbol == symbol).order_by(MarketQuote.as_of.desc()).limit(1)).first()


def quotes_due(db: Session, now: datetime) -> bool:
    last = db.scalar(select(func.max(MarketQuote.created_at)))
    return last is None or now - last >= QUOTE_EVERY


def refresh_quotes(db: Session) -> dict:
    rows = []
    for q in coingecko.quotes():
        rows.append(
            {
                "symbol": q.symbol, "as_of": q.as_of, "price_usd": q.price, "market_cap_usd": q.market_cap, "rank": q.rank, "change_24h": q.change_24h,
                "divergence": abs(binance.ticker(q.symbol) / q.price - 1), "source": coingecko.SOURCE, "source_url": coingecko.INFO_URL,
            }
        )
    stored = market._insert_ignore(db, MarketQuote, rows)
    db.commit()
    return {"stored": stored, "divergence": max(r["divergence"] for r in rows)}


def cross_check(db: Session, symbol: str, now: datetime, limit: float) -> str:
    """coincide | difiere | sin_comprobar (CoinGecko no respondió en el último día)."""
    q = latest_quote(db, symbol)
    if q is None or q.divergence is None or now - q.as_of > CHECK_MAX_AGE:
        return "sin_comprobar"
    return "coincide" if q.divergence <= limit else "difiere"


# ---------- Historia en pesos (guía) ----------
def asset(db: Session, symbol: str) -> Asset:
    return db.scalars(select(Asset).where(Asset.symbol == symbol, Asset.kind == "cripto")).one()


def latest_evaluation(db: Session, asset_id: uuid.UUID) -> Evaluation | None:
    return db.scalars(select(Evaluation).where(Evaluation.asset_id == asset_id).order_by(Evaluation.as_of.desc()).limit(1)).first()


def evaluation_due(db: Session, symbol: str, today: date) -> bool:
    e = latest_evaluation(db, asset(db, symbol).id)
    return (e is None or (today - e.as_of).days >= 7) and not pending(db, symbol, "1d", datetime.now(timezone.utc))


def evaluate(db: Session, symbol: str) -> dict:
    a, b = asset(db, symbol), load(db, symbol, "1d")
    daily = [(datetime.fromtimestamp(t, timezone.utc).date(), c) for t, c in zip(b.t, b.c)]
    metrics = crypto_metrics(daily, etf.trm_history())
    row = {
        "asset_id": a.id, "as_of": daily[-1][0], "model_version": MODEL_VERSION, "metrics": metrics,
        "source": f"{binance.SOURCE} y TRM (datos.gov.co)", "source_url": binance.INFO_URL,
    }
    stored = market._insert_ignore(db, Evaluation, [row])
    db.commit()
    return {"symbol": symbol, "as_of": daily[-1][0].isoformat(), "stored": stored}


def prune(db: Session, now: datetime) -> None:
    for timeframe, days in RETENTION.items():
        if days is not None:
            db.execute(delete(Candle).where(Candle.timeframe == timeframe, Candle.open_time < now - timedelta(days=days + 1)))
    db.execute(delete(MarketQuote).where(MarketQuote.created_at < now - timedelta(days=400)))
