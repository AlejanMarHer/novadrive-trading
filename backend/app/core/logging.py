"""Logging sin secretos ni datos personales: nunca registramos cabeceras, cuerpos ni correos."""
from __future__ import annotations

import logging
import re

_PATTERNS = [
    re.compile(r"(?i)(bearer\s+)[a-z0-9\-_\.]+"),
    re.compile(r"(?i)(password=|token=|secret=|apikey=|api_key=)[^&\s]+"),
    re.compile(r"(?i)(bot)\d{5,}:[\w-]+"),  # token de Telegram dentro de la URL
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
]


def redact(text: str) -> str:
    for p in _PATTERNS:
        text = p.sub(lambda m: (m.group(1) if m.groups() else "") + "[oculto]", text)
    return text


class RedactFormatter(logging.Formatter):
    """Oculta también lo que aparezca en el detalle de una excepción."""

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg, record.args = redact(record.getMessage()), ()
        return True


def setup_logging() -> None:
    handler = logging.StreamHandler()
    handler.addFilter(RedactFilter())
    handler.setFormatter(RedactFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    # httpx registra cada URL y la de Telegram contiene el token.
    for name in ("httpx", "httpcore", "httpx2", "httpcore2"):
        logging.getLogger(name).setLevel(logging.WARNING)
