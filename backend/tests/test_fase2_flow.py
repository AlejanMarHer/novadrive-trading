"""Fase 2 de punta a punta con base de datos real y muestras reales de datos.gov.co (tests/fixtures).

Las fechas de las muestras se corren para que siempre sean recientes: la prueba no depende del día en que se ejecute.
"""
import base64
import json
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import psycopg
import pytest
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.providers import socrata
from app.providers.base import ProviderError
from app.services import backup_service, telegram
from tests.conftest import make_token
from tests.test_api_flow import _answers, _diag

API = "/api/v1"
USER_ID = uuid.UUID(int=1)
FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_DAY = date(2026, 12, 20)  # fecha más reciente de las muestras
CRON = {"Authorization": "Bearer secreto-de-cron-solo-para-pruebas"}


def bogota_today() -> date:
    return (datetime.now(timezone.utc) - timedelta(hours=5)).date()


def _load(name: str) -> list[dict]:
    delta = bogota_today() - SAMPLE_DAY
    shift = lambda m: (date.fromisoformat(m.group()) + delta).isoformat()  # noqa: E731
    return json.loads(re.sub(r"20\d\d-\d\d-\d\d(?=T)", shift, (FIXTURES / name).read_text()))


@pytest.fixture()
def fuentes(monkeypatch):
    """Reemplaza la red por las muestras. `caidas` simula conjuntos que no responden."""
    caidas: set[str] = set()

    def fake(dataset, params, **_):
        if dataset in caidas:
            raise ProviderError("datos.gov.co no está disponible: respondió 503")
        today = bogota_today()
        if dataset == "axk9-g2nh":
            return _load("sfc_cdt.json")
        if dataset == "sr9n-792w":
            return _load("sfc_entidades.json")
        if dataset == "j54b-d3i3":
            return _load("fogafin.json")
        if dataset == "32sa-8pi3":
            return [{"valor": "3405.82", "vigenciadesde": f"{today}T00:00:00.000", "vigenciahasta": f"{today}T00:00:00.000"}]
        rows = _load("fic.json")
        if "max(fecha_corte)" in params.get("$select", ""):
            return [{"d": rows[0]["fecha_corte"]}]
        if params.get("$select") == "fecha_corte,valor_unidad_operaciones":
            lo, hi = re.findall(r"'(\d{4}-\d\d-\d\d)T", params["$where"])
            return [r for r in _load("fic_historia.json") if lo < r["fecha_corte"][:10] <= hi]
        return rows

    monkeypatch.setattr(socrata, "query", fake)
    return caidas


def _sql(database, query, args=None):
    u = make_url(database["owner_url"])
    with psycopg.connect(host=u.host, port=u.port, user=u.username, password=u.password, dbname=u.database, autocommit=True) as c:
        cur = c.execute(query, args or None)
        return cur.fetchall() if cur.description else None


def _tick(client):
    r = client.get(f"{API}/internal/tick", headers=CRON)
    assert r.status_code == 200, r.text
    return r.json()


def _ready_user(client, **diag):
    """Usuario con diagnóstico verde, cuestionario y límites confirmados."""
    client.post(f"{API}/questionnaire", json={"answers": _answers(client)})
    body = _diag(emergency_fund_current="12000000", available_savings="30000000", **diag)
    r = client.post(f"{API}/diagnostics", json=body)
    assert r.status_code == 201, r.text
    limits = {
        "max_pct_per_asset": "0.5", "max_pct_per_category": "1", "max_per_entity_cop": "50000000", "max_pct_usd": "0.3",
        "max_pct_speculative": "0.05", "max_hypothetical_loss_pct": "0.1", "confirm": True,
    }
    assert client.put(f"{API}/limits", json=limits).status_code == 200
    r = client.post(f"{API}/indicators", json={"key": "inflation_12m", "as_of": str(bogota_today()), "value": "0.0662", "source": "DANE"})
    assert r.status_code == 201, r.text


