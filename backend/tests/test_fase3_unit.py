"""Fase 3 sin base de datos: medidas de ETF, puntuación, validador de la IA y lectura de las fuentes.

Las cifras de la SEC son reales (dominio público). Las de precios son inventadas con el formato de la fuente.
"""
import json
import logging
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

from app.ai.base import LLMError
from app.ai.gemini import Gemini
from app.ai.validator import problems
from app.core.config import get_settings
from app.providers import alphavantage, edgar
from app.providers.base import ProviderError
from app.quant.comparison import Peer, compare, reference_for
from app.quant.etf import Costs, Week, etf_metrics, etf_outcome, last_split, to_cop
from app.quant.funds import HistoryError
from app.quant.scoring import WEIGHTS, combine, score_cdt, score_fundamentals, score_market_asset

FIX = Path(__file__).parent / "fixtures"
SAMPLE = json.loads((FIX / "alphavantage.json").read_text())
TODAY = date(2026, 12, 22)


def weeks(n: int, growth: float = 0.08, start: date = date(2006, 1, 6), dip: tuple[int, int, float] | None = None, dividend: float = 0.0) -> list[Week]:
    out = []
    for i in range(n):
        v = 100 * (1 + growth) ** (i / 52)
        if dip and dip[0] <= i < dip[1]:
            v *= 1 + dip[2]
        out.append(Week(start + timedelta(weeks=i), v, v, 50_000_000, dividend * v if i % 13 == 0 else 0.0))
    return out


FLAT_TRM = [(date(2005, 1, 1), 4000.0)]


# ---------- Medidas ----------
def test_medidas_con_crecimiento_constante():
    m = etf_metrics(weeks(1000, dividend=0.005), FLAT_TRM, 8)
    five = 1.08 ** (261 / 52) - 1
    assert m["pessimistic"] == m["base"] == m["optimistic"] == pytest.approx(five, abs=1e-5)
    assert m["losing_share"] == 0 and m["max_drawdown"] == 0 and m["volatility"] == pytest.approx(0, abs=1e-5)
    assert m["return_1y"] == pytest.approx(0.08, abs=1e-5) and m["windows"] == 1000 - 261
    assert m["dividend_yield"] == pytest.approx(0.02, abs=0.001)  # cuatro pagos de 0,5 % al año
    assert m["last_split"] is None and m["traded_usd"] > 1e8


def test_la_peor_caida_y_el_dolar_cuentan():
    h = weeks(1000, dip=(400, 420, -0.4))
    m = etf_metrics(h, FLAT_TRM, 8)
    assert m["max_drawdown"] == pytest.approx(-0.4, abs=0.005) == m["max_drawdown_usd"]
    # Si el dólar cae a la mitad en el año final, en pesos se pierde aunque en dólares se gane.
    trm = FLAT_TRM + [(h[-20].day, 2000.0)]
    m = etf_metrics(h, trm, 8)
    assert m["return_1y"] < -0.4 < 0 < m["return_1y_usd"] and m["max_drawdown"] < -0.45


def test_trm_usa_la_que_regia_ese_dia():
    usd = [(date(2024, 1, 5), 10.0), (date(2024, 1, 12), 10.0)]
    assert to_cop(usd, [(date(2024, 1, 6), 4000.0)]) == [(date(2024, 1, 12), 40000.0)]
    assert to_cop(usd, [(date(2024, 1, 1), 4000.0), (date(2024, 1, 12), 5000.0)])[-1][1] == 50000.0


def test_historia_corta_o_con_huecos_no_se_usa():
    with pytest.raises(HistoryError, match="pedimos al menos 8"):
        etf_metrics(weeks(300), FLAT_TRM, 8)
    h = weeks(1000)
    with pytest.raises(HistoryError, match="huecos"):
        etf_metrics(h[:500] + h[510:], FLAT_TRM, 8)


def test_detecta_division_pero_no_dividendos():
    h = weeks(30, dividend=0.01)
    assert last_split(h) is None
    halved = [w if i < 20 else Week(w.day, w.close / 10, w.adjusted, w.volume, w.dividend / 10) for i, w in enumerate(h)]
    assert last_split(halved) == h[20].day


