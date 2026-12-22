"""Importación CSV de ofertas de CDT e indicadores. Primero se revisa todo; si una fila falla, no se guarda nada."""
from __future__ import annotations

import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.quant.fraud import normalize

MAX_ROWS = 500
OFFER_COLUMNS = ["entidad", "plazo_dias", "tasa_ea", "monto_minimo", "pago", "fecha", "fuente", "enlace", "notas"]
INDICATOR_COLUMNS = ["indicador", "fecha", "valor", "fuente", "enlace"]
REQUIRED = {"ofertas_cdt": ["entidad", "plazo_dias", "tasa_ea", "fecha", "fuente"], "indicadores": ["indicador", "fecha", "valor", "fuente"]}
INDICATOR_KEYS = {
    "inflacion": "inflation_12m", "ipc": "inflation_12m", "inflation_12m": "inflation_12m",
    "tasa_politica": "policy_rate", "policy_rate": "policy_rate", "dtf": "dtf", "trm": "trm",
}
PAYMENTS = {"vencimiento", "mensual", "trimestral", "semestral", "anual"}


class CsvError(ValueError):
    pass


def number(text: str) -> Decimal:
    """Acepta «11,5», «11.5», «1.500.000», «$ 1.500.000» y «11,5 %»."""
    t = text.replace("$", "").replace("%", "").replace(" ", "").replace("\u00a0", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif t.count(".") > 1 or (t.count(".") == 1 and len(t.split(".")[1]) == 3 and t.split(".")[0] != "0"):
        t = t.replace(".", "")
    try:
        n = Decimal(t)
    except InvalidOperation as exc:
        raise CsvError(f"«{text}» no es un número") from exc
    if not n.is_finite():
        raise CsvError(f"«{text}» no es un número")
    return n


def day(text: str) -> date:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise CsvError(f"«{text}» no es una fecha (usa AAAA-MM-DD o DD/MM/AAAA)")


def _link(text: str) -> str | None:
    if text and not text.startswith("https://"):
        raise CsvError("El enlace debe empezar por https://")
    return text or None


def _offer(r: dict, today: date) -> dict:
    days = number(r["plazo_dias"])
    rate = number(r["tasa_ea"]) / 100
    observed = day(r["fecha"])
    if days != int(days) or not 1 <= days <= 3650:
        raise CsvError("El plazo debe ser un número entero de días (1 a 3650)")
    if not Decimal("0.001") <= rate < 2:
        raise CsvError("La tasa va en porcentaje EA, por ejemplo 11,5")
    if observed > today:
        raise CsvError("La fecha está en el futuro")
    payment = normalize(r.get("pago") or "") or "vencimiento"
    if payment not in PAYMENTS:
        raise CsvError("El pago debe ser vencimiento, mensual, trimestral, semestral o anual")
    minimum = number(r["monto_minimo"]) if r.get("monto_minimo") else None
    if minimum is not None and not 0 <= minimum <= Decimal("1e13"):
        raise CsvError("El monto mínimo no es válido")
    return {
        "entity_name": r["entidad"][:160], "term_days": int(days), "rate_ea": round(rate, 6), "min_amount": minimum, "payment": payment,
        "observed_at": observed, "source": r["fuente"][:300], "source_url": _link(r.get("enlace", "")), "notes": (r.get("notas") or "")[:2000] or None,
    }


def _indicator(r: dict, today: date) -> dict:
    key = INDICATOR_KEYS.get(normalize(r["indicador"]).replace(" ", "_"))
    if key is None:
        raise CsvError("Indicador desconocido (usa inflacion, tasa_politica, dtf o trm)")
    value, as_of = number(r["valor"]), day(r["fecha"])
    if as_of > today:
        raise CsvError("La fecha está en el futuro")
    if key == "trm":
        if not 500 < value < 20000:
            raise CsvError("La TRM va en pesos por dólar")
    else:
        value = value / 100
        if not Decimal("-0.1") < value < 1:
            raise CsvError("El valor va en porcentaje, por ejemplo 6,62")
    return {"key": key, "as_of": as_of, "value": round(value, 6), "source": r["fuente"][:300], "source_url": _link(r.get("enlace", ""))}


def parse(kind: str, text: str, today: date) -> tuple[list[dict], list[dict]]:
    """Devuelve (filas válidas, errores por fila)."""
    text = text.lstrip("\ufeff").strip()
    if not text:
        raise CsvError("El archivo está vacío")
    header = text.splitlines()[0]
    delimiter = max(";,\t", key=header.count)
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    columns = [normalize(c or "").replace(" ", "_") for c in reader.fieldnames or []]
    missing = [c for c in REQUIRED[kind] if c not in columns]
    if missing:
        raise CsvError("Faltan columnas: " + ", ".join(missing))
    reader.fieldnames = columns
    convert = _offer if kind == "ofertas_cdt" else _indicator
    rows, errors = [], []
    for n, raw in enumerate(reader, start=2):
        if n > MAX_ROWS + 1:
            raise CsvError(f"El archivo tiene más de {MAX_ROWS} filas")
        if raw.get(None):
            errors.append({"line": n, "message": "Hay más valores que columnas. Si usas coma decimal, separa las columnas con punto y coma"})
            continue
        r = {k: (v or "").strip() for k, v in raw.items() if k}
        if not any(r.values()):
            continue
        empty = [c for c in REQUIRED[kind] if not r.get(c)]
        if empty:
            errors.append({"line": n, "message": "Falta: " + ", ".join(empty)})
            continue
        try:
            rows.append(convert(r, today))
        except CsvError as exc:
            errors.append({"line": n, "message": str(exc)})
    if not rows and not errors:
        raise CsvError("El archivo no tiene filas")
    return rows, errors