def _offer(client, name="Bancolombia", rate="0.125", days=360, **over):
    e = client.get(f"{API}/entities", params={"q": name}).json()[0]
    body = {"entity_id": e["id"], "term_days": days, "rate": rate, "observed_at": str(bogota_today()), "source": "Página web del banco"} | over
    r = client.post(f"{API}/fixed-income/offers", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------- Fuentes ----------
def test_tick_exige_secreto(client, fuentes):
    assert client.get(f"{API}/internal/tick").status_code == 401  # una sesión de usuario no sirve
    assert client.get(f"{API}/internal/tick", headers={"Authorization": "Bearer otra"}).status_code == 401


def test_tick_actualiza_fuentes_y_no_repite(client, fuentes, database):
    first = _tick(client)
    assert first["failed"] == 0 and first["done"] >= 5
    status = {s["key"]: s["status"] for s in client.get(f"{API}/sources").json()}
    assert status == {"sfc_cdt": "vigente", "sfc_entidades": "vigente", "fogafin": "vigente", "fic": "vigente", "trm": "vigente", "banrep": "no_disponible"}
    runs = _sql(database, "SELECT count(*) FROM job_runs WHERE kind = 'fuente'")[0][0]
    _tick(client)
    assert _sql(database, "SELECT count(*) FROM job_runs WHERE kind = 'fuente'")[0][0] == runs == 5

    ref = client.get(f"{API}/fixed-income/reference").json()
    assert ref["status"] == "vigente" and ref["terms"][0]["entities"]
    # Se llena sola la tasa de referencia que usa el diagnóstico, y queda marcada como automática.
    p = next(p for p in client.get(f"{API}/parameters").json() if p["key"] == "cdt_reference_rate_ea")
    assert p["status"] == "automatico" and 0.05 < p["value"]["v"] < 0.25 and p["source_url"].startswith("https://")
    system = client.get(f"{API}/system/status").json()
    assert system["worker"]["ok"] is True and system["phase"] == 2


def test_no_pisa_una_tasa_verificada_a_mano(client, fuentes):
    client.put(f"{API}/parameters/cdt_reference_rate_ea", json={"value": 0.1, "source": "Mi consulta", "verified_at": str(bogota_today())})
    _tick(client)
    p = next(p for p in client.get(f"{API}/parameters").json() if p["key"] == "cdt_reference_rate_ea")
    assert p["value"]["v"] == 0.1 and p["status"] == "verificado"


def test_fuente_caida_conserva_datos_y_reintenta(client, fuentes, database):
    _tick(client)
    before = client.get(f"{API}/fixed-income/reference").json()
    fuentes.add("axk9-g2nh")
    r = client.post(f"{API}/sources/sfc_cdt/refresh")
    assert r.status_code == 503 and "Conservamos" in r.json()["detail"]["message"]
    assert client.get(f"{API}/fixed-income/reference").json() == before
    src = next(s for s in client.get(f"{API}/sources").json() if s["key"] == "sfc_cdt")
    assert src["status"] == "vigente" and src["failures"] == 1 and "503" in src["last_error"]

    # En la cola: falla, queda pendiente para después y, cuando la fuente vuelve, se completa.
    _sql(database, "TRUNCATE job_queue; UPDATE source_health SET last_success_at = now() - interval '20 days' WHERE key = 'sfc_cdt'")
    assert _tick(client)["failed"] == 1
    status, attempts, later = _sql(database, "SELECT status, attempts, run_after > now() FROM job_queue WHERE dedupe_key LIKE 'fuente:sfc_cdt%'")[0]
    assert (status, attempts, later) == ("pendiente", 1, True)
    fuentes.clear()
    _sql(database, "UPDATE job_queue SET run_after = now() WHERE status = 'pendiente'")
    assert _tick(client)["failed"] == 0


def test_tarea_interrumpida_se_recupera(client, fuentes, database):
    _tick(client)
    _sql(database, "UPDATE job_queue SET status = 'en_curso', attempts = 1, locked_at = now() - interval '1 hour' WHERE kind = 'limpieza'")
    r = _tick(client)
    assert r["recovered"] == 1 and r["done"] == 1


def test_entidades_vigiladas_y_fogafin(client, fuentes):
    _tick(client)
    e = client.get(f"{API}/entities", params={"q": "bancolombia"}).json()[0]
    assert e["supervised"] is True and e["fogafin"] is True and e["sfc_checked_at"] == str(bogota_today())
    fraud = client.post(f"{API}/fraud-check", json={
        "entity_name": "Inversiones El Dorado Fácil", "rate_ea": "0.9", "text": "Ganancia garantizada, invita a tus amigos",
    }).json()
    assert fraud["level"] == "alto"
    assert {"no_vigilada", "tasa_muy_alta", "garantizada", "referidos"} == {s["code"] for s in fraud["signals"]}
    assert "{" not in json.dumps([s["text"] for s in fraud["signals"]])


# ---------- Comparador ----------
def test_comparador_ordena_por_resultado_neto(client, fuentes):
    _tick(client)
    _ready_user(client)
    _offer(client, "Bancolombia", "0.11")
    _offer(client, "Davivienda", "0.125")
    _offer(client, "Banco de Bogotá", "0.20", observed_at=str(bogota_today() - timedelta(days=30)))  # vieja: va al final
    data = client.get(f"{API}/fixed-income/offers", params={"amount": 10_000_000}).json()
    assert [o["rate_ea"] for o in data["offers"]] == [0.125, 0.11, 0.20]
    assert [o["status"] for o in data["offers"]] == ["vigente", "vigente", "desactualizada"]
    best = data["offers"][0]
    gross = 10_000_000 * (1.125 ** (360 / 365) - 1)
    assert best["outcome"]["gross_interest"] == pytest.approx(gross, abs=1)
    assert best["outcome"]["net_gain"] == pytest.approx(gross * 0.96, abs=2)
    assert best["outcome"]["real_ea"] > 0 and best["reference"]["term_key"] == "360"
    assert best["coverage"]["excess"] == 0 and best["fraud"]["level"] == "sin_senales"
    assert data["tax"]["unverified"]  # la retención sigue marcada como pendiente de verificar
    big = client.get(f"{API}/fixed-income/offers", params={"amount": 60_000_000}).json()["offers"][0]
    assert big["coverage"]["excess"] > 10_000_000


def test_tasa_nominal_se_convierte_y_archivar(client, fuentes):
    _tick(client)
    oid = _offer(client, rate="0.12", rate_type="nominal", periods_per_year=12, payment="mensual")
    o = client.get(f"{API}/fixed-income/offers").json()["offers"][0]
    assert o["rate_ea"] == pytest.approx(1.01**12 - 1, abs=1e-6)
    assert client.delete(f"{API}/fixed-income/offers/{oid}").status_code == 204
    assert client.get(f"{API}/fixed-income/offers").json()["offers"] == []
    assert client.delete(f"{API}/fixed-income/offers/{oid}").status_code == 404


def test_csv_revisa_antes_de_guardar(client, fuentes):
    _tick(client)
    d = bogota_today()
    text = f"entidad;plazo_dias;tasa_ea;monto_minimo;pago;fecha;fuente\nBANCOLOMBIA S.A.;360;11,5;1.000.000;vencimiento;{d};Página web\nDavivienda;x;11;;;{d};Página\n"
    r = client.post(f"{API}/fixed-income/csv", json={"kind": "ofertas_cdt", "text": text}).json()
    assert r["valid"] == 1 and r["saved"] == 0 and r["errors"][0]["line"] == 3
    r = client.post(f"{API}/fixed-income/csv", json={"kind": "ofertas_cdt", "text": text, "dry_run": False})
    assert r.status_code == 400 and client.get(f"{API}/fixed-income/offers").json()["offers"] == []
    good = "\n".join(text.splitlines()[:2])
    assert client.post(f"{API}/fixed-income/csv", json={"kind": "ofertas_cdt", "text": good, "dry_run": False}).json()["saved"] == 1
    o = client.get(f"{API}/fixed-income/offers").json()["offers"][0]
    assert o["rate_ea"] == 0.115 and o["min_amount"] == 1_000_000 and o["entity"]["supervised"] is True

    ind = f"indicador,fecha,valor,fuente\ninflacion,{d.strftime('%d/%m/%Y')},6.62,DANE\ndtf,{d},9.5,Banco de la República"
    assert client.post(f"{API}/fixed-income/csv", json={"kind": "indicadores", "text": ind, "dry_run": False}).json()["saved"] == 2
    by = {i["key"]: i for i in client.get(f"{API}/indicators").json()}
    assert by["inflation_12m"]["value"] == 0.0662 and by["inflation_12m"]["status"] == "vigente"
    assert by["dtf"]["value"] == 0.095 and by["trm"]["value"] == 3405.82
    assert client.post(f"{API}/fixed-income/csv", json={"kind": "ofertas_cdt", "text": "a;b\n1;2"}).status_code == 400


# ---------- Guía ----------
ANSWERS = {
    "cdt": {"retiro_anticipado": "b", "cobertura": "c", "inflacion": "a"},
    "fondo_liquidez": {"garantia": "b", "seguro": "c", "retiro": "a"},
}


def _step(client, gid, n, confirmed=(), expect=200):
    r = client.post(f"{API}/guides/{gid}/steps/{n}", json={"confirmed": list(confirmed)})
    assert r.status_code == expect, f"paso {n}: {r.text}"
    return r.json()


def _until_reflection(client, gid, product):
    for n in range(1, 6):
        _step(client, gid, n)
    g = client.get(f"{API}/guides/{gid}").json()
    _step(client, gid, 6, expect=400)  # sin marcar la lista no avanza
    _step(client, gid, 6, [c["key"] for c in g["steps"][5]["content"]["confirmations"]])
    _step(client, gid, 7, expect=400)  # sin responder no avanza
    for q, a in ANSWERS[product].items():
        r = client.post(f"{API}/guides/{gid}/quiz", json={"question": q, "option": a})
        assert r.json()["correct"] is True, r.text
    return _step(client, gid, 7)


def test_guia_cdt_completa(client, fuentes, database):
    _tick(client)
    _ready_user(client)
    goal = client.post(f"{API}/goals", json={"name": "Viaje", "target_amount": "9000000", "target_date": str(bogota_today() + timedelta(days=720))}).json()
    offer = _offer(client)
    r = client.post(f"{API}/guides", json={"product_type": "cdt", "amount": "5000000", "offer_id": offer, "goal_id": goal["id"]})
    assert r.status_code == 201, r.text
    g = r.json()
    gid = g["id"]
    assert g["current_step"] == 1 and g["steps"][0]["content"]["paragraphs"] and g["steps"][1]["content"] is None
    _step(client, gid, 3, expect=409)  # no se puede saltar
    assert client.get(f"{API}/today").json()["primary_action"]["code"] == "guia_pendiente"

    g = _until_reflection(client, gid, "cdt")
    assert g["current_step"] == 8 and g["steps"][7]["content"]["ready"] is False
    numbers = g["steps"][3]["content"]
    assert [s["key"] for s in numbers["scenarios"]] == ["pesimista", "base", "optimista"]
    assert numbers["scenarios"][0]["real_gain"] < numbers["scenarios"][1]["real_gain"] < numbers["scenarios"][2]["real_gain"]
    assert numbers["worst_amount"] == 0 and "bloqueado" in numbers["lockup"]
    assert all(c["level"] == "ok" for c in g["steps"][2]["content"]["checks"])
    # Ningún texto queda con plantillas sin llenar, y las preguntas no revelan la respuesta.
    assert not re.search(r"\{\w+\}", json.dumps(g))
    assert "correct" not in json.dumps(g["steps"][6]) and "explain" not in json.dumps(g["steps"][6])

    _step(client, gid, 8, expect=409)
    _sql(database, "UPDATE decision_guides SET reflection_until = now() - interval '1 minute'")
    assert client.get(f"{API}/today").json()["primary_action"]["code"] == "guia_lista"
    g = _step(client, gid, 8)
    items = g["steps"][8]["content"]["items"]
    _step(client, gid, 9, expect=400)
    _step(client, gid, 9, [str(i) for i in range(len(items))])
    _step(client, gid, 10, expect=400)  # el último se completa registrando

    body = {"amount": "5000000", "start_date": str(bogota_today()), "rate_ea": "0.12", "term_days": 360, "receipt": "Constancia 123"}
    r = client.post(f"{API}/guides/{gid}/register", json=body)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "completada" and r.json()["position_id"]
    assert client.post(f"{API}/guides/{gid}/register", json=body).status_code == 409  # no se duplica
    p = client.get(f"{API}/portfolio/positions").json()
    assert len(p) == 1 and float(p[0]["rate_ea"]) == 0.12 and p[0]["maturity_date"] == str(bogota_today() + timedelta(days=360))
    j = client.get(f"{API}/journal").json()
    assert len(j) == 1 and "12,0 %" in j[0]["why"] and "$" in j[0]["expected"]
    assert client.get(f"{API}/guides/{gid}").status_code == 200


def test_quiz_explica_cuando_falla(client, fuentes):
    _tick(client)
    _ready_user(client)
    gid = client.post(f"{API}/guides", json={"product_type": "cdt", "amount": "1000000", "offer_id": _offer(client)}).json()["id"]
    assert client.post(f"{API}/guides/{gid}/quiz", json={"question": "cobertura", "option": "a"}).status_code == 409
    for n in range(1, 6):
        _step(client, gid, n)
    _step(client, gid, 6, ["verifique_sfc", "sin_promesas", "costos"])
    r = client.post(f"{API}/guides/{gid}/quiz", json={"question": "cobertura", "option": "a"}).json()
    assert r["correct"] is False and len(r["explanation"]) > 40
    _step(client, gid, 7, expect=400)


def _blocked(client, gid, step, words):
    for n in range(1, step):
        _step(client, gid, n)
    r = client.post(f"{API}/guides/{gid}/steps/{step}", json={"confirmed": ["verifique_sfc", "sin_promesas", "costos"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "guide_blocked", r.text
    texts = " ".join(b["text"] for b in client.get(f"{API}/guides/{gid}").json()["blockers"])
    assert words in texts, texts


def test_guia_se_bloquea_con_datos_viejos(client, fuentes):
    _tick(client)
    _ready_user(client)
    old = _offer(client, observed_at=str(bogota_today() - timedelta(days=20)))
    gid = client.post(f"{API}/guides", json={"product_type": "cdt", "amount": "1000000", "offer_id": old}).json()["id"]
    _blocked(client, gid, 2, "desactualizado")
    # Con la misma tasa consultada hoy, la guía sigue sin empezar de cero.
    r = client.post(f"{API}/guides/{gid}/refresh", json={"offer_id": _offer(client)})
    assert r.status_code == 200 and r.json()["blockers"] == []
    _step(client, gid, 2)


def test_guia_se_bloquea_sin_datos_oficiales(client, fuentes):
    """Con las fuentes caídas desde el principio no se puede avanzar: no se inventa nada."""
    fuentes.update({"axk9-g2nh", "sr9n-792w", "j54b-d3i3"})
    _ready_user(client)
    r = client.post(f"{API}/fixed-income/offers", json={
        "entity_name": "Bancolombia", "term_days": 360, "rate": "0.12", "observed_at": str(bogota_today()), "source": "Web del banco"})
    gid = client.post(f"{API}/guides", json={"product_type": "cdt", "amount": "1000000", "offer_id": r.json()["id"]}).json()["id"]
    _blocked(client, gid, 2, "no está disponible")


@pytest.mark.parametrize("amount,words", [("29000000", "límite por producto"), ("90000000", "supera tu dinero disponible")])
def test_guia_respeta_capital_y_limites(client, fuentes, amount, words):
    _tick(client)
    _ready_user(client)
    gid = client.post(f"{API}/guides", json={"product_type": "cdt", "amount": amount, "offer_id": _offer(client)}).json()["id"]
    _blocked(client, gid, 3, words)
    r = client.post(f"{API}/guides/{gid}/refresh", json={"amount": "2000000"})
    assert r.json()["blockers"] == [] and r.json()["current_step"] == 3


def test_guia_exige_diagnostico_y_semaforo(client, fuentes):
    _tick(client)
    client.post(f"{API}/indicators", json={"key": "inflation_12m", "as_of": str(bogota_today()), "value": "0.0662", "source": "DANE"})
    offer = _offer(client)
    gid = client.post(f"{API}/guides", json={"product_type": "cdt", "amount": "1000000", "offer_id": offer}).json()["id"]
    _blocked(client, gid, 3, "diagnóstico")
    client.post(f"{API}/diagnostics", json=_diag(emergency_fund_current="0"))
    texts = " ".join(b["text"] for b in client.get(f"{API}/guides/{gid}").json()["blockers"])
    assert "semáforo está en rojo" in texts and "límites personales" in texts


def test_guia_objetivo_antes_del_vencimiento(client, fuentes):
    _tick(client)
    _ready_user(client)
    goal = client.post(f"{API}/goals", json={"name": "Matrícula", "target_amount": "900000", "target_date": str(bogota_today() + timedelta(days=100))}).json()
    gid = client.post(f"{API}/guides", json={"product_type": "cdt", "amount": "1000000", "offer_id": _offer(client), "goal_id": goal["id"]}).json()["id"]
    _blocked(client, gid, 3, "no llegaría a tiempo")


def test_guia_detiene_entidad_no_vigilada(client, fuentes, database):
    _tick(client)
    _ready_user(client)
    offer = _offer(client, notes="Rentabilidad garantizada, últimos cupos")
    gid = client.post(f"{API}/guides", json={"product_type": "cdt", "amount": "1000000", "offer_id": offer}).json()["id"]
    _sql(database, "UPDATE regulated_entities SET sfc_supervised = false, fogafin_registered = false WHERE display_name ILIKE 'bancolombia'")
    _blocked(client, gid, 6, "no aparece en la lista oficial")
    checks = {c["code"]: c["level"] for c in client.get(f"{API}/guides/{gid}").json()["steps"][5]["content"]["checks"]}
    assert checks["vigilada_no"] == checks["fogafin_no"] == "bloquea" and "garantizada" in checks


def test_guia_fondo_de_liquidez(client, fuentes, database):
    _tick(client)
    _ready_user(client)
    funds = client.get(f"{API}/funds").json()
    assert funds["status"] == "vigente" and funds["total"] >= 1
    fund = next(f for f in funds["funds"] if "ALTA LIQUIDEZ" in f["name"])
    r = client.post(f"{API}/guides", json={"product_type": "fondo_liquidez", "amount": "3000000", "fund_id": fund["id"]})
    assert r.status_code == 201, r.text
    gid = r.json()["id"]
    g = _until_reflection(client, gid, "fondo_liquidez")
    sc = g["steps"][3]["content"]["scenarios"]
    assert sc[0]["net_gain"] < sc[1]["net_gain"] < sc[2]["net_gain"] and g["steps"][3]["content"]["worst_amount"] < 0
    assert not re.search(r"\{\w+\}", json.dumps(g))
    _sql(database, "UPDATE decision_guides SET reflection_until = now() - interval '1 minute'")
    items = _step(client, gid, 8)["steps"][8]["content"]["items"]
    _step(client, gid, 9, [str(i) for i in range(len(items))])
    r = client.post(f"{API}/guides/{gid}/register", json={"amount": "3000000", "start_date": str(bogota_today())})
    assert r.status_code == 201, r.text
    assert client.get(f"{API}/portfolio/positions").json()[0]["product_type"] == "fondo_liquidez"


def test_guia_cerrada_y_ajena(client, fuentes, database):
    _tick(client)
    offer = _offer(client)
    gid = client.post(f"{API}/guides", json={"product_type": "cdt", "amount": "1000000", "offer_id": offer}).json()["id"]
    assert client.post(f"{API}/guides/{gid}/close").json()["status"] == "cerrada"
    _step(client, gid, 1, expect=409)
    _sql(database, "UPDATE decision_guides SET user_id = %s", (uuid.uuid4(),))
    _sql(database, "UPDATE cdt_offers_manual SET user_id = %s", (uuid.uuid4(),))
    assert client.get(f"{API}/guides/{gid}").status_code == 404
    assert client.post(f"{API}/guides", json={"product_type": "cdt", "amount": "1000000", "offer_id": offer}).status_code == 404


# ---------- Alertas y Telegram ----------
@pytest.fixture()
def telegram_on(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "telegram_bot_token", "12345678:token-falso")
    monkeypatch.setattr(s, "telegram_chat_id", "99")
    sent: list[dict] = []

    def fake(settings, method, payload, client=None):
        sent.append(payload)
        return {"message_id": len(sent)}

    monkeypatch.setattr(telegram, "_call", fake)
    return sent


def _cdt(client, days, amount="60000000"):
    return client.post(f"{API}/portfolio/positions", json={
        "product_type": "cdt", "name": "CDT de prueba", "entity": "Bancolombia S.A.", "amount_invested": amount,
        "start_date": str(bogota_today() - timedelta(days=90)), "maturity_date": str(bogota_today() + timedelta(days=days))})


def test_alertas_sin_duplicados_y_sin_montos(client, fuentes, telegram_on, database):
    client.get(f"{API}/me")
    client.put(f"{API}/alert-preferences", json={
        "telegram_enabled": True, "daily_summary": False, "daily_summary_hour": 8, "risk_alerts": True, "follow_up_alerts": True, "max_per_day": 5})
    assert _cdt(client, 10).status_code == 201
    _tick(client)
    alerts = client.get(f"{API}/alerts").json()
    assert {a["kind"] for a in alerts["alerts"]} == {"seguimiento", "riesgo"} and alerts["unread"] == 2
    assert all(a["delivery"]["status"] == "enviada" and a["source"] and a["data_as_of"] for a in alerts["alerts"])
    assert len(telegram_on) == 2 and all(m["chat_id"] == "99" and "$" not in m["text"] and "60" not in m["text"] for m in telegram_on)
    assert all("Datos:" in m["text"] and "http://localhost:3000/portafolio" in m["text"] for m in telegram_on)
    _sql(database, "TRUNCATE job_queue")  # aunque la cola se pierda, los avisos no se repiten
    _tick(client)
    assert len(telegram_on) == 2
    client.post(f"{API}/alerts/{alerts['alerts'][0]['id']}/read")
    assert client.get(f"{API}/alerts").json()["unread"] == 1
    client.post(f"{API}/alerts/read-all")
    assert client.get(f"{API}/alerts").json()["unread"] == 0


def test_resumen_diario_una_vez_y_limite(client, fuentes, telegram_on, monkeypatch):
    from app.core.db import _session_factory
    from app.services import jobs

    client.get(f"{API}/me")
    client.put(f"{API}/alert-preferences", json={
        "telegram_enabled": True, "daily_summary": True, "daily_summary_hour": 8, "risk_alerts": False, "follow_up_alerts": True, "max_per_day": 1})
    _cdt(client, 10)
    day = bogota_today() + timedelta(days=1)
    with _session_factory()() as db:
        for hour in (11, 14, 15):  # 6, 9 y 10 a. m. en Colombia
            jobs.tick(db, get_settings(), datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc))
    kinds = [a["kind"] for a in client.get(f"{API}/alerts").json()["alerts"]]
    assert kinds.count("resumen") == 1
    states = {a["kind"]: a["delivery"]["status"] for a in client.get(f"{API}/alerts").json()["alerts"]}
    # A las 6 a. m. sale el vencimiento; el riesgo está desactivado y el resumen ya supera el máximo de 1 al día.
    assert states == {"seguimiento": "enviada", "riesgo": "omitida", "resumen": "omitida"}
    assert len(telegram_on) == 1


def test_telegram_caido_reintenta_sin_repetir(client, fuentes, telegram_on, monkeypatch, database):
    client.get(f"{API}/me")
    _sql(database, "INSERT INTO alert_preferences (user_id, daily_summary) VALUES (%s, false)", (USER_ID,))
    _cdt(client, 10, "1000000")

    def down(*a, **k):
        raise telegram.TelegramError("Telegram pidió esperar", permanent=False, retry_after=900)

    ok = telegram._call
    monkeypatch.setattr(telegram, "_call", down)
    assert _tick(client)["failed"] == 1
    a = client.get(f"{API}/alerts").json()["alerts"][0]
    assert a["delivery"] == {"status": "error", "detail": "Telegram pidió esperar", "sent_at": None}
    assert _sql(database, "SELECT run_after > now() + interval '14 minutes' FROM job_queue WHERE kind = 'enviar'")[0][0]
    monkeypatch.setattr(telegram, "_call", ok)
    _sql(database, "UPDATE job_queue SET run_after = now() WHERE kind = 'enviar'")
    _tick(client)
    assert client.get(f"{API}/alerts").json()["alerts"][0]["delivery"]["status"] == "enviada" and len(telegram_on) == 1


def test_sin_telegram_las_alertas_quedan_en_la_app(client, fuentes):
    _cdt(client, 0)
    assert _tick(client)["failed"] == 0
    a = client.get(f"{API}/alerts").json()["alerts"]
    assert a and all(x["delivery"]["status"] == "omitida" for x in a)
    assert client.post(f"{API}/telegram/test").status_code == 400


def test_token_de_telegram_no_aparece_en_errores(monkeypatch):
    import httpx

    s = get_settings().model_copy(update={"telegram_bot_token": "12345678:SECRETO", "telegram_chat_id": "1"})
    for transport in (
        httpx.MockTransport(lambda r: httpx.Response(401, json={"ok": False, "description": "Unauthorized"})),
        httpx.MockTransport(lambda r: (_ for _ in ()).throw(httpx.ConnectError(f"falló {r.url}"))),
    ):
        with pytest.raises(telegram.TelegramError) as e:
            telegram.send(s, "hola", client=httpx.Client(transport=transport))
        assert "SECRETO" not in str(e.value) and e.value.__cause__ is None
    calls = []

    def ok(r):
        calls.append(json.loads(r.content))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 7}})

    assert telegram.send(s, "x" * 5000, client=httpx.Client(transport=httpx.MockTransport(ok))) == "7"
    assert len(calls[0]["text"]) == 4096 and calls[0]["chat_id"] == "1"


