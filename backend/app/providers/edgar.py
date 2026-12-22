"""SEC EDGAR: cifras oficiales que las empresas de Estados Unidos reportan cada año. Gratis y sin clave.

La SEC pide que los programas se identifiquen con un contacto (SEC_EDGAR_USER_AGENT). Esa variable la pone la persona
en el servidor; sin ella no se consulta nada.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import httpx

from app.core.config import get_settings
from app.providers.base import ProviderError

LABEL = "SEC EDGAR (reportes oficiales)"
FACTS = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
TICKERS = "https://www.sec.gov/files/company_tickers.json"
TIMEOUT = httpx.Timeout(25.0, connect=10.0)

# Cada empresa usa una u otra etiqueta contable: se toma la que tenga el dato del año.
REVENUE = ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet")
CAPEX = ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets")
DEBT = (("LongTermDebt",), ("LongTermDebtNoncurrent", "LongTermDebtCurrent"), ("LongTermDebtAndCapitalLeaseObligations", "LongTermDebtAndCapitalLeaseObligationsCurrent"))


@dataclass(frozen=True)
class Company:
    name: str
    cik: str


@dataclass(frozen=True)
class Fundamentals:
    as_of: date
    filed_at: date
    metrics: dict


def ready() -> bool:
    return bool(get_settings().sec_edgar_user_agent.strip())


def company_page(cik: str) -> str:
    return f"https://www.sec.gov/edgar/browse/?CIK={cik}"


def _get(url: str, client: httpx.Client | None = None) -> dict:
    agent = get_settings().sec_edgar_user_agent.strip()
    if not agent:
        raise ProviderError("falta SEC_EDGAR_USER_AGENT en el servidor")
    own = client is None
    client = client or httpx.Client(timeout=TIMEOUT)
    try:
        res = client.get(url, headers={"User-Agent": agent})
    except httpx.HTTPError as exc:
        raise ProviderError(f"la SEC no responde ({type(exc).__name__})") from None
    finally:
        if own:
            client.close()
    if res.status_code == 404:
        raise ProviderError("la SEC no tiene cifras de esta empresa")
    if res.status_code == 403:
        raise ProviderError("la SEC no aceptó la identificación de SEC_EDGAR_USER_AGENT")
    if res.status_code != 200:
        raise ProviderError(f"la SEC respondió {res.status_code}")
    try:
        data = res.json()
    except ValueError:
        raise ProviderError("la SEC no devolvió datos en el formato esperado") from None
    if not isinstance(data, dict):
        raise ProviderError("la SEC no devolvió datos en el formato esperado")
    return data


def find_company(symbol: str, client: httpx.Client | None = None) -> Company | None:
    wanted = symbol.upper().replace(".", "-")
    for row in _get(TICKERS, client).values():
        if str(row.get("ticker", "")).upper() == wanted:
            return Company(str(row["title"]), f"{int(row['cik_str']):010d}")
    return None


def _annual(gaap: dict, concept: str, unit: str = "USD") -> dict[date, tuple[float, date]]:
    """Valor de cada año fiscal {cierre: (valor, fecha del reporte)}, según el reporte anual más reciente que lo trae."""
    out: dict[date, tuple[float, date]] = {}
    for r in gaap.get(concept, {}).get("units", {}).get(unit, []):
        if r.get("form") not in ("10-K", "10-K/A"):
            continue
        end, filed = date.fromisoformat(r["end"]), date.fromisoformat(r["filed"])
        if "start" in r and not 350 <= (end - date.fromisoformat(r["start"])).days <= 380:
            continue  # un trimestre, no un año
        if end not in out or filed > out[end][1]:
            out[end] = (float(r["val"]), filed)
    return out


def _first(gaap: dict, concepts: tuple[str, ...]) -> dict[date, tuple[float, date]]:
    merged: dict[date, tuple[float, date]] = {}
    for c in concepts:
        merged = _annual(gaap, c) | merged
    return merged


def parse_facts(data: dict) -> Fundamentals:
    gaap = data.get("facts", {}).get("us-gaap")
    if not gaap:
        raise ProviderError("la SEC no tiene cifras anuales de esta empresa en el formato de Estados Unidos")
    try:
        revenue, income = _first(gaap, REVENUE), _annual(gaap, "NetIncomeLoss")
        cash, capex = _annual(gaap, "NetCashProvidedByUsedInOperatingActivities"), _first(gaap, CAPEX)
        equity, eps = _annual(gaap, "StockholdersEquity"), _annual(gaap, "EarningsPerShareDiluted", "USD/shares")
        debts = [[_annual(gaap, c) for c in group] for group in DEBT]
    except (KeyError, TypeError, ValueError):
        raise ProviderError("la SEC cambió el formato de sus datos") from None
    if not income:
        raise ProviderError("la SEC no tiene cifras anuales de esta empresa")
    end = max(income)

    def at(series: dict) -> float | None:
        return series[end][0] if end in series else None

    sales, net, own = at(revenue), at(income), at(equity)
    before = next((v for d, (v, _) in revenue.items() if abs((end - d).days - 1096) <= 10), None)
    debt = next((sum(at(s) for s in group) for group in debts if all(at(s) is not None for s in group)), None)
    metrics = {
        "revenue": sales, "net_income": net, "eps_diluted": at(eps),
        "revenue_growth_3y": round((sales / before) ** (1 / 3) - 1, 6) if sales and before and sales > 0 and before > 0 else None,
        "net_margin": round(net / sales, 6) if sales and sales > 0 else None,
        "free_cash_flow": at(cash) - at(capex) if at(cash) is not None and at(capex) is not None else None,
        "debt_to_equity": round(debt / own, 4) if debt is not None and own and own > 0 else None,
    }
    return Fundamentals(end, income[end][1], metrics)


def fundamentals(cik: str, client: httpx.Client | None = None) -> Fundamentals:
    return parse_facts(_get(FACTS.format(cik=cik), client))
