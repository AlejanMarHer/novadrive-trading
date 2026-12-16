"""Motor cuantitativo con casos de referencia calculados a mano (comentados en cada prueba)."""
from datetime import date
from decimal import Decimal

import pytest

from app.education.content import format_cop, format_pct, load
from app.quant import fixed_income as fi
from app.quant.diagnostics import (
    DebtIn,
    DiagnosticInput,
    EngineParams,
    GoalIn,
    ProfileContext,
    UpcomingExpense,
    add_months,
    compute_diagnostic,
    effective_profile,
    horizon_of,
)
from app.quant.portfolio import PositionLite, summarize
from app.quant.risk_profile import score_questionnaire

D = Decimal
TODAY = date(2026, 12, 15)
RANGES = {"conservador": (0.0, 0.1), "moderado_conservador": (0.1, 0.3), "moderado": (0.3, 0.5), "arriesgado": (0.5, 0.7)}


# ---------------- Renta fija ----------------
def test_nominal_mes_vencido_a_ea():
    # 12 % NMV → (1 + 0,12/12)^12 − 1 = 1,01^12 − 1 = 0,126825030...
    assert fi.nominal_to_ea(0.12, 12) == pytest.approx(0.12682503013, abs=1e-10)
    assert fi.ea_to_nominal(0.12682503013196977, 12) == pytest.approx(0.12, abs=1e-12)


def test_ea_10_equivale_a_9_57_nmv():
    # Ejemplo del glosario: 10 % EA ≈ 9,57 % NMV → 12·(1,1^(1/12) − 1) = 0,095689...
    assert fi.ea_to_nominal(0.10, 12) == pytest.approx(0.0956897, abs=1e-6)


def test_nominal_anticipada():
    # 12 % NTA (trimestre anticipado) → (1 − 0,03)^−4 − 1 = 1/0,88529281 − 1 = 0,129570...
    assert fi.nominal_anticipada_to_ea(0.12, 4) == pytest.approx(0.1295698, abs=1e-6)


def test_tasa_periodo_y_fisher():
    assert fi.period_rate(0.10, 365) == pytest.approx(0.10)
    assert fi.period_rate(0.21, 182) == pytest.approx(1.21 ** (182 / 365) - 1)
    # Fisher: 1,10/1,05 − 1 = 0,047619...
    assert fi.real_rate(0.10, 0.05) == pytest.approx(0.0476190476)


def test_rendimiento_neto_cdt():
    # $10.000.000 a 365 días al 10 % EA, retención 4 %:
    # intereses 1.000.000; retención 40.000; neto 960.000; final 10.960.000; EA neta 9,6 %.
    r = fi.net_return(10_000_000, 0.10, 365, withholding_rate=0.04)
    assert (r.gross_interest, r.withholding, r.net_interest, r.final_amount) == (D(1_000_000), D(40_000), D(960_000), D(10_960_000))
    assert r.gmf == 0
    assert r.net_ea == pytest.approx(0.096)
    # Con GMF de 4 por mil al retirar: 10.960.000 × 0,004 = 43.840 → final 10.916.160
    r2 = fi.net_return(10_000_000, 0.10, 365, withholding_rate=0.04, gmf_rate=0.004, gmf_on_withdrawal=True)
    assert r2.gmf == D(43_840) and r2.final_amount == D(10_916_160)


def test_validaciones_renta_fija():
    with pytest.raises(ValueError):
        fi.ea_to_nominal(0.1, 0)
    with pytest.raises(ValueError):
        fi.period_rate(0.1, -1)
    with pytest.raises(ValueError):
        fi.net_return(-1, 0.1, 30, 0.04)


# ---------------- Perfil de riesgo ----------------
Q = load("risk_questionnaire")


def _answers(opt: str, **over) -> dict:
    a = {q["id"]: opt for q in Q["questions"]}
    a.update(over)
    return a