def test_registro_oculta_el_token():
    import logging

    from app.core.logging import RedactFilter

    rec = logging.LogRecord("x", 20, "f", 1, "POST https://api.telegram.org/bot12345678:AAE-abc_DEF/sendMessage", (), None)
    RedactFilter().filter(rec)
    assert "AAE" not in rec.msg


# ---------- Copias ----------
def test_copia_cifrada_y_restauracion(client, fuentes, monkeypatch, database):
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    from app.core.db import normalize_url

    store: dict[str, bytes] = {}
    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "falso")

    def put(name, body):  # como el almacén real: nunca reemplaza un archivo existente
        name = f"{name}-{len(store)}"
        store[name] = body
        return name

    monkeypatch.setattr(backup_service, "store_put", put)
    monkeypatch.setattr(backup_service, "store_get", store.__getitem__)
    monkeypatch.setattr(get_settings(), "backup_encryption_key", base64.b64encode(os.urandom(32)).decode())
    _tick(client)
    _ready_user(client)
    _cdt(client, 100)
    gid = client.post(f"{API}/guides", json={"product_type": "cdt", "amount": "1000000", "offer_id": _offer(client)}).json()["id"]
    r = client.post(f"{API}/backups")
    assert r.status_code == 201, r.text
    body = client.get(f"{API}/backups/{r.json()['id']}/file").content
    assert body[:4] == b"IIA1" and b"CDT de prueba" not in body

    data = backup_service.decrypt(body, get_settings())
    with pytest.raises(backup_service.BackupError):
        backup_service.decrypt(body, get_settings().model_copy(update={"backup_encryption_key": base64.b64encode(b"0" * 32).decode()}))
    engine = create_engine(normalize_url(database["owner_url"]))
    with Session(engine) as db:
        with pytest.raises(backup_service.BackupError):  # nunca mezcla con datos existentes
            backup_service.restore(db, data)
        db.rollback()
        names = ", ".join(t.name for t in backup_service.tables())
        db.execute(text(f"TRUNCATE {names} CASCADE"))
        db.commit()
        backup_service.restore(db, data)
        again = backup_service.snapshot(db)
    engine.dispose()
    key = lambda rows: sorted(json.dumps(r, sort_keys=True) for r in rows)  # noqa: E731
    assert {k: key(v) for k, v in again["tables"].items()} == {k: key(v) for k, v in data["tables"].items()}
    # La app sigue funcionando después de restaurar (incluida la numeración de los registros nuevos).
    _step(client, gid, 1)


