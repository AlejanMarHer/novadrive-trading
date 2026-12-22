"""Casos hechos a mano para renta fija, fondos y señales de fraude."""
from datetime import date, timedelta

import pytest

from app.quant.fixed_income import cdt_outcome
from app.quant.fraud import fraud_level, fraud_signals
from app.quant.funds import HistoryError, fund_stats, max_drawdown, rolling_returns


def test_cdt_un_anio_al_vencimiento():
    # 10.000.000 al 10 % EA, 365 días: 1.000.000 de intereses; retención 4 % = 40.000.
    o = cdt_outcome(10_000_000, 0.10, 365, 0.04, inflation=0.06)
    assert (o.gross_interest, o.withholding, o.final_amount, o.net_gain) == (1_000_000, 40_000, 10_960_000, 960_000)
    assert o.net_ea == pytest.approx(0.096)
    # 10.960.000 / 1,06 = 10.339.622,64 → ganancia real 339.623
    assert o.real_gain == 339_623
    assert o.real_ea == pytest.approx(1.096 / 1.06 - 1)


def test_cdt_180_dias_con_4x1000():
    # (1,12)^(180/365) − 1 = 5,7475 %: 5.000.000 → 287.376 de intereses; retención 11.495.
    o = cdt_outcome(5_000_000, 0.12, 180, 0.04, gmf_rate=0.004, gmf_on_withdrawal=True)
    gross = 5_000_000 * (1.12 ** (180 / 365) - 1)
    received = 5_000_000 + gross * 0.96
    assert float(o.gross_interest) == pytest.approx(gross, abs=1)
    assert float(o.gmf) == pytest.approx(received * 0.004, abs=1)
    assert float(o.final_amount) == pytest.approx(received * 0.996, abs=1)
    assert o.real_gain is None


def test_pago_mensual_rinde_menos_que_al_vencimiento():
    # Mensual equivalente a 12 % EA = 0,94888 %; × 12 = 11,3866 % sin reinvertir.
    m = cdt_outcome(1_000_000, 0.12, 365, 0.0, payment="mensual")
    v = cdt_outcome(1_000_000, 0.12, 365, 0.0)
    assert m.gross_interest == 113_866
    assert v.gross_interest == 120_000


def test_cdt_puede_perder_contra_la_inflacion():
    o = cdt_outcome(1_000_000, 0.05, 365, 0.04, inflation=0.08)
    assert o.net_gain > 0 and o.real_gain < 0 and o.real_ea < 0


@pytest.mark.parametrize("args", [(0, 0.1, 30, 0.04), (1000, 0.1, 0, 0.04)])
def test_cdt_entradas_invalidas(args):
    with pytest.raises(ValueError):
        cdt_outcome(*args)


def _series(values, start=date(2024, 1, 1)):
    return [(start + timedelta(days=i), v) for i, v in enumerate(values)]


def test_maxima_caida_a_mano():
    dd = max_drawdown(_series([100, 110, 99, 105, 120, 114]))
    assert dd["depth"] == pytest.approx(-0.10)  # de 110 a 99
    assert (dd["from"], dd["to"]) == (date(2024, 1, 2), date(2024, 1, 3))


def test_rendimientos_por_ventana():
    assert rolling_returns(_series([100, 101, 102, 103]), 2) == pytest.approx([0.02, 103 / 101 - 1])


def test_estadisticas_de_un_fondo_que_crece_siempre_igual():
    daily = 1.10 ** (1 / 365)
    s = fund_stats(_series([1000 * daily**i for i in range(800)]), 365)
    assert s["pessimistic"] == s["base"] == s["optimistic"] == pytest.approx(0.10, abs=1e-6)
    assert s["max_drawdown"] == 0 and s["negative_months_share"] == 0


def test_historia_corta_o_con_saltos_no_se_usa():
    with pytest.raises(HistoryError):
        fund_stats(_series([100] * 200), 90)
    with pytest.raises(HistoryError):
        fund_stats(_series([100] * 400 + [10] * 100), 90)


def test_senales_de_fraude():
    assert fraud_signals(supervised=True, rate_ea=0.12, reference_ea=0.115) == []
    codes = [s["code"] for s in fraud_signals(
        supervised=False, rate_ea=0.60, reference_ea=0.12,
        text="Rentabilidad GARANTIZADA. Invita a tus amigos y gana. Últimos cupos. Transfiere al Nequi de Juan",
    )]
    assert codes == ["no_vigilada", "tasa_muy_alta", "garantizada", "referidos", "presion", "cuenta_personal"]
    assert fraud_level(fraud_signals(supervised=True)) == "sin_senales"
    assert fraud_level(fraud_signals(supervised=None)) == "medio"
    assert fraud_level(fraud_signals(supervised=False)) == "alto"


def test_un_texto_normal_no_dispara_senales():
    assert fraud_signals(supervised=True, text="CDT virtual a 360 días, tasa de la página del banco, paga al vencimiento") == []
