"""Comparador de CDT: ofertas registradas por el usuario, resultado neto y cobertura de Fogafín."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CdtOffer, PortfolioPosition
from app.providers.base import classify
from app.quant.fixed_income import cdt_outcome
from app.quant.fraud import fraud_level, fraud_signals
from app.quant.portfolio import DEPOSIT_TYPES
from app.services import market_service as market
from app.services.core import all_parameters, param_value


def active_positions(db: Session, user_id) -> list[PortfolioPosition]:
    return list(db.scalars(select(PortfolioPosition).where(PortfolioPosition.user_id == user_id, PortfolioPosition.status == "activa")))


def position_value(p: PortfolioPosition) -> Decimal:
    return p.current_value if p.current_value is not None else p.amount_invested


def speculative_falls(db: Session, user_id, params: dict) -> list[PortfolioPosition]:
    """Inversiones en cripto que cayeron más del umbral desde que se registraron."""
    limit = Decimal(str(param_value(params, "lab_fall_alert", 0.25)))
    return [p for p in active_positions(db, user_id) if p.product_type == "cripto" and p.amount_invested > 0 and position_value(p) <= p.amount_invested * (1 - limit)]


def deposits_at(positions: list[PortfolioPosition], entity_name: str) -> Decimal:
    """Depósitos en pesos ya registrados en esa entidad (compara nombres sin tildes ni «S.A.»)."""
    return sum(
        (position_value(p) for p in positions if p.product_type in DEPOSIT_TYPES and p.currency == "COP" and market.same_entity(p.entity, entity_name)),
        Decimal("0"),
    )


def tax_params(params: dict) -> dict:
    return {
        "withholding_cdt": float(param_value(params, "withholding_rate_cdt", 0)),
        "withholding_fund": float(param_value(params, "withholding_rate_fund", 0)),
        "gmf": float(param_value(params, "gmf_rate", 0)),
        "fogafin": param_value(params, "fogafin_coverage_cop"),
        "unverified": [
            k for k in ("withholding_rate_cdt", "withholding_rate_fund", "gmf_rate")
            if params.get(k) is not None and params[k].status == "pendiente_verificar"
        ],
    }


def outcome_dict(o) -> dict:
    return {
        "capital": int(o.capital), "gross_interest": int(o.gross_interest), "withholding": int(o.withholding), "gmf": int(o.gmf),
        "final_amount": int(o.final_amount), "net_gain": int(o.net_gain), "net_ea": round(o.net_ea, 6),
        "real_gain": int(o.real_gain) if o.real_gain is not None else None, "real_ea": round(o.real_ea, 6) if o.real_ea is not None else None,
    }


def offer_status(offer: CdtOffer, today: date, params: dict) -> str:
    return classify(offer.observed_at, today, int(param_value(params, "cdt_offer_stale_days", 7)))


def offer_view(db: Session, offer: CdtOffer, amount: Decimal, gmf: bool, today: date, params: dict, positions: list[PortfolioPosition]) -> dict:
    tax = tax_params(params)
    inflation = market.inflation_state(params, today)
    entity = market.entity_view(market.get_entity(db, offer.entity_type, offer.entity_code), today)
    reference = market.reference_for(db, offer.term_days, today, (offer.entity_type, offer.entity_code))
    outcome = cdt_outcome(
        amount, float(offer.rate_ea), offer.term_days, tax["withholding_cdt"], tax["gmf"], gmf, inflation["value"], offer.payment
    )
    already = deposits_at(positions, offer.entity_name)
    # El seguro cubre capital e intereses: se compara el total que quedaría en la entidad.
    in_entity = already + amount + outcome.gross_interest
    coverage = Decimal(str(tax["fogafin"])) if tax["fogafin"] is not None else None
    signals = fraud_signals(
        supervised=entity["supervised"], rate_ea=float(offer.rate_ea), reference_ea=reference["rate_ea"] if reference else None,
        margin=float(param_value(params, "suspicious_rate_margin", 0.05)), text=f"{offer.source} {offer.notes or ''}",
    )
    return {
        "id": str(offer.id), "entity_name": offer.entity_name, "term_days": offer.term_days, "rate_ea": float(offer.rate_ea),
        "min_amount": int(offer.min_amount) if offer.min_amount is not None else None, "payment": offer.payment,
        "observed_at": offer.observed_at.isoformat(), "source": offer.source, "source_url": offer.source_url, "notes": offer.notes,
        "status": offer_status(offer, today, params), "below_minimum": bool(offer.min_amount and amount < offer.min_amount),
        "entity": entity, "reference": reference, "outcome": outcome_dict(outcome),
        "coverage": {
            "limit": int(coverage) if coverage is not None else None, "already": int(already), "total": int(in_entity),
            "excess": int(max(in_entity - coverage, 0)) if coverage is not None else None,
        },
        "fraud": {"level": fraud_level(signals), "signals": signals},
    }


def comparison(db: Session, user_id, amount: Decimal, gmf: bool, today: date) -> dict:
    params = all_parameters(db)
    positions = active_positions(db, user_id)
    offers = db.scalars(select(CdtOffer).where(CdtOffer.user_id == user_id, CdtOffer.archived_at.is_(None))).all()
    items = [offer_view(db, o, amount, gmf, today, params, positions) for o in offers]
    # Primero las vigentes y sin señales de alarma; dentro de cada grupo, la de mejor tasa neta.
    items.sort(key=lambda i: (i["status"] != "vigente", i["fraud"]["level"] == "alto", -i["outcome"]["net_ea"]))
    tax = tax_params(params)
    return {
        "amount": int(amount), "gmf_on_withdrawal": gmf, "offers": items, "inflation": market.inflation_state(params, today),
        "tax": {"withholding_rate": tax["withholding_cdt"], "gmf_rate": tax["gmf"], "unverified": tax["unverified"]},
    }


def reference_table(db: Session, today: date) -> dict:
    """Promedios por plazo (del sistema) y, para cada plazo, lo que reportó cada entidad."""
    rows = market.latest_reference(db)
    order = list(market.TERM_LABELS)
    names = {(e.entity_type, e.entity_code): e.display_name for e in market._entities(db).values()}
    terms = []
    for r in sorted((r for r in rows if r.scope == "sistema"), key=lambda r: order.index(r.term_key)):
        ents = sorted((x for x in rows if x.scope == "entidad" and x.term_key == r.term_key), key=lambda x: -x.rate_ea)
        terms.append(
            {
                "term_key": r.term_key, "label": market.TERM_LABELS[r.term_key], "rate_ea": float(r.rate_ea), "amount_cop": int(r.amount_cop),
                "entities": [
                    {"name": names.get((x.entity_type, x.entity_code)) or x.entity_name, "rate_ea": float(x.rate_ea), "amount_cop": int(x.amount_cop)}
                    for x in ents
                ],
            }
        )
    first = rows[0] if rows else None
    return {
        "terms": terms, "as_of": first.as_of.isoformat() if first else None, "window_start": first.window_start.isoformat() if first else None,
        "source": first.source if first else None, "source_url": first.source_url if first else None,
        "status": market.source_state(db, "sfc_cdt", today)["status"],
    }
