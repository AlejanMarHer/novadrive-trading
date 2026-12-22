"""Motor del laboratorio: indicadores contra TA-Lib, estrategias sin mirar el futuro, simulador, adaptadores."""
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

from app.providers import binance, coingecko
from app.providers.base import ProviderError
from app.quant import backtest as bt
from app.quant import indicators as ind
from app.quant.crypto import crypto_metrics
from app.quant.funds import HistoryError
from app.quant.strategies import STRATEGIES, WARMUP, Bars, Costs, Setup, default_params, find_setups, reading, setup_at

FREE = Costs(0, 0)


def walk(n: int, seed: int = 7, step: int = 14_400, vol: float = 0.012) -> Bars:
    """Serie inventada pero repetible, solo para probar las reglas."""
    rng, price = random.Random(seed), 100.0
    b = Bars([], [], [], [], [], [])
    for i in range(n):
        o = price
        price *= math.exp(rng.gauss(0.0004, vol))
        hi, lo = max(o, price) * (1 + rng.random() * vol / 2), min(o, price) * (1 - rng.random() * vol / 2)
        for column, value in zip((b.t, b.o, b.h, b.l, b.c, b.v), (i * step, o, hi, lo, price, 100 * (0.5 + rng.random()))):
            column.append(value)
    return b


def flat(rows: list[tuple[float, float, float, float]]) -> Bars:
    o, h, lo, c = map(list, zip(*rows))
    return Bars([i * 300 for i in range(len(rows))], o, h, lo, c, [1.0] * len(rows))


# ---------- Indicadores ----------
def test_indicadores_coinciden_con_talib():
    """Valores de referencia calculados con TA-Lib 0.8.4 sobre las mismas 80 velas."""
    d = json.loads((Path(__file__).parent / "fixtures" / "indicadores_talib.json").read_text())
    h, lo, c, ref = d["high"], d["low"], d["close"], d["at79"]
    line, signal = ind.macd(c)
    low, _, up = ind.bollinger(c)
    ours = {
        "sma20": ind.sma(c, 20), "ema20": ind.ema(c, 20), "rsi": ind.rsi(c), "macd": line, "macd_signal": signal, "atr": ind.atr(h, lo, c),
        "adx": ind.adx(h, lo, c), "bb_low": low, "bb_high": up,
    }
    for name, series in ours.items():
        assert series[79] == pytest.approx(ref[name], abs=1e-5), name
        assert series[0] is None  # sin datos suficientes no se inventa un valor


def test_soportes_y_estructura():
    x = [10, 11, 12, 13, 12, 11, 10, 9, 10, 11, 12, 13.02, 12, 11, 10, 9.01, 10, 11, 11.5]
    points = ind.pivots(x, x)
    assert [p[1] for p in points] == ["alto", "bajo", "alto", "bajo"]
    lv = ind.levels(points, 11.5, 0.1)
    assert lv["support"][0]["touches"] == 2 and lv["resistance"][0]["touches"] == 2


# ---------- Estrategias ----------
@pytest.mark.parametrize("key", STRATEGIES)
def test_no_mira_el_futuro(key):
    """Con la serie recortada en cada punto se detecta exactamente lo mismo que con la serie completa."""
    b, s, p = walk(900), STRATEGIES[key], default_params(key)
    full = find_setups(b, s, p, FREE)
    assert full, "la serie de prueba debe producir señales"
    for i in [*list(full)[:6], 500, 700]:
        cut = Bars(*(x[: i + 1] for x in (b.t, b.o, b.h, b.l, b.c, b.v)))
        assert setup_at(cut, i, s, p, FREE) == full.get(i)
    assert all(x.stop < x.price < x.target for x in full.values())


def test_costos_altos_descartan_la_senal():
    b, s = walk(900), STRATEGIES["retroceso"]
    assert find_setups(b, s, default_params("retroceso"), FREE)
    assert not find_setups(b, s, default_params("retroceso"), Costs(0.05, 0.05))
    assert setup_at(b, WARMUP - 1, s, default_params("retroceso"), FREE) is None


