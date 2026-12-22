"""ETF y acciones: precios, evaluación con toda la historia, puntuación y encaje con la persona."""
from __future__ import annotations

import math
import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.education.content import fill, load
from app.models import AlertPreferences, Asset, Evaluation, Fundamental, InvestorProfile, PortfolioPosition, PriceHistory
from app.providers import alphavantage, edgar, socrata
from app.providers.base import NO_DISPONIBLE, VIGENTE, ProviderError, classify
from app.providers.official import PROVIDERS
from app.quant.comparison import Compared, Peer, compare, lived_crisis, reference_for
from app.quant.etf import MODEL_VERSION, WINDOW_YEARS, Costs, etf_metrics, etf_outcome, to_cop
from app.quant.fixed_income import real_rate, round_cop
from app.quant.scoring import Score, score_cdt, score_fundamentals, score_market_asset
from app.services import market_service as market
from app.services import offers_service as offers
from app.services import usage_service as usage
from app.services.core import all_parameters, audit, param_value
from app.services.diagnostic_service import latest_diagnostic

EVALUATION_MAX_DAYS = 14
MAX_ASSETS = 15
LAB_KIND = "cripto"
DEEP_FALL = -0.25  # desde esta caída histórica en pesos se rotula como riesgo alto
SPLIT_JUMP = (0.7, 1.4)  # fuera de este rango, el cambio entre dos cierres se revisa como posible división de acciones


def active_assets(db: Session) -> list[Asset]:
    """ETF y acciones. Las criptomonedas viven aparte, en el laboratorio."""
    return list(db.scalars(select(Asset).where(Asset.active, Asset.kind != LAB_KIND).order_by(Asset.kind.desc(), Asset.broad.desc(), Asset.symbol)))


def by_symbol(db: Session, symbol: str) -> Asset | None:
    return db.scalars(select(Asset).where(Asset.symbol == symbol.upper(), Asset.active, Asset.kind != LAB_KIND)).first()


# ---------- Actualización ----------
def _call(db: Session, operation: str, credits: int, fn):
    """Reserva cupo, llama y deja registrado el resultado."""
    row = usage.reserve_market(db, all_parameters(db), operation, credits)
    try:
        out = fn()
    except ProviderError as exc:
        usage.settle(db, row, "error", str(exc))
        raise
    usage.settle(db, row, "ok")
    return out


def latest_price(db: Session, asset_id: uuid.UUID) -> PriceHistory | None:
    return db.scalars(
        select(PriceHistory).where(PriceHistory.asset_id == asset_id).order_by(PriceHistory.as_of.desc(), PriceHistory.series.desc()).limit(1)
    ).first()


def price_on(db: Session, asset_id: uuid.UUID, day: date) -> PriceHistory | None:
    """El cierre más cercano a ese día, hasta una semana antes."""
    return db.scalars(
        select(PriceHistory).where(PriceHistory.asset_id == asset_id, PriceHistory.as_of <= day, PriceHistory.as_of > day - timedelta(days=7))
        .order_by(PriceHistory.as_of.desc(), PriceHistory.series.desc()).limit(1)
    ).first()


def last_session(today: date) -> date:
    """Último día hábil ya terminado (no conoce los festivos)."""
    day = today - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def _store_price(db: Session, asset: Asset, day: date, close: float, volume: int | None, today: date) -> int:
    """Guarda un cierre. Un salto enorme solo se acepta si la fuente confirma una división de acciones."""
    last = latest_price(db, asset.id)
    series = last.series if last else 1
    if last and day <= last.as_of:
        return 0
    if last and not SPLIT_JUMP[0] < close / float(last.close) < SPLIT_JUMP[1]:
        found = _call(db, f"divisiones {asset.symbol}", 1, lambda: alphavantage.splits(asset.symbol, last.as_of, day))
        factor = math.prod(f for _, f in found)
        if not 0.7 < close * factor / float(last.close) < 1.4:
            raise ProviderError(f"El precio de {asset.symbol} cambió demasiado y no hay una división que lo explique. No se guardó.")
        series += 1
        _adjust_units(db, asset, factor)
    row = {"asset_id": asset.id, "series": series, "as_of": day, "close": Decimal(str(round(close, 6))), "volume": volume, "source": alphavantage.LABEL}
    stored = market._insert_ignore(db, PriceHistory, [row])
    value_positions(db, asset, today)
    return stored


