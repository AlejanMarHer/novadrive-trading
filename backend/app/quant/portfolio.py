"""Resumen del portafolio registrado manualmente: distribución, concentración y vencimientos."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

# Productos que son depósitos (potencialmente cubiertos por el seguro de Fogafín si la entidad está inscrita).
DEPOSIT_TYPES = {"cuenta_ahorro", "cdt"}
VOLATILE_TYPES = {"etf", "accion", "cripto"}


@dataclass(frozen=True)
class PositionLite:
    id: str
    product_type: str
    name: str
    entity: str | None
    currency: str
    amount_invested: Decimal
    current_value: Decimal | None
    maturity_date: date | None
    usd_linked: bool = False  # se registró en pesos, pero su valor se mueve con el dólar (ETF y acciones de EE. UU.)


def value_of(p: PositionLite) -> Decimal:
    """Valor registrado por el usuario; si no lo ha actualizado, el monto invertido."""
    return p.current_value if p.current_value is not None else p.amount_invested


def summarize(
    positions: list[PositionLite],
    today: date,
    fogafin_coverage: Decimal | None,
    max_pct_per_asset: Decimal | None = None,
    trm: Decimal | None = None,
    max_pct_usd: Decimal | None = None,
) -> dict:
    """`trm` son pesos por dólar. Sin una TRM vigente no se suman pesos con dólares: esas posiciones van aparte."""
    usd_positions = [p for p in positions if p.currency == "USD"]
    all_positions = positions
    usd_total = sum((value_of(p) for p in usd_positions), Decimal("0"))
    if trm is None:
        positions = [p for p in positions if p.currency != "USD"]

    def cop(p: PositionLite) -> Decimal:
        return value_of(p) * trm if p.currency == "USD" else value_of(p)

    total = sum((cop(p) for p in positions), Decimal("0"))
    by_type: dict[str, Decimal] = defaultdict(Decimal)
    deposits_by_entity: dict[str, Decimal] = defaultdict(Decimal)
    for p in positions:
        v = cop(p)
        by_type[p.product_type] += v
        if p.product_type in DEPOSIT_TYPES and p.entity:
            deposits_by_entity[p.entity.strip()] += v

    warnings = []
    if fogafin_coverage is not None:
        for entity, amount in deposits_by_entity.items():
            if amount > fogafin_coverage:
                warnings.append(
                    {"code": "supera_fogafin", "entity": entity, "amount": int(amount), "excess": int(amount - fogafin_coverage)}
                )
    if max_pct_per_asset is not None and total > 0:
        for p in positions:
            share = cop(p) / total
            if share > max_pct_per_asset:
                warnings.append({"code": "supera_limite_activo", "position_id": p.id, "name": p.name, "share": float(share)})

    linked = sum((value_of(p) for p in all_positions if p.usd_linked and p.currency == "COP"), Decimal("0"))
    exposed = linked + (usd_total * trm if trm is not None else Decimal("0"))
    usd_share = exposed / total if total > 0 and (trm is not None or not usd_positions) else None
    if max_pct_usd is not None and usd_share is not None and usd_share > max_pct_usd:
        warnings.append({"code": "supera_limite_usd", "share": float(usd_share)})

    maturities = sorted(
        (
            {"id": p.id, "name": p.name, "maturity_date": p.maturity_date.isoformat(), "days": (p.maturity_date - today).days}
            for p in all_positions
            if p.maturity_date and p.maturity_date >= today
        ),
        key=lambda m: m["days"],
    )

    return {
        "total": int(total),
        "count": len(positions),
        "by_type": {k: {"amount": int(v), "share": float(v / total) if total else 0.0} for k, v in sorted(by_type.items())},
        "deposits_by_entity": {k: int(v) for k, v in sorted(deposits_by_entity.items())},
        "usd_total": float(usd_total),
        "usd_count": len(usd_positions),
        "usd_share": float(usd_share) if usd_share is not None else None,
        "volatile_share": float(sum((v for k, v in by_type.items() if k in VOLATILE_TYPES), Decimal("0")) / total) if total else 0.0,
        "maturities": maturities,
        "warnings": warnings,
        "note": "Valores registrados por ti, en COP."
        + (
            ""
            if not usd_positions
            else " Los dólares se convierten con la TRM." if trm is not None
            else " Los dólares se muestran aparte porque no hay una TRM vigente."
        ),
    }
