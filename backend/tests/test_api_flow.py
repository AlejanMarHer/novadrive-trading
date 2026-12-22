"""Flujo completo de la Fase 1 a través de la API, con base de datos real."""
import uuid
from datetime import date, timedelta

import psycopg
from sqlalchemy.engine import make_url

from tests.conftest import make_token

API = "/api/v1"


def _answers(client, opt="c"):
    q = client.get(f"{API}/questionnaire").json()
    return {x["id"]: opt for x in q["questions"]}


def _diag(**over):
    body = {
        "income_monthly_net": "5000000",
        "income_stability": "fijo",
        "essential_expenses_monthly": "2000000",
        "emergency_fund_current": "3000000",
        "emergency_fund_location": "Cuenta de ahorros",
        "available_savings": "15000000",
        "upcoming_expenses": [],
    }
    body.update(over)
    return body


def test_flujo_diagnostico_completo(client):
    # Sin diagnóstico, la acción principal es completarlo.
    today = client.get(f"{API}/today").json()
    assert today["primary_action"]["code"] == "completar_diagnostico"
    assert today["summary"]["traffic_light"] is None

    r = client.post(f"{API}/goals", json={"name": "Cuota inicial", "target_amount": "30000000", "target_date": "2030-12-01", "priority": 1})
    assert r.status_code == 201, r.text
    goal_id = r.json()["id"]
    r = client.post(f"{API}/debts", json={"name": "Tarjeta", "kind": "tarjeta_credito", "balance": "4000000", "rate_ea": "0.30", "monthly_payment": "300000"})
    assert r.status_code == 201

    # Cuestionario: todo "c" = 24 puntos → moderado; el configurado (moderado-conservador) prevalece por ser más conservador.
    qr = client.post(f"{API}/questionnaire", json={"answers": _answers(client)}).json()
    assert qr["profile"] == "moderado" and qr["effective_profile"] == "moderado_conservador"

    r = client.post(f"{API}/diagnostics", json=_diag())
    assert r.status_code == 201, r.text
    d = r.json()
    res = d["result"]
    assert res["traffic_light"] == "rojo"
    assert res["emergency_fund"]["gap"] == 9_000_000
    # Sin tasa de referencia de CDT no se puede decidir si la tarjeta es cara: no se inventa.
    assert res["debts"][0]["is_expensive"] is None
    assert res["investable_capital"] == 6_000_000
    assert d["texts"]["primary_action"]["title"] == "Completa tu fondo de emergencia"
    assert "$9.000.000" in d["texts"]["primary_action"]["text"]
    assert d["texts"]["traffic_light"]["title"] == "Primero, la base"

    # Registrar la tasa de referencia con fuente y fecha cambia la evaluación de la deuda.
    r = client.put(
        f"{API}/parameters/cdt_reference_rate_ea",
        json={"value": 0.10, "source": "Registrada por el usuario (prueba)", "source_url": "https://www.banrep.gov.co/", "verified_at": "2026-12-15"},
    )
    assert r.status_code == 200 and r.json()["status"] == "verificado"
    res2 = client.post(f"{API}/diagnostics/preview", json=_diag()).json()["result"]
    assert res2["debts"][0]["is_expensive"] is True
    assert res2["investable_capital"] == 2_000_000  # 15M − 9M fondo − 4M deuda cara

    # Historial append-only: dos cálculos guardados → dos filas (la vista previa no guarda).
    client.post(f"{API}/diagnostics", json=_diag())
    assert len(client.get(f"{API}/diagnostics").json()) == 2
    latest = client.get(f"{API}/diagnostics/latest").json()
    assert latest["result"]["debts"][0]["is_expensive"] is True

    # Fondo ≥ 1 mes de gastos y deuda cara conocida: primero la deuda (sección 4.2).
    today = client.get(f"{API}/today").json()
    assert today["primary_action"]["code"] == "pagar_deuda_cara"
    assert "$800.000" in today["primary_action"]["text"]
    assert today["summary"]["traffic_light"] == "rojo"

    # Editar y borrar objetivo
    r = client.put(f"{API}/goals/{goal_id}", json={"name": "Vivienda", "target_amount": "35000000", "target_date": "2030-12-01", "priority": 1})
    assert r.json()["name"] == "Vivienda"
    assert client.delete(f"{API}/goals/{goal_id}").status_code == 204
    assert client.get(f"{API}/goals").json() == []