def test_resultado_neto_a_mano():
    o = etf_outcome(1_000_000, 0.5, Costs(), 0.0, 0.3, 0.15, 0.0)
    assert o.final_amount == pytest.approx(1_425_000) and o.taxes == pytest.approx(75_000) and o.costs == 0
    o = etf_outcome(1_000_000, 0.0, Costs(commission=0.01), 0.0, 0.3, 0.15, 0.05)
    assert o.final_amount == pytest.approx(980_100) and o.taxes == 0  # una pérdida no paga impuesto de ganancia
    assert o.real_gain == pytest.approx(980_100 / 1.05**5 - 1_000_000)
    with_costs = etf_outcome(1_000_000, 0.5, Costs(0.005, 0.01, 0.002), 0.02, 0.3, 0.15, 0.05)
    assert with_costs.final_amount == pytest.approx(1_000_000 + 500_000 - with_costs.costs - with_costs.taxes)


# ---------- Puntuación ----------
def test_puntuacion_reparte_pesos_y_baja_confianza():
    assert sum(WEIGHTS.values()) == 100
    full = combine(dict.fromkeys(WEIGHTS, 80.0))
    assert full.total == 80 and full.category == "interesante" and full.confidence == "alta"
    partial = combine({"rentabilidad": 100.0, "riesgo": 0.0})
    assert partial.total == round(20 / 45 * 100) and partial.confidence == "baja"
    assert next(c for c in partial.criteria if c["key"] == "costos")["points"] is None


def test_mas_riesgo_da_menos_puntos():
    m = etf_metrics(weeks(1000), FLAT_TRM, 8)
    good = score_market_asset(m, 0.05, 0.0005, True, None, "etf")
    bad = score_market_asset(m | {"max_drawdown": -0.65, "losing_share": 0.3}, 0.05, 0.0005, True, None, "etf")
    assert good.total > bad.total
    assert score_cdt(0.03, 0, True, True, 360, 0.04, True).total > score_cdt(0.03, 5, True, True, 360, 0.04, True).total


