"""Fase 3 de punta a punta: precios con cupo, puntuación, guía de ETF, lecciones, IA y copias. La red se reemplaza por datos inventados."""
import base64
import json
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from app import ai
from app.ai.base import LLMError, LLMProvider, LLMResult
from app.core.config import get_settings
from app.education.content import load
from app.providers import alphavantage, edgar
from app.quant.etf import Week
from app.services import backup_service, etf_service
from tests.test_api_flow import _diag
from tests.test_fase2_flow import API, _ready_user, _sql, _step, _tick, bogota_today, fuentes  # noqa: F401

ANSWERS = {"caida": "b", "dolar": "a", "seguro": "c"}


def session_day() -> date:
    return etf_service.last_session(datetime.now(timezone.utc).date())


class Market:
    """Fuente de precios simulada: 25 años de semanas con una caída fuerte en 2008. `born` recorta la historia de un símbolo."""

    def __init__(self):
        self.calls: list[tuple[str, str]] = []
        self.price = 200.0
        self.splits: list[tuple[date, float]] = []
        self.born: dict[str, date] = {}

    def weekly(self, symbol, today, client=None):
        self.calls.append(("weekly", symbol))
        end, n = session_day(), 1300
        out = []
        for i in range(n):
            day = end - timedelta(weeks=n - 1 - i)
            if day < self.born.get(symbol, day):
                continue
            v = self.price * 1.09 ** (-(n - 1 - i) / 52) * (0.7 if date(2008, 9, 1) <= day < date(2009, 4, 1) else 1)
            out.append(Week(day, v, v, 20_000_000, 0.004 * v if i % 13 == 0 else 0.0))
        return out

    def quote(self, symbol, today, client=None):
        self.calls.append(("quote", symbol))
        return alphavantage.Bar(session_day(), self.price, 4_000_000)

    def find_splits(self, symbol, since, until, client=None):
        self.calls.append(("splits", symbol))
        return self.splits


@pytest.fixture()
def mercado(monkeypatch, fuentes):  # noqa: F811
    m = Market()
    monkeypatch.setattr(get_settings(), "alpha_vantage_api_key", "falsa")
    monkeypatch.setattr(alphavantage, "weekly", m.weekly)
    monkeypatch.setattr(alphavantage, "quote", m.quote)
    monkeypatch.setattr(alphavantage, "splits", m.find_splits)
    monkeypatch.setattr(etf_service, "trm_history", lambda: [(date(1991, 12, 2), 3000.0), (date(2016, 1, 1), 3405.82)])
    monkeypatch.setattr("app.services.usage_service.MARKET_PER_MINUTE", 100)
    return m


def _asset_id(database, symbol="VT"):
    return str(_sql(database, "SELECT id FROM assets WHERE symbol = %s", (symbol,))[0][0])


def _lessons(client):
    for x in load("lessons")["lessons"]:
        r = client.post(f"{API}/lessons/{x['key']}/answers", json={"answers": {q["key"]: q["correct"] for q in x["quiz"]}})
        assert r.json()["completed"] is True


def _goal(client, years=8):
    r = client.post(f"{API}/goals", json={"name": "Retiro", "target_amount": "90000000", "target_date": str(bogota_today() + timedelta(days=365 * years))})
    return r.json()["id"]


def _green(client):
    """Semáforo verde: base completa y un objetivo de largo plazo registrado antes del diagnóstico."""
    goal = _goal(client)
    _ready_user(client)
    assert client.get(f"{API}/diagnostics/latest").json()["result"]["traffic_light"] == "verde"
    return goal


def _broker_id(client):
    rows = client.get(f"{API}/entities", params={"kind": "etf"}).json()
    assert rows and all(e["supervised"] for e in rows)
    return rows[0]["id"]


COSTS = {"commission": 0.005, "fx_spread": 0.01, "custody_year": 0.0}


def _guide(client, database, amount="1500000", **over):
    body = {"product_type": "etf", "amount": amount, "asset_id": _asset_id(database), "entity_id": _broker_id(client), "costs": COSTS} | over
    return client.post(f"{API}/guides", json=body)


