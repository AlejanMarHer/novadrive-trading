"""Gemini por la API de Interactions (docs/proveedores.md). Sin estado: `store: false` para que Google no guarde la conversación."""
from __future__ import annotations

import httpx

from app.ai.base import LLMError, LLMProvider, LLMResult

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
REVISION = "2026-05-20"


class Gemini(LLMProvider):
    name = "gemini"
    max_output_tokens = 2000

    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None):
        self._key, self.model, self._client = api_key, model, client

    def generate(self, system: str, prompt: str, schema: dict) -> LLMResult:
        body = {
            "model": self.model, "input": prompt, "system_instruction": system, "store": False,
            "generation_config": {"max_output_tokens": self.max_output_tokens, "thinking_level": "minimal"},
            "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
        }
        client = self._client or httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0))
        try:
            res = client.post(URL, json=body, headers={"x-goog-api-key": self._key, "Api-Revision": REVISION})
        except httpx.HTTPError as exc:
            raise LLMError(f"Gemini no responde ({type(exc).__name__})") from None
        finally:
            if self._client is None:
                client.close()
        if res.status_code != 200:
            raise LLMError(f"Gemini respondió {res.status_code}")
        try:
            data = res.json()
            if data["status"] != "completed":
                raise LLMError("Gemini no terminó la respuesta")
            text = "".join(
                block["text"] for step in data["steps"] if step["type"] == "model_output" for block in step["content"] if block["type"] == "text"
            )
            u = data["usage"]
            # Lo que el modelo «piensa» se cobra como salida.
            result = LLMResult(text, int(u["total_input_tokens"]), int(u["total_output_tokens"]) + int(u.get("total_thought_tokens") or 0))
        except (KeyError, TypeError, ValueError, AttributeError):
            raise LLMError("Gemini cambió el formato de su respuesta") from None
        if not text:
            raise LLMError("Gemini devolvió una respuesta vacía")
        return result