def refresh_prices(db: Session, asset: Asset, today: date) -> dict:
    """Trae el último cierre, salvo que la evaluación de hoy ya lo haya dejado guardado."""
    last = latest_price(db, asset.id)
    if last and last.as_of >= last_session(today):
        return {"symbol": asset.symbol, "as_of": last.as_of.isoformat(), "stored": 0}
    bar = _call(db, f"precio {asset.symbol}", 1, lambda: alphavantage.quote(asset.symbol, today))
    stored = _store_price(db, asset, bar.day, bar.close, bar.volume, today)
    db.commit()
    return {"symbol": asset.symbol, "as_of": bar.day.isoformat(), "stored": stored}


def _adjust_units(db: Session, asset: Asset, ratio: float) -> None:
    for p in db.scalars(select(PortfolioPosition).where(PortfolioPosition.asset_id == asset.id, PortfolioPosition.status == "activa")):
        if p.units:
            before, p.units = p.units, (p.units * Decimal(str(ratio))).quantize(Decimal("1e-8"))
            audit(db, p.user_id, "division_acciones", "portfolio_positions", str(p.id), {"antes": before, "despues": p.units})


def value_positions(db: Session, asset: Asset, today: date) -> None:
    """Actualiza en pesos las inversiones registradas de este activo: unidades × cierre × TRM."""
    price, trm = latest_price(db, asset.id), market.current_trm(db, today)
    if price is None or trm is None or trm["status"] != VIGENTE:
        return
    for p in db.scalars(select(PortfolioPosition).where(PortfolioPosition.asset_id == asset.id, PortfolioPosition.status == "activa")):
        if p.units:
            p.current_value, p.current_value_date = round_cop(p.units * price.close * Decimal(str(trm["value"]))), price.as_of


def trm_history() -> list[tuple[date, float]]:
    rows = socrata.query(PROVIDERS["trm"].dataset, {"$select": "vigenciadesde,valor", "$order": "vigenciadesde", "$limit": "20000"})
    out = [(date.fromisoformat(r["vigenciadesde"][:10]), float(r["valor"])) for r in rows if r.get("valor")]
    if not out:
        raise ProviderError("No llegó la historia de la TRM")
    return out


def _monthly(series: list[tuple[date, float]]) -> list[dict]:
    """Un punto por mes: cuánto serían hoy $1.000.000 puestos al comienzo, con dividendos y en pesos."""
    last_of_month = {d.strftime("%Y-%m"): (d, v) for d, v in series}
    base = series[0][1]
    return [{"d": d.isoformat(), "v": round(v / base * 1_000_000)} for d, v in last_of_month.values()]


def evaluate(db: Session, asset: Asset, today: date) -> dict:
    """Recalcula las medidas con toda la historia semanal disponible, con dividendos."""
    history = _call(db, f"historia {asset.symbol}", 1, lambda: alphavantage.weekly(asset.symbol, today))
    # El último cierre viene incluido: se guarda y se ahorra una consulta.
    _store_price(db, asset, history[-1].day, history[-1].close, None, today)
    db.commit()
    trm = trm_history()
    metrics = etf_metrics(history, trm, float(param_value(all_parameters(db), "etf_min_history_years", 8)))
    metrics["chart"] = _monthly(to_cop([(w.day, w.adjusted) for w in history], trm))
    as_of = history[-1].day
    stored = market._insert_ignore(
        db, Evaluation,
        [{"asset_id": asset.id, "as_of": as_of, "model_version": MODEL_VERSION, "metrics": metrics, "source": f"{alphavantage.LABEL} (cierres semanales) y TRM (datos.gov.co)", "source_url": alphavantage.INFO_URL}],
    )
    db.commit()
    return {"symbol": asset.symbol, "as_of": as_of.isoformat(), "stored": stored}