def test_cuestionario_extremos_y_topes():
    low = score_questionnaire(Q, _answers("a"))
    assert (low.score, low.max_score, low.profile) == (8, 32, "conservador")
    assert score_questionnaire(Q, _answers("d")).profile == "arriesgado"
    assert score_questionnaire(Q, _answers("c")).profile == "moderado"  # 24 puntos
    # Todo "d" (32) salvo la pregunta de la caída en "b" (30 puntos): el tope lo deja en moderado-conservador.
    capped = score_questionnaire(Q, _answers("d", caida_un_mes="b"))
    assert capped.score == 30 and capped.profile == "moderado_conservador" and capped.capped_by == ["caida_un_mes"]


def test_cuestionario_incompleto_o_invalido():
    a = _answers("c")
    a.pop("experiencia")
    with pytest.raises(ValueError):
        score_questionnaire(Q, a)
    with pytest.raises(ValueError):
        score_questionnaire(Q, _answers("z"))


def test_perfil_efectivo_prevalece_el_mas_conservador():
    assert effective_profile(ProfileContext("moderado", None)) == ("moderado_conservador", "supuesto_sin_cuestionario")
    assert effective_profile(ProfileContext("conservador", None))[0] == "conservador"
    assert effective_profile(ProfileContext("moderado", "conservador")) == ("conservador", "cuestionario_mas_conservador")
    assert effective_profile(ProfileContext("moderado", "conservador", override_acknowledged=True)) == (
        "moderado",
        "configurado_con_confirmacion",
    )
    assert effective_profile(ProfileContext("moderado_conservador", "arriesgado")) == ("moderado_conservador", "configurado")


# ---------------- Diagnóstico ----------------
def _params(ref=0.10):
    return EngineParams(cdt_reference_rate_ea=ref, debt_priority_margin=0.02, etf_ranges=RANGES, starter_fund_months=1)


def _inp(**kw):
    base = dict(
        income_monthly_net=D(5_000_000),
        income_stability="fijo",
        essential_expenses_monthly=D(2_000_000),
        emergency_fund_current=D(12_000_000),
        available_savings=D(0),
        upcoming_expenses=[],
        emergency_months=6,
    )
    base.update(kw)
    return DiagnosticInput(**base)


def test_horizontes():
    assert horizon_of(date(2027, 6, 1), TODAY) == "corto"
    assert horizon_of(date(2030, 12, 15), TODAY) == "mediano"  # 48 meses
    assert horizon_of(date(2031, 12, 15), TODAY) == "mediano"  # 60 meses exactos
    assert horizon_of(date(2032, 1, 15), TODAY) == "largo"
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)


def test_caso_fondo_incompleto():
    # Gastos 2.000.000 × 6 = 12.000.000; fondo 3.000.000 → faltan 9.000.000.
    # Disponible 15.000.000 − 9.000.000 (fondo) − 2.000.000 (gasto en 6 meses) = 4.000.000 invertibles.
    r = compute_diagnostic(
        _inp(emergency_fund_current=D(3_000_000), available_savings=D(15_000_000),
             upcoming_expenses=[UpcomingExpense("Matrícula", D(2_000_000), date(2027, 6, 1))]),
        [],
        [GoalIn("g1", "Cuota inicial", D(30_000_000), date(2030, 12, 1), 1)],
        _params(),
        ProfileContext("moderado_conservador", "moderado_conservador"),
        TODAY,
    )
    assert r["emergency_fund"] == {"months_target": 6, "target": 12_000_000, "current": 3_000_000, "gap": 9_000_000, "months_covered": 1.5}
    assert [w["assigned"] for w in r["waterfall"]] == [9_000_000, 2_000_000, 0]
    assert r["investable_capital"] == 4_000_000
    assert r["traffic_light"] == "rojo"
    assert r["reasons"][0]["code"] == "fondo_incompleto"
    # En rojo no se propone invertir nada todavía.
    assert sum(b["amount"] for b in r["buckets"].values()) == 0
    assert r["primary_action"] == {"code": "completar_fondo", "params": {"faltante": 9_000_000}}
    assert r["next_review"] == "2027-06-15"