def test_lectura_completa():
    r = reading(walk(400))
    assert r["direction"] in ("alcista", "bajista", "lateral") and r["strength"] in ("fuerte", "moderada", "debil")
    assert r["atr_pct"] > 0 and 0 <= r["rsi"] <= 100


# ---------- Simulador ----------
@pytest.mark.parametrize("bar,expected", [
    ((100, 111, 94, 100), (95, "salida")),  # tocó los dos: cuenta el peor
    ((90, 92, 88, 91), (90, "salida")),  # abrió por debajo de la salida
    ((100, 111, 99, 110), (110, "objetivo")),
    ((100, 105, 98, 101), None),
])
def test_reglas_de_salida(bar, expected):
    o, h, lo, _ = bar
    out = bt.check_exit(o, h, lo, 95, 110)
    assert (out and (out.price, out.reason)) == expected


def test_costos_siempre_restan():
    c = Costs(0.001, 0.0005)
    assert bt.net_result(100, 100, c) == pytest.approx(-0.003, abs=1e-5)
    assert bt.net_result(100, 110, FREE) == pytest.approx(0.1)


def test_simulacion_entra_en_la_vela_siguiente():
    b = flat([(100, 100, 100, 100), (101, 103, 100, 102), (102, 112, 101, 111), (111, 111, 111, 111)])
    trades, equity = bt.simulate(b, {0: Setup(0, 100, 95, 110)}, FREE, 10, 0, 4)
    assert [(t.entry_index, t.exit_index, t.entry, t.exit, t.reason) for t in trades] == [(1, 2, 101, 110, "objetivo")]
    assert len(equity) == 4 and equity[0] == 1 and equity[-1] == pytest.approx(110 / 101)


def test_medidas():
    assert bt.drawdown([1.2, 0.9, 1.1]) == pytest.approx(0.25)
    s = bt.trade_stats([0.1, -0.05, -0.05, 0.04])
    assert s["win_rate"] == 0.5 and s["profit_factor"] == pytest.approx(1.4) and s["expectancy"] == pytest.approx(0.01)
    assert bt.trade_stats([])["win_rate"] is None


@pytest.mark.parametrize("trades,total,sharpe,expected", [
    (29, 5, 2, "insuficiente"), (40, -0.1, 0, "perdio"), (40, 0.1, 0.2, "peor_que_mantener"), (40, 0.1, 0.9, "gano_menos_con_menos_susto"), (40, 2, 1, "gano_mas"),
])
def test_veredictos(trades, total, sharpe, expected):
    assert bt.verdict({"trades": trades, "total_return": total, "sharpe": sharpe}, {"total_return": 1.0, "sharpe": 0.5}) == expected


def test_walk_forward_solo_usa_el_pasado():
    """Cambiar el futuro no altera los parámetros ni los resultados de los tramos anteriores."""
    n = WARMUP + 730 * 6 + 180 * 6 * 3
    a = walk(n)
    b = Bars(*(list(x) for x in (a.t, a.o, a.h, a.l, a.c, a.v)))
    cut = WARMUP + 730 * 6 + 180 * 6 * 2
    for i in range(cut, n):
        for column in (b.o, b.h, b.l, b.c):
            column[i] *= 0.5
    ra, rb = (bt.walk_forward(x, STRATEGIES["tendencia"], "4h", Costs()) for x in (a, b))
    assert len(ra["folds"]) == 3 and ra["folds"][:2] == rb["folds"][:2]
    assert ra["curve"][0][0] == ra["from"] and len(ra["curve"]) <= bt.CURVE_POINTS
    assert bt.walk_forward(walk(1000), STRATEGIES["tendencia"], "4h", Costs()) is None


