"""Renta fija: referencias oficiales, ofertas registradas, entidades, fondos, indicadores y fuentes."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_profile, not_found, user_today
from app.core.db import get_db
from app.education.content import fill, load
from app.models import CdtOffer, InvestorProfile, RegulatedEntity
from app.providers.base import ProviderError
from app.providers.official import PROVIDERS
from app.quant.fixed_income import nominal_to_ea
from app.quant.fraud import SFC_LOOKUP_URL, fraud_level, fraud_signals
from app.schemas import CsvIn, FraudCheckIn, IndicatorIn, OfferIn, OfferOut
from app.services import csv_import
from app.services import market_service as market
from app.services.guide_service import BROKER_TYPES
from app.services.core import all_parameters, audit, param_value
from app.services.offers_service import comparison, reference_table

router = APIRouter()


@router.get("/fixed-income/reference", tags=["renta fija"])
def reference(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    return reference_table(db, user_today(profile))


# ---------- Ofertas registradas ----------
@router.get("/fixed-income/offers", tags=["renta fija"])
def list_offers(
    amount: Decimal = Query(default=Decimal("1000000"), gt=0, le=Decimal("1e13")),
    gmf: bool = False,
    profile: InvestorProfile = Depends(current_profile),
    db: Session = Depends(get_db),
):
    return comparison(db, profile.user_id, amount, gmf, user_today(profile))


@router.post("/fixed-income/offers", response_model=OfferOut, status_code=201, tags=["renta fija"])
def register_offer(body: OfferIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    if body.observed_at > user_today(profile):
        raise HTTPException(status_code=400, detail={"code": "invalid_date", "message": "La fecha está en el futuro"})
    entity = db.get(RegulatedEntity, body.entity_id) if body.entity_id else market.match_entity(db, body.entity_name)
    if body.entity_id and entity is None:
        raise not_found("Entidad")
    rate = float(body.rate)
    if body.rate_type == "nominal":
        rate = nominal_to_ea(rate, body.periods_per_year)
    row = CdtOffer(
        user_id=profile.user_id, entity_name=entity.display_name if entity else body.entity_name,
        entity_type=entity.entity_type if entity else None, entity_code=entity.entity_code if entity else None,
        term_days=body.term_days, rate_ea=Decimal(str(round(rate, 6))), min_amount=body.min_amount, payment=body.payment,
        observed_at=body.observed_at, source=body.source, source_url=body.source_url, notes=body.notes, method="manual",
    )
    db.add(row)
    db.flush()
    audit(db, profile.user_id, "registrar", "cdt_offers_manual", str(row.id), {"metodo": "manual"})
    db.commit()
    db.refresh(row)
    return row


@router.delete("/fixed-income/offers/{offer_id}", status_code=204, tags=["renta fija"])
def archive_offer(offer_id: uuid.UUID, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    """No se borra: se archiva, para conservar la historia de tasas consultadas."""
    row = db.get(CdtOffer, offer_id)
    if row is None or row.user_id != profile.user_id or row.archived_at:
        raise not_found("Oferta")
    row.archived_at = datetime.now(timezone.utc)
    audit(db, profile.user_id, "archivar", "cdt_offers_manual", str(offer_id), {})
    db.commit()
    return Response(status_code=204)


# ---------- CSV e indicadores ----------
@router.post("/fixed-income/csv", tags=["renta fija"])
def import_csv(body: CsvIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    """Con `dry_run` solo revisa. Para guardar no puede quedar ninguna fila con error."""
    try:
        rows, errors = csv_import.parse(body.kind, body.text, user_today(profile))
    except csv_import.CsvError as exc:
        raise HTTPException(status_code=400, detail={"code": "invalid_csv", "message": str(exc)}) from exc
    saved = 0
    if not body.dry_run:
        if errors:
            raise HTTPException(status_code=400, detail={"code": "csv_with_errors", "message": f"Corrige las {len(errors)} filas con error antes de guardar"})
        for r in rows:
            if body.kind == "ofertas_cdt":
                e = market.match_entity(db, r["entity_name"])
                if e:
                    r |= {"entity_name": e.display_name, "entity_type": e.entity_type, "entity_code": e.entity_code}
                db.add(CdtOffer(user_id=profile.user_id, method="csv", **r))
            else:
                market.record_indicator(db, profile.user_id, method="csv", **r)
        saved = len(rows)
        audit(db, profile.user_id, "importar", body.kind, None, {"filas": saved})
        db.commit()
    return {"rows": [{**r, "source_url": r.get("source_url")} for r in rows[:50]], "valid": len(rows), "errors": errors, "saved": saved}


@router.get("/fixed-income/csv-columns", tags=["renta fija"])
def csv_columns():
    return {"ofertas_cdt": csv_import.OFFER_COLUMNS, "indicadores": csv_import.INDICATOR_COLUMNS}


@router.get("/indicators", tags=["renta fija"])
def indicators(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    today = user_today(profile)
    out = [{"key": "inflation_12m", "label": market.INDICATORS["inflation_12m"], **market.inflation_state(all_parameters(db), today)}]
    out.append({"key": "trm", "label": market.INDICATORS["trm"], **(market.current_trm(db, today) or {"value": None, "status": "no_disponible"})})
    for key in ("policy_rate", "dtf"):
        row = market.latest_indicator(db, key)
        out.append(
            {
                "key": key, "label": market.INDICATORS[key], "value": float(row.value) if row else None, "as_of": row.as_of.isoformat() if row else None,
                "source": row.source if row else None, "source_url": row.source_url if row else None,
                # Se cargan a mano: solo se informa su fecha.
                "status": "manual" if row else "no_disponible",
            }
        )
    return out


@router.post("/indicators", status_code=201, tags=["renta fija"])
def register_indicator(body: IndicatorIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    if body.as_of > user_today(profile):
        raise HTTPException(status_code=400, detail={"code": "invalid_date", "message": "La fecha está en el futuro"})
    market.record_indicator(db, profile.user_id, body.key, body.as_of, body.value, body.source, body.source_url, "manual")
    db.commit()
    return {"ok": True}


# ---------- Entidades y señales de fraude ----------
@router.get("/entities", tags=["entidades"])
def entities(
    q: str = Query(default="", max_length=100),
    kind: str = Query(default="cdt", pattern="^(cdt|etf|todas)$"),
    profile: InvestorProfile = Depends(current_profile),
    db: Session = Depends(get_db),
):
    stmt = select(RegulatedEntity).order_by(RegulatedEntity.entity_type, RegulatedEntity.display_name)
    if kind == "cdt":
        stmt = stmt.where(RegulatedEntity.entity_type.in_(market.DEPOSIT_ENTITY_TYPES))
    elif kind == "etf":
        stmt = stmt.where(RegulatedEntity.entity_type.in_(BROKER_TYPES))
    needle, today = market.normalize(q), user_today(profile)
    return [
        market.entity_view(e, today) for e in db.scalars(stmt)
        if needle in market.normalize(f"{e.display_name} {e.sfc_name or ''} {e.fogafin_name or ''}")
    ]


@router.post("/fraud-check", tags=["entidades"])
def fraud_check(body: FraudCheckIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    """Revisa una propuesta que alguien le hizo al usuario. No guarda el texto."""
    today = user_today(profile)
    entity = market.entity_view(market.match_entity(db, body.entity_name, tuple(market.ENTITY_TYPES)), today)
    list_ok = market.source_state(db, "sfc_entidades", today)["status"] == market.VIGENTE
    # Si la lista está al día y el nombre no aparece, se informa como no encontrada.
    supervised = entity["supervised"] if entity["known"] else (False if list_ok else None)
    ref = market.reference_for(db, body.term_days or 360, today)
    signals = fraud_signals(
        supervised=supervised, rate_ea=float(body.rate_ea) if body.rate_ea else None, reference_ea=ref["rate_ea"] if ref else None,
        margin=float(param_value(all_parameters(db), "suspicious_rate_margin", 0.05)), text=body.text,
    )
    texts = load("guides")["fraud"]
    return {
        "level": fraud_level(signals), "entity": entity, "lookup_url": SFC_LOOKUP_URL,
        "signals": [{"code": s["code"], "text": fill(texts[s["code"]], s["params"])} for s in signals],
    }


# ---------- Fondos ----------
@router.get("/funds", tags=["fondos"])
def funds(
    q: str = Query(default="", max_length=100),
    only_money_market: bool = True,
    profile: InvestorProfile = Depends(current_profile),
    db: Session = Depends(get_db),
):
    today, needle = user_today(profile), market.normalize(q)
    rows = [
        f for f in market.latest_funds(db)
        if (not only_money_market or f.subtype == "FIC DE MERCADO MONETARIO") and needle in market.normalize(f"{f.name} {f.entity_name}")
    ]
    return {
        "as_of": rows[0].as_of if rows else None, "status": market.source_state(db, "fic", today)["status"],
        "source": rows[0].source if rows else None, "source_url": rows[0].source_url if rows else None, "total": len(rows),
        "funds": [
            {
                "id": f.id, "name": f.name, "entity_name": f.entity_name, "subtype": f.subtype, "participation": f.participation,
                "fund_value_cop": int(f.fund_value_cop or 0), "investors": f.investors,
                "return_monthly": float(f.return_monthly) if f.return_monthly is not None else None,
                "return_semester": float(f.return_semester) if f.return_semester is not None else None,
                "return_annual": float(f.return_annual) if f.return_annual is not None else None,
            }
            for f in rows[:60]
        ],
    }


# ---------- Fuentes ----------
@router.get("/sources", tags=["sistema"])
def sources(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    return market.sources_view(db, user_today(profile))


@router.post("/sources/{key}/refresh", tags=["sistema"])
def refresh_source(key: str, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    if key not in PROVIDERS:
        raise not_found("Fuente")
    try:
        return market.refresh_source(db, key, user_today(profile))
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail={"code": "source_down", "message": f"{exc}. Conservamos los últimos datos."}) from exc
