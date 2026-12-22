"""Prohibiciones verificadas automáticamente (secciones 7 y 18)."""
import re
import unicodedata
from pathlib import Path

from app.main import create_app
from tests.conftest import all_routes

ROOT = Path(__file__).resolve().parents[2]

# Sección 18: ninguna ruta de compra, venta, retiro, transferencia u órdenes.
FORBIDDEN_ROUTE = re.compile(
    r"(buy|sell|order|trade|withdraw|transfer|execut|swap|deposit|"
    r"compra|comprar|venta|vender|retiro|retirar|transferen|transferir|orden|ejecut|giro|consign)",
    re.IGNORECASE,
)


def test_no_hay_endpoints_de_ejecucion_financiera(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "test")
    app = create_app()
    offenders, checked = [], 0
    for path, name, _ in all_routes(app):
        checked += 1
        if path.startswith("/docs") or path.startswith("/openapi"):
            continue
        if FORBIDDEN_ROUTE.search(path) or FORBIDDEN_ROUTE.search(name):
            offenders.append(path)
    assert checked > 70
    assert offenders == [], f"Rutas prohibidas: {offenders}"


# Sección 7: sin urgencia artificial en plantillas, contenido ni interfaz.
URGENCY = [
    "ultima oportunidad",
    "no te lo pierdas",
    "no te la pierdas",
    "ahora o nunca",
    "solo por hoy",
    "por tiempo limitado",
    "oferta limitada",
    "date prisa",
    "apresurate",
    "antes de que sea tarde",
    "quedan pocos",
    "quedan pocas",
    "aprovecha ya",
    "actua ya",
    "actua rapido",
    "urgente",
    "no esperes mas",
]


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _files():
    yield from (ROOT / "backend" / "app").rglob("*.yaml")
    yield from (ROOT / "backend" / "app").rglob("*.md")
    yield from (ROOT / "backend" / "app").rglob("*.py")
    front = ROOT / "frontend" / "src"
    if front.exists():
        for ext in ("*.ts", "*.tsx"):
            yield from front.rglob(ext)


def test_sin_lenguaje_de_urgencia():
    hits = []
    checked = 0
    for f in _files():
        checked += 1
        if f.name == "validator.py":  # es la lista con la que se rechazan esas frases en las respuestas de la IA
            continue
        text = _norm(f.read_text(encoding="utf-8"))
        for phrase in URGENCY:
            if re.search(r"\b" + re.escape(phrase) + r"\b", text):
                hits.append(f"{f.relative_to(ROOT)}: «{phrase}»")
    assert checked > 5
    assert hits == [], "Lenguaje de urgencia encontrado:\n" + "\n".join(hits)


def test_ningun_secreto_en_el_codigo():
    pattern = re.compile(r"(sk_live|service_role\s*=\s*['\"]ey|-----BEGIN (RSA |EC )?PRIVATE KEY-----)")
    for f in _files():
        assert not pattern.search(f.read_text(encoding="utf-8")), f"Posible secreto en {f}"
