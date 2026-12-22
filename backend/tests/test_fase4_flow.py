"""Fase 4 de punta a punta: velas, señales, práctica, candados y guía de criptomonedas. La red se reemplaza por datos inventados."""
import math
import re
import time
from datetime import date, datetime, timedelta, timezone

import psycopg
import pytest

from app.core import db as core_db
from app.core.config import get_settings
from app.providers import binance, coingecko
from app.providers.base import ProviderError
from app.quant.strategies import TIMEFRAMES, Bars
from app.services import etf_service, jobs, lab_data
from tests.test_fase2_flow import API, _ready_user, _sql, _step, bogota_today, fuentes  # noqa: F401
from tests.test_fase3_flow import _green, _lessons

FIVE = 300
PHASE = 2.0  # aquí el salto de `_breakout` activa solo la ruptura


class Exchange:
    """Precio inventado con ondas suaves; `jumps` son saltos permanentes en un momento dado."""

    def __init__(self):
        left = FIVE - time.time() % FIVE
        if left < 20:  # que la vela de 5 minutos no cambie a mitad de la prueba
            time.sleep(left + 0.5)
        self.now = datetime.now(timezone.utc)
        self.last = int(self.now.timestamp()) // FIVE * FIVE  # cierre de la última vela de 5 minutos
        self.jumps: list[tuple[int, float]] = []
        self.gecko: float | None = 1.0
        self.down = False

    def price(self, t: float) -> float:
        x = t - self.last  # relativo a la última vela: las de 5 minutos salen iguales a cualquier hora del día
        v = 60_000 * (1 + 0.3 * math.sin(x / (200 * 86_400))) * (1 + 0.01 * math.sin(x / 1500 + PHASE))
        for at, factor in self.jumps:
            v *= factor if t > at else 1
        return v

    def candles(self, symbol, timeframe, since, now=None, client=None):
        if self.down:
            raise ProviderError("Binance no respondió")
        step, out = TIMEFRAMES[timeframe], Bars([], [], [], [], [], [])
        t = -(-since // step) * step
        while t + step <= now and len(out.t) < binance.PAGE:
            o, c = self.price(t), self.price(t + step)
            busy = any(t < at + 1 <= t + step for at, _ in self.jumps)
            for column, value in zip((out.t, out.o, out.h, out.l, out.c, out.v), (t, o, max(o, c) * 1.005, min(o, c) * 0.995, c, 50.0 if busy else 10.0)):
                column.append(value)
            t += step
        return out

    def ticker(self, symbol, client=None):
        if self.down:
            raise ProviderError("Binance no respondió")
        return self.price(max([self.last, *(at + 1 for at, _ in self.jumps)]))

    def quotes(self, client=None):
        if self.gecko is None:
            raise ProviderError("CoinGecko está recibiendo demasiadas consultas; se intentará más tarde")
        return [coingecko.Quote(s, self.now, self.ticker(s) * self.gecko, 1e12, i + 1, 0.01) for i, s in enumerate(coingecko.IDS)]


@pytest.fixture()
def bolsa(monkeypatch, fuentes):  # noqa: F811
    x = Exchange()
    monkeypatch.setattr(binance, "candles", x.candles)
    monkeypatch.setattr(binance, "ticker", x.ticker)
    monkeypatch.setattr(coingecko, "quotes", x.quotes)
    monkeypatch.setattr(etf_service, "trm_history", lambda: [(date(2015, 1, 1), 3400.0)])
    monkeypatch.setattr(lab_data, "FIRST", int((x.now - timedelta(days=1500)).timestamp()) // 86_400 * 86_400)
    monkeypatch.setitem(lab_data.RETENTION, "1h", 60)
    return x


def _run(now=None):
    with core_db._session_factory()() as s:
        return jobs.tick(s, get_settings(), now)


def _enable(client):
    r = client.put(f"{API}/lab/settings", json={"enabled": True, "acknowledged": True})
    assert r.status_code == 200 and r.json()["enabled"] is True


def _practice(client, expect=201, **over):
    body = {"symbol": "BTC", "amount": "200000", "stop": 1000, "reason": "Quiero ver cómo se comporta"} | over
    r = client.post(f"{API}/lab/practices", json=body)
    assert r.status_code == expect, r.text
    return r.json()


def _prepared(client, database):
    """Lección, 30 días y cinco prácticas terminadas."""
    _lessons(client)
    for _ in range(5):
        p = _practice(client, amount="10000")
        assert client.post(f"{API}/lab/practices/{p['id']}/close").json()["status"] == "manual"
    _sql(database, "UPDATE practice_positions SET opened_at = opened_at - interval '31 days'")


# ---------- Datos ----------
def test_apagado_no_consulta_nada(client, bolsa, database):
    _run()
    assert _sql(database, "SELECT count(*) FROM candles")[0][0] == 0
    o = client.get(f"{API}/lab").json()
    assert o["enabled"] is False and o["coins"] == [] and o["locks"]["crypto_guide"]["open"] is False
    assert client.get(f"{API}/lab/signals").status_code == 409
    assert client.put(f"{API}/lab/settings", json={"enabled": True}).status_code == 400  # exige aceptar


def test_llena_la_historia_y_no_repite(client, bolsa, database):
    _enable(client)
    assert _run()["failed"] == 0
    rows = {(s, t): n for s, t, n in _sql(database, "SELECT symbol, timeframe, count(*) FROM candles GROUP BY 1, 2")}
    assert set(rows) == {(s, t) for s in ("BTC", "ETH") for t in TIMEFRAMES}
    assert rows["BTC", "1d"] in (1500, 1501) and rows["BTC", "5m"] in (8639, 8640)
    total = sum(rows.values())
    _run()
    assert _sql(database, "SELECT count(*) FROM candles")[0][0] == total
    c = client.get(f"{API}/lab").json()["coins"][0]
    assert c["symbol"] == "BTC" and c["loading"] == [] and c["status"] == "casi_en_vivo" and c["price"] > 0
    assert c["market"]["check"] == "coincide" and all(f["direction"] for f in c["timeframes"])
    chart = client.get(f"{API}/lab/chart", params={"symbol": "BTC", "timeframe": "4h"}).json()
    assert len(chart["candles"]) == 180 == len(chart["lines"]["ema200"]) and chart["reading"]["text"]["lines"] and chart["source"]
    assert client.get(f"{API}/lab/chart", params={"symbol": "BTC", "timeframe": "2h"}).status_code == 422
    b = client.get(f"{API}/lab/backtests", params={"symbol": "BTC"}).json()
    items = {f["key"]: f["items"] for f in b["timeframes"]}
    assert len(items["4h"]) == 3 and items["1h"] == []
    x = items["4h"][0]
    assert x["cop"]["cdt"] > 0 and x["verdict_label"] and x["curve"] and x["hold"]["max_drawdown"] > 0


def test_recupera_huecos(client, bolsa, database):
    _enable(client)
    with core_db._session_factory()() as s:
        lab_data.sync(s, "BTC", "5m", bolsa.now - timedelta(hours=5))
    _run()
    gaps = _sql(database, "SELECT count(*) FROM (SELECT open_time - lag(open_time) OVER (PARTITION BY symbol ORDER BY open_time) AS g FROM candles WHERE timeframe = '5m') x WHERE g <> interval '5 minutes'")
    assert gaps[0][0] == 0


def test_historia_a_medias_no_se_lee_como_actual(client, bolsa, database):
    _enable(client)
    _run()
    _sql(database, "DELETE FROM candles WHERE timeframe = '4h' AND open_time > now() - interval '400 days'")
    o = client.get(f"{API}/lab").json()["coins"][0]
    frames = {f["key"]: f for f in o["timeframes"]}
    assert frames["4h"]["direction"] is None and frames["1d"]["direction"] and "4h" in o["loading"]
    c = client.get(f"{API}/lab/chart", params={"symbol": "BTC", "timeframe": "4h"}).json()
    assert c["stale"] is True and c["reading"] is None and len(c["candles"]) == 180


def test_binance_caida_conserva_lo_guardado(client, bolsa, database):
    _enable(client)
    _run()
    bolsa.down = True
    _sql(database, "DELETE FROM candles WHERE timeframe = '5m' AND open_time > now() - interval '3 hours'")
    r = client.post(f"{API}/lab/refresh", json={"symbol": "BTC"})
    assert r.status_code == 503 and "último dato guardado" in r.json()["detail"]["message"]
    assert client.get(f"{API}/lab").json()["coins"][0]["status"] == "desactualizada"
    assert _practice(client, 503)["detail"]["code"] == "source_down"
    bolsa.down = False
    assert client.post(f"{API}/lab/refresh", json={"symbol": "BTC"}).json()["stored"] >= 35


# ---------- Señales ----------
def _breakout(bolsa):
    bolsa.jumps.append((bolsa.last - 1, 1.04))  # la última vela de 5 minutos rompe el máximo con volumen


def test_senal_nace_y_termina_hacia_adelante(client, bolsa, database):
    _enable(client)
    _breakout(bolsa)
    _run()
    s = [x for x in client.get(f"{API}/lab/signals").json()["open"] if x["timeframe"] == "5m" and x["symbol"] == "BTC"]
    assert len(s) == 1 and s[0]["strategy"] == "ruptura" and s[0]["active"] is True
    s = s[0]
    assert s["stop"] < s["zone_low"] <= s["price"] <= s["zone_high"] < s["target"] and s["backtest"]["label"] == "Sin prueba con historia"
    assert not re.search(r"\{\w+\}", s["why"]) and s["risks"]
    n = _sql(database, "SELECT count(*) FROM signals")[0][0]
    _run()
    assert _sql(database, "SELECT count(*) FROM signals")[0][0] == n  # no se repite

    p = _practice(client, signal_id=s["id"], stop=None)
    assert p["stop"] == s["stop"] and p["target"] == s["target"] and p["worst_cop"] < 0
    bolsa.jumps.append((bolsa.last + 1200, 1.2))
    _run(bolsa.now + timedelta(minutes=45))
    h = client.get(f"{API}/lab/signals").json()
    done = next(x for x in h["closed"] if x["id"] == s["id"])
    assert done["status"] == "objetivo" and done["result"] > 0 and done["exit_price"] == pytest.approx(s["target"])
    assert h["history"]["closed"] >= 1 and h["history"]["needed"] == 30
    p = client.get(f"{API}/lab/practices").json()["items"][0]
    assert p["status"] == "objetivo" and p["result_cop"] > 0


def test_no_emite_si_las_fuentes_no_coinciden(client, bolsa, database):
    _enable(client)
    _breakout(bolsa)
    bolsa.gecko = 1.05
    _run()
    assert _sql(database, "SELECT count(*) FROM signals")[0][0] == 0
    assert client.get(f"{API}/lab").json()["coins"][0]["market"]["check"] == "difiere"


def test_sin_segunda_fuente_lo_avisa(client, bolsa):
    _enable(client)
    _breakout(bolsa)
    bolsa.gecko = None
    _run()
    s = client.get(f"{API}/lab/signals").json()["open"]
    assert s and any("segunda fuente" in x for x in s[0]["risks"])


def test_lo_emitido_no_se_puede_cambiar(client, bolsa, database):
    """La base impide reescribir una señal: solo se anota su desenlace."""
    _enable(client)
    _breakout(bolsa)
    _run()
    url = database["app_url"].replace("postgresql+psycopg", "postgresql")
    with psycopg.connect(url, autocommit=True) as c:
        for q in ("UPDATE signals SET price = 1", "UPDATE signals SET stop = 1", "DELETE FROM signals", "UPDATE practice_positions SET entry_price = 1", "UPDATE backtest_results SET result = '{}'"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                c.execute(q)


# ---------- Práctica ----------
def test_practica_con_dinero_ficticio(client, bolsa):
    assert client.post(f"{API}/lab/practices", json={"symbol": "BTC", "amount": "1000", "stop": 1, "reason": "prueba"}).status_code == 409
    _enable(client)
    _run()
    assert "ficticio" in _practice(client, 400, amount="2000000")["detail"]["message"]
    assert _practice(client, 400, stop=None)["detail"]["code"] == "missing_stop"
    assert _practice(client, 400, stop=9e6)["detail"]["code"] == "bad_stop"
    assert _practice(client, 400, target=2000)["detail"]["code"] == "bad_target"
    _practice(client, 422, reason="")
    p = _practice(client)
    items = client.get(f"{API}/lab/practices").json()
    assert items["balance"]["in_use"] == 200_000 and items["items"][0]["now"]["result"] < 0  # los costos ya cuentan
    assert client.put(f"{API}/lab/practices/{p['id']}/note", json={"lesson": "Aprendí algo"}).status_code == 409
    done = client.post(f"{API}/lab/practices/{p['id']}/close").json()
    assert done["status"] == "manual" and done["result_cop"] < 0
    assert client.put(f"{API}/lab/practices/{p['id']}/note", json={"lesson": "Los costos pesan"}).json()["lesson"] == "Los costos pesan"
    assert client.get(f"{API}/lab").json()["practice"]["free"] == 1_000_000 + done["result_cop"]
    assert client.get(f"{API}/portfolio/positions").json() == []  # nunca se mezcla con lo real


# ---------- Candados ----------
def test_nivel_intermedio_exige_preparacion(client, bolsa, database):
    _enable(client)
    _run()
    body = {"experience_level": "intermedio", "acknowledge_level_change": True}
    r = client.put(f"{API}/profile", json=body)
    assert r.status_code == 409 and "Criptoactivos y fraudes" in r.json()["detail"]["message"]
    _prepared(client, database)
    locks = client.get(f"{API}/lab").json()["locks"]
    assert locks["crypto_guide"]["open"] is True and locks["intermediate"]["open"] is False
    assert client.put(f"{API}/profile", json=body).status_code == 409  # falta historial hacia adelante
    _sql(database, """INSERT INTO signals (symbol, timeframe, strategy, version, params, candle_time, emitted_at, price, zone_low, zone_high, stop, target,
        valid_until, expires_at, context, source, status, checked_to, closed_at, exit_price, result)
        SELECT 'BTC', '5m', 'ruptura', 1, '{}', now() - i * interval '3 days', now() - i * interval '3 days', 100, 99, 101, 95, 110, now(), now(), '{}', 'prueba',
        'salida', now(), now(), 95, -0.05 FROM generate_series(1, 31) i""")
    r = client.put(f"{API}/profile", json=body)
    assert r.status_code == 200 and r.json()["experience_level"] == "intermedio"


def _guide(client, database, **over):
    asset = str(_sql(database, "SELECT id FROM assets WHERE symbol = 'BTC'")[0][0])
    body = {"product_type": "cripto", "asset_id": asset, "amount": "500000", "platform": "Plataforma de prueba", "costs": {"commission": 0.01, "fx_spread": 0.01, "custody_year": 0}}
    return client.post(f"{API}/guides", json=body | over)


def test_guia_cripto_completa(client, bolsa, database):
    _enable(client)
    _run()
    _run()  # la historia en pesos se calcula en la pasada siguiente a tener las velas
    _green(client)
    r = _guide(client, database)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "lab_locked"
    _prepared(client, database)
    assert _guide(client, database, platform=None).status_code == 400
    r = _guide(client, database)
    assert r.status_code == 201, r.text
    gid = r.json()["id"]
    for n in range(1, 4):
        _step(client, gid, n)
    g = _step(client, gid, 4)
    numbers = g["steps"][3]["content"]
    assert numbers["worst_amount"] == -500_000 and len(numbers["scenarios"]) == 3
    g = _step(client, gid, 5)
    text = str(g["steps"][4:6])
    assert "Superintendencia Financiera no vigila" in text and "seguro de depósitos" in text
    _step(client, gid, 6, [c["key"] for c in g["steps"][5]["content"]["confirmations"]])
    for q, a in {"perdida": "b", "vigilancia": "c", "caida": "a"}.items():
        assert client.post(f"{API}/guides/{gid}/quiz", json={"question": q, "option": a}).json()["correct"] is True
    _step(client, gid, 7)
    hours = _sql(database, "SELECT extract(epoch FROM reflection_until - now()) / 3600 FROM decision_guides")[0][0]
    assert 71 < hours <= 72
    _sql(database, "UPDATE decision_guides SET reflection_until = now() - interval '1 minute'")
    g = _step(client, gid, 8)
    assert not re.search(r"\{\w+\}", str(g).replace("{}", ""))
    _step(client, gid, 9, [str(i) for i in range(len(g["steps"][8]["content"]["items"]))])
    price = float(_sql(database, "SELECT close FROM price_history h JOIN assets a ON a.id = h.asset_id WHERE a.symbol = 'BTC' ORDER BY as_of DESC LIMIT 1")[0][0])
    units = round(490_000 / price / 3405.82, 8)
    body = {"amount": "500000", "start_date": str(bogota_today()), "units": f"{units:.8f}"}
    r = client.post(f"{API}/guides/{gid}/register", json=body)
    assert r.status_code == 201, r.text
    p = client.get(f"{API}/portfolio/positions").json()[0]
    assert p["product_type"] == "cripto" and float(p["current_value"]) == pytest.approx(490_000, rel=0.01)

    # Una caída fuerte muestra el plan escrito, sin sugerir poner más dinero.
    assert client.get(f"{API}/portfolio/summary").json()["speculative_plans"] == []
    _sql(database, "UPDATE portfolio_positions SET current_value = 200000")
    plan = client.get(f"{API}/portfolio/summary").json()["speculative_plans"][0]
    assert plan["change"] == -0.6 and plan["exit_condition"] and plan["why"]


@pytest.mark.parametrize("ready,over,words", [(_green, {"amount": "4000000"}, "límite especulativo"), (_ready_user, {}, "semáforo")])
def test_guia_cripto_respeta_limites(client, bolsa, database, ready, over, words):
    _enable(client)
    _run()
    _run()  # la historia en pesos se calcula en la pasada siguiente a tener las velas
    ready(client)
    _prepared(client, database)
    r = _guide(client, database, **over)
    assert r.status_code == 201, r.text
    gid = r.json()["id"]
    _step(client, gid, 1)
    _step(client, gid, 2)
    assert words in _step(client, gid, 3, expect=409)["detail"]["message"]


def test_cripto_no_aparece_entre_las_oportunidades(client, bolsa):
    _enable(client)
    _run()
    assert "BTC" not in client.get(f"{API}/opportunities").text
    r = client.post(f"{API}/opportunities/stocks", json={"symbol": "BTC"})
    assert r.status_code in (400, 404, 409, 422, 503)
