"""Guarda lo que publican las fuentes oficiales y responde con su fecha y su estado de vigencia."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import AppParameter, CdtReferenceRate, LiquidityFund, MacroIndicator, RegulatedEntity, SourceHealth
from app.providers.base import NO_DISPONIBLE, VIGENTE, FetchResult, ProviderError, classify
from app.providers.official import ENTITY_TYPES, PROVIDERS, TERM_LABELS, term_for_days
from app.quant.fraud import normalize
from app.services.core import audit

REFERENCE_TERM = "360"
DEPOSIT_ENTITY_TYPES = (1, 2, 4, 32)

INDICATORS = {
    "inflation_12m": "Inflación anual (IPC)",
    "policy_rate": "Tasa de política monetaria (Banco de la República)",
    "dtf": "DTF",
    "trm": "TRM (pesos por dólar)",
}
PCT_INDICATORS = {"inflation_12m", "policy_rate", "dtf"}


def now() -> datetime:
    return datetime.now(timezone.utc)


# ---------- Actualización ----------
def refresh_source(db: Session, key: str, today: date) -> dict:
    """Consulta una fuente y guarda el resultado. Si falla, conserva lo anterior y registra el error."""
    provider = PROVIDERS[key]
    health = db.get(SourceHealth, key) or SourceHealth(key=key, consecutive_failures=0)
    db.add(health)
    health.last_attempt_at = now()
    db.commit()
    try:
        result = provider.fetch(today)
        stored = _STORE[key](db, result, today)
    except ProviderError as exc:
        db.rollback()
        health = db.get(SourceHealth, key)
        health.consecutive_failures += 1
        health.last_error = str(exc)[:500]
        db.commit()
        raise
    health.last_success_at = now()
    health.data_as_of = result.as_of
    health.consecutive_failures = 0
    health.last_error = None
    db.commit()
    return {"key": key, "as_of": result.as_of.isoformat(), "stored": stored}


def _insert_ignore(db: Session, model, rows: list[dict]) -> int:
    count = 0
    for i in range(0, len(rows), 500):
        res = db.execute(pg_insert(model).values(rows[i : i + 500]).on_conflict_do_nothing().returning(model.id))
        count += len(res.all())
    return count


def _store_cdt(db: Session, r: FetchResult, today: date) -> int:
    rows = [{**row, "as_of": r.as_of, "source": r.source, "source_url": r.source_url} for row in r.rows]
    n = _insert_ignore(db, CdtReferenceRate, rows)
    ref = next((x for x in rows if x["scope"] == "sistema" and x["term_key"] == REFERENCE_TERM), None)
    param = db.get(AppParameter, "cdt_reference_rate_ea")
    # Un valor que el usuario verificó a mano no se pisa.
    if ref and param and param.status in ("sin_valor", "automatico"):
        param.value = {"v": ref["rate_ea"]}
        param.source, param.source_url, param.verified_at, param.status = r.source, r.source_url, r.as_of, "automatico"
    return n


def _store_funds(db: Session, r: FetchResult, today: date) -> int:
    return _insert_ignore(db, LiquidityFund, [{**row, "as_of": r.as_of, "source": r.source, "source_url": r.source_url} for row in r.rows])


def _store_trm(db: Session, r: FetchResult, today: date) -> int:
    rows = [{"key": "trm", "as_of": x["as_of"], "value": Decimal(str(x["value"])), "source": r.source, "source_url": r.source_url, "method": "api"} for x in r.rows]
    return _insert_ignore(db, MacroIndicator, rows)


def _entities(db: Session) -> dict[tuple[int, int], RegulatedEntity]:
    return {(e.entity_type, e.entity_code): e for e in db.scalars(select(RegulatedEntity))}


def _store_sfc(db: Session, r: FetchResult, today: date) -> int:
    known, seen = _entities(db), set()
    for x in r.rows:
        k = (x["entity_type"], x["entity_code"])
        seen.add(k)
        e = known.get(k)
        if e is None:
            e = known[k] = RegulatedEntity(entity_type=k[0], entity_code=k[1], fogafin_registered=False)
            db.add(e)
        e.type_name, e.sfc_name, e.display_name, e.website = x["type_name"], x["sfc_name"], x["display_name"], x["website"]
        e.sfc_supervised, e.sfc_checked_at = True, today
    for k, e in known.items():
        if k not in seen and e.sfc_supervised:  # salió de la lista oficial
            e.sfc_supervised, e.sfc_checked_at = False, today
    return len(seen)


def _store_fogafin(db: Session, r: FetchResult, today: date) -> int:
    known, seen = _entities(db), set()
    for x in r.rows:
        k = (x["entity_type"], x["entity_code"])
        seen.add(k)
        e = known.get(k)
        if e is None:
            e = known[k] = RegulatedEntity(
                entity_type=k[0], entity_code=k[1], type_name=ENTITY_TYPES.get(k[0], "Otra"), display_name=x["fogafin_name"][:160], sfc_supervised=False
            )
            db.add(e)
        e.fogafin_name, e.fogafin_registered, e.fogafin_registered_on, e.fogafin_checked_at = x["fogafin_name"], True, x["registered_on"], today
    for k, e in known.items():
        if k not in seen:
            e.fogafin_registered, e.fogafin_checked_at = False, today
    return len(seen)


_STORE = {"sfc_cdt": _store_cdt, "fic": _store_funds, "trm": _store_trm, "sfc_entidades": _store_sfc, "fogafin": _store_fogafin}


# ---------- Consulta ----------
def sources_view(db: Session, today: date) -> list[dict]:
    rows = {h.key: h for h in db.scalars(select(SourceHealth))}
    out = []
    for key, p in PROVIDERS.items():
        h = rows.get(key)
        as_of = h.data_as_of if h else None
        out.append(
            {
                "key": key, "label": p.label, "url": p.info_url, "status": p.classify_freshness(as_of, today),
                "data_as_of": as_of, "last_success_at": h.last_success_at if h else None,
                "last_error": h.last_error if h else None, "failures": h.consecutive_failures if h else 0,
                "rate_limit": p.rate_limit_status(),
            }
        )
    out.append(
        {
            "key": "banrep", "label": "Banco de la República (tasa de política, DTF)", "url": "https://www.banrep.gov.co/es/estadisticas",
            "status": NO_DISPONIBLE, "data_as_of": None, "last_success_at": None, "failures": 0, "rate_limit": None,
            "last_error": "Su servicio automático no está disponible. Estas series se cargan por CSV en Renta fija.",
        }
    )
    return out


def source_state(db: Session, key: str, today: date) -> dict:
    h = db.get(SourceHealth, key)
    as_of = h.data_as_of if h else None
    return {"as_of": as_of, "status": PROVIDERS[key].classify_freshness(as_of, today)}


def latest_reference(db: Session) -> list[CdtReferenceRate]:
    latest = select(func.max(CdtReferenceRate.as_of)).scalar_subquery()
    return list(db.scalars(select(CdtReferenceRate).where(CdtReferenceRate.as_of == latest)))


def reference_for(db: Session, days: int, today: date, entity: tuple[int, int] | None = None) -> dict | None:
    """Promedio oficial del plazo (y de la entidad, si reportó ese plazo)."""
    term = term_for_days(days)
    if term is None:
        return None
    rows = [r for r in latest_reference(db) if r.term_key == term]
    system = next((r for r in rows if r.scope == "sistema"), None)
    if system is None:
        return None
    own = next((r for r in rows if r.scope == "entidad" and entity == (r.entity_type, r.entity_code)), None)
    return {
        "term_key": term, "term_label": TERM_LABELS[term], "rate_ea": float(system.rate_ea), "entity_rate_ea": float(own.rate_ea) if own else None,
        "as_of": system.as_of.isoformat(), "source": system.source, "source_url": system.source_url,
        "status": PROVIDERS["sfc_cdt"].classify_freshness(system.as_of, today),
    }


def latest_funds(db: Session) -> list[LiquidityFund]:
    latest = select(func.max(LiquidityFund.as_of)).scalar_subquery()
    return list(db.scalars(select(LiquidityFund).where(LiquidityFund.as_of == latest).order_by(LiquidityFund.fund_value_cop.desc())))


def latest_indicator(db: Session, key: str) -> MacroIndicator | None:
    return db.scalars(
        select(MacroIndicator).where(MacroIndicator.key == key).order_by(MacroIndicator.as_of.desc(), MacroIndicator.id.desc()).limit(1)
    ).first()


def current_trm(db: Session, today: date) -> dict | None:
    row = latest_indicator(db, "trm")
    if row is None:
        return None
    state = source_state(db, "trm", today)
    # El dato guardado lleva la fecha en que empezó a regir; la vigencia la da la última consulta exitosa.
    status = state["status"] if row.method == "api" else classify(row.as_of, today, PROVIDERS["trm"].max_age_days)
    return {"value": float(row.value), "as_of": row.as_of.isoformat(), "source": row.source, "source_url": row.source_url, "status": status}


def inflation_state(params: dict[str, AppParameter], today: date) -> dict:
    p = params.get("inflation_12m")
    value = p.value.get("v") if p and p.value else None
    stale = params.get("inflation_stale_days")
    max_age = int(stale.value["v"]) if stale and stale.value.get("v") else 45
    status = NO_DISPONIBLE if value is None else classify(p.verified_at, today, max_age)
    return {
        "value": float(value) if value is not None else None, "status": status,
        "as_of": p.verified_at.isoformat() if p and p.verified_at else None, "source": p.source if p else None, "source_url": p.source_url if p else None,
    }


# ---------- Entidades ----------
_LEGAL_WORDS = {"sa", "s", "a", "sas", "bic", "cf", "c", "f", "compania", "de", "financiamiento", "la", "el", "del", "colombia", "sociedad", "banco", "y", "o"}


def name_tokens(name: str) -> frozenset[str]:
    words = re.findall(r"[a-z0-9]+", normalize(name))
    core = frozenset(w for w in words if w not in _LEGAL_WORDS)
    return core or frozenset(words)


def same_entity(a: str | None, b: str | None) -> bool:
    """¿Dos nombres escritos distinto parecen la misma entidad? Ante la duda agrupa (más prudente para la concentración)."""
    if not a or not b:
        return False
    ta, tb = name_tokens(a), name_tokens(b)
    return bool(ta) and bool(tb) and (ta <= tb or tb <= ta)


def match_entity(db: Session, name: str, types: tuple[int, ...] = DEPOSIT_ENTITY_TYPES) -> RegulatedEntity | None:
    """Busca una entidad por nombre exacto (sin tildes ni «S.A.»). Si hay más de una posible, no adivina."""
    target = name_tokens(name)
    hits = [
        e for e in db.scalars(select(RegulatedEntity).where(RegulatedEntity.entity_type.in_(types)))
        if target in (name_tokens(e.display_name), name_tokens(e.fogafin_name or e.display_name))
    ]
    if len(hits) > 1:  # «Davivienda»: el banco, no su corporación financiera
        hits = [e for e in hits if e.entity_type != 2] or hits
    return hits[0] if len(hits) == 1 else None


def get_entity(db: Session, etype: int | None, code: int | None) -> RegulatedEntity | None:
    if etype is None or code is None:
        return None
    return db.scalars(select(RegulatedEntity).where(RegulatedEntity.entity_type == etype, RegulatedEntity.entity_code == code)).first()


def entity_view(e: RegulatedEntity | None, today: date) -> dict:
    """Estado de vigilancia y seguro. `None` = no se ha podido comprobar (distinto de «no está»)."""
    if e is None:
        return {"known": False, "supervised": None, "fogafin": None, "sfc_checked_at": None, "fogafin_checked_at": None}
    sfc = classify(e.sfc_checked_at, today, PROVIDERS["sfc_entidades"].max_age_days)
    fog = classify(e.fogafin_checked_at, today, PROVIDERS["fogafin"].max_age_days)
    return {
        "known": True, "id": str(e.id), "entity_type": e.entity_type, "entity_code": e.entity_code, "type_name": e.type_name,
        "name": e.display_name, "official_name": e.sfc_name or e.fogafin_name, "fogafin_name": e.fogafin_name, "website": e.website,
        "supervised": e.sfc_supervised if sfc == VIGENTE else None, "sfc_checked_at": e.sfc_checked_at.isoformat() if e.sfc_checked_at else None,
        "fogafin": e.fogafin_registered if fog == VIGENTE else None,
        "fogafin_checked_at": e.fogafin_checked_at.isoformat() if e.fogafin_checked_at else None,
        "fogafin_since": e.fogafin_registered_on.isoformat() if e.fogafin_registered_on else None,
    }


# ---------- Indicadores a mano o por CSV ----------
def record_indicator(db: Session, user_id, key: str, as_of: date, value: Decimal, source: str, source_url: str | None, method: str) -> None:
    _insert_ignore(db, MacroIndicator, [{"key": key, "as_of": as_of, "value": value, "source": source, "source_url": source_url, "method": method}])
    if key == "inflation_12m":
        p = db.get(AppParameter, key)
        # Se conserva el dato más reciente aunque se importe historia antigua.
        if p and (p.verified_at is None or p.value.get("v") is None or as_of >= p.verified_at):
            p.value = {"v": float(value)}
            p.source, p.source_url, p.verified_at, p.status = source, source_url, as_of, "verificado"
    audit(db, user_id, "registrar", "macro_indicators", key, {"fecha": as_of, "metodo": method})


def refreshable(db: Session, key: str) -> bool:
    """¿Ya toca volver a consultar esta fuente?"""
    h = db.get(SourceHealth, key)
    return h is None or h.last_success_at is None or now() - h.last_success_at > timedelta(days=PROVIDERS[key].every_days) - timedelta(hours=6)