# ---------- Datos y cupo ----------
def test_sin_clave_queda_en_espera(client, fuentes):  # noqa: F811
    _tick(client)
    o = client.get(f"{API}/opportunities").json()
    assert o["market_ready"] is False
    etfs = next(c for c in o["classes"] if c["key"] == "etf")["items"]
    assert len(etfs) == 8 and all(e["score"] is None and e["price"] is None and e["excluded"][0]["code"] == "sin_datos" for e in etfs)
    assert client.get(f"{API}/assets/VT").status_code == 200
    u = client.get(f"{API}/usage").json()
    assert u["market"]["configured"] is False and u["ai"]["state"] == "sin_clave" and u["market"]["daily_cap"] == 22


def test_una_consulta_por_activo_y_no_repite(client, mercado, database):
    assert _tick(client)["failed"] == 0
    # La historia semanal ya trae el último cierre: no se gasta otra consulta en pedirlo.
    assert sorted(mercado.calls) == sorted(("weekly", s) for s in ("VT", "VTI", "VOO", "IVV", "VXUS", "BND", "EEM", "QQQ"))
    _tick(client)
    assert len(mercado.calls) == 8
    assert client.get(f"{API}/usage").json()["market"]["used_today"] == 8
    assert _sql(database, "SELECT count(*) FROM price_history")[0][0] == 8


def test_el_tope_diario_se_respeta(client, mercado, database):
    _sql(database, "UPDATE app_parameters SET value = '{\"v\": 3}' WHERE key = 'market_daily_credits'")
    _tick(client)
    assert len(mercado.calls) == 3
    waiting = _sql(database, "SELECT status, attempts, run_after > now() + interval '1 minute' FROM job_queue WHERE kind = 'evaluacion' AND status = 'pendiente'")
    assert waiting and all(row == ("pendiente", 0, True) for row in waiting)  # se aplazan sin gastar intentos


def test_division_de_acciones_ajusta_unidades(client, mercado, database):
    _tick(client)
    uid, aid = uuid.UUID(int=1), _asset_id(database)
    client.get(f"{API}/me")
    _sql(database, "INSERT INTO portfolio_positions (user_id, product_type, name, currency, amount_invested, start_date, status, asset_id, units) VALUES (%s,'etf','ETF VT','COP',6800000,current_date,'activa',%s,10)", (uid, aid))
    _sql(database, "UPDATE price_history SET as_of = as_of - 7")
    from app.core.db import _session_factory
    from app.models import Asset
    from app.providers.base import ProviderError

    today = datetime.now(timezone.utc).date()
    mercado.price = 50.0
    with _session_factory()() as db:
        asset = db.get(Asset, uuid.UUID(aid))
        with pytest.raises(ProviderError, match="cambió demasiado"):  # sin división confirmada no se cree el precio
            etf_service.refresh_prices(db, asset, today)
        db.rollback()
        mercado.splits = [(session_day(), 4.0)]
        etf_service.refresh_prices(db, asset, today)
    units, value = _sql(database, "SELECT units, current_value FROM portfolio_positions")[0]
    assert float(units) == 40 and float(value) == pytest.approx(40 * 50 * 3405.82, abs=1)
    assert _sql(database, "SELECT max(series) FROM price_history WHERE asset_id = %s", (aid,))[0][0] == 2


# ---------- Oportunidades ----------
def test_puntua_solo_lo_que_encaja(client, mercado):
    _tick(client)
    o = client.get(f"{API}/opportunities").json()
    etfs = next(c for c in o["classes"] if c["key"] == "etf")["items"]
    assert all(e["score"] is None and e["excluded"][0]["code"] == "sin_diagnostico" and e["metrics"] for e in etfs)
    _green(client)
    o = client.get(f"{API}/opportunities").json()
    etfs = next(c for c in o["classes"] if c["key"] == "etf")["items"]
    assert all(e["score"] and 0 <= e["score"]["total"] <= 100 for e in etfs), etfs[0]["excluded"]
    assert [e["score"]["total"] for e in etfs] == sorted((e["score"]["total"] for e in etfs), reverse=True)
    qqq = next(e for e in etfs if e["symbol"] == "QQQ")
    assert qqq["has_guide"] is False and qqq["expense_ratio"] is None and next(c for c in qqq["score"]["criteria"] if c["key"] == "costos")["points"] is None
    d = client.get(f"{API}/assets/VT", params={"amount": 1000000}).json()
    assert [s["key"] for s in d["scenarios"]] == ["pesimista", "base", "optimista"]
    finals = [s["final_amount"] for s in d["scenarios"]]
    assert finals == sorted(finals) and d["worst_amount"] < 0 and len(d["chart"]) > 200
    assert d["expense"]["ratio"] == 0.0006 and d["expense"]["url"].startswith("https://investor.vanguard.com")
    assert not re.search(r"\{\w+\}", json.dumps([o, d]))