def refresh_fundamentals(db: Session, asset: Asset) -> dict:
    f = edgar.fundamentals(asset.cik)
    stored = market._insert_ignore(
        db, Fundamental,
        [{"asset_id": asset.id, "as_of": f.as_of, "filed_at": f.filed_at, "metrics": f.metrics, "source": edgar.LABEL, "source_url": edgar.company_page(asset.cik)}],
    )
    db.commit()
    return {"symbol": asset.symbol, "as_of": f.as_of.isoformat(), "stored": stored}


def add_stock(db: Session, user_id, symbol: str) -> Asset:
    """Sigue una acción de Estados Unidos. Solo como información: las acciones no tienen guía para invertir."""
    symbol = symbol.strip().upper()
    known = db.scalars(select(Asset).where(Asset.symbol == symbol)).first()
    if known is not None and known.kind == LAB_KIND:
        raise ValueError(f"{symbol} es una criptomoneda: la encuentras en el laboratorio especulativo.")
    if known is None or not known.active:
        if db.scalar(select(func.count()).select_from(Asset).where(Asset.active, Asset.kind != LAB_KIND)) >= MAX_ASSETS:
            raise ValueError(f"Puedes seguir máximo {MAX_ASSETS} símbolos. Quita una acción antes de agregar otra.")
    if known is None:
        company = edgar.find_company(symbol)
        if company is None:
            raise ValueError(f"No encontramos «{symbol}» entre las empresas que reportan a la SEC.")
        known = Asset(symbol=symbol, name=company.name[:160], kind="accion", category="empresa", broad=False, cik=company.cik, origin="usuario")
        db.add(known)
        db.flush()
    known.active = True
    audit(db, user_id, "agregar", "assets", symbol, {})
    db.commit()
    return known


# ---------- Consulta ----------
def _latest(db: Session, model, order) -> dict[uuid.UUID, object]:
    rows = db.scalars(select(model).distinct(model.asset_id).order_by(model.asset_id, *order))
    return {r.asset_id: r for r in rows}


def snapshots(db: Session) -> tuple[dict, dict, dict]:
    return (
        _latest(db, PriceHistory, (PriceHistory.as_of.desc(), PriceHistory.series.desc())),
        _latest(db, Evaluation, (Evaluation.as_of.desc(), Evaluation.model_version.desc())),
        _latest(db, Fundamental, (Fundamental.as_of.desc(), Fundamental.filed_at.desc())),
    )


def _peer(asset: Asset, e: Evaluation) -> Peer:
    m = e.metrics
    return Peer(asset.symbol, asset.category, asset.broad, date.fromisoformat(m["from"]), m["max_drawdown"], [(date.fromisoformat(x["d"]), x["v"]) for x in m.get("chart", [])])


def etf_peers(db: Session, evaluations: dict) -> list[Peer]:
    return [_peer(a, evaluations[a.id]) for a in active_assets(db) if a.kind == "etf" and a.id in evaluations]


def crisis_note(asset: Asset, metrics: dict | None, peers: list[Peer]) -> dict | None:
    """Aviso cuando la historia no incluye completa la crisis de 2008. En un ETF trae además la caída de uno más antiguo."""
    if metrics is None or lived_crisis(date.fromisoformat(metrics["from"])):
        return None
    c, start = load("opportunities")["crisis"], date.fromisoformat(metrics["from"])
    ref = reference_for(Peer(asset.symbol, asset.category, asset.broad, start, metrics["max_drawdown"], []), peers) if asset.kind == "etf" else None
    if ref is None:
        return {"symbol": None, "fall": metrics["max_drawdown"], "text": c["sin_referencia"].format(anio=start.year)}
    key = "misma_clase" if ref.category == asset.category else "otra_clase"
    return {
        "symbol": ref.symbol, "fall": min(ref.worst_fall, metrics["max_drawdown"]),
        "text": fill(c[key], {"anio": str(start.year), "simbolo": ref.symbol, "caida": abs(ref.worst_fall)}),
    }