def test_copia_sin_configurar_lo_dice(client):
    r = client.post(f"{API}/backups")
    assert r.status_code == 503 and "BACKUP_ENCRYPTION_KEY" in r.json()["detail"]["message"]
    assert client.get(f"{API}/backups").json()[0]["status"] == "error"
    assert "investor_profiles" in client.get(f"{API}/export").json()["tables"]


# ---------- Portafolio en dólares ----------
def test_dolares_se_convierten_con_trm_vigente(client, fuentes, database):
    _cdt(client, 100, "3405820")
    client.post(f"{API}/portfolio/positions", json={
        "product_type": "etf", "name": "ETF", "currency": "USD", "amount_invested": "1000", "start_date": str(bogota_today())})
    s = client.get(f"{API}/portfolio/summary").json()
    assert s["trm"] is None and "no hay una TRM vigente" in s["note"]
    _tick(client)
    s = client.get(f"{API}/portfolio/summary").json()
    assert s["usd_share"] == pytest.approx(0.5) and s["trm"]["status"] == "vigente"


def test_otra_persona_no_entra(client):
    h = {"Authorization": f"Bearer {make_token(email='otra@example.com')}"}
    for path in ("guides", "alerts", "fixed-income/offers", "export", "backups"):
        assert client.get(f"{API}/{path}", headers=h).status_code == 403
