"""«Explícamelo simple»: el motor pone los datos, la IA solo los redacta y un validador revisa cada cifra.

Sin clave, sin permiso, sin presupuesto o con una respuesta que no pasa el validador, se usa una plantilla fija.
A la IA no se le envía correo, nombre, ni los nombres que la persona puso a sus objetivos y deudas.
"""
from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app import ai
from app.ai.base import LLMError, LLMProvider
from app.ai.validator import problems
from app.core.config import Settings
from app.education.content import format_cop, format_pct, load, render
from app.models import AiExplanation, DecisionGuide, InvestorProfile
from app.services import etf_service as etf
from app.services import guide_service as guides
from app.services import usage_service as usage
from app.services.core import all_parameters, param_value
from app.services.diagnostic_service import latest_diagnostic

log = logging.getLogger("app.ai")


class ExplainError(Exception):
    pass


class Explanation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resumen: str = Field(min_length=20, max_length=700)
    puntos: list[str] = Field(min_length=2, max_length=4)
    ojo: str = Field(min_length=10, max_length=400)


SCHEMA = {
    "type": "object", "required": ["resumen", "puntos", "ojo"],
    "properties": {"resumen": {"type": "string"}, "puntos": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 4}, "ojo": {"type": "string"}},
}


# ---------- Datos que entrega el motor ----------
def _diagnostic_facts(db: Session, profile: InvestorProfile) -> tuple[list[str], dict]:
    d = latest_diagnostic(db, profile.user_id)
    if d is None:
        raise ExplainError("Primero completa tu diagnóstico")
    r, light = d.result, d.traffic_light
    cash, fund = r["cash_flow"], r["emergency_fund"]
    light_text = render("traffic_light", light)
    facts = [
        f"Semáforo: {light}. {light_text}",
        f"Ingresos al mes: {format_cop(cash['income'])}", f"Gastos esenciales al mes: {format_cop(cash['essential_expenses'])}",
        f"Cuotas de deudas al mes: {format_cop(cash['debt_payments'])}",
        f"Lo que sobra cada mes: {format_cop(cash['monthly_surplus'])}" if cash["monthly_surplus"] >= 0 else f"Lo que falta cada mes para cubrir los gastos: {format_cop(-cash['monthly_surplus'])}",
        f"Fondo de emergencia: tiene {format_cop(fund['current'])} y la meta es {format_cop(fund['target'])}; le faltan {format_cop(fund['gap'])}",
        f"Dinero disponible para invertir hoy: {format_cop(r['investable_capital'])}",
    ]
    facts += [render("reasons", x["code"], x.get("params")) for x in r["reasons"]]
    return facts, {"semaforo_texto": light_text}


def _asset_facts(db: Session, profile: InvestorProfile, symbol: str, today: date) -> tuple[list[str], dict]:
    asset = etf.by_symbol(db, symbol)
    v = etf.detail(db, profile, asset, None, today) if asset else None
    if v is None or not v["metrics"]:
        raise ExplainError("Todavía no hay datos de este activo")
    m = v["metrics"]
    pes, base, opt = v["scenarios"]
    facts = [
        f"Activo: {v['name']} ({v['symbol']}). Tipo: {'ETF amplio' if v['broad'] else 'ETF concentrado' if v['class'] == 'etf' else 'acción de una sola empresa'}. Contiene: {v['category_label']}",
        f"Ejemplo con {format_cop(v['amount'])} durante 5 años, según lo que ya pasó, después de impuestos estimados y antes de comisiones de la plataforma",
        f"Caso malo: habría quedado en {format_cop(pes['final_amount'])}", f"Caso normal: habría quedado en {format_cop(base['final_amount'])}",
        f"Caso bueno: habría quedado en {format_cop(opt['final_amount'])}",
        f"Períodos de 5 años que terminaron en pérdida: {format_pct(m['losing_share'])}",
        f"Mayor caída en pesos: {format_pct(abs(m['max_drawdown']))}; con ese monto serían {format_cop(abs(v['worst_amount']))} menos",
        f"Años de historia analizados: {round(m['years'])}",
    ]
    if v["expense_ratio"] is not None:
        facts.append(f"Costo anual del ETF, ya descontado del precio: {format_pct(v['expense_ratio'], 2)}")
    if v["crisis"]:
        facts.append(f"Aviso: {v['crisis']['text']}")
    facts += [f"Aviso: {x['text']}" for x in v["excluded"]]
    return facts, {}


def _guide_facts(db: Session, profile: InvestorProfile, ref: str, today: date) -> tuple[list[str], dict]:
    try:
        g = db.get(DecisionGuide, uuid.UUID(ref))
    except ValueError:
        g = None
    if g is None or g.user_id != profile.user_id or g.current_step < 4:
        raise ExplainError("La guía todavía no llega a los números")
    n = guides.numbers(guides.Context(db, profile, g, guides.utcnow(), today))
    kind = {"cdt": "CDT", "fondo_liquidez": "fondo de liquidez", "etf": "ETF en dólares", "cripto": "criptomoneda, especulativa"}[g.product_type]
    facts = [f"Producto: {kind}", f"Monto: {format_cop(n['amount'])}"]
    for s in n["scenarios"]:
        real = "" if s["real_gain"] is None else f" y ganancia real de {format_cop(s['real_gain'])} después de la inflación"
        facts.append(f"Caso {s['key']}: al final tendría {format_cop(s['final_amount'])}, con ganancia de {format_cop(s['net_gain'])}{real}")
    return facts + [f"Lo peor: {n['worst']}", f"Sobre sacar el dinero antes: {n['lockup']}"], {}