def test_validacion_de_entradas(client):
    assert client.post(f"{API}/diagnostics", json=_diag(income_monthly_net="-1")).status_code == 422
    assert client.post(f"{API}/diagnostics", json=_diag(income_stability="raro")).status_code == 422
    assert client.post(f"{API}/diagnostics", json={**_diag(), "campo_extra": 1}).status_code == 422
    assert client.post(f"{API}/debts", json={"name": "x", "kind": "tarjeta_credito", "balance": "1", "rate_ea": "28", "monthly_payment": "1"}).status_code == 422
    assert client.post(f"{API}/questionnaire", json={"answers": {"caida_un_mes": "a"}}).status_code == 400


def test_limites_sugeridos_requieren_confirmacion(client):
    lim = client.get(f"{API}/limits").json()
    assert lim["confirmed"] is False
    assert lim["label"] == "Valor inicial sugerido – revísalo"
    entity = next(i for i in lim["items"] if i["key"] == "max_per_entity_cop")
    assert entity["suggested"] == 50_000_000  # tope de Fogafín vigente (parámetro)
    values = {i["key"]: i["value"] for i in lim["items"]}
    assert client.put(f"{API}/limits", json={**values, "confirm": False}).status_code == 422
    r = client.put(f"{API}/limits", json={**values, "max_pct_per_asset": 0.15, "confirm": True})
    assert r.status_code == 200 and r.json()["confirmed"] is True
    assert next(i for i in r.json()["items"] if i["key"] == "max_pct_per_asset")["value"] == 0.15
    assert client.put(f"{API}/limits", json={**values, "max_pct_speculative": 0.5, "confirm": True}).status_code == 422


