"""Guía de Decisión Paso a Paso (sección 5): 10 pasos en orden, que no se pueden saltar.

Reglas:
- Cada avance se valida en el servidor con los datos del momento; la interfaz solo muestra.
- Datos desactualizados, un producto que no encaja o una alarma de seguridad detienen la guía.
- El paso 10 siempre se puede registrar: para entonces la persona ya invirtió por su cuenta.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import cached_property
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.education.content import fill, format_pct, load
from app.education.lessons import missing_for_etf
from app.models import (
    Asset, CdtOffer, ComprehensionCheck, DecisionGuide, DecisionJournalEntry, Goal, InvestorProfile, LiquidityFund, PortfolioPosition, RegulatedEntity, UserLimits,
)
from app.providers.base import DESACTUALIZADA, NO_DISPONIBLE, VIGENTE, ProviderError, classify
from app.providers.official import PROVIDERS, TERM_LABELS, term_for_days
from app.quant.diagnostics import months_between
from app.quant.etf import WINDOW_YEARS, Costs
from app.quant.fixed_income import cdt_outcome, round_cop
from app.quant.fraud import SFC_LOOKUP_URL, fraud_level, fraud_signals
from app.quant.funds import HistoryError, fund_stats
from app.quant.portfolio import VOLATILE_TYPES
from app.services import etf_service as etf
from app.services import lab_data, practice_service
from app.services import market_service as market
from app.services import offers_service as offers
from app.services.core import all_parameters, audit, param_value
from app.services.diagnostic_service import latest_diagnostic

REFLECTION_STEP, LAST_STEP = 8, 10
OK, WARN, BLOCK = "ok", "aviso", "bloquea"
ETF_MIN_MONTHS = WINDOW_YEARS * 12
CRYPTO_STALE_DAYS = 3
BROKER_TYPES = (85, 1)  # comisionistas de bolsa y bancos
COST_KEYS = ("commission", "fx_spread", "custody_year")


class GuideError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def _content() -> dict:
    return load("guides")


@dataclass
class Context:
    """Todo lo que hace falta para evaluar una guía, leído una sola vez."""

    db: Session
    profile: InvestorProfile
    guide: DecisionGuide
    now: datetime
    today: date
    params: dict = field(init=False)

    def __post_init__(self):
        self.params = all_parameters(self.db)

    @property
    def is_cdt(self) -> bool:
        return self.guide.product_type == "cdt"

    @property
    def is_etf(self) -> bool:
        return self.guide.product_type == "etf"

    @property
    def is_crypto(self) -> bool:
        return self.guide.product_type == "cripto"

    @property
    def subject(self) -> dict:
        return self.guide.subject

    @property
    def amount(self) -> Decimal:
        return self.guide.amount

    @property
    def maturity(self) -> date:
        return self.today + timedelta(days=self.subject["term_days"])

    @cached_property
    def positions(self):
        return offers.active_positions(self.db, self.guide.user_id)

    @cached_property
    def diagnostic(self):
        return latest_diagnostic(self.db, self.guide.user_id)

    @cached_property
    def limits(self) -> UserLimits | None:
        row = self.db.get(UserLimits, self.guide.user_id)
        return row if row and row.confirmed_at else None

    @cached_property
    def goal(self) -> Goal | None:
        return self.db.get(Goal, self.guide.goal_id) if self.guide.goal_id else None

    @cached_property
    def entity(self) -> dict:
        return market.entity_view(market.get_entity(self.db, self.subject.get("entity_type"), self.subject.get("entity_code")), self.today)

    @cached_property
    def reference(self) -> dict | None:
        if not self.is_cdt:
            return None
        return market.reference_for(self.db, self.subject["term_days"], self.today, (self.subject.get("entity_type"), self.subject.get("entity_code")))

    @cached_property
    def inflation(self) -> dict:
        return market.inflation_state(self.params, self.today)

    @cached_property
    def tax(self) -> dict:
        return offers.tax_params(self.params)

    @cached_property
    def deposits(self) -> Decimal:
        return offers.deposits_at(self.positions, self.subject["entity_name"])

    @cached_property
    def available(self) -> Decimal | None:
        """Capital invertible del diagnóstico menos lo que ya se registró después de hacerlo."""
        if self.diagnostic is None:
            return None
        used = sum(
            (p.amount_invested for p in self.positions if p.currency == "COP" and p.created_at > self.diagnostic.created_at), Decimal("0")
        )
        return max(self.diagnostic.investable_capital - used, Decimal("0"))

    @cached_property
    def asset_cap(self) -> Decimal | None:
        """Máximo en un solo producto: tu porcentaje sobre lo invertido más lo disponible."""
        if self.limits is None or self.base is None:
            return None
        return round_cop(self.base * self.limits.max_pct_per_asset)

    @cached_property
    def trm(self) -> dict | None:
        return market.current_trm(self.db, self.today)

    def cop(self, p: PortfolioPosition) -> Decimal:
        """Valor en pesos. Sin una TRM vigente los dólares no se cuentan (y la guía de ETF se detiene en el paso 2)."""
        if p.currency == "COP":
            return offers.position_value(p)
        usable = self.trm is not None and self.trm["status"] == VIGENTE
        return offers.position_value(p) * Decimal(str(self.trm["value"])) if usable else Decimal("0")

    @cached_property
    def base(self) -> Decimal | None:
        """Todo lo invertido más lo disponible: sobre esto se aplican los porcentajes de los límites."""
        return None if self.available is None else sum((self.cop(p) for p in self.positions), Decimal("0")) + self.available

    @property
    def reference_fall(self) -> float:
        crisis = self.subject.get("crisis")
        return crisis["fall"] if crisis else self.subject["stats"]["max_drawdown"]

    @cached_property
    def etf_room(self) -> dict[str, tuple[Decimal, Decimal, float]]:
        """Para cada límite que aplica a un ETF: (lo que ya hay, el tope en pesos, el porcentaje del límite)."""
        if self.limits is None or self.base is None or self.diagnostic is None:
            return {}
        lim, base = self.limits, self.base
        volatile = [p for p in self.positions if p.product_type in VOLATILE_TYPES]
        same = sum((self.cop(p) for p in volatile if p.product_type == "etf"), Decimal("0"))
        usd = sum((self.cop(p) for p in self.positions if p.currency == "USD" or p.asset_id is not None), Decimal("0"))
        held = sum((self.cop(p) for p in volatile if str(p.asset_id) == self.subject["asset_id"]), Decimal("0"))
        # La pérdida hipotética supone que todo lo que sube y baja repite la peor caída de este ETF (o la de uno que sí vivió 2008).
        drop = Decimal(str(abs(self.reference_fall))) or Decimal("1")
        at_risk = sum((self.cop(p) for p in volatile), Decimal("0"))
        profile_cap = Decimal(str(self.diagnostic.result["buckets"]["largo"]["etf_amount_range"][1]))
        recent = sum((self.cop(p) for p in volatile if p.product_type == "etf" and p.created_at > self.diagnostic.created_at), Decimal("0"))
        return {
            "activo": (held, base * lim.max_pct_per_asset, float(lim.max_pct_per_asset)),
            "categoria": (same, base * lim.max_pct_per_category, float(lim.max_pct_per_category)),
            "usd": (usd, base * lim.max_pct_usd, float(lim.max_pct_usd)),
            "perdida": (at_risk, base * lim.max_hypothetical_loss_pct / drop, float(lim.max_hypothetical_loss_pct)),
            "perfil": (recent, profile_cap, float(self.diagnostic.result["buckets"]["largo"]["etf_pct_range"][1])),
        }

    @cached_property
    def crypto_room(self) -> dict[str, tuple[Decimal, Decimal, float]]:
        """Límites para cripto, con el mismo formato de `etf_room`. Aquí la pérdida posible es del 100 %."""
        if self.limits is None or self.base is None:
            return {}
        lim, base = self.limits, self.base
        crypto = sum((self.cop(p) for p in self.positions if p.product_type == "cripto"), Decimal("0"))
        held = sum((self.cop(p) for p in self.positions if str(p.asset_id) == self.subject["asset_id"]), Decimal("0"))
        usd = sum((self.cop(p) for p in self.positions if p.currency == "USD" or p.asset_id is not None), Decimal("0"))
        pcts = {
            "especulativo": (crypto, lim.max_pct_speculative), "activo": (held, lim.max_pct_per_asset), "usd": (usd, lim.max_pct_usd),
            "perdida": (crypto, lim.max_hypothetical_loss_pct),
        }
        return {k: (current, base * pct, float(pct)) for k, (current, pct) in pcts.items()}

    @cached_property
    def lab_lock(self) -> dict:
        return practice_service.locks(self.db, self.profile, self.today)["crypto_guide"]

    @property
    def costs(self) -> Costs | None:
        c = self.subject.get("costs")
        return Costs(**c) if c else None

    @cached_property
    def emergency_use(self) -> bool:
        """Fondo de liquidez con semáforo rojo: solo sirve para guardar el fondo de emergencia."""
        return self.guide.product_type == "fondo_liquidez" and self.diagnostic is not None and self.diagnostic.traffic_light == "rojo"

    @cached_property
    def max_amount(self) -> int | None:
        if self.emergency_use:
            return None
        if self.is_etf or self.is_crypto:
            caps = [] if self.available is None else [self.available]
            caps += [max(cap - current, Decimal("0")) for current, cap, _ in (self.etf_room if self.is_etf else self.crypto_room).values()]
            return int(min(caps)) if caps else None
        caps = [c for c in (self.available, self.asset_cap) if c is not None]
        if self.is_cdt and self.limits is not None:
            caps.append(max(self.limits.max_per_entity_cop - self.deposits, Decimal("0")))
        return int(min(caps)) if caps else None

    def outcome(self, *, gmf: bool = False, inflation: float | None = None):
        s = self.subject
        return cdt_outcome(
            self.amount, s["rate_ea"], s["term_days"], self.tax["withholding_cdt"], self.tax["gmf"], gmf,
            self.inflation["value"] if inflation is None else inflation, s["payment"],
        )

    @cached_property
    def words(self) -> dict:
        """Valores que usan las plantillas de texto."""
        s = self.subject
        w = {"monto": int(self.amount), "entidad": s["entity_name"], "cobertura": int(self.tax["fogafin"] or 0)}
        if self.is_cdt:
            w |= {
                "plazo": s["term_days"], "vence": self.maturity, "tasa": float(s["rate_ea"]),
                "plazo_texto": TERM_LABELS.get(term_for_days(s["term_days"]) or "", f"{s['term_days']} días"),
            }
        elif self.is_etf:
            st = s["stats"]
            w |= {
                "nombre": s["name"], "simbolo": s["symbol"], "que_tiene": s["category_label"].lower(), "caida_pct": float(abs(st["max_drawdown"])), "caida_ref": float(abs(self.reference_fall)),
                "caida_cop": int(round_cop(float(self.amount) * abs(st["max_drawdown"]))), "desde": date.fromisoformat(st["from"]), "hasta": date.fromisoformat(st["to"]),
                "caida_desde": date.fromisoformat(st["drawdown_from"]), "caida_hasta": date.fromisoformat(st["drawdown_to"]), "con_perdida": f"{format_pct(st['losing_share'])} terminó en pérdida" if st["losing_share"] else "ninguno terminó en pérdida",
                "resultado": f"{'ganar' if st['base'] >= 0 else 'perder'} {format_pct(abs(st['base']))}", "retencion": self.etf_tax["dividend"], "ganancia_ocasional": self.etf_tax["gains"],
                "costo_etf": format_pct(s["expense_ratio"], 2) if s["expense_ratio"] is not None else "que indique su ficha",
            }
        elif self.is_crypto:
            st = s["stats"]
            w |= {
                "nombre": s["name"], "simbolo": s["symbol"], "caida_pct": float(abs(st["max_drawdown"])), "peor": float(abs(st["pessimistic"])),
                "desde": date.fromisoformat(st["from"]), "hasta": date.fromisoformat(st["to"]),
                "caida_desde": date.fromisoformat(st["drawdown_from"]), "caida_hasta": date.fromisoformat(st["drawdown_to"]),
                "con_perdida": f"{format_pct(st['losing_share'], 0)} de ellos terminó en pérdida",
            }
        else:
            st = s["stats"]
            w |= {
                "nombre": s["name"], "plazo": s["horizon_days"], "base": float(st["base"]), "desde": date.fromisoformat(st["from"]),
                "hasta": date.fromisoformat(st["to"]), "caida_pct": float(st["max_drawdown"]), "caida_cop": int(round_cop(float(self.amount) * st["max_drawdown"])),
            }
        return w

    @cached_property
    def etf_tax(self) -> dict:
        return etf.tax_rates(self.params)

    def text(self, section: str, code: str, **extra) -> str:
        return fill(_content()[section][code], self.words | extra)


# ---------- Creación ----------
def _offer_subject(o: CdtOffer) -> dict:
    return {
        "offer_id": str(o.id), "entity_name": o.entity_name, "entity_type": o.entity_type, "entity_code": o.entity_code, "term_days": o.term_days,
        "rate_ea": float(o.rate_ea), "payment": o.payment, "min_amount": int(o.min_amount) if o.min_amount is not None else None,
        "observed_at": o.observed_at.isoformat(), "source": o.source, "source_url": o.source_url, "notes": o.notes,
    }


def _fund_subject(f: LiquidityFund, horizon_days: int) -> dict:
    ref = {k: getattr(f, k) for k in ("entity_type", "entity_code", "fund_code", "compartment", "participation")}
    try:
        stats = fund_stats(PROVIDERS["fic"].history(ref, f.as_of), horizon_days)
    except HistoryError as exc:
        raise GuideError("fund_history", f"No podemos hacer la guía de este fondo: {exc}.") from exc
    except ProviderError as exc:
        raise GuideError("source_down", f"No pudimos traer la historia del fondo ({exc}). Intenta más tarde.", 503) from exc
    return ref | {
        "fund_id": f.id, "entity_name": f.entity_name, "name": f.name, "subtype": f.subtype, "as_of": f.as_of.isoformat(),
        "horizon_days": horizon_days, "stats": stats, "source": f.source, "source_url": f.source_url,
        "return_annual": float(f.return_annual) if f.return_annual is not None else None,
        "fund_value_cop": int(f.fund_value_cop or 0), "investors": f.investors,
    }


def _etf_subject(db: Session, asset_id, entity: dict, costs: dict | None) -> dict:
    a = db.get(Asset, asset_id) if asset_id is not None else None
    if a is None or not a.active:
        raise GuideError("not_found", "ETF no encontrado", 404)
    if a.kind != "etf" or not a.broad:
        raise GuideError("no_guide", "Solo hay guía para ETF amplios y diversificados. Este activo es información para aprender.")
    prices, evaluations, _ = etf.snapshots(db)
    price, e = prices.get(a.id), evaluations.get(a.id)
    if price is None or e is None:
        raise GuideError("no_data", "Todavía no tenemos la historia de este ETF. Intenta más tarde.", 503)
    crisis = etf.crisis_note(a, e.metrics, etf.etf_peers(db, evaluations))
    if crisis is not None and crisis["symbol"] is None:
        raise GuideError("no_data", "Falta la historia de otros ETF más antiguos para medir bien el riesgo de este. Intenta más tarde.", 503)
    return entity | {
        "crisis": crisis, "asset_id": str(a.id), "symbol": a.symbol, "name": a.name, "category_label": load("opportunities")["asset_categories"][a.category],
        "price_usd": float(price.close), "price_as_of": price.as_of.isoformat(), "price_source": price.source,
        "stats": {k: v for k, v in e.metrics.items() if k != "chart"}, "evaluated_on": e.as_of.isoformat(), "source": e.source, "source_url": e.source_url,
        "expense_ratio": float(a.expense_ratio) if a.expense_ratio is not None else None, "expense_source": a.expense_source, "costs": costs,
    }


def _crypto_subject(db: Session, asset_id, platform: str | None, costs: dict | None) -> dict:
    a = db.get(Asset, asset_id) if asset_id is not None else None
    if a is None or not a.active or a.kind != "cripto":
        raise GuideError("not_found", "Criptomoneda no encontrada", 404)
    platform = " ".join((platform or "").split())
    if len(platform) < 2:
        raise GuideError("missing_entity", "Escribe el nombre de la plataforma donde lo harías")
    price, e = etf.latest_price(db, a.id), lab_data.latest_evaluation(db, a.id)
    if price is None or e is None:
        raise GuideError("no_data", "Todavía no tenemos la historia de esta moneda. Activa el laboratorio y vuelve en unas horas.", 503)
    return {
        "entity_name": platform, "asset_id": str(a.id), "symbol": a.symbol, "name": a.name, "price_usd": float(price.close), "price_as_of": price.as_of.isoformat(),
        "price_source": price.source, "stats": {k: v for k, v in e.metrics.items() if k != "chart"}, "evaluated_on": e.as_of.isoformat(),
        "source": e.source, "source_url": e.source_url, "costs": costs,
    }


def _broker(db: Session, entity_id) -> dict:
    e = db.get(RegulatedEntity, entity_id) if entity_id is not None else None
    if e is None or e.entity_type not in BROKER_TYPES:
        raise GuideError("missing_entity", "Elige de la lista la comisionista de bolsa o el banco donde lo harías")
    return {"entity_name": e.display_name, "entity_type": e.entity_type, "entity_code": e.entity_code}


def _own_offer(db: Session, user_id, offer_id: uuid.UUID) -> CdtOffer:
    o = db.get(CdtOffer, offer_id)
    if o is None or o.user_id != user_id or o.archived_at is not None:
        raise GuideError("not_found", "Oferta no encontrada", 404)
    return o


def create(
    db: Session, profile: InvestorProfile, product_type: str, amount: Decimal, *, offer_id=None, fund_id=None, goal_id=None, horizon_days: int = 180,
    asset_id=None, entity_id=None, platform: str | None = None, costs: dict | None = None,
) -> DecisionGuide:
    if goal_id is not None:
        goal = db.get(Goal, goal_id)
        if goal is None or goal.user_id != profile.user_id:
            raise GuideError("not_found", "Objetivo no encontrado", 404)
    if product_type == "cdt":
        if offer_id is None:
            raise GuideError("missing_offer", "Elige una oferta registrada")
        subject = _offer_subject(_own_offer(db, profile.user_id, offer_id))
        title = f"CDT de {subject['entity_name']} a {subject['term_days']} días"
    elif product_type == "etf":
        subject = _etf_subject(db, asset_id, _broker(db, entity_id), costs)
        title = f"ETF {subject['symbol']} – {subject['name']}"
    elif product_type == "cripto":
        if goal_id is not None:
            raise GuideError("no_goal", "Las criptomonedas no sirven para una meta: usa solo dinero que puedas perder completo")
        lock = practice_service.locks(db, profile, utcnow().astimezone(ZoneInfo(profile.timezone)).date())["crypto_guide"]
        if not lock["open"]:
            raise GuideError("lab_locked", fill(_content()["checks"]["cripto_candado"], {"falta": practice_service.missing(lock)}), 409)
        subject = _crypto_subject(db, asset_id, platform, costs)
        title = f"{subject['name']} ({subject['symbol']})"
    else:
        fund = db.get(LiquidityFund, fund_id) if fund_id is not None else None
        if fund is None:
            raise GuideError("not_found", "Fondo no encontrado", 404)
        subject = _fund_subject(fund, horizon_days)
        title = f"Fondo {subject['name']}"
    guide = DecisionGuide(
        user_id=profile.user_id, product_type=product_type, template_version=_content()["version"], title=title[:200],
        subject=subject, amount=amount, goal_id=goal_id, status="en_curso", current_step=1, steps={},
    )
    db.add(guide)
    db.flush()
    audit(db, profile.user_id, "crear", "decision_guides", str(guide.id), {"producto": product_type})
    db.commit()
    db.refresh(guide)
    return guide


# ---------- Evaluación ----------
def data_items(c: Context) -> list[dict]:
    """Paso 2: qué datos se usaron, de dónde vienen, de cuándo son y si siguen vigentes."""
    out = []

    def add(key: str, status: str, as_of, source, url, fix: str) -> None:
        out.append({"key": key, "label": c.text("data_labels", key), "status": status, "as_of": as_of, "source": source, "source_url": url, "fix": fix})

    s = c.subject
    if c.is_cdt:
        stale_days = int(param_value(c.params, "cdt_offer_stale_days", 7))
        add("oferta", classify(date.fromisoformat(s["observed_at"]), c.today, stale_days), s["observed_at"], s["source"], s["source_url"],
            "Consulta de nuevo la tasa en el canal oficial y registra la oferta con la fecha de hoy.")
        r = c.reference
        add("promedio", r["status"] if r else NO_DISPONIBLE, r["as_of"] if r else None, r["source"] if r else None, r["source_url"] if r else None,
            "Actualiza la fuente en Ajustes → Fuentes.")
    elif c.is_etf:
        stale_days, refresh_tip = int(param_value(c.params, "etf_stale_days", 6)), "Se actualiza sola cada día. Cuando haya un dato nuevo, pulsa «Actualizar datos»."
        add("precio", classify(date.fromisoformat(s["price_as_of"]), c.today, stale_days), s["price_as_of"], s["price_source"], s["source_url"], refresh_tip)
        add("historia", classify(date.fromisoformat(s["evaluated_on"]), c.today, etf.EVALUATION_MAX_DAYS), s["evaluated_on"], s["source"], s["source_url"], refresh_tip)
        t = c.trm
        add("trm", t["status"] if t else NO_DISPONIBLE, t["as_of"] if t else None, t["source"] if t else None, t["source_url"] if t else None,
            "Actualiza la fuente en Ajustes → Fuentes.")
    elif c.is_crypto:
        refresh_tip = "Se actualiza sola mientras el laboratorio esté activo. Cuando haya un dato nuevo, pulsa «Actualizar datos»."
        add("precio_cripto", classify(date.fromisoformat(s["price_as_of"]), c.today, CRYPTO_STALE_DAYS), s["price_as_of"], s["price_source"], s["source_url"], refresh_tip)
        add("historia_cripto", classify(date.fromisoformat(s["evaluated_on"]), c.today, etf.EVALUATION_MAX_DAYS), s["evaluated_on"], s["source"], s["source_url"], refresh_tip)
        t = c.trm
        add("trm", t["status"] if t else NO_DISPONIBLE, t["as_of"] if t else None, t["source"] if t else None, t["source_url"] if t else None,
            "Actualiza la fuente en Ajustes → Fuentes.")
    else:
        add("fondo", PROVIDERS["fic"].classify_freshness(date.fromisoformat(s["as_of"]), c.today), s["as_of"], s["source"], s["source_url"],
            "Pulsa «Actualizar datos» en esta guía.")
    for key, src in (("vigiladas", "sfc_entidades"), ("fogafin", "fogafin")):
        if c.is_crypto or (key == "fogafin" and not c.is_cdt):  # las plataformas de cripto no están en esas listas
            continue
        st, p = market.source_state(c.db, src, c.today), PROVIDERS[src]
        add(key, st["status"], st["as_of"].isoformat() if st["as_of"] else None, p.label, p.info_url, "Actualiza la fuente en Ajustes → Fuentes.")
    i = c.inflation
    add("inflacion", i["status"], i["as_of"], i["source"], i["source_url"], "Registra el dato más reciente del DANE en Renta fija → Datos.")
    return out


def reasons(c: Context) -> list[str]:
    out = []
    inflation = c.inflation["value"]
    if c.is_cdt:
        rate = c.subject["rate_ea"]
        if c.reference:
            out.append(c.text("reasons", "sobre_promedio" if rate >= c.reference["rate_ea"] else "bajo_promedio", promedio=c.reference["rate_ea"]))
        if inflation is not None:
            net = c.outcome().net_ea
            out.append(c.text("reasons", "gana_inflacion" if net > inflation else "pierde_inflacion", neta=net, inflacion=float(inflation)))
    elif c.is_etf:
        out += [c.text("reasons", "etf_historia"), c.text("reasons", "etf_perdedoras")]
        if c.subject.get("crisis"):
            out.append(c.subject["crisis"]["text"])
        out.append(c.text("reasons", "etf_amplio"))
        if c.subject["expense_ratio"] is not None:
            out.append(c.text("reasons", "etf_costo"))
    elif c.is_crypto:
        out += [c.text("reasons", k) for k in ("cripto_especulacion", "cripto_historia")]
    else:
        out.append(c.text("reasons", "fondo_historia"))
        out.append(c.text("reasons", "fondo_tamano", valor_fondo=c.subject["fund_value_cop"], n=c.subject["investors"] or 0))
    return out


def fit_checks(c: Context) -> list[dict]:
    """Paso 3: verificación contra el diagnóstico y los límites confirmados."""
    out = []

    def add(level: str, code: str, link: str | None = None, **p) -> None:
        out.append({"code": code, "level": level, "text": c.text("checks", code, **p), "link": link})

    d = c.diagnostic
    if d is None:
        add(BLOCK, "sin_diagnostico", "/diagnostico")
        return out
    age = months_between(d.created_at.date(), c.today)
    if age >= c.profile.diagnostic_review_months:
        add(BLOCK, "diagnostico_vencido", "/diagnostico", meses=c.profile.diagnostic_review_months)
    if c.is_etf:
        add(OK, "semaforo_ok") if d.traffic_light == "verde" else add(BLOCK, "semaforo_no_verde", "/diagnostico?paso=resultado")
        pending = missing_for_etf(c.db, c.guide.user_id)
        add(BLOCK, "lecciones_pendientes", "/aprender", lecciones=" y ".join(f"«{t}»" for t in pending)) if pending else add(OK, "lecciones_ok")
    elif c.is_crypto:
        add(OK, "semaforo_ok") if d.traffic_light == "verde" else add(BLOCK, "cripto_semaforo", "/diagnostico?paso=resultado")
        add(OK, "cripto_candado_ok") if c.lab_lock["open"] else add(BLOCK, "cripto_candado", "/laboratorio", falta=practice_service.missing(c.lab_lock))
    elif d.traffic_light == "rojo":
        add(BLOCK, "semaforo_rojo", "/diagnostico?paso=resultado") if c.is_cdt else add(WARN, "semaforo_rojo_fondo", "/diagnostico?paso=resultado")
    else:
        add(OK, "semaforo_ok")
    if c.limits is None:
        add(BLOCK, "sin_limites", "/configuracion#limites")
    if not c.emergency_use:
        fits = c.amount <= c.available
        add(OK if fits else BLOCK, "capital_ok" if fits else "capital_excede", None if fits else "/diagnostico?paso=resultado", disponible=int(c.available))
        for name, (current, cap, pct) in c.etf_room.items() if c.is_etf else ():
            fits = current + c.amount <= cap
            add(OK if fits else BLOCK, f"etf_{name}_{'ok' if fits else 'excede'}", None if fits else "/diagnostico?paso=resultado" if name == "perfil" else "/configuracion#limites",
                limite=pct, actual=int(current), maximo=c.max_amount or 0)
        for name, (current, cap, pct) in c.crypto_room.items() if c.is_crypto else ():
            fits = current + c.amount <= cap
            add(OK if fits else BLOCK, f"cripto_{name}_{'ok' if fits else 'excede'}", None if fits else "/configuracion#limites", limite=pct, actual=int(current), maximo=c.max_amount or 0)
        if c.asset_cap is not None and not (c.is_etf or c.is_crypto):
            fits = c.amount <= c.asset_cap
            add(OK if fits else BLOCK, "activo_ok" if fits else "activo_excede", None if fits else "/configuracion#limites",
                limite=float(c.limits.max_pct_per_asset), maximo=c.max_amount or 0)
    if c.is_cdt and c.limits is not None:
        fits = c.deposits + c.amount <= c.limits.max_per_entity_cop
        add(OK if fits else BLOCK, "entidad_ok" if fits else "entidad_excede", None if fits else "/configuracion#limites",
            actual=int(c.deposits), tope=int(c.limits.max_per_entity_cop))
    minimum = c.subject.get("min_amount")
    if minimum and c.amount < minimum:
        add(BLOCK, "minimo", minimo=int(minimum))
    g = c.goal
    if c.is_cdt:
        if g is None:
            add(WARN, "horizonte_sin_objetivo")
        elif c.maturity <= g.target_date:
            add(OK, "horizonte_ok", nombre=g.name, fecha=g.target_date)
        else:
            add(BLOCK, "horizonte_no", nombre=g.name, fecha=g.target_date)
    elif c.is_etf:
        if g is None:
            add(BLOCK, "etf_sin_objetivo", "/diagnostico")
        elif months_between(c.today, g.target_date) >= ETF_MIN_MONTHS:
            add(OK, "etf_horizonte_ok", nombre=g.name, fecha=g.target_date)
        else:
            add(BLOCK, "etf_horizonte_no", nombre=g.name, fecha=g.target_date)
    elif c.is_crypto:
        add(WARN, "cripto_sin_meta")
    elif g is not None and months_between(c.today, g.target_date) >= 60:
        add(WARN, "horizonte_fondo_largo", nombre=g.name)
    else:
        add(OK, "horizonte_fondo_ok")
    add(WARN, "dolar_etf" if c.is_etf else "dolar_cripto") if c.is_etf or c.is_crypto else add(OK, "dolar_ok")
    return out


def numbers(c: Context) -> dict:
    """Paso 4: escenarios netos en pesos, lo peor y el tiempo bloqueado."""
    infl = c.inflation["value"]
    p = _content()["products"][c.guide.product_type]
    out = {"amount": int(c.amount), "max_amount": c.max_amount, "unverified_taxes": c.tax["unverified"]}
    if c.is_cdt:
        delta = float(param_value(c.params, "inflation_scenario_delta", 0.02))
        rows = [("pesimista", True, None if infl is None else infl + delta), ("base", False, infl), ("optimista", False, None if infl is None else max(infl - delta, 0.0))]
        out["scenarios"] = [
            {"key": k, "inflation": i, "gmf": gmf, **offers.outcome_dict(c.outcome(gmf=gmf, inflation=i))} for k, gmf, i in rows
        ]
        out["assumptions"] = (
            "La tasa es la misma en los tres casos. Cambia la inflación futura (un supuesto, no un pronóstico) y, en el pesimista, "
            "se cobra el 4x1000 al retirar."
        )
        coverage, total = c.words["cobertura"], int(c.deposits + c.amount + c.outcome().gross_interest)
        out["worst_amount"] = -max(total - coverage, 0)
        out["withholding_rate"] = c.tax["withholding_cdt"]
    elif c.is_etf:
        out |= {
            "scenarios": etf.scenarios(float(c.amount), c.subject["stats"], c.costs or Costs(), c.etf_tax, infl), "costs": c.subject["costs"],
            "costs_missing": c.costs is None, "unverified_taxes": c.etf_tax["unverified"], "worst_amount": -c.words["caida_cop"], "withholding_rate": c.etf_tax["gains"],
            "assumptions": c.text("notes", "etf_supuestos"),
        }
    elif c.is_crypto:
        # Sin impuestos: en cripto dependen de cuánto tiempo la tengas y de tu declaración. La peor cifra es siempre el total.
        out |= {
            "scenarios": etf.scenarios(float(c.amount), c.subject["stats"], c.costs or Costs(), {"dividend": 0.0, "gains": 0.0}, infl, years=1), "costs": c.subject["costs"],
            "costs_missing": c.costs is None, "unverified_taxes": [], "worst_amount": -int(c.amount), "withholding_rate": 0.0, "assumptions": c.text("notes", "cripto_supuestos"),
        }
    else:
        st, days = c.subject["stats"], c.subject["horizon_days"]
        out["scenarios"] = []
        for key, field_name in (("pesimista", "pessimistic"), ("base", "base"), ("optimista", "optimistic")):
            gross = float(c.amount) * st[field_name]
            tax = max(gross, 0.0) * c.tax["withholding_fund"]
            final = float(c.amount) + gross - tax
            real = final / (1 + infl) ** (days / 365) - float(c.amount) if infl is not None else None
            out["scenarios"].append(
                {
                    "key": key, "inflation": infl, "gmf": 0, "capital": int(c.amount), "gross_interest": int(round_cop(gross)), "withholding": int(round_cop(tax)),
                    "final_amount": int(round_cop(final)), "net_gain": int(round_cop(final - float(c.amount))), "net_ea": round((final / float(c.amount)) ** (365 / days) - 1, 6),
                    "real_gain": int(round_cop(real)) if real is not None else None,
                }
            )
        out["assumptions"] = (
            f"Es lo que pasó de verdad en ventanas de {days} días entre {c.words['desde']:%d/%m/%Y} y {c.words['hasta']:%d/%m/%Y}: el peor 5 %, lo normal y el mejor 5 %. "
            "No es un pronóstico. Si el valor de la unidad no descuenta alguna comisión, ganarías menos."
        )
        out["worst_amount"] = c.words["caida_cop"]
        out["withholding_rate"] = c.tax["withholding_fund"]
    out["worst"] = fill(p["worst"], c.words)
    if c.is_etf and c.subject.get("crisis"):
        out["worst"] += f" {c.subject['crisis']['text']}"
    out["lockup"] = fill(p["lockup"], c.words)
    return out


def safety(c: Context) -> dict:
    """Paso 6: comprobaciones automáticas y lo que la persona debe confirmar."""
    checks, e = [], c.entity

    def add(level: str, code: str, **p) -> None:
        checks.append({"code": code, "level": level, "text": c.text("safety", code, **p)})

    def by(value: bool | None, prefix: str, checked: str | None) -> None:
        if value is None:
            add(BLOCK, f"{prefix}_sin_dato")
        else:
            add(OK if value else BLOCK, f"{prefix}_{'si' if value else 'no'}", fecha=date.fromisoformat(checked))

    if c.is_crypto:
        for code in ("cripto_sin_vigilancia", "cripto_sin_seguro", "cripto_impuestos"):
            add(WARN, code)
    else:
        by(e["supervised"], "vigilada", e["sfc_checked_at"])
    if c.is_cdt:
        by(e["fogafin"], "fogafin", e["fogafin_checked_at"])
        coverage, total = c.words["cobertura"], int(c.deposits + c.amount + c.outcome().gross_interest)
        # Pasarse de la cobertura no es ilegal ni imposible, pero la guía lo exige (sección 5, paso 6).
        add(OK if total <= coverage else BLOCK, "cobertura_si" if total <= coverage else "cobertura_no", total=total, exceso=max(total - coverage, 0))
    elif c.is_etf:
        for code in ("etf_sin_seguro", "etf_impuestos", "etf_dividendos"):
            add(WARN, code)
    elif not c.is_crypto:
        add(WARN, "fondo_sin_seguro")
    signals = [] if c.is_crypto else fraud_signals(
        supervised=e["supervised"], rate_ea=c.subject.get("rate_ea"), reference_ea=c.reference["rate_ea"] if c.reference else None,
        margin=float(param_value(c.params, "suspicious_rate_margin", 0.05)), text=f"{c.subject['source']} {c.subject.get('notes') or ''}" if c.is_cdt else "",
    )
    others = [s for s in signals if s["code"] not in ("no_vigilada", "vigilancia_sin_comprobar")]  # ya aparecen arriba
    for s in others:
        checks.append({"code": s["code"], "level": WARN, "text": fill(_content()["fraud"][s["code"]], s["params"])})
    if len(others) >= 2:
        checks[-1]["level"] = BLOCK
    if not others and not c.is_crypto:  # en cripto no hay nada que comprobar: lo dice la persona en las confirmaciones
        add(OK, "sin_senales")
    done = c.guide.steps.get("6", {}).get("confirmed", [])
    return {
        "checks": checks, "fraud_level": fraud_level(signals), "lookup_url": SFC_LOOKUP_URL, "entity": e,
        "confirmations": [{"key": k, "text": t, "done": k in done} for k, t in _content()["confirmations"][c.guide.product_type].items()],
    }


def blockers(c: Context, step: int) -> list[dict]:
    """Qué impide avanzar desde `step`. Se revisa todo lo anterior: un dato puede envejecer durante la reflexión."""
    if step >= LAST_STEP or c.guide.status != "en_curso":
        return []
    out = []
    if step >= 2:
        out += [
            {"step": 2, "text": f"{i['label']}: el dato {'está desactualizado' if i['status'] == DESACTUALIZADA else 'no está disponible'}. {i['fix']}"}
            for i in data_items(c) if i["status"] != VIGENTE
        ]
    if step >= 3:
        out += [{"step": 3, "text": k["text"], "link": k["link"]} for k in fit_checks(c) if k["level"] == BLOCK]
    if step >= 4 and (c.is_etf or c.is_crypto) and c.costs is None:
        out.append({"step": 4, "text": c.text("notes", "etf_faltan_costos" if c.is_etf else "cripto_faltan_costos")})
    if step >= 6:
        out += [{"step": 6, "text": k["text"]} for k in safety(c)["checks"] if k["level"] == BLOCK]
    return out


# ---------- Vista ----------
def _solved(db: Session, guide: DecisionGuide) -> set[str]:
    return set(db.scalars(select(ComprehensionCheck.question_key).where(ComprehensionCheck.guide_id == guide.id, ComprehensionCheck.correct)))


def _step_content(c: Context, n: int) -> dict:
    p = _content()["products"][c.guide.product_type]
    if n == 1:
        return {"paragraphs": [fill(t, c.words) for t in p["what"]], "analogy": p["analogy"], "glossary": p["glossary"]}
    if n == 2:
        return {"reasons": reasons(c), "data": data_items(c)}
    if n == 3:
        return {"checks": fit_checks(c), "goal": c.goal.name if c.goal else None}
    if n == 4:
        return numbers(c)
    if n == 5:
        return {
            "risks": [{"title": r["title"], "text": fill(r["text"], c.words)} for r in p["risks"]],
            "invalidation": [fill(t, c.words) for t in p["invalidation"]],
        }
    if n == 6:
        return safety(c)
    if n == 7:
        solved = _solved(c.db, c.guide)
        return {
            "questions": [
                {
                    "key": q["key"], "text": fill(q["text"], c.words), "solved": q["key"] in solved,
                    "options": [{"key": k, "text": fill(t, c.words)} for k, t in q["options"].items()],
                }
                for q in p["questions"]
            ]
        }
    if n == REFLECTION_STEP:
        return {"until": c.guide.reflection_until, "ready": bool(c.guide.reflection_until and c.now >= c.guide.reflection_until)}
    if n == 9:
        return {"items": [fill(t, c.words) for t in p["instructions"]], "lookup_url": SFC_LOOKUP_URL}
    return {
        "defaults": {
            "amount": int(c.amount), "entity": c.subject["entity_name"], "rate_ea": c.subject.get("rate_ea"),
            "term_days": c.subject.get("term_days"), "start_date": c.today.isoformat(), "symbol": c.subject.get("symbol"),
        }
    }


def view(c: Context) -> dict:
    g = c.guide
    titles = _content()["steps"]
    last = LAST_STEP if g.status == "completada" else g.current_step
    steps = [
        {
            "n": n, "title": titles[n], "state": "hecho" if str(n) in g.steps else "actual" if n == g.current_step else "pendiente",
            "content": _step_content(c, n) if n <= last else None,
        }
        for n in range(1, LAST_STEP + 1)
    ]
    return summary(g) | {"steps": steps, "blockers": blockers(c, g.current_step), "subject": {k: v for k, v in g.subject.items() if k != "stats"}}


def summary(g: DecisionGuide) -> dict:
    return {
        "id": str(g.id), "product_type": g.product_type, "title": g.title, "amount": int(g.amount), "status": g.status, "current_step": g.current_step,
        "reflection_until": g.reflection_until, "goal_id": str(g.goal_id) if g.goal_id else None, "position_id": str(g.position_id) if g.position_id else None,
        "created_at": g.created_at, "updated_at": g.updated_at, "completed_at": g.completed_at,
    }


# ---------- Avance ----------
def _require_open(g: DecisionGuide) -> None:
    if g.status != "en_curso":
        raise GuideError("guide_closed", "Esta guía ya terminó", 409)


def complete_step(c: Context, step: int, confirmed: list[str]) -> None:
    g = c.guide
    _require_open(g)
    if step != g.current_step:
        raise GuideError("wrong_step", f"Vas en el paso {g.current_step}. Los pasos se hacen en orden.", 409)
    if step == LAST_STEP:
        raise GuideError("use_register", "El último paso se completa registrando tu inversión")
    stops = blockers(c, step)
    if stops:
        raise GuideError("guide_blocked", stops[0]["text"], 409)
    data: dict = {"at": c.now.isoformat()}
    if step in (6, 9):
        p = _content()
        need = set(p["confirmations"][g.product_type]) if step == 6 else {str(i) for i in range(len(p["products"][g.product_type]["instructions"]))}
        if not need <= set(confirmed):
            raise GuideError("missing_confirmation", "Marca todos los puntos de la lista para continuar")
        data["confirmed"] = sorted(need)
    if step == 7 and not {q["key"] for q in _content()["products"][g.product_type]["questions"]} <= _solved(c.db, g):
        raise GuideError("quiz_pending", "Responde bien las tres preguntas para continuar")
    if step == REFLECTION_STEP and (g.reflection_until is None or c.now < g.reflection_until):
        raise GuideError("reflection_pending", "Tu período de reflexión aún no termina", 409)
    if step == 7:
        g.reflection_until = c.now + timedelta(hours=c.profile.reflection_hours_speculative if c.is_crypto else c.profile.reflection_hours)
    g.steps = {**g.steps, str(step): data}
    g.current_step = step + 1
    audit(c.db, g.user_id, "avanzar", "decision_guides", str(g.id), {"paso": step})
    c.db.commit()
    c.db.refresh(g)


def answer(c: Context, question_key: str, option: str) -> dict:
    g = c.guide
    _require_open(g)
    if g.current_step != 7:
        raise GuideError("wrong_step", "Las preguntas se responden en el paso 7", 409)
    q = next((q for q in _content()["products"][g.product_type]["questions"] if q["key"] == question_key), None)
    if q is None or option not in q["options"]:
        raise GuideError("not_found", "Pregunta u opción desconocida", 404)
    ok = option == q["correct"]
    c.db.add(ComprehensionCheck(guide_id=g.id, question_key=question_key, answer=option, correct=ok))
    c.db.commit()
    return {"correct": ok, "explanation": fill(q["explain"], c.words)}


def refresh(c: Context, amount: Decimal | None, offer_id, entity_id=None, costs: dict | None = None) -> None:
    """Trae datos nuevos sin perder el avance. Si cambia el monto, se vuelve al paso 3 para revisar todo otra vez."""
    g = c.guide
    _require_open(g)
    if g.current_step == LAST_STEP:
        raise GuideError("wrong_step", "Ya solo falta registrar tu inversión", 409)
    if c.is_cdt and offer_id is not None:
        new = _offer_subject(_own_offer(c.db, g.user_id, offer_id))
        if (new["entity_name"], new["term_days"]) != (g.subject["entity_name"], g.subject["term_days"]):
            raise GuideError("different_offer", "Esa oferta es de otra entidad o plazo: empieza una guía nueva")
        if new["rate_ea"] != g.subject["rate_ea"]:
            _back_to(g, 4)
        g.subject = new
    elif c.is_etf:
        s = g.subject
        entity = _broker(c.db, entity_id) if entity_id else {k: s[k] for k in ("entity_name", "entity_type", "entity_code")}
        new = _etf_subject(c.db, uuid.UUID(s["asset_id"]), entity, costs or s["costs"])
        if any(new[k] != s[k] for k in ("costs", "entity_name")):  # los números del paso 4 ya son otros
            _back_to(g, 4)
        g.subject = new
    elif c.is_crypto:
        s = g.subject
        new = _crypto_subject(c.db, uuid.UUID(s["asset_id"]), s["entity_name"], costs or s["costs"])
        if new["costs"] != s["costs"]:
            _back_to(g, 4)
        g.subject = new
    elif not c.is_cdt:
        s = g.subject
        fund = next(
            (f for f in market.latest_funds(c.db) if all(getattr(f, k) == s[k] for k in ("entity_type", "entity_code", "fund_code", "compartment", "participation"))),
            None,
        )
        if fund is None:
            raise GuideError("not_found", "El fondo ya no aparece en los datos oficiales", 404)
        g.subject = _fund_subject(fund, s["horizon_days"])
    if amount is not None and amount != g.amount:
        g.amount = amount
        _back_to(g, 3)
    audit(c.db, g.user_id, "actualizar", "decision_guides", str(g.id), {})
    c.db.commit()
    c.db.refresh(g)


def _back_to(g: DecisionGuide, step: int) -> None:
    if g.current_step > step:
        g.current_step = step
        g.steps = {k: v for k, v in g.steps.items() if int(k) < step}
        g.reflection_until = None


def _check_units(c: Context, amount: Decimal, units: Decimal, start_date: date) -> None:
    """Para una compra reciente, unidades × precio × TRM debe parecerse a lo pagado: atrapa comas y ceros de más."""
    asset_id = uuid.UUID(c.subject["asset_id"])
    price = etf.price_on(c.db, asset_id, start_date) or etf.latest_price(c.db, asset_id)
    if price is None or c.trm is None or (c.today - start_date).days > 15:
        return
    expected = units * price.close * Decimal(str(c.trm["value"]))
    if not Decimal("0.7") <= expected / amount <= Decimal("1.2"):
        raise GuideError("units_mismatch", fill("Revisa los datos: esas unidades valdrían cerca de {valor} y escribiste {monto}.", {"valor": int(expected), "monto": int(amount)}))


def register(
    c: Context, *, amount: Decimal, start_date: date, rate_ea: Decimal | None, term_days: int | None, receipt: str | None, why: str | None,
    units: Decimal | None = None,
) -> DecisionGuide:
    """Paso 10: crea la inversión y la entrada del diario. Los recordatorios salen solos de la fecha de vencimiento."""
    g, s = c.guide, c.guide.subject
    _require_open(g)
    if g.current_step != LAST_STEP:
        raise GuideError("wrong_step", f"Vas en el paso {g.current_step}. Los pasos se hacen en orden.", 409)
    if start_date > c.today:
        raise GuideError("invalid_date", "La fecha está en el futuro")
    maturity = None
    if c.is_cdt:
        if rate_ea is None or term_days is None:
            raise GuideError("missing_data", "Escribe la tasa y el plazo que pactaste")
        maturity = start_date + timedelta(days=term_days)
        # Se recalcula con lo pactado de verdad.
        g.amount = amount
        g.subject = s = {**s, "rate_ea": float(rate_ea), "term_days": term_days}
    asset_id = None
    if c.is_etf or c.is_crypto:
        if units is None:
            raise GuideError("missing_data", "Escribe cuántas unidades del ETF recibiste" if c.is_etf else f"Escribe cuánto {s['symbol']} recibiste")
        _check_units(c, amount, units, start_date)
        asset_id = uuid.UUID(s["asset_id"])
        g.amount = amount
    texts = _content()["journal"][g.product_type]
    extra: dict = {"razon": why or (reasons(c) or [""])[0]}
    if c.is_cdt:
        o = c.outcome()
        extra |= {"final": int(o.final_amount), "ganancia": int(o.net_gain), "vence": maturity}
    words = {k: v for k, v in c.words.items()} | extra
    position = PortfolioPosition(
        user_id=g.user_id, product_type=g.product_type, name=g.title[:120], entity=s["entity_name"][:120], currency="COP", amount_invested=amount,
        rate_ea=rate_ea if c.is_cdt else None, start_date=start_date, maturity_date=maturity, status="activa",
        notes=f"Comprobante: {receipt}" if receipt else None, asset_id=asset_id, units=units if asset_id else None,
    )
    c.db.add(position)
    c.db.flush()
    if asset_id:
        etf.value_positions(c.db, c.db.get(Asset, asset_id), c.today)
    invalidation = [fill(t, words) for t in _content()["products"][g.product_type]["invalidation"]]
    c.db.add(
        DecisionJournalEntry(
            user_id=g.user_id, position_id=position.id, title=g.title[:160], decision_date=start_date, why=fill(texts["why"], words),
            expected=fill(texts["expected"], words), exit_condition=" ".join(invalidation), reviews=[],
        )
    )
    g.steps = {**g.steps, str(LAST_STEP): {"at": c.now.isoformat()}}
    g.status, g.position_id, g.completed_at = "completada", position.id, c.now
    audit(c.db, g.user_id, "registrar", "portfolio_positions", str(position.id), {"guia": str(g.id)})
    c.db.commit()
    c.db.refresh(g)
    return g


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
