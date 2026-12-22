"""Matemática de renta fija. Funciones puras, sin acceso a datos ni a la IA.

Convenciones:
- Las tasas se expresan como fracción (0.10 = 10 %).
- EA = efectiva anual. Base de días 365 (convención usual para CDT en Colombia; parametrizable).
- Los montos en COP se redondean a pesos enteros solo al presentarlos (`round_cop`).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


def round_cop(value: float | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _check_periods(n: int) -> None:
    if n <= 0:
        raise ValueError("El número de periodos por año debe ser positivo")


def ea_to_nominal(ea: float, periods_per_year: int) -> float:
    """Tasa nominal anual vencida equivalente a una EA. Ej.: 12 → nominal mes vencido (NMV)."""
    _check_periods(periods_per_year)
    if ea <= -1:
        raise ValueError("La EA debe ser mayor que -100 %")
    return periods_per_year * ((1 + ea) ** (1 / periods_per_year) - 1)


def nominal_to_ea(nominal: float, periods_per_year: int) -> float:
    """EA equivalente a una tasa nominal anual vencida capitalizable n veces al año."""
    _check_periods(periods_per_year)
    return (1 + nominal / periods_per_year) ** periods_per_year - 1


def nominal_anticipada_to_ea(nominal: float, periods_per_year: int) -> float:
    """EA equivalente a una tasa nominal anual anticipada."""
    _check_periods(periods_per_year)
    per = nominal / periods_per_year
    if per >= 1:
        raise ValueError("Tasa anticipada inválida")
    return (1 - per) ** (-periods_per_year) - 1


def period_rate(ea: float, days: int, day_base: int = 365) -> float:
    """Tasa efectiva para un plazo en días a partir de una EA."""
    if days < 0:
        raise ValueError("El plazo no puede ser negativo")
    return (1 + ea) ** (days / day_base) - 1


def real_rate(nominal_ea: float, inflation: float) -> float:
    """Rentabilidad real por la ecuación de Fisher: (1 + r) / (1 + π) − 1."""
    if inflation <= -1:
        raise ValueError("Inflación inválida")
    return (1 + nominal_ea) / (1 + inflation) - 1


@dataclass(frozen=True)
class NetReturn:
    capital: Decimal
    gross_interest: Decimal
    withholding: Decimal
    gmf: Decimal
    net_interest: Decimal
    final_amount: Decimal
    net_ea: float


def net_return(
    capital: float | Decimal,
    ea: float,
    days: int,
    withholding_rate: float,
    gmf_rate: float = 0.0,
    gmf_on_withdrawal: bool = False,
    day_base: int = 365,
) -> NetReturn:
    """Rendimiento de un depósito a plazo con retención sobre intereses y GMF opcional.

    - La retención en la fuente se aplica sobre los intereses (rendimiento) del periodo.
    - El GMF (4 por mil cuando aplica) se calcula sobre el monto retirado (capital + intereses netos)
      solo si `gmf_on_withdrawal` es verdadero; depende de cómo y desde qué cuenta se mueve el dinero.
    Las tarifas son parámetros con fuente y fecha de verificación; esta función no las conoce.
    """
    cap = float(capital)
    if cap < 0:
        raise ValueError("El capital no puede ser negativo")
    gross = cap * period_rate(ea, days, day_base)
    withholding = max(gross, 0.0) * withholding_rate
    net_interest = gross - withholding
    gmf = (cap + net_interest) * gmf_rate if gmf_on_withdrawal else 0.0
    final_amount = cap + net_interest - gmf
    if cap > 0 and days > 0:
        net_ea = (final_amount / cap) ** (day_base / days) - 1
    else:
        net_ea = 0.0
    return NetReturn(
        capital=round_cop(cap),
        gross_interest=round_cop(gross),
        withholding=round_cop(withholding),
        gmf=round_cop(gmf),
        net_interest=round_cop(net_interest),
        final_amount=round_cop(final_amount),
        net_ea=net_ea,
    )


def annual_cost_of_debt(balance: float | Decimal, debt_ea: float) -> Decimal:
    """Aproximación del costo de intereses de un año manteniendo el saldo constante."""
    return round_cop(float(balance) * debt_ea)


# ---------- Fase 2: resultado neto de un CDT ----------
PAYMENTS_PER_YEAR = {"vencimiento": 0, "mensual": 12, "trimestral": 4, "semestral": 2, "anual": 1}


@dataclass(frozen=True)
class CdtOutcome:
    capital: Decimal
    gross_interest: Decimal
    withholding: Decimal
    gmf: Decimal
    final_amount: Decimal  # lo que recibes en total, en pesos de ese día
    net_gain: Decimal
    net_ea: float
    real_gain: Decimal | None  # ganancia en poder de compra de hoy
    real_ea: float | None


def cdt_outcome(
    capital: float | Decimal,
    ea: float,
    days: int,
    withholding_rate: float,
    gmf_rate: float = 0.0,
    gmf_on_withdrawal: bool = False,
    inflation: float | None = None,
    payment: str = "vencimiento",
) -> CdtOutcome:
    """Resultado de un CDT hasta su vencimiento.

    Si paga intereses periódicos (mensual, trimestral…) se supone que NO se reinvierten: por eso, con la misma
    EA, el total recibido es un poco menor que si todo se paga al vencimiento.
    """
    if days <= 0:
        raise ValueError("El plazo debe ser positivo")
    if payment not in PAYMENTS_PER_YEAR:
        raise ValueError("Periodicidad de pago desconocida")
    cap = float(capital)
    if cap <= 0:
        raise ValueError("El capital debe ser positivo")
    m = PAYMENTS_PER_YEAR[payment]
    if m == 0 or days <= 365 / m:
        gross = cap * period_rate(ea, days)
    else:
        gross = cap * ((1 + ea) ** (1 / m) - 1) * (days * m / 365)
    withholding = gross * withholding_rate
    received = cap + gross - withholding
    gmf = received * gmf_rate if gmf_on_withdrawal else 0.0
    final = received - gmf
    real_gain = real_ea = None
    net_ea = (final / cap) ** (365 / days) - 1
    if inflation is not None:
        real_gain = round_cop(final / (1 + inflation) ** (days / 365) - cap)
        real_ea = real_rate(net_ea, inflation)
    return CdtOutcome(
        capital=round_cop(cap), gross_interest=round_cop(gross), withholding=round_cop(withholding), gmf=round_cop(gmf),
        final_amount=round_cop(final), net_gain=round_cop(final - cap), net_ea=net_ea, real_gain=real_gain, real_ea=real_ea,
    )