def price_status(price: PriceHistory | None, today: date, params: dict) -> str:
    return classify(price.as_of if price else None, today, int(param_value(params, "etf_stale_days", 6)))


def evaluation_status(e: Evaluation | None, today: date) -> str:
    return classify(e.as_of if e else None, today, EVALUATION_MAX_DAYS)


def tax_rates(params: dict) -> dict:
    keys = ("us_dividend_withholding", "capital_gains_tax_rate")
    return {
        "dividend": float(param_value(params, keys[0], 0)), "gains": float(param_value(params, keys[1], 0)),
        "unverified": [k for k in keys if params.get(k) is not None and params[k].status == "pendiente_verificar"],
    }


def scenarios(amount: float, m: dict, costs: Costs, tax: dict, inflation: float | None, years: int = WINDOW_YEARS) -> list[dict]:
    """Lo que habría pasado con ese monto en períodos ya vividos (de cinco años, salvo que se pida otro plazo): el peor 5 %, lo normal y el mejor 5 %."""
    out = []
    for key, name in (("pesimista", "pessimistic"), ("base", "base"), ("optimista", "optimistic")):
        o = etf_outcome(amount, m[name], costs, m["dividend_yield"], tax["dividend"], tax["gains"], inflation, years)
        out.append(
            {
                "key": key, "inflation": inflation, "capital": int(amount), "gross_interest": int(round_cop(o.gross_gain)), "costs": int(round_cop(o.costs)),
                "withholding": int(round_cop(o.taxes)), "gmf": 0, "final_amount": int(round_cop(o.final_amount)), "net_gain": int(round_cop(o.net_gain)),
                "net_ea": round(o.net_ea, 6), "real_gain": int(round_cop(o.real_gain)) if o.real_gain is not None else None,
            }
        )
    return out


def _real_ea(m: dict, tax: dict, inflation: float | None) -> float | None:
    if inflation is None:
        return None
    o = etf_outcome(1_000_000, m["base"], Costs(), m["dividend_yield"], tax["dividend"], tax["gains"], None)
    return real_rate(o.net_ea, inflation)


def price_to_earnings(price: PriceHistory | None, f: Fundamental | None, evaluation: Evaluation | None) -> float | None:
    eps = f.metrics.get("eps_diluted") if f else None
    split = evaluation.metrics.get("last_split") if evaluation else None
    if f and split and split > f.filed_at.isoformat():
        return None  # la ganancia por acción reportada es de antes de la división: no se puede comparar
    return float(price.close) / eps if price and eps and eps > 0 else None


def fit(db: Session, profile: InvestorProfile, kind: str) -> list[str]:
    """Encaje con la persona, aparte de la puntuación. Lista vacía = el tipo de producto encaja."""
    diag = latest_diagnostic(db, profile.user_id)
    if diag is None:
        return ["sin_diagnostico"]
    if kind == "cdt":
        return ["semaforo"] if diag.traffic_light == "rojo" else []
    if diag.traffic_light != "verde":
        return ["semaforo"]
    return [] if diag.result["buckets"]["largo"]["etf_pct_range"][1] > 0 else ["perfil"]


def _texts(score: Score, simple_word: str) -> dict:
    c = load("opportunities")
    good = [c["criteria"][x["key"]]["good"] for x in score.criteria if x["points"] is not None and x["points"] >= 70]
    bad = [c["criteria"][x["key"]]["bad"] for x in score.criteria if x["points"] is not None and x["points"] <= 40]
    phrase = f"{simple_word}: " + (", ".join(good[:3]) if good else "no destaca en ningún criterio")
    phrase += f". A tener en cuenta: {', '.join(bad[:2])}." if bad else "."
    return {
        "total": score.total, "category": score.category, "label": c["categories"][score.category]["label"], "text": c["categories"][score.category]["text"],
        "phrase": phrase, "confidence": score.confidence, "confidence_text": c["confidence"][score.confidence],
        "criteria": [{**x, "label": c["criteria"][x["key"]]["label"]} for x in score.criteria],
    }