def test_cambio_de_nivel_exige_confirmacion(client):
    r = client.put(f"{API}/profile", json={"experience_level": "intermedio"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "level_change_needs_ack"
    r = client.put(f"{API}/profile", json={"experience_level": "intermedio", "acknowledge_level_change": True})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "level_locked"  # antes exige lección, práctica e historial
    assert client.put(f"{API}/profile", json={"emergency_months": 13}).status_code == 422


def test_portafolio_vencimiento_y_concentracion(client):
    client.post(f"{API}/diagnostics", json=_diag(emergency_fund_current="12000000"))
    soon = (date.today() + timedelta(days=10)).isoformat()
    for name, amount, maturity in (("CDT Banco A 1", "40000000", soon), ("CDT Banco A 2", "20000000", None)):
        r = client.post(
            f"{API}/portfolio/positions",
            json={"product_type": "cdt", "name": name, "entity": "Banco A", "amount_invested": amount, "rate_ea": "0.10",
                  "start_date": "2026-06-01", "maturity_date": maturity},
        )
        assert r.status_code == 201, r.text
    s = client.get(f"{API}/portfolio/summary").json()
    assert s["total"] == 60_000_000
    assert any(w["code"] == "supera_fogafin" and w["excess"] == 10_000_000 for w in s["warnings"])
    today = client.get(f"{API}/today").json()
    assert today["primary_action"]["code"] == "vencimiento_proximo"
    assert "CDT Banco A 1" in today["primary_action"]["title"]
    bad = client.post(
        f"{API}/portfolio/positions",
        json={"product_type": "cdt", "name": "x", "amount_invested": "1", "start_date": "2026-06-01", "maturity_date": "2026-01-01"},
    )
    assert bad.status_code == 400


def test_diario_solo_agrega_revisiones(client):
    decided = date.today() - timedelta(days=130)
    e = client.post(
        f"{API}/journal",
        json={"title": "CDT a 1 año", "decision_date": decided.isoformat(), "why": "Fondo completo", "expected": "Rendimiento fijo", "exit_condition": "Necesitar el dinero"},
    ).json()
    assert set(e["review_dates"]) == {"3", "6", "12"}
    assert client.post(f"{API}/journal/{e['id']}/reviews", json={"milestone_months": 6, "what_happened": "x"}).json()["detail"]["code"] == "too_early"
    r = client.post(f"{API}/journal/{e['id']}/reviews", json={"milestone_months": 3, "what_happened": "Todo según lo esperado"})
    assert r.status_code == 200 and len(r.json()["reviews"]) == 1
    assert client.post(f"{API}/journal/{e['id']}/reviews", json={"milestone_months": 3, "what_happened": "x"}).status_code == 409
    # No existe ruta para editar lo registrado al decidir.
    assert client.put(f"{API}/journal/{e['id']}", json={"title": "otro"}).status_code in (404, 405)


def test_hoy_prioriza_limites_y_luego_diario(client):
    client.post(f"{API}/questionnaire", json={"answers": _answers(client, "d")})
    client.put(f"{API}/profile", json={"configured_risk_profile": "moderado"})
    client.post(f"{API}/diagnostics", json=_diag(emergency_fund_current="12000000", available_savings="0"))
    assert client.get(f"{API}/today").json()["primary_action"]["code"] == "confirmar_limites"
    lim = client.get(f"{API}/limits").json()
    client.put(f"{API}/limits", json={**{i["key"]: i["value"] for i in lim["items"]}, "confirm": True})
    client.post(
        f"{API}/journal",
        json={"title": "Fondo de liquidez", "decision_date": (date.today() - timedelta(days=100)).isoformat(), "why": "a", "expected": "b", "exit_condition": "c"},
    )
    act = client.get(f"{API}/today").json()["primary_action"]
    assert act["code"] == "revisar_diario" and "Fondo de liquidez" in act["text"]


def test_aislamiento_entre_identidades(client):
    gid = client.post(f"{API}/goals", json={"name": "Mío", "target_amount": "1000", "target_date": "2030-01-01"}).json()["id"]
    other = {"Authorization": f"Bearer {make_token(sub=str(uuid.uuid4()))}"}
    assert client.get(f"{API}/goals", headers=other).json() == []
    assert client.delete(f"{API}/goals/{gid}", headers=other).status_code == 404


def test_auditoria_registra_cambios(client, database):
    client.put(f"{API}/profile", json={"detail_mode": "avanzado"})
    u = make_url(database["owner_url"])
    with psycopg.connect(host=u.host, port=u.port, user=u.username, password=u.password, dbname=u.database) as c:
        rows = c.execute("SELECT action, entity FROM audit_logs ORDER BY id").fetchall()
    assert ("actualizar", "investor_profiles") in rows


def test_glosario_y_estado(client):
    g = client.get(f"{API}/glossary").json()
    keys = {t["key"] for t in g["terms"]}
    assert {"cdt", "tasa_ea", "gmf", "fogafin", "maxima_caida", "puntuacion_vs_probabilidad"} <= keys
    st = client.get(f"{API}/system/status").json()
    assert st["database"] == "ok" and "withholding_rate_cdt" in st["parameters_pending"]


def test_primera_visita_con_peticiones_simultaneas(client):
    """La pantalla de inicio pide varias cosas a la vez; crear el perfil no debe fallar por concurrencia."""
    from concurrent.futures import ThreadPoolExecutor

    headers = {"Authorization": f"Bearer {make_token(sub=str(uuid.uuid4()))}"}
    with ThreadPoolExecutor(max_workers=6) as pool:
        codes = list(pool.map(lambda p: client.get(f"{API}{p}", headers=headers).status_code, ["/today", "/system/status", "/me", "/portfolio/summary", "/limits", "/profile"]))
    assert codes == [200] * 6