def test_caso_deuda_cara_comparada_en_pesos():
    # Umbral = 10 % + 2 pp = 12 % EA. Tarjeta 4.000.000 al 30 % EA es cara:
    # costo anual 1.200.000 vs. 400.000 que rendiría en un CDT de referencia → diferencia 800.000.
    # Hipotecario al 11 % EA no supera el umbral.
    r = compute_diagnostic(
        _inp(available_savings=D(10_000_000)),
        [
            DebtIn("d1", "Tarjeta", "tarjeta_credito", D(4_000_000), 0.30, D(300_000)),
            DebtIn("d2", "Hipoteca", "hipotecario", D(80_000_000), 0.11, D(900_000)),
        ],
        [],
        _params(),
        ProfileContext("moderado_conservador", "moderado"),
        TODAY,
    )
    tarjeta = next(d for d in r["debts"] if d["id"] == "d1")
    hipoteca = next(d for d in r["debts"] if d["id"] == "d2")
    assert tarjeta["is_expensive"] is True and hipoteca["is_expensive"] is False
    assert (tarjeta["annual_interest_cost"], tarjeta["annual_reference_return"], tarjeta["annual_difference"]) == (1_200_000, 400_000, 800_000)
    assert r["debt_rule"]["threshold_ea"] == pytest.approx(0.12)
    assert r["waterfall"][2] == {"code": "deudas_caras", "need": 4_000_000, "assigned": 4_000_000, "missing": 0}
    assert r["investable_capital"] == 6_000_000
    assert r["traffic_light"] == "rojo"
    assert r["primary_action"]["code"] == "pagar_deuda_cara"
    assert r["primary_action"]["params"]["diferencia"] == 800_000
    # Flujo: 5.000.000 − 2.000.000 − 1.200.000 de cuotas = 1.800.000
    assert r["cash_flow"]["monthly_surplus"] == 1_800_000


def test_caso_verde_con_cubos():
    # Sin deudas, fondo completo, perfil moderado y objetivo a 10 años.
    # 20.000.000 invertibles van primero al objetivo de prioridad 1 (largo plazo).
    # ETF para moderado 30 %–50 % del cubo largo → 6.000.000 a 10.000.000.
    r = compute_diagnostic(
        _inp(available_savings=D(20_000_000)),
        [],
        [
            GoalIn("g2", "Viaje", D(5_000_000), date(2028, 12, 1), 2),
            GoalIn("g1", "Retiro", D(100_000_000), date(2036, 12, 1), 1),
        ],
        _params(),
        ProfileContext("moderado", "moderado"),
        TODAY,
    )
    assert r["traffic_light"] == "verde"
    assert r["buckets"]["largo"]["amount"] == 20_000_000
    assert r["buckets"]["largo"]["etf_pct_range"] == [0.3, 0.5]
    assert r["buckets"]["largo"]["etf_amount_range"] == [6_000_000, 10_000_000]
    assert r["buckets"]["mediano"]["amount"] == 0
    assert r["primary_action"] == {"code": "revisar_propuesta", "params": {"invertible": 20_000_000}}


def test_amarillo_sin_cuestionario_y_sin_etf():
    r = compute_diagnostic(
        _inp(available_savings=D(10_000_000)),
        [],
        [GoalIn("g1", "Retiro", D(100_000_000), date(2036, 12, 1), 1)],
        _params(),
        ProfileContext("moderado", None),
        TODAY,
    )
    assert r["traffic_light"] == "amarillo"
    assert {x["code"] for x in r["reasons"]} == {"sin_cuestionario"}
    assert r["buckets"]["largo"]["etf_pct_range"] == [0.0, 0.0]
    assert r["buckets"]["largo"]["vehicle"] == "renta_fija"
    assert r["primary_action"]["code"] == "hacer_cuestionario"


