"""Envío de mensajes por la API oficial de bots de Telegram. El token nunca sale en errores ni registros."""
from __future__ import annotations

import httpx

from app.core.config import Settings

BASE = "https://api.telegram.org"
MAX_TEXT = 4096


class TelegramError(Exception):
    """`permanent` = reintentar no lo arregla (token o chat equivocados)."""

    def __init__(self, message: str, *, permanent: bool, retry_after: int | None = None):
        super().__init__(message)
        self.permanent, self.retry_after = permanent, retry_after


def _call(settings: Settings, method: str, payload: dict, client: httpx.Client | None = None) -> dict | list:
    own = client is None
    client = client or httpx.Client(timeout=15)
    try:
        # `from None`: la excepción original incluye la URL y con ella el token.
        try:
            res = client.post(f"{BASE}/bot{settings.telegram_bot_token}/{method}", json=payload)
        except httpx.HTTPError as exc:
            raise TelegramError(f"Telegram no respondió ({type(exc).__name__})", permanent=False) from None
        try:
            data = res.json()
        except ValueError:
            raise TelegramError(f"Telegram respondió {res.status_code}", permanent=False) from None
        if res.status_code == 200 and data.get("ok"):
            return data["result"]
        if res.status_code == 429:
            wait = (data.get("parameters") or {}).get("retry_after")
            raise TelegramError("Telegram pidió esperar", permanent=False, retry_after=wait)
        hints = {401: "El token del bot no es válido", 403: "El bot no puede escribirte: ábrelo en Telegram y pulsa Iniciar", 404: "El token del bot no es válido"}
        hint = hints.get(res.status_code) or f"Telegram rechazó el mensaje ({res.status_code}). Revisa el identificador del chat"
        raise TelegramError(hint, permanent=res.status_code < 500)
    finally:
        if own:
            client.close()


def send(settings: Settings, text: str, client: httpx.Client | None = None) -> str:
    """Envía al único chat autorizado y devuelve el identificador del mensaje."""
    if not settings.telegram_ready:
        raise TelegramError("Telegram no está configurado", permanent=True)
    result = _call(
        settings, "sendMessage",
        {"chat_id": settings.telegram_chat_id, "text": text[:MAX_TEXT], "link_preview_options": {"is_disabled": True}}, client,
    )
    return str(result["message_id"])


def find_chats(settings: Settings, client: httpx.Client | None = None) -> list[dict]:
    """Chats privados que le han escrito al bot hace poco, para copiar el identificador correcto."""
    if not settings.telegram_bot_token:
        raise TelegramError("Falta el token del bot", permanent=True)
    seen: dict[int, dict] = {}
    for update in _call(settings, "getUpdates", {"timeout": 0, "allowed_updates": ["message"]}, client):
        chat = (update.get("message") or {}).get("chat") or {}
        if chat.get("type") == "private":
            seen[chat["id"]] = {"chat_id": str(chat["id"]), "name": chat.get("first_name") or "Sin nombre"}
    return list(seen.values())