def test_etf_joven_no_parece_mas_seguro(client, mercado, database):
    """VOO e IVV siguen lo mismo: que uno haya nacido después de 2008 no puede darle ventaja ni dejar invertir más."""
    mercado.born = {"VOO": date(2010, 9, 17), "VXUS": date(2011, 1, 28)}
    _tick(client)
    goal = _green(client)
    etfs = {e["symbol"]: e for e in next(c for c in client.get(f"{API}/opportunities").json()["classes"] if c["key"] == "etf")["items"]}
    voo, ivv = etfs["VOO"], etfs["IVV"]
    assert voo["metrics"]["max_drawdown"] > -0.05 and ivv["metrics"]["max_drawdown"] < -0.25  # cada historia completa se sigue mostrando
    points = lambda e: {c["key"]: c["points"] for c in e["score"]["criteria"]}  # noqa: E731
    assert points(voo) == points(ivv) and voo["score"]["total"] == ivv["score"]["total"]
    assert voo["risk"] == ivv["risk"] == "alto" and voo["score"]["confidence"] == "media" and ivv["score"]["confidence"] == "alta"
    assert ivv["crisis"] is None and voo["crisis"]["symbol"] in ("IVV", "VTI") and "2010" in voo["crisis"]["text"] and "mismo grupo" in voo["crisis"]["text"]
    assert "otro ETF amplio" in etfs["VXUS"]["crisis"]["text"] and "desde 2011" in voo["score"]["compared_text"]
    _lessons(client)
    room = {}
    for s in ("VOO", "IVV"):
        g = _guide(client, database, asset_id=_asset_id(database, s), goal_id=goal).json()
        for n in (1, 2, 3):
            g = _step(client, g["id"], n)
        room[s] = g["steps"][3]["content"]["max_amount"]
        warned = "crisis de 2008" in " ".join(g["steps"][1]["content"]["reasons"]) and "crisis de 2008" in g["steps"][3]["content"]["worst"]
        assert warned is (s == "VOO") and not re.search(r"\{\w+\}", json.dumps(g))
    assert room["VOO"] == room["IVV"]


def test_sin_etf_antiguos_no_se_puntua_ni_se_guia(client, mercado, database):
    mercado.born = {s: date(2010, 9, 17) for s in ("VT", "VTI", "VOO", "IVV", "VXUS", "BND", "EEM", "QQQ")}
    _tick(client)
    _green(client)
    etfs = next(c for c in client.get(f"{API}/opportunities").json()["classes"] if c["key"] == "etf")["items"]
    assert all(e["score"] is None and e["excluded"][0]["code"] == "sin_comparacion" and e["risk"] == "alto" for e in etfs)
    assert "puede caer más" in etfs[0]["crisis"]["text"]
    assert _guide(client, database).status_code == 503


def test_semaforo_rojo_deja_explorar_pero_no_puntua(client, mercado, database):
    _tick(client)
    _ready_user(client)
    client.post(f"{API}/diagnostics", json=_diag(income_monthly_net="1000000", available_savings="0"))
    etfs = next(c for c in client.get(f"{API}/opportunities").json()["classes"] if c["key"] == "etf")["items"]
    assert all(e["score"] is None and e["excluded"][0]["code"] == "semaforo" and e["metrics"] for e in etfs)
    assert client.get(f"{API}/assets/VT").json()["scenarios"]
    gid = _guide(client, database, goal_id=_goal(client)).json()["id"]
    for n in (1, 2):
        _step(client, gid, n)
    assert "semáforo en verde" in _step(client, gid, 3, expect=409)["detail"]["message"]


