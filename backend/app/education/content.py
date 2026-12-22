"""Carga del contenido versionado (YAML) y renderizado de textos a partir de códigos del motor."""
from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

CONTENT_DIR = Path(__file__).resolve().parent.parent / "content"

# Parámetros de los textos que NO son montos en pesos.
_PLAIN_KEYS = {"meses", "n", "dias", "nombre", "titulo", "plazo", "paso", "guia"}


@lru_cache
def load(name: str) -> dict:
    with open(CONTENT_DIR / f"{name}.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def format_cop(value: int | float) -> str:
    """$2.400.000 (separador de miles con punto, sin decimales)."""
    n = round(float(value))
    sign = "-" if n < 0 else ""
    return f"{sign}${abs(n):,}".replace(",", ".")


def format_pct(value: float, decimals: int = 1) -> str:
    return f"{value * 100:.{decimals}f} %".replace(".", ",")


def _fmt_params(params: dict) -> dict:
    out = {}
    for k, v in params.items():
        if k in _PLAIN_KEYS or isinstance(v, str) or isinstance(v, bool):
            out[k] = v
        elif v is None:
            out[k] = "—"
        elif isinstance(v, float):
            out[k] = format_pct(v)
        elif isinstance(v, int):
            out[k] = format_cop(v)
        else:
            out[k] = v
    return out


def fill(template: str, params: dict | None = None) -> str:
    """Pone los valores del motor en una plantilla: enteros en pesos, fracciones en % y fechas en DD/MM/AAAA."""
    params = {k: v.strftime("%d/%m/%Y") if isinstance(v, date) else v for k, v in (params or {}).items()}
    return template.format(**_fmt_params(params))


def render(section: str, code: str, params: dict | None = None) -> str:
    tpl = load("messages")[section][code]
    if isinstance(tpl, dict):
        tpl = tpl["text"]
    return tpl.format(**_fmt_params(params or {}))


def render_action(code: str, params: dict | None = None) -> dict:
    tpl = load("messages")["actions"][code]
    p = _fmt_params(params or {})
    return {"code": code, "title": tpl["title"].format(**p), "text": tpl["text"].format(**p), "link": tpl["link"].format(**p)}
