"""Motor del diagnóstico financiero (sección 4.2). Funciones puras y deterministas.

Todo número que ve el usuario sale de aquí, nunca de la IA. Los textos se generan aparte a partir
de los códigos (`code`) y parámetros que devuelve este módulo.

Montos en COP como Decimal; el resultado serializable usa pesos enteros (int).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.quant.fixed_income import annual_cost_of_debt, round_cop
from app.quant.risk_profile import DEFAULT_PROFILE, PROFILES, most_conservative, rank

ZERO = Decimal("0")
HORIZON_SHORT_MONTHS = 12
HORIZON_LONG_MONTHS = 60


@dataclass(frozen=True)
class DebtIn:
    id: str
    name: str
    kind: str
    balance: Decimal
    rate_ea: float
    monthly_payment: Decimal


@dataclass(frozen=True)
class GoalIn:
    id: str
    name: str
    target_amount: Decimal
    target_date: date
    priority: int = 2  # 1 alta, 2 media, 3 baja
    current_saved: Decimal = ZERO


@dataclass(frozen=True)
class UpcomingExpense:
    description: str
    amount: Decimal
    date: date


@dataclass(frozen=True)
class DiagnosticInput:
    income_monthly_net: Decimal
    income_stability: str  # fijo | variable | independiente
    essential_expenses_monthly: Decimal  # sin contar cuotas de deudas
    emergency_fund_current: Decimal
    available_savings: Decimal  # dinero adicional al fondo de emergencia
    upcoming_expenses: list[UpcomingExpense] = field(default_factory=list)
    emergency_months: int = 6


@dataclass(frozen=True)
class EngineParams:
    cdt_reference_rate_ea: float | None
    debt_priority_margin: float
    etf_ranges: dict[str, tuple[float, float]]
    starter_fund_months: int = 1


@dataclass(frozen=True)
class ProfileContext:
    configured_profile: str = DEFAULT_PROFILE
    questionnaire_profile: str | None = None
    override_acknowledged: bool = False
    experience_level: str = "principiante"


def months_between(start: date, end: date) -> int:
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return months


def horizon_of(target: date, today: date) -> str:
    m = months_between(today, target)
    if m < HORIZON_SHORT_MONTHS:
        return "corto"
    if m <= HORIZON_LONG_MONTHS:
        return "mediano"
    return "largo"


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    raise ValueError("fecha inválida")


def effective_profile(ctx: ProfileContext) -> tuple[str, str]:
    """Devuelve (perfil efectivo, origen)."""
    configured = ctx.configured_profile if ctx.configured_profile in PROFILES else DEFAULT_PROFILE
    if ctx.questionnaire_profile is None:
        return most_conservative(configured, DEFAULT_PROFILE), "supuesto_sin_cuestionario"
    if rank(ctx.questionnaire_profile) < rank(configured):
        if ctx.override_acknowledged:
            return configured, "configurado_con_confirmacion"
        return ctx.questionnaire_profile, "cuestionario_mas_conservador"
    return configured, "configurado"


def _i(x: Decimal) -> int:
    return int(round_cop(x))


def _validate(inp: DiagnosticInput, debts: list[DebtIn], goals: list[GoalIn]) -> None:
    for name in ("income_monthly_net", "essential_expenses_monthly", "emergency_fund_current", "available_savings"):
        if getattr(inp, name) < 0:
            raise ValueError(f"{name} no puede ser negativo")
    if not 3 <= inp.emergency_months <= 12:
        raise ValueError("Los meses del fondo de emergencia deben estar entre 3 y 12")
    if inp.income_stability not in {"fijo", "variable", "independiente"}:
        raise ValueError("Estabilidad de ingresos inválida")
    for d in debts:
        if d.balance < 0 or d.monthly_payment < 0 or d.rate_ea < 0:
            raise ValueError("Los datos de una deuda no pueden ser negativos")
    for g in goals:
        if g.target_amount <= 0 or g.current_saved < 0:
            raise ValueError("El monto de un objetivo debe ser positivo")


def compute_diagnostic(
    inp: DiagnosticInput,
    debts: list[DebtIn],
    goals: list[GoalIn],
    params: EngineParams,
    profile: ProfileContext,
    today: date,
    review_months: int = 6,
) -> dict:
    _validate(inp, debts, goals)
    warnings: list[dict] = []

    # 1. Flujo de caja mensual
    debt_payments = sum((d.monthly_payment for d in debts if d.balance > 0), ZERO)
    surplus = inp.income_monthly_net - inp.essential_expenses_monthly - debt_payments

    # 2. Fondo de emergencia
    target_fund = inp.essential_expenses_monthly * inp.emergency_months
    fund_gap = max(target_fund - inp.emergency_fund_current, ZERO)
    months_covered = (
        float(inp.emergency_fund_current / inp.essential_expenses_monthly) if inp.essential_expenses_monthly > 0 else None
    )
    starter_target = inp.essential_expenses_monthly * params.starter_fund_months
    if inp.income_stability != "fijo" and inp.emergency_months < 9:
        warnings.append({"code": "ingresos_variables_fondo", "params": {"meses": inp.emergency_months}})

    # 3. Deudas: ¿cuáles conviene pagar antes de invertir?
    ref = params.cdt_reference_rate_ea
    threshold = ref + params.debt_priority_margin if ref is not None else None
    debt_rows = []
    for d in debts:
        if d.balance <= 0:
            continue
        expensive = None if threshold is None else d.rate_ea > threshold
        annual_cost = annual_cost_of_debt(d.balance, d.rate_ea)
        ref_return = annual_cost_of_debt(d.balance, ref) if ref is not None else None
        debt_rows.append(
            {
                "id": d.id,
                "name": d.name,
                "kind": d.kind,
                "balance": _i(d.balance),
                "rate_ea": d.rate_ea,
                "is_expensive": expensive,
                "annual_interest_cost": int(annual_cost),
                "annual_reference_return": int(ref_return) if ref_return is not None else None,
                "annual_difference": int(annual_cost - ref_return) if ref_return is not None else None,
            }
        )
    debt_rows.sort(key=lambda r: r["rate_ea"], reverse=True)
    expensive_debt_total = sum((Decimal(r["balance"]) for r in debt_rows if r["is_expensive"]), ZERO)
    unknown_debts = [r for r in debt_rows if r["is_expensive"] is None]
    if unknown_debts:
        warnings.append({"code": "falta_tasa_referencia_deudas", "params": {"n": len(unknown_debts)}})

    # 4. Gastos grandes en los próximos 12 meses
    horizon_end = add_months(today, 12)
    upcoming_12m = [e for e in inp.upcoming_expenses if today <= e.date <= horizon_end]
    if any(e.date > horizon_end for e in inp.upcoming_expenses):
        warnings.append({"code": "gastos_despues_12m_como_objetivo", "params": {}})
    upcoming_total = sum((e.amount for e in upcoming_12m), ZERO)

    # 5. Cascada: del dinero disponible se aparta primero lo que no es invertible
    remaining = inp.available_savings
    waterfall = []
    for code, need in (
        ("fondo_emergencia", fund_gap),
        ("gastos_proximos_12m", upcoming_total),
        ("deudas_caras", expensive_debt_total),
    ):
        assigned = min(remaining, need)
        remaining -= assigned
        waterfall.append({"code": code, "need": _i(need), "assigned": _i(assigned), "missing": _i(need - assigned)})
    investable = max(remaining, ZERO)

    # 6. Perfil efectivo
    eff_profile, profile_source = effective_profile(profile)

    # 7. Semáforo
    red: list[dict] = []
    if surplus < 0:
        red.append({"code": "flujo_negativo", "params": {"deficit": _i(-surplus)}})
    if fund_gap > 0:
        red.append({"code": "fondo_incompleto", "params": {"faltante": _i(fund_gap), "objetivo": _i(target_fund)}})
    if expensive_debt_total > 0:
        red.append({"code": "deudas_caras", "params": {"saldo": _i(expensive_debt_total)}})

    long_goals = [g for g in goals if horizon_of(g.target_date, today) == "largo"]
    amber: list[dict] = []
    if unknown_debts:
        amber.append({"code": "deudas_sin_evaluar", "params": {"n": len(unknown_debts)}})
    if profile_source == "supuesto_sin_cuestionario":
        amber.append({"code": "sin_cuestionario", "params": {}})
    if eff_profile == "conservador":
        amber.append({"code": "perfil_conservador", "params": {}})
    if not long_goals:
        amber.append({"code": "sin_objetivo_largo_plazo", "params": {}})
    if investable <= 0:
        amber.append({"code": "sin_capital_invertible", "params": {}})

    if red:
        light, reasons = "rojo", red
    elif amber:
        light, reasons = "amarillo", amber
    else:
        light, reasons = "verde", [{"code": "base_lista", "params": {}}]

    # 8. Propuesta de cubos por horizonte (para revisar, no definitiva)
    buckets = {h: {"amount": ZERO, "goals": []} for h in ("corto", "mediano", "largo")}
    remaining_inv = investable if light != "rojo" else ZERO
    for g in sorted(goals, key=lambda g: (g.priority, g.target_date)):
        need = max(g.target_amount - g.current_saved, ZERO)
        assigned = min(remaining_inv, need)
        remaining_inv -= assigned
        h = horizon_of(g.target_date, today)
        buckets[h]["amount"] += assigned
        buckets[h]["goals"].append(
            {"id": g.id, "name": g.name, "horizon": h, "need": _i(need), "assigned": _i(assigned), "target_date": g.target_date.isoformat()}
        )
    unassigned = remaining_inv if light != "rojo" else ZERO
    buckets["corto"]["amount"] += unassigned

    etf_min, etf_max = params.etf_ranges.get(eff_profile, (0.0, 0.0))
    long_amount = buckets["largo"]["amount"]
    if light != "verde":
        etf_min = etf_max = 0.0
    bucket_out = {
        "corto": {
            "amount": _i(buckets["corto"]["amount"]),
            "vehicle": "liquidez",
            "goals": buckets["corto"]["goals"],
            "unassigned": _i(unassigned),
        },
        "mediano": {"amount": _i(buckets["mediano"]["amount"]), "vehicle": "renta_fija", "goals": buckets["mediano"]["goals"]},
        "largo": {
            "amount": _i(long_amount),
            "vehicle": "renta_fija_y_etf" if etf_max > 0 else "renta_fija",
            "goals": buckets["largo"]["goals"],
            "etf_pct_range": [etf_min, etf_max],
            "etf_amount_range": [_i(long_amount * Decimal(str(etf_min))), _i(long_amount * Decimal(str(etf_max)))],
        },
    }

    # 9. Acción principal sugerida por el diagnóstico (la pantalla "¿Qué hago hoy?" la combina con otras)
    if surplus < 0:
        action = {"code": "revisar_presupuesto", "params": {"deficit": _i(-surplus)}}
    elif inp.emergency_fund_current < starter_target:
        action = {"code": "fondo_inicial", "params": {"faltante": _i(starter_target - inp.emergency_fund_current), "meses": params.starter_fund_months}}
    elif expensive_debt_total > 0:
        top = next(r for r in debt_rows if r["is_expensive"])
        action = {"code": "pagar_deuda_cara", "params": {"nombre": top["name"], "diferencia": top["annual_difference"], "tasa": top["rate_ea"]}}
    elif fund_gap > 0:
        action = {"code": "completar_fondo", "params": {"faltante": _i(fund_gap)}}
    elif light == "amarillo" and profile_source == "supuesto_sin_cuestionario":
        action = {"code": "hacer_cuestionario", "params": {}}
    elif investable > 0:
        action = {"code": "revisar_propuesta", "params": {"invertible": _i(investable)}}
    else:
        action = {"code": "plan_en_orden", "params": {}}

    return {
        "computed_on": today.isoformat(),
        "next_review": add_months(today, review_months).isoformat(),
        "cash_flow": {
            "income": _i(inp.income_monthly_net),
            "essential_expenses": _i(inp.essential_expenses_monthly),
            "debt_payments": _i(debt_payments),
            "monthly_surplus": _i(surplus),
        },
        "emergency_fund": {
            "months_target": inp.emergency_months,
            "target": _i(target_fund),
            "current": _i(inp.emergency_fund_current),
            "gap": _i(fund_gap),
            "months_covered": round(months_covered, 1) if months_covered is not None else None,
        },
        "debts": debt_rows,
        "debt_rule": {
            "reference_rate_ea": ref,
            "margin": params.debt_priority_margin,
            "threshold_ea": threshold,
        },
        "upcoming_expenses_12m": _i(upcoming_total),
        "available_savings": _i(inp.available_savings),
        "waterfall": waterfall,
        "investable_capital": _i(investable),
        "profile": {"effective": eff_profile, "source": profile_source, "configured": profile.configured_profile, "questionnaire": profile.questionnaire_profile},
        "traffic_light": light,
        "reasons": reasons,
        "buckets": bucket_out,
        "primary_action": action,
        "warnings": warnings,
    }