def test_seguir_una_accion(client, mercado, monkeypatch):
    client.get(f"{API}/me")
    r = client.post(f"{API}/assets", json={"symbol": "KO"})
    assert r.status_code == 503 and "SEC_EDGAR_USER_AGENT" in r.json()["detail"]["message"]
    monkeypatch.setattr(get_settings(), "sec_edgar_user_agent", "Prueba contacto@ejemplo.com")
    monkeypatch.setattr(edgar, "find_company", lambda s: edgar.Company("COCA COLA CO", "0000021344") if s == "KO" else None)
    facts = {"revenue": 100.0, "net_margin": 0.2, "free_cash_flow": 15.0, "revenue_growth_3y": 0.05, "debt_to_equity": 1.0, "eps_diluted": 8.0, "net_income": 20.0}
    monkeypatch.setattr(edgar, "fundamentals", lambda cik: edgar.Fundamentals(date(2025, 12, 31), date(2026, 2, 20), facts))
    assert client.post(f"{API}/assets", json={"symbol": "NOEXISTE"}).status_code == 400
    assert client.post(f"{API}/assets", json={"symbol": "ko"}).status_code == 201
    _tick(client)
    d = client.get(f"{API}/assets/KO").json()
    assert d["class"] == "accion" and d["has_guide"] is False and d["fundamentals"]["price_to_earnings"] == pytest.approx(25)
    assert client.delete(f"{API}/assets/KO").status_code == 204 and client.get(f"{API}/assets/KO").status_code == 404
    assert client.delete(f"{API}/assets/VT").status_code == 404  # los del sistema no se quitan


# ---------- Guía ----------
def test_guia_etf_completa(client, mercado, database):
    _tick(client)
    goal = _green(client)
    r = _guide(client, database, goal_id=goal, costs=None)
    assert r.status_code == 201, r.text
    gid = r.json()["id"]
    _step(client, gid, 1)
    _step(client, gid, 2)
    assert "completa en aprender" in _step(client, gid, 3, expect=409)["detail"]["message"].lower()
    _lessons(client)
    g = _step(client, gid, 3)
    why = " ".join(g["steps"][1]["content"]["reasons"])
    assert "lo normal fue ganar" in why and "costo anual propio es de 0,06 %" in why
    assert g["steps"][3]["content"]["costs_missing"] is True
    _step(client, gid, 4, expect=409)  # sin costos los números no están completos
    r = client.post(f"{API}/guides/{gid}/refresh", json={"costs": COSTS})
    assert r.status_code == 200, r.text
    n = r.json()["steps"][3]["content"]
    assert n["costs_missing"] is False and all(s["costs"] > 0 for s in n["scenarios"])
    finals = [s["final_amount"] for s in n["scenarios"]]
    assert finals == sorted(finals) and n["worst_amount"] < 0 and set(n["unverified_taxes"]) == {"us_dividend_withholding", "capital_gains_tax_rate"}
    _step(client, gid, 4)
    g = _step(client, gid, 5)
    _step(client, gid, 6, [c["key"] for c in g["steps"][5]["content"]["confirmations"]])
    for q, a in ANSWERS.items():
        assert client.post(f"{API}/guides/{gid}/quiz", json={"question": q, "option": a}).json()["correct"] is True
    g = _step(client, gid, 7)
    _sql(database, "UPDATE decision_guides SET reflection_until = now() - interval '1 minute'")
    g = _step(client, gid, 8)
    assert not re.search(r"\{\w+\}", json.dumps(g))
    _step(client, gid, 9, [str(i) for i in range(len(g["steps"][8]["content"]["items"]))])

    body = {"amount": "1500000", "start_date": str(bogota_today())}
    assert client.post(f"{API}/guides/{gid}/register", json=body).status_code == 400  # faltan las unidades
    r = client.post(f"{API}/guides/{gid}/register", json=body | {"units": "22"})
    assert r.status_code == 400 and "Revisa los datos" in r.json()["detail"]["message"]
    r = client.post(f"{API}/guides/{gid}/register", json=body | {"units": "2.17"})
    assert r.status_code == 201, r.text
    p = client.get(f"{API}/portfolio/positions").json()[0]
    assert float(p["units"]) == 2.17 and float(p["current_value"]) == pytest.approx(2.17 * 200 * 3405.82, abs=1)
    s = client.get(f"{API}/portfolio/summary").json()
    assert s["usd_share"] == pytest.approx(1)  # se compró con pesos, pero depende del dólar


@pytest.mark.parametrize("over,words", [
    ({"goal_id": None}, "objetivo"), ({"amount": "12000000"}, "límite"), ({"years": 2}, "años"),
])
def test_guia_etf_respeta_limites(client, mercado, database, over, words):
    _tick(client)
    goal = _green(client)
    _lessons(client)
    goal = None if "goal_id" in over else _goal(client, over["years"]) if "years" in over else goal
    gid = _guide(client, database, over.get("amount", "1500000"), goal_id=goal).json()["id"]
    _step(client, gid, 1)
    _step(client, gid, 2)
    _step(client, gid, 3, expect=409)
    texts = " ".join(b["text"] for b in client.get(f"{API}/guides/{gid}").json()["blockers"])
    assert words in texts, texts


