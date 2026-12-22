"""Validador de las respuestas de la IA: ninguna cifra que no venga del motor, ni promesas, órdenes o presión.

Límite conocido: comprueba que cada cifra exista en los datos del motor con su misma unidad, no que la frase la
interprete bien. Por eso la pantalla muestra siempre los datos originales junto a la explicación.
"""
from __future__ import annotations

import re
import unicodedata

_NUMBER = re.compile(r"(?P<cur>US\$|USD\s?|\$)?\s?(?P<num>\d+(?:[.,]\d+)*)\s?(?P<pct>%|por ciento)?", re.IGNORECASE)
# Cantidades escritas con palabras. «un/una» y los ordinales se permiten: no son cifras.
_NUMBER_WORDS = re.compile(
    r"\b(dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|dieci\w+|veint\w+|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta"
    r"|noventa|cien|cientos?|doscient\w+|trescient\w+|cuatrocient\w+|quinient\w+|seiscient\w+|setecient\w+|ochocient\w+|novecient\w+|mil|miles|millon|millones|billon|billones"
    r"|mitad|tercio|tercios|tercera parte|cuarta parte|quinta parte|decima parte|doble|dobles|triple|cuadruple|duplica\w*|triplica\w*|docena|docenas|decena|decenas)\b"
)
_ALWAYS_BAD = {
    "recomendación directa": r"\b(te recomiendo|te recomendamos|recomiendo|deberias|debes (comprar|vender|invertir)|(compra|vende|invierte|aprovecha) (ya|ahora|hoy|este|esta|el|la)\b|te conviene (comprar|vender|invertir))",
    "pronóstico": r"\b(subira|bajara|va a (subir|bajar|ganar|crecer)|vas a (ganar|perder)|ganaras|seguramente|con seguridad|sin duda)\b",
    "probabilidad": r"\b(probabilidad|probabilidades|chance de ganar)\b",
    "presión": r"\b(urgente|ultima oportunidad|no te lo pierdas|apresurate|date prisa|cuanto antes|antes de que sea tarde|oferta limitada)\b",
    "enlace": r"(https?://|www\.|@\w)",
}
# Solo se admiten cuando la frase las niega («no está garantizado»).
_NEEDS_NEGATION = r"\b(garantiza\w*|asegurad[oa]s?|sin riesgos?|libre de riesgos?)\b"
_NEGATIONS = {"no", "ni", "nunca", "nadie", "tampoco", "ningun", "ninguna", "nada"}


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _value(raw: str) -> str:
    """Forma canónica de un número en español: 1.234.567 → 1234567; 12,50 → 12.5."""
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", raw):
        raw = raw.replace(".", "")
    raw = raw.replace(",", ".") if raw.count(",") == 1 and "." not in raw else raw
    if re.fullmatch(r"\d+\.\d+", raw):
        return raw.lstrip("0").rstrip("0").rstrip(".") or "0"
    return raw.lstrip("0") or "0"


def figures(text: str) -> set[tuple[str, str]]:
    """Cifras de un texto como (unidad, valor). La unidad evita que $30 pase por 30 %."""
    out = set()
    for m in _NUMBER.finditer(text):
        cur = (m["cur"] or "").strip().upper()
        unit = "%" if m["pct"] else "USD" if cur.startswith("US") else "$" if cur else ""
        out.add((unit, _value(m["num"])))
    return out


def problems(answer: str, facts: str) -> list[str]:
    """Motivos para rechazar la respuesta. Lista vacía = se puede mostrar."""
    out = [f"cifra que no viene del motor: {n}{u}" for u, n in sorted(figures(answer) - figures(facts))]
    text, known = _plain(answer), _plain(facts)
    allowed = {m.group() for m in _NUMBER_WORDS.finditer(known)}
    out += [f"cantidad en palabras: {w}" for w in sorted({m.group() for m in _NUMBER_WORDS.finditer(text)} - allowed)]
    out += [label for label, pattern in _ALWAYS_BAD.items() if re.search(pattern, text)]
    for m in re.finditer(_NEEDS_NEGATION, text):
        sentence = re.split(r"[.!?;:]", text[: m.start()])[-1]
        if not _NEGATIONS & set(re.findall(r"\w+", sentence)[-6:]):
            out.append(f"promesa: {m.group()}")
    return out