def asset_view(db: Session, asset: Asset, snaps: tuple, params: dict, today: date, inflation: float | None, misfit: list[str], peers: list[Peer], compared: dict[str, Compared]) -> dict:
    price, evaluation, fund = (s.get(asset.id) for s in snaps)
    c = load("opportunities")
    p_status, e_status = price_status(price, today, params), evaluation_status(evaluation, today)
    m = evaluation.metrics if evaluation else None
    excluded = []
    if NO_DISPONIBLE in (p_status, e_status):
        excluded.append("sin_datos")
    elif (p_status, e_status) != (VIGENTE, VIGENTE):
        excluded.append("desactualizado")
    elif (m["traded_usd"] or 0) < float(param_value(params, "etf_min_traded_usd", 1e7)):
        excluded.append("iliquido")
    elif asset.kind == "etf" and asset.symbol not in compared:
        excluded.append("sin_comparacion")
    score, same, crisis = None, compared.get(asset.symbol), crisis_note(asset, m, peers)
    if not excluded and not misfit:
        ratio = float(asset.expense_ratio) if asset.expense_ratio is not None else None
        health = score_fundamentals(fund.metrics, price_to_earnings(price, fund, evaluation)) if fund else None
        fair = m | {"base": same.base, "losing_share": same.losing_share, "max_drawdown": same.max_drawdown, "years": same.years} if same else m
        s = score_market_asset(fair, _real_ea(fair, tax_rates(params), inflation), ratio, True, health, asset.kind, crisis is None)
        score = _texts(s, asset.symbol)
        if same:
            score["compared_text"] = c["crisis"]["comparacion"].format(desde=same.since.year, riesgo=same.risk_since.year)
    known_fall = None if m is None or (crisis and crisis["symbol"] is None) else crisis["fall"] if crisis else m["max_drawdown"]
    return {
        "class": asset.kind, "horizon": "largo", "risk": "medio" if asset.broad and known_fall is not None and known_fall > DEEP_FALL else "alto", "symbol": asset.symbol, "id": str(asset.id), "name": asset.name, "category_label": c["asset_categories"][asset.category],
        "broad": asset.broad, "has_guide": asset.kind == "etf" and asset.broad, "own": asset.origin == "usuario",
        "price": {
            "close": float(price.close), "as_of": price.as_of.isoformat(), "source": price.source, "status": p_status, "kind": "cierre de mercado",
        } if price else None,
        "evaluated_on": evaluation.as_of.isoformat() if evaluation else None, "evaluation_status": e_status,
        "expense_ratio": float(asset.expense_ratio) if asset.expense_ratio is not None else None,
        "metrics": {k: v for k, v in m.items() if k != "chart"} if m else None,
        "excluded": [{"code": x, "text": c["excluded"][x]} for x in excluded + misfit], "score": score, "crisis": crisis,
    }