def test_guia_etf_solo_para_amplios_y_con_intermediario(client, mercado, database):
    _tick(client)
    _ready_user(client)
    assert _guide(client, database, asset_id=_asset_id(database, "QQQ")).status_code == 400
    assert _guide(client, database, entity_id=None).status_code == 400
    assert _guide(client, database, asset_id=str(uuid.uuid4())).status_code == 404
    gid = _guide(client, database).json()["id"]
    _step(client, gid, 1)
    _sql(database, "UPDATE decision_guides SET subject = jsonb_set(subject, '{price_as_of}', '\"2026-01-05\"')")
    assert "desactualizado" in _step(client, gid, 2, expect=409)["detail"]["message"]
    assert client.post(f"{API}/guides/{gid}/refresh", json={}).status_code == 200
    _step(client, gid, 2)


# ---------- Avisos ----------
def test_aviso_de_oportunidad_solo_si_se_activa(client, mercado, database):
    _tick(client)
    _green(client)
    _sql(database, "UPDATE app_parameters SET value = '{\"v\": 10}' WHERE key = 'opportunity_threshold'")
    _sql(database, "TRUNCATE job_queue")
    _tick(client)
    assert not [a for a in client.get(f"{API}/alerts").json()["alerts"] if a["kind"] == "prioritaria"]
    prefs = client.get(f"{API}/alert-preferences").json()
    assert client.put(f"{API}/alert-preferences", json={k: v for k, v in prefs.items() if k != "telegram_ready"} | {"opportunity_alerts": True}).status_code == 200
    _sql(database, "TRUNCATE job_queue")
    _tick(client)
    found = [a for a in client.get(f"{API}/alerts").json()["alerts"] if a["kind"] == "prioritaria"]
    assert found and all("no son una probabilidad" in a["body"] and a["source"] and a["data_as_of"] for a in found)


# ---------- Lecciones ----------
def test_lecciones_con_montos_propios(client):
    d = client.get(f"{API}/lessons").json()
    assert len(d["lessons"]) == 8 and d["illustrative"] is True and "correct" not in json.dumps(d)
    assert not re.search(r"\{\w+\}", json.dumps(d))
    x = load("lessons")["lessons"][0]
    wrong = {q["key"]: next(k for k in q["options"] if k != q["correct"]) for q in x["quiz"]}
    r = client.post(f"{API}/lessons/{x['key']}/answers", json={"answers": wrong}).json()
    assert r["completed"] is False and all(not i["correct"] and i["explanation"] for i in r["results"])
    _lessons(client)
    assert client.get(f"{API}/lessons").json()["done"] == 8
    assert client.post(f"{API}/lessons/otra/answers", json={"answers": {}}).status_code == 404


# ---------- IA ----------
GOOD = {"resumen": "Tu base financiera define si estás listo para invertir.", "puntos": ["Primero van las emergencias.", "Después lo demás."], "ojo": "Si algo cambia, repite el diagnóstico."}


class FakeLLM(LLMProvider):
    name, model, max_output_tokens = "falsa", "modelo-falso", 2000

    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def generate(self, system, prompt, schema):
        self.prompts.append(prompt)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return LLMResult(json.dumps(a), 1000, 200)


@pytest.fixture()
def con_ia(client, monkeypatch, fuentes):  # noqa: F811
    _tick(client)
    _ready_user(client)
    monkeypatch.setattr(get_settings(), "gemini_api_key", "falsa")
    assert client.put(f"{API}/ai-settings", json={"enabled": True, "paid_project": False}).status_code == 400
    assert client.put(f"{API}/ai-settings", json={"enabled": True, "paid_project": True}).json()["ai"]["state"] == "lista"

    def use(*answers):
        llm = FakeLLM(*answers)
        monkeypatch.setattr(ai, "provider", lambda settings: llm)
        return llm

    return use


def _explain(client):
    r = client.post(f"{API}/explain", json={"kind": "diagnostico"})
    assert r.status_code == 200, r.text
    return r.json()