def test_seguimiento_hacia_adelante():
    b = flat([(100, 120, 50, 100), (100, 101, 99, 100), (100, 111, 99, 110)])
    assert bt.follow(b, 300, 100, 95, 110, FREE)["reason"] == "objetivo"  # ignora la vela anterior a la emisión
    assert bt.follow(b, 300, 100, 95, 130, FREE) is None
    assert bt.follow(b, 300, 100, 95, 130, FREE, until=600) == {"at": 600, "price": 100, "reason": "tiempo", "result": 0}


# ---------- Historia en pesos ----------
def test_historia_en_pesos():
    start, trm = date(2020, 1, 1), [(date(2019, 1, 1), 4000.0)]
    days = [(start + timedelta(days=i), 100 * (1 + 0.5 * math.sin(i / 200))) for i in range(1500)]
    m = crypto_metrics(days, trm)
    assert m["pessimistic"] < m["base"] < m["optimistic"] and 0 < m["losing_share"] < 1 and m["max_drawdown"] < -0.5
    with pytest.raises(HistoryError):
        crypto_metrics(days[:900], trm)
    with pytest.raises(HistoryError):
        crypto_metrics(days[:500] + days[520:], trm)


# ---------- Adaptadores ----------
def _client(status=200, body=None, headers=None, seen=None):
    def handle(request):
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=body, headers=headers or {})
    return httpx.Client(transport=httpx.MockTransport(handle))


def _kline(t, o=100, h=110, lo=90, c=105):
    return [t * 1000, str(o), str(h), str(lo), str(c), "12.5", 0, "0", 1, "0", "0", "0"]


def test_binance_descarta_la_vela_en_curso():
    seen = []
    b = binance.candles("BTC", "5m", 0, 700, _client(body=[_kline(0), _kline(300), _kline(600)], seen=seen))
    assert b.t == [0, 300] and b.c == [105, 105]
    assert seen[0].url.host == "data-api.binance.vision" and seen[0].url.params["symbol"] == "BTCUSDT"


@pytest.mark.parametrize("row", [_kline(0, lo=101), _kline(0, h=100), _kline(7), [0, "x"]])
def test_binance_rechaza_velas_incoherentes(row):
    with pytest.raises(ProviderError):
        binance.candles("BTC", "5m", 0, 700, _client(body=[row]))


def test_binance_respeta_bloqueos_y_cupos():
    with pytest.raises(binance.RegionBlocked):
        binance.ticker("BTC", _client(451, {}))
    with pytest.raises(binance.Throttled) as e:
        binance.ticker("BTC", _client(429, {}, {"retry-after": "17"}))
    assert e.value.retry_after == 17
    with pytest.raises(binance.Throttled):
        binance.ticker("BTC", _client(200, {"price": "1"}, {"x-mbx-used-weight-1m": "5000"}))
    assert binance.ticker("ETH", _client(200, {"price": "3000.5"})) == 3000.5
    with pytest.raises(ProviderError):
        binance.ticker("ETH", _client(200, {"price": "0"}))


def test_coingecko(monkeypatch):
    monkeypatch.setattr(coingecko, "get_settings", lambda: type("S", (), {"coingecko_api_key": ""})())
    row = {"id": "bitcoin", "current_price": 60000, "market_cap": 1.2e12, "market_cap_rank": 1, "price_change_percentage_24h": -2.5, "last_updated": "2026-12-22T10:00:00.000Z"}
    seen = []
    q = coingecko.quotes(_client(body=[row], seen=seen))
    assert [x.symbol for x in q] == ["BTC"] and q[0].change_24h == -0.025 and q[0].as_of.tzinfo is not None
    assert "x-cg-demo-api-key" not in seen[0].headers
    for bad in (_client(429, {}), _client(500, {}), _client(body=[]), _client(body=[row | {"current_price": None}])):
        with pytest.raises(ProviderError):
            coingecko.quotes(bad)