def facts_for(db: Session, profile: InvestorProfile, kind: str, ref: str | None, today: date) -> tuple[list[str], dict]:
    if kind == "diagnostico":
        return _diagnostic_facts(db, profile)
    return _asset_facts(db, profile, ref or "", today) if kind == "activo" else _guide_facts(db, profile, ref or "", today)


# ---------- Redacción ----------
def template(kind: str, words: dict) -> Explanation:
    t = load("explain")["templates"][kind]
    return Explanation(resumen=t["resumen"].format(**words), puntos=t["puntos"], ojo=t["ojo"])


def _cost(params: dict, tokens_in: int, tokens_out: int) -> Decimal:
    price_in, price_out = (Decimal(str(param_value(params, k, 0))) for k in ("ai_price_input_usd", "ai_price_output_usd"))
    return (price_in * tokens_in + price_out * tokens_out) / Decimal(1_000_000)


def _ask(db: Session, llm: LLMProvider, params: dict, kind: str, system: str, prompt: str) -> str:
    # Peor caso: un token por cada dos caracteres enviados y la respuesta más larga permitida.
    worst = _cost(params, (len(system) + len(prompt)) // 2 + 200, llm.max_output_tokens)
    row = usage.reserve_ai(db, params, f"explicar {kind}", worst)
    try:
        r = llm.generate(system, prompt, SCHEMA)
    except LLMError as exc:  # pudo cobrarse: se deja contado el costo máximo
        usage.settle(db, row, "error", str(exc))
        raise
    usage.settle(db, row, "ok", tokens_in=r.tokens_in, tokens_out=r.tokens_out, cost_usd=_cost(params, r.tokens_in, r.tokens_out))
    return r.text


def _review(text: str, facts: str) -> tuple[Explanation | None, list[str]]:
    try:
        e = Explanation.model_validate_json(text)
    except ValidationError:
        return None, ["el formato no es el pedido"]
    bad = problems("\n".join([e.resumen, *e.puntos, e.ojo]), facts)
    return (None if bad else e), bad


def ai_state(settings: Settings, params: dict, profile: InvestorProfile) -> str:
    """lista | sin_clave | sin_permiso | sin_precio"""
    if not settings.gemini_api_key:
        return "sin_clave"
    if not (param_value(params, "ai_price_input_usd") and param_value(params, "ai_price_output_usd")):
        return "sin_precio"  # sin precio verificado no se puede cuidar el tope de gasto
    return "lista" if profile.ai_enabled_at else "sin_permiso"


def explain(db: Session, settings: Settings, profile: InvestorProfile, kind: str, ref: str | None, today: date) -> dict:
    facts, words = facts_for(db, profile, kind, ref, today)
    c, params = load("explain"), all_parameters(db)
    fallback = {"by": "plantilla", "content": template(kind, words).model_dump(), "facts": facts, "note": None}
    if ai_state(settings, params, profile) != "lista":
        return fallback
    llm = ai.provider(settings)
    data = "\n".join(f"- {f}" for f in facts)
    key = hashlib.sha256(json.dumps([c["version"], llm.model, kind, data], ensure_ascii=False).encode()).hexdigest()
    saved = db.scalars(select(AiExplanation).where(AiExplanation.user_id == profile.user_id, AiExplanation.cache_key == key)).first()
    if saved:
        return fallback | {"by": "ia", "content": saved.content}
    prompt = c["prompt"].format(tema=c["templates"][kind]["tema"], datos=data)
    extra = ""
    for attempt in range(2):
        try:
            text = _ask(db, llm, params, kind, c["system"], prompt + extra)
        except usage.BudgetExhausted as exc:
            return fallback | {"note": f"{exc}. Usamos una explicación fija."}
        except LLMError as exc:
            log.warning("IA: %s", exc)
            return fallback | {"note": "La IA no respondió. Usamos una explicación fija."}
        e, bad = _review(text, data)
        if e:
            db.execute(
                pg_insert(AiExplanation).values(user_id=profile.user_id, cache_key=key, kind=kind, content=e.model_dump(), model=llm.model)
                .on_conflict_do_nothing(constraint="uq_ai_explanation")
            )
            db.commit()
            return fallback | {"by": "ia", "content": e.model_dump()}
        log.warning("IA: respuesta rechazada (intento %s): %s", attempt + 1, "; ".join(bad)[:300])
        extra = "\nTu respuesta anterior se rechazó por: " + "; ".join(bad)[:500] + ". Corrígela usando solo los datos de la lista."
    return fallback | {"note": "La IA escribió algo que no pudimos comprobar y lo descartamos. Usamos una explicación fija."}