def _cdt_views(db: Session, profile: InvestorProfile, amount: Decimal, today: date, misfit: list[str]) -> list[dict]:
    c, out = load("opportunities"), []
    comparison = offers.comparison(db, profile.user_id, amount, False, today)
    inflation = comparison["inflation"]["value"]
    for o in comparison["offers"]:
        excluded = []
        if o["status"] != VIGENTE:
            excluded.append("desactualizado")
        if o["entity"]["supervised"] is not True:
            excluded.append("no_vigilada")
        if o["fraud"]["level"] == "alto":
            excluded.append("alarma")
        score, r = None, o["outcome"]
        if not excluded and not misfit:
            share = r["withholding"] / r["gross_interest"] if r["gross_interest"] else 0.0
            s = score_cdt(r["real_ea"] if inflation is not None else None, o["coverage"]["excess"], o["entity"]["supervised"], o["entity"]["fogafin"], o["term_days"], share, True)
            score = _texts(s, o["entity_name"])
        out.append(
            {
                "class": "cdt", "horizon": "corto" if o["term_days"] <= 365 else "mediano", "risk": "bajo", "id": o["id"], "symbol": None, "name": f"CDT de {o['entity_name']} a {o['term_days']} días", "category_label": "Renta fija en pesos",
                "has_guide": True, "rate_ea": o["rate_ea"], "observed_at": o["observed_at"], "net_ea": r["net_ea"],
                "excluded": [{"code": x, "text": c["excluded"][x]} for x in excluded + misfit], "score": score,
            }
        )
    return out


def opportunities(db: Session, profile: InvestorProfile, today: date) -> dict:
    """Lista ordenada por clase. Clases distintas nunca se mezclan: sus puntos no significan lo mismo."""
    params, snaps, titles = all_parameters(db), snapshots(db), load("opportunities")["classes"]
    diag = latest_diagnostic(db, profile.user_id)
    amount = diag.investable_capital if diag and diag.investable_capital > 0 else profile.reference_capital_min
    inflation = market.inflation_state(params, today)
    usable = inflation["value"] if inflation["status"] == VIGENTE else None
    market_fit, peers = fit(db, profile, "etf"), etf_peers(db, snaps[1])
    compared = compare(peers)
    groups = {"cdt": _cdt_views(db, profile, amount, today, fit(db, profile, "cdt")), "etf": [], "accion": []}
    for a in active_assets(db):
        groups[a.kind].append(asset_view(db, a, snaps, params, today, usable, market_fit, peers, compared))
    for items in groups.values():
        items.sort(key=lambda i: (i["score"] is None, -(i["score"]["total"] if i["score"] else 0), i["name"]))
    return {
        "classes": [{"key": k, "title": titles[k], "items": v} for k, v in groups.items()], "traffic_light": diag.traffic_light if diag else None,
        "market_ready": alphavantage.ready(), "inflation_status": inflation["status"],
    }


def detail(db: Session, profile: InvestorProfile, asset: Asset, amount: Decimal | None, today: date) -> dict:
    params, snaps = all_parameters(db), snapshots(db)
    inflation, peers = market.inflation_state(params, today), etf_peers(db, snaps[1])
    out = asset_view(db, asset, snaps, params, today, inflation["value"] if inflation["status"] == VIGENTE else None, fit(db, profile, "etf"), peers, compare(peers))
    evaluation, f = snaps[1].get(asset.id), snaps[2].get(asset.id)
    amount = amount or profile.reference_capital_min
    tax = tax_rates(params)
    out |= {
        "amount": int(amount), "window_years": WINDOW_YEARS, "inflation": inflation, "taxes": tax, "trm": market.current_trm(db, today),
        "expense": {"ratio": out["expense_ratio"], "source": asset.expense_source, "url": asset.expense_url, "as_of": asset.expense_as_of} if asset.kind == "etf" else None,
        "source": evaluation.source if evaluation else None, "source_url": evaluation.source_url if evaluation else None,
        "chart": evaluation.metrics.get("chart", []) if evaluation else [],
        "scenarios": scenarios(float(amount), evaluation.metrics, Costs(), tax, inflation["value"]) if evaluation else [],
        "worst_amount": int(round_cop(float(amount) * evaluation.metrics["max_drawdown"])) if evaluation else None,
        "fundamentals": {
            **f.metrics, "price_to_earnings": price_to_earnings(snaps[0].get(asset.id), f, evaluation), "as_of": f.as_of, "filed_at": f.filed_at, "source": f.source, "source_url": f.source_url,
        } if f else None,
    }
    return out