def test_sin_tasa_de_referencia_no_se_inventa_la_comparacion():
    r = compute_diagnostic(
        _inp(available_savings=D(1_000_000)),
        [DebtIn("d1", "Tarjeta", "tarjeta_credito", D(4_000_000), 0.30, D(300_000))],
        [],
        _params(ref=None),
        ProfileContext("moderado", "moderado"),
        TODAY,
    )
    d = r["debts"][0]
    assert d["is_expensive"] is None and d["annual_reference_return"] is None and d["annual_difference"] is None
    assert r["traffic_light"] == "amarillo"
    assert "deudas_sin_evaluar" in {x["code"] for x in r["reasons"]}
    assert "falta_tasa_referencia_deudas" in {w["code"] for w in r["warnings"]}


def test_flujo_negativo_y_fondo_inicial():
    neg = compute_diagnostic(
        _inp(income_monthly_net=D(2_000_000), essential_expenses_monthly=D(1_800_000)),
        [DebtIn("d1", "Crédito", "libre_inversion", D(3_000_000), 0.25, D(500_000))],
        [], _params(), ProfileContext(), TODAY,
    )
    assert neg["cash_flow"]["monthly_surplus"] == -300_000
    assert neg["primary_action"] == {"code": "revisar_presupuesto", "params": {"deficit": 300_000}}
    # Fondo menor a 1 mes de gastos: primero el fondo inicial, aun con deuda cara.
    starter = compute_diagnostic(
        _inp(emergency_fund_current=D(500_000)),
        [DebtIn("d1", "Tarjeta", "tarjeta_credito", D(1_000_000), 0.30, D(100_000))],
        [], _params(), ProfileContext(), TODAY,
    )
    assert starter["primary_action"] == {"code": "fondo_inicial", "params": {"faltante": 1_500_000, "meses": 1}}


def test_gastos_fuera_de_12_meses_y_validacion():
    r = compute_diagnostic(
        _inp(available_savings=D(5_000_000), upcoming_expenses=[UpcomingExpense("Carro", D(3_000_000), date(2028, 6, 1))]),
        [], [], _params(), ProfileContext("moderado", "moderado"), TODAY,
    )
    assert r["upcoming_expenses_12m"] == 0 and r["investable_capital"] == 5_000_000
    assert "gastos_despues_12m_como_objetivo" in {w["code"] for w in r["warnings"]}
    with pytest.raises(ValueError):
        compute_diagnostic(_inp(emergency_months=2), [], [], _params(), ProfileContext(), TODAY)
    with pytest.raises(ValueError):
        compute_diagnostic(_inp(available_savings=D(-1)), [], [], _params(), ProfileContext(), TODAY)


def test_ingresos_variables_sugieren_fondo_mayor():
    r = compute_diagnostic(_inp(income_stability="independiente"), [], [], _params(), ProfileContext(), TODAY)
    assert "ingresos_variables_fondo" in {w["code"] for w in r["warnings"]}


# ---------------- Portafolio ----------------
def test_resumen_portafolio_concentracion_fogafin():
    ps = [
        PositionLite("1", "cdt", "CDT 1", "Banco A", "COP", D(40_000_000), None, date(2027, 1, 1)),
        PositionLite("2", "cuenta_ahorro", "Ahorros", "Banco A ", "COP", D(15_000_000), None, None),
        PositionLite("3", "etf", "ETF", "Broker", "USD", D(1_000), D(1_100), None),
        PositionLite("4", "fic", "Fondo", "Fiduciaria", "COP", D(5_000_000), D(5_100_000), None),
    ]
    s = summarize(ps, TODAY, D(50_000_000), D("0.5"))
    assert s["total"] == 60_100_000  # Solo COP; USD aparte.
    assert s["usd_total"] == 1_100 and s["usd_count"] == 1
    assert s["deposits_by_entity"] == {"Banco A": 55_000_000}
    w = [x for x in s["warnings"] if x["code"] == "supera_fogafin"][0]
    assert w["excess"] == 5_000_000
    assert any(x["code"] == "supera_limite_activo" for x in s["warnings"])  # 40M / 60,1M > 50 %
    assert s["maturities"][0]["days"] == 17


def test_formato_pesos():
    assert format_cop(2_400_000) == "$2.400.000"
    assert format_cop(-300_000) == "-$300.000"
    assert format_pct(0.3) == "30,0 %"
