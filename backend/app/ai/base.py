"""Interfaz de los proveedores de IA. Añadir otro (p. ej. OpenAI) es implementar `LLMProvider`; el núcleo no cambia."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class LLMError(Exception):
    """El mensaje es apto para mostrarse: nunca incluye claves ni el texto enviado."""


@dataclass(frozen=True)
class LLMResult:
    text: str
    tokens_in: int
    tokens_out: int


class LLMProvider(ABC):
    name: str
    model: str
    max_output_tokens: int

    @abstractmethod
    def generate(self, system: str, prompt: str, schema: dict) -> LLMResult:
        """Devuelve un JSON (texto) que sigue `schema`. Lanza `LLMError` si no responde."""
