"""Señales de alerta de fraude (sección 7). Son reglas simples y explicables, no un veredicto."""
from __future__ import annotations

import re
import unicodedata

SFC_LOOKUP_URL = "https://www.superfinanciera.gov.co"

_PATTERNS: list[tuple[str, str]] = [
    ("garantizada", r"garantiz|sin (ningun )?riesgo|ganancia(s)? segura|rentabilidad fija diaria"),
    ("referidos", r"referid[oa]s?|multinivel|invita(r)? (a )?(tus |mas )?(amig|person|famil)|trae(r)? (a )?(tus )?amig|bono por (cada )?(persona|amigo)"),
    ("presion", r"ultim[oa]s? (cupo|dia|hora|oportunidad)|\bcupos\b|hoy mismo|solo (por )?hoy|decid(e|ir|as) (ya|hoy|rapido)|se acaba|antes de (las|hoy)"),
    ("cuenta_personal", r"cuenta (personal|de (un|una) (amig|asesor|persona|particular))|a (mi|su) (cuenta|nombre)|(nequi|daviplata) (de|del|a nombre)|persona natural|criptomoneda|\busdt\b"),
]


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def fraud_signals(
    *,
    supervised: bool | None,
    rate_ea: float | None = None,
    reference_ea: float | None = None,
    margin: float = 0.05,
    text: str = "",
) -> list[dict]:
    """`supervised` es None cuando no se pudo comprobar. Devuelve códigos; los textos están en guides.yaml."""
    out: list[dict] = []
    if supervised is not True:
        out.append({"code": "no_vigilada" if supervised is False else "vigilancia_sin_comprobar", "params": {}})
    if rate_ea is not None and reference_ea is not None and rate_ea > reference_ea + margin:
        out.append({"code": "tasa_muy_alta", "params": {"tasa": float(rate_ea), "promedio": float(reference_ea)}})
    clean = normalize(text)
    out += [{"code": code, "params": {}} for code, pattern in _PATTERNS if clean and re.search(pattern, clean)]
    return out


def fraud_level(signals: list[dict]) -> str:
    codes = {s["code"] for s in signals}
    if "no_vigilada" in codes or len(codes) >= 2:
        return "alto"
    return "medio" if codes else "sin_senales"