def _peer(symbol: str, start: int, category: str = "eeuu", crash: float = 0.4, growth: float = 0.1, broad: bool = True) -> Peer:
    chart = []
    for i in range((2026 - start) * 12):
        day = date(start + i // 12, i % 12 + 1, 28)
        chart.append((day, 100 * (1 + growth) ** (i / 12) * (1 - crash if date(2008, 9, 1) <= day <= date(2009, 3, 31) else 1)))
    worst = -crash if start <= 2007 else 0.0
    return Peer(symbol, category, broad, chart[0][0], worst, chart)


def test_compara_en_los_mismos_anios():
    viejo, joven, otro = _peer("A", 2000), _peer("B", 2011), _peer("C", 2005, "bonos", crash=0.1, growth=0.03)
    r = compare([viejo, joven, otro])
    assert {x.since.year for x in r.values()} == {2011} and {x.risk_since.year for x in r.values()} == {2005}
    assert (r["A"].base, r["A"].losing_share, r["A"].max_drawdown) == (r["B"].base, r["B"].losing_share, r["B"].max_drawdown)
    assert r["B"].reference.symbol == "A" and r["A"].reference is None and r["B"].max_drawdown < -0.35 < r["C"].max_drawdown
    assert compare([joven]) == {}  # nadie vivió la crisis: no hay con qué medir el riesgo


def test_referencia_misma_categoria_o_la_que_mas_cayo():
    peers = [_peer("A", 2000), _peer("E", 2003, "emergentes", crash=0.6), _peer("Q", 1999, "tecnologia", crash=0.8, broad=False)]
    assert reference_for(_peer("B", 2011), peers).symbol == "A"
    assert reference_for(_peer("X", 2011, "internacional"), peers).symbol == "E"  # la más prudente entre los amplios


def test_fundamentales_exige_tres_medidas():
    assert score_fundamentals({"net_margin": 0.2}, 15) is None
    assert score_fundamentals({"net_margin": 0.25, "revenue_growth_3y": 0.15, "debt_to_equity": 0.3}, 10) == 100


# ---------- Validador ----------
FACTS = "- Monto: $1.500.000\n- Mayor caída: 34,5 %\n- Períodos de 5 años\n- Ganancia: $120.000"


@pytest.mark.parametrize("text", [
    "Con $1.500.000 podrías haber visto una baja de 34,5 %.", "En 5 años no está garantizado que ganes.", "No hay nada sin riesgo aquí.",
])
def test_validador_acepta(text):
    assert problems(text, FACTS) == []


@pytest.mark.parametrize("text", [
    "Ganarías $1.600.000.", "La caída fue de 35 %.", "Son 34,5 pesos.", "La caída fue de treinta y cuatro por ciento.", "Perderías la mitad.",
    "Te recomiendo este ETF.", "El precio va a subir.", "Está garantizado.", "Es una inversión sin riesgo.", "Compra ya.", "Es urgente decidir.",
    "Hay alta probabilidad de ganar.", "Mira https://ejemplo.com", "Ganancia de US$120.000.",
])
def test_validador_rechaza(text):
    assert problems(text, FACTS)


# ---------- Alpha Vantage ----------
def client(payload, status=200):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(status, json=payload) if not isinstance(payload, Exception) else (_ for _ in ()).throw(payload)

    c = httpx.Client(transport=httpx.MockTransport(handler))
    c.seen = seen
    return c


@pytest.fixture()
def keys(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "alpha_vantage_api_key", "CLAVE-SECRETA")
    monkeypatch.setattr(s, "sec_edgar_user_agent", "Prueba contacto@ejemplo.com")


def test_lee_la_historia_semanal(keys):
    c = client(SAMPLE["weekly"])
    h = alphavantage.weekly("IBM", TODAY, c)
    assert c.seen[0].url.params["function"] == "TIME_SERIES_WEEKLY_ADJUSTED"
    assert len(h) == 60 and h[0].day < h[-1].day == date(2026, 12, 21) and h[-1].close == 281.44
    assert any(w.dividend > 0 for w in h) and h[0].adjusted < h[0].close
    assert last_split(h) is None
    assert alphavantage.weekly("IBM", date(2026, 12, 20), client(SAMPLE["weekly"]))[-1].day == date(2026, 12, 18)  # nada con fecha futura


def test_lee_cierre_y_divisiones(keys):
    b = alphavantage.quote("IBM", TODAY, client(SAMPLE["quote"]))
    assert (b.day, b.close, b.volume) == (date(2026, 12, 21), 281.44, 5189309)
    s = alphavantage.splits("IBM", date(2000, 1, 1), TODAY, client(SAMPLE["splits"]))
    assert s == [(date(2021, 11, 4), 1.046)]


@pytest.mark.parametrize("payload,status,error,words", [
    ({"Information": "We have detected your API key as CLAVE-SECRETA and our standard API rate limit is 25 requests per day."}, 200, alphavantage.QuotaError, "cupo"),
    ({"Note": "Please consider 1 request per second"}, 200, alphavantage.QuotaError, "cupo"),
    ({"Information": "This is a premium endpoint"}, 200, ProviderError, "plan pago"),
    ({"Error Message": "Invalid API call"}, 200, ProviderError, "no tiene datos"),
    ({"Global Quote": {}}, 200, ProviderError, "no tiene datos"),
    ({"Global Quote": {"05. price": "x"}}, 200, ProviderError, "formato"),
    ({}, 500, ProviderError, "500"),
    (httpx.ConnectError("falló https://x/?apikey=CLAVE-SECRETA"), 200, ProviderError, "no responde"),
])
def test_errores_de_precios_sin_filtrar_la_clave(keys, payload, status, error, words):
    with pytest.raises(error, match=words) as e:
        alphavantage.quote("IBM", TODAY, client(payload, status))
    assert "CLAVE" not in str(e.value) and e.value.__cause__ is None


def test_sin_clave_no_consulta(monkeypatch):
    monkeypatch.setattr(get_settings(), "alpha_vantage_api_key", "")
    c = client(SAMPLE["quote"])
    with pytest.raises(ProviderError, match="Falta la clave"):
        alphavantage.quote("IBM", TODAY, c)
    assert c.seen == [] and not alphavantage.ready()


def test_registro_oculta_la_clave():
    from app.core.logging import setup_logging

    setup_logging()
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING


# ---------- SEC ----------
def test_cifras_reales_de_la_sec(keys):
    c = client(json.loads((FIX / "sec_ko.json").read_text()))
    f = edgar.fundamentals("0000021344", c)
    assert c.seen[0].headers["user-agent"] == "Prueba contacto@ejemplo.com"
    assert f.as_of == date(2025, 12, 31) and f.filed_at == date(2026, 2, 20)
    m = f.metrics
    assert m["revenue"] == 47_941_000_000 and m["net_income"] == 13_107_000_000
    assert m["net_margin"] == pytest.approx(13107 / 47941, abs=1e-6) and m["free_cash_flow"] == (7408 - 2112) * 1_000_000
    assert 0 < m["revenue_growth_3y"] < 0.1 and m["eps_diluted"] > 0
    assert m["debt_to_equity"] is None or 0 < m["debt_to_equity"] < 5
    assert score_fundamentals(m, 24) is not None


def test_sec_busca_empresa_y_exige_identificacion(keys, monkeypatch):
    rows = {"0": {"cik_str": 21344, "ticker": "KO", "title": "COCA COLA CO"}, "1": {"cik_str": 1067983, "ticker": "BRK-B", "title": "BERKSHIRE"}}
    assert edgar.find_company("ko", client(rows)) == edgar.Company("COCA COLA CO", "0000021344")
    assert edgar.find_company("BRK.B", client(rows)).cik == "0001067983"
    assert edgar.find_company("ZZZZ", client(rows)) is None
    with pytest.raises(ProviderError, match="identificación"):
        edgar.find_company("KO", client({}, 403))
    monkeypatch.setattr(get_settings(), "sec_edgar_user_agent", " ")
    c = client(rows)
    with pytest.raises(ProviderError, match="SEC_EDGAR_USER_AGENT"):
        edgar.find_company("KO", c)
    assert c.seen == []


def test_empresa_sin_cifras_de_estados_unidos(keys):
    with pytest.raises(ProviderError, match="formato de Estados Unidos"):
        edgar.fundamentals("1", client({"facts": {"ifrs-full": {}}}))


# ---------- Gemini ----------
OK_GEMINI = {
    "status": "completed", "usage": {"total_input_tokens": 100, "total_output_tokens": 40, "total_thought_tokens": 10},
    "steps": [{"type": "thought", "summary": []}, {"type": "model_output", "content": [{"type": "text", "text": '{"a":1}'}]}],
}


def test_gemini_no_guarda_y_cuenta_lo_que_piensa():
    c = client(OK_GEMINI)
    r = Gemini("CLAVE-SECRETA", "modelo", c).generate("reglas", "datos", {"type": "object"})
    body = json.loads(c.seen[0].content)
    assert body["store"] is False and body["system_instruction"] == "reglas" and "CLAVE" not in str(c.seen[0].url)
    assert (r.text, r.tokens_in, r.tokens_out) == ('{"a":1}', 100, 50)


@pytest.mark.parametrize("payload,status", [
    (OK_GEMINI | {"status": "incomplete"}, 200), ({"error": {"message": "CLAVE-SECRETA"}}, 400), ({}, 200), (OK_GEMINI | {"steps": []}, 200),
    (httpx.ReadTimeout("CLAVE-SECRETA"), 200),
])
def test_gemini_errores_sin_filtrar(payload, status):
    with pytest.raises(LLMError) as e:
        Gemini("CLAVE-SECRETA", "modelo", client(payload, status)).generate("s", "p", {})
    assert "CLAVE" not in str(e.value)
