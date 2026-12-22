"""IA para redactar explicaciones. No calcula nada: solo reescribe en lenguaje simple los datos del motor."""
from __future__ import annotations

from app.ai.base import LLMProvider
from app.core.config import Settings


def provider(settings: Settings) -> LLMProvider | None:
    """Proveedor configurado, o None si no hay clave (la app sigue funcionando con plantillas)."""
    if not settings.gemini_api_key:
        return None
    from app.ai.gemini import Gemini

    return Gemini(settings.gemini_api_key, settings.gemini_model)