# ---------- Avisos ----------
def alert_candidates(db: Session, profile: InvestorProfile, prefs: AlertPreferences, today: date) -> list[dict]:
    """Oportunidades prioritarias (solo si la persona las activó) y caídas fuertes de lo que ya tiene."""
    out, params, snaps = [], all_parameters(db), snapshots(db)
    held = {
        p.asset_id: p for p in db.scalars(select(PortfolioPosition).where(PortfolioPosition.user_id == profile.user_id, PortfolioPosition.status == "activa", PortfolioPosition.asset_id.is_not(None)))
    }
    for a in active_assets(db):
        e = snaps[1].get(a.id)
        if a.id in held and evaluation_status(e, today) == VIGENTE and e.metrics["current_drawdown"] <= -0.2:
            quarter = (e.as_of.month - 1) // 3 + 1
            out.append(
                {
                    "kind": "riesgo", "key": f"caida:{a.symbol}:{e.as_of.year}-{quarter}", "title": f"{a.symbol} está en una caída fuerte",
                    "body": fill("Está {baja} por debajo de su punto más alto, en pesos. Las caídas así son parte de este tipo de inversión. Revisa si tu plazo y tu razón para invertir siguen iguales antes de decidir algo.", {"baja": abs(e.metrics["current_drawdown"])}),
                    "link": f"/oportunidades?activo={a.symbol}", "source": e.source, "as_of": e.as_of,
                }
            )
    if not prefs.opportunity_alerts or fit(db, profile, "etf"):
        return out
    inflation = market.inflation_state(params, today)
    if inflation["status"] != VIGENTE:
        return out
    peers = etf_peers(db, snaps[1])
    compared = compare(peers)
    threshold = float(param_value(params, "opportunity_threshold", 85))
    for a in active_assets(db):
        if a.id in held or a.kind != "etf" or not a.broad:
            continue
        v = asset_view(db, a, snaps, params, today, inflation["value"], [], peers, compared)
        if v["score"] and v["score"]["total"] >= threshold:
            m = v["metrics"]
            out.append(
                {
                    "kind": "prioritaria", "key": f"oportunidad:{a.symbol}:{today:%Y-%m}", "title": f"{a.name} cumple muy bien tus criterios",
                    "body": f"{v['score']['phrase']} Es un ETF en dólares para plazos de {WINDOW_YEARS} años o más. "
                    + fill("En períodos así, el peor 5 % dejó {peor} y lo normal fue {normal}, en pesos y antes de costos e impuestos. Su mayor caída fue de {caida}.", {"peor": m["pessimistic"], "normal": m["base"], "caida": abs(m["max_drawdown"])})
                    + (f" {v['crisis']['text']}" if v["crisis"] else "")
                    + f" Cierre: US${v['price']['close']:.2f} del {date.fromisoformat(v['price']['as_of']):%d/%m/%Y}. {v['score']['total']} puntos de 100, que no son una probabilidad de ganar."
                    " Deja de tener sentido si vas a necesitar el dinero antes o si tu semáforo cambia. No hay afán: la guía paso a paso te ayuda a revisarlo.",
                    "link": f"/oportunidades?activo={a.symbol}", "source": v["price"]["source"], "as_of": date.fromisoformat(v["price"]["as_of"]),
                }
            )
    return out


def due(db: Session, today: date) -> dict[str, list[Asset]]:
    """Qué falta por consultar: cierres del último día hábil, evaluaciones de más de una semana y reportes de más de un mes."""
    prices, evaluations, funds = snapshots(db)
    assets = active_assets(db)
    return {
        "evaluacion": [a for a in assets if a.id not in evaluations or (today - evaluations[a.id].as_of).days >= 7 or evaluations[a.id].model_version != MODEL_VERSION],
        "precio": [a for a in assets if a.id not in prices or prices[a.id].as_of < last_session(today)],  # después: la evaluación ya trae el cierre
        "reportes": [a for a in assets if edgar.ready() and a.kind == "accion" and a.cik and (a.id not in funds or (today - funds[a.id].created_at.date()).days >= 30)],
    }

