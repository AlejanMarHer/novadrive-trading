"""Lo que muestra la pantalla del laboratorio: datos con su fecha, lecturas en lenguaje simple e historial."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.education.content import format_pct, load
from app.models import InvestorProfile, PracticePosition, Signal
from app.providers import binance, coingecko
from app.quant.backtest import MIN_TRADES, WINDOWS, net_result
from app.quant.strategies import STRATEGIES, TIMEFRAMES, WARMUP, Bars, Costs, reading
from app.services import lab_data as data
from app.services import lab_service as lab
from app.services import practice_service as practice
from app.services.core import all_parameters, param_value

SHOWN = 180  # velas en la gráfica
COMBINATIONS = sum(len(s.grid()) for s in STRATEGIES.values()) * len(data.SYMBOLS) * len(WINDOWS)


def _num(x: float) -> str:
    return f"{x:.0f}"


def reading_text(r: dict) -> dict:
    t = load("lab")
    lines = [
        t["reading"][f"tendencia_{r['direction']}"], t["reading"][f"fuerza_{r['strength']}"].format(adx=_num(r["adx"])), t["reading"][f"impulso_{r['momentum']}"],
        t["reading"][f"rsi_{r['rsi_state']}"].format(rsi=_num(r["rsi"])), t["reading"][f"volatilidad_{r['volatility']}"].format(atr=format_pct(r["atr_pct"])),
    ]
    if r["band"] != "dentro":
        lines.append(t["reading"][f"banda_{r['band']}"])
    if (r["volume_ratio"] or 0) >= 1.5:
        lines.append(t["reading"]["volumen_alto"])
    return {"label": t["direction"][r["direction"]], "conclusion": t["conclusion"][r["direction"]], "lines": lines}


def _price(db: Session, symbol: str, now: datetime) -> dict:
    """Último cierre de 5 minutos y cambio frente a hace 24 horas."""
    bars = data.load(db, symbol, "5m", since=now - timedelta(hours=26))
    last = bars.t[-1] if len(bars) else data.last_open(db, symbol, "5m")
    status = data.freshness(last, now)
    out = {"status": status, "status_label": load("lab")["freshness"][status], "price": None, "as_of": lab.utc(last + 300) if last else None, "change_24h": None, "source": binance.SOURCE, "source_url": binance.INFO_URL}
    if len(bars):
        before = [c for t, c in zip(bars.t, bars.c) if t <= last - data.DAY]
        out |= {"price": bars.c[-1], "change_24h": round(bars.c[-1] / before[-1] - 1, 6) if before else None}
    return out


def _quote(db: Session, symbol: str, now: datetime, limit: float) -> dict:
    q = data.latest_quote(db, symbol)
    base = {"check": data.cross_check(db, symbol, now, limit), "source": coingecko.SOURCE, "source_url": coingecko.INFO_URL}
    if q is None:
        return base | {"as_of": None, "market_cap_usd": None, "rank": None, "price_usd": None, "divergence": None}
    return base | {k: getattr(q, k) for k in ("as_of", "market_cap_usd", "rank", "price_usd", "divergence")}


def _current(bars: Bars, step: int, now: datetime) -> bool:
    """Hay velas suficientes y la última es reciente. Si no, leerlas como si fueran de hoy engañaría (por ejemplo, con la historia a medio cargar)."""
    return len(bars) > WARMUP and now.timestamp() - (bars.t[-1] + step) <= 3 * step + lab.MAX_DELAY


def _loading(db: Session, symbol: str, now: datetime) -> list[str]:
    """Temporalidades cuya historia todavía no está completa."""
    return [t for t in TIMEFRAMES if data.pending(db, symbol, t, now - timedelta(hours=2))]


def overview(db: Session, profile: InvestorProfile, now: datetime) -> dict:
    t, params = load("lab"), all_parameters(db)
    today = now.astimezone(ZoneInfo(profile.timezone)).date()
    limit, coins = float(param_value(params, "lab_max_divergence", 0.02)), []
    if profile.lab_enabled_at is not None:
        for symbol in data.SYMBOLS:
            frames = []
            for key, step in TIMEFRAMES.items():
                bars = data.load(db, symbol, key, lab.RECENT)
                direction = reading(bars)["direction"] if _current(bars, step, now) else None
                frames.append({"key": key, "label": t["timeframes"][key]["label"], "direction": direction, "direction_label": t["direction"][direction] if direction else "Sin datos recientes"})
            coins.append(
                {
                    "symbol": symbol, "name": t["coins"][symbol], "asset_id": str(data.asset(db, symbol).id), **_price(db, symbol, now),
                    "market": _quote(db, symbol, now, limit), "timeframes": frames, "loading": _loading(db, symbol, now),
                }
            )
    return {
        "enabled": profile.lab_enabled_at is not None, "level": profile.experience_level, "title": t["title"], "label": t["label"], "intro": t["intro"], "accept": t["accept"],
        "coins": coins, "locks": practice.locks(db, profile, today), "practice": practice.balance(practice.positions(db, profile.user_id), params), "trm": lab.trm_now(db, today),
    }



def chart(db: Session, symbol: str, timeframe: str, now: datetime) -> dict:
    t, bars = load("lab"), data.load(db, symbol, timeframe, lab.RECENT)
    step = TIMEFRAMES[timeframe]
    out = {
        "symbol": symbol, "timeframe": timeframe, "label": t["timeframes"][timeframe]["label"], "note": t["timeframes"][timeframe]["note"], "source": binance.SOURCE, "source_url": binance.INFO_URL,
        "as_of": lab.utc(bars.t[-1] + step) if len(bars) else None, "stale": not len(bars) or now.timestamp() - (bars.t[-1] + step) > step + lab.MAX_DELAY,
        "candles": [list(x) for x in zip(*(c[-SHOWN:] for c in (bars.t, bars.o, bars.h, bars.l, bars.c, bars.v)))], "lines": {}, "reading": None,
    }
    if len(bars) > WARMUP:
        out["lines"] = {f"ema{n}": bars.get("ema", n)[-SHOWN:] for n in (20, 50, 200)}
    if _current(bars, step, now):
        r = reading(bars)
        out["reading"] = r | {"text": reading_text(r)}
    return out


def signal_view(s: Signal, now: datetime) -> dict:
    t = load("lab")
    st, v = t["strategies"][s.strategy], s.context["backtest"]
    verdict = t["verdicts"][v["verdict"] if v else "sin_prueba"]
    risks = [*st["risks"], t["signal_risks"]["general"]] + ([t["signal_risks"]["sin_comprobar"]] if s.context["cross_check"] == "sin_comprobar" else [])
    return {
        "id": str(s.id), "symbol": s.symbol, "timeframe": s.timeframe, "timeframe_label": t["timeframes"][s.timeframe]["label"], "strategy": s.strategy, "strategy_name": st["name"],
        "direction": "alcista", "emitted_at": s.emitted_at, "price": s.price, "zone_low": s.zone_low, "zone_high": s.zone_high, "stop": s.stop, "first_target": s.context["first_target"], "target": s.target,
        "reward_risk": s.context["reward_risk"], "risk_pct": round(1 - s.stop / s.price, 6), "valid_until": s.valid_until, "expires_at": s.expires_at,
        "active": s.status == "abierta" and now <= s.valid_until, "why": st["why"].format(**s.params), "risks": risks, "backtest": {"label": verdict["label"], "text": verdict["text"], "trades": v["trades"] if v else None},
        "status": s.status, "closed_at": s.closed_at, "exit_price": s.exit_price, "result": s.result, "source": s.source,
    }


def signals(db: Session, now: datetime, limit: int = 60) -> dict:
    t, history = load("lab"), lab.prospective(db)
    needed = int(param_value(all_parameters(db), "lab_prospective_signals", 30))
    rows = db.scalars(select(Signal).order_by(Signal.emitted_at.desc()).limit(limit)).all()
    return {
        "open": [signal_view(s, now) for s in rows if s.status == "abierta"], "closed": [signal_view(s, now) for s in rows if s.status != "abierta"],
        "history": {
            "since": history["since"], "closed": history["closed"], "needed": needed, "total": history["total"],
            "strategies": [{"key": k, "name": t["strategies"][k]["name"], "text": t["strategies"][k]["text"], "enough": v["trades"] >= needed, **v} for k, v in history["strategies"].items()],
        },
    }


def backtests(db: Session, symbol: str) -> dict:
    t, tested = load("lab"), lab.latest_backtests(db)
    frames = []
    for key in WINDOWS:
        items = []
        for strategy in STRATEGIES:
            r = tested.get((symbol, key, strategy))
            if r is None:
                continue
            x, v = r.result, t["verdicts"][r.result["verdict"]]
            items.append(
                {
                    "strategy": strategy, "name": t["strategies"][strategy]["name"], "text": t["strategies"][strategy]["text"], "verdict": r.result["verdict"], "verdict_label": v["label"], "verdict_text": v["text"],
                    "from": lab.utc(x["from"]), "to": lab.utc(x["to"]), "metrics": x["metrics"], "hold": x["hold"], "cop": x["cop"], "folds": len(x["folds"]), "positive_folds": x["positive_folds"],
                    "curve": x["curve"], "costs": x["costs"], "computed_at": r.created_at,
                }
            )
        frames.append({"key": key, "label": t["timeframes"][key]["label"], "note": t["timeframes"][key]["note"], "train_days": WINDOWS[key][0], "test_days": WINDOWS[key][1], "items": items})
    return {"symbol": symbol, "note": t["backtest_note"].format(pruebas=COMBINATIONS), "min_trades": MIN_TRADES, "timeframes": frames, "source": binance.SOURCE, "source_url": binance.INFO_URL}


def practices(db: Session, profile: InvestorProfile, now: datetime) -> dict:
    params, rows = all_parameters(db), practice.positions(db, profile.user_id)
    trm = lab.trm_now(db, now.astimezone(ZoneInfo(profile.timezone)).date())
    prices = {s: _price(db, s, now) for s in {p.symbol for p in rows if p.status == "abierta"}}
    return {"balance": practice.balance(rows, params), "items": [practice_view(p, prices.get(p.symbol), trm) for p in rows]}


def practice_view(p: PracticePosition, price: dict | None = None, trm: float | None = None) -> dict:
    out = {k: getattr(p, k) for k in ("id", "symbol", "opened_at", "entry_price", "stop", "target", "reason", "status", "closed_at", "exit_price", "result", "lesson", "signal_id")}
    out |= {"amount": int(p.amount_cop), "result_cop": int(p.result_cop) if p.result_cop is not None else None, "worst_cop": round(float(p.amount_cop) * net_result(p.entry_price, p.stop, Costs(**p.costs))), "now": None}
    if p.status == "abierta" and price and price["price"]:
        result = net_result(p.entry_price, price["price"], Costs(**p.costs))
        out["now"] = {"price": price["price"], "as_of": price["as_of"], "result": round(result, 6), "result_cop": round(float(p.amount_cop) * ((1 + result) * (trm or p.trm_open) / p.trm_open - 1))}
    return out