def test_ia_responde_se_guarda_y_se_cobra(client, con_ia):
    llm = con_ia(GOOD)
    r = _explain(client)
    assert r["by"] == "ia" and r["content"] == GOOD and r["facts"]
    assert "usuaria@ejemplo.com" not in llm.prompts[0] and "Semáforo" in llm.prompts[0]
    assert _explain(client)["by"] == "ia" and len(llm.prompts) == 1  # la segunda vez sale de lo guardado
    u = client.get(f"{API}/usage").json()["ai"]
    assert u["calls_month"] == 1 and u["spent_month_usd"] == pytest.approx((1000 * 0.30 + 200 * 2.50) / 1e6)


def test_ia_que_inventa_cifras_se_descarta(client, con_ia):
    bad = GOOD | {"resumen": "Con esto vas a tener $99.999.999 en poco tiempo."}
    llm = con_ia(bad, GOOD)
    assert _explain(client)["by"] == "ia" and "99999999" in llm.prompts[1]  # se le dice qué corregir
    llm = con_ia(bad, bad)
    client.post(f"{API}/diagnostics", json=_diag(emergency_fund_current="12500000", available_savings="31000000"))
    r = _explain(client)
    assert r["by"] == "plantilla" and "no pudimos comprobar" in r["note"] and "99.999" not in json.dumps(r["content"])


def test_ia_caida_o_sin_presupuesto_usa_plantilla(client, con_ia, database):
    con_ia(LLMError("Gemini respondió 500"))
    r = _explain(client)
    assert r["by"] == "plantilla" and "no respondió" in r["note"] and r["content"]["puntos"]
    spent = client.get(f"{API}/usage").json()["ai"]["spent_month_usd"]
    assert spent > 0  # una falla pudo cobrarse: cuenta el máximo
    _sql(database, "UPDATE app_parameters SET value = '{\"v\": 0.001}' WHERE key = 'ai_monthly_cap_usd'")
    llm = con_ia(GOOD)
    r = _explain(client)
    assert r["by"] == "plantilla" and "tope de gasto" in r["note"] and llm.prompts == []


def test_ia_sin_permiso_no_envia_nada(client, con_ia):
    llm = con_ia(GOOD)
    assert client.put(f"{API}/ai-settings", json={"enabled": False, "paid_project": False}).json()["ai"]["state"] == "sin_permiso"
    assert _explain(client)["by"] == "plantilla" and llm.prompts == []


def test_explica_activo_y_guia(client, mercado, database):
    _tick(client)
    goal = _green(client)
    r = client.post(f"{API}/explain", json={"kind": "activo", "ref": "VT"})
    assert r.status_code == 200 and r.json()["by"] == "plantilla" and any("Mayor caída" in f for f in r.json()["facts"])
    _lessons(client)
    gid = _guide(client, database, goal_id=goal).json()["id"]
    assert client.post(f"{API}/explain", json={"kind": "guia", "ref": gid}).status_code == 409
    for n in (1, 2, 3):
        _step(client, gid, n)
    assert client.post(f"{API}/explain", json={"kind": "guia", "ref": gid}).status_code == 200
    assert client.post(f"{API}/explain", json={"kind": "guia", "ref": "x"}).status_code == 409


# ---------- Copias ----------
def test_copia_restaura_en_una_base_nueva(client, mercado, monkeypatch, database):
    """En una base recién migrada los activos sembrados tienen otros identificadores: mandan los de la copia."""
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    from app.core.db import normalize_url
    from app.models import Base

    _tick(client)
    _ready_user(client)
    _guide(client, database)
    aid = _asset_id(database)
    monkeypatch.setattr(get_settings(), "backup_encryption_key", base64.b64encode(os.urandom(32)).decode())
    engine = create_engine(normalize_url(database["owner_url"]))
    with Session(engine) as db:
        data = json.loads(json.dumps(backup_service.snapshot(db), default=str))
        db.execute(text("TRUNCATE " + ", ".join(t for t in Base.metadata.tables if t not in ("assets", "app_parameters"))))
        db.execute(text("UPDATE assets SET id = gen_random_uuid()"))
        db.commit()
        assert _asset_id(database) != aid
        backup_service.restore(db, data)
        db.commit()
    engine.dispose()
    assert _asset_id(database) == aid and client.get(f"{API}/guides").status_code == 200
    # Los precios no van en la copia: se vuelven a pedir a la fuente.
    _tick(client)
    assert client.get(f"{API}/assets/VT").json()["metrics"]
