"""Última capa alrededor de las rutas: cabeceras, tamaño máximo de las peticiones y errores inesperados sin datos."""
from __future__ import annotations

import logging
import traceback

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse

log = logging.getLogger("app.errors")
MAX_BODY = 2 * 1024 * 1024  # el CSV más grande que acepta la app cabe de sobra
HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"detail": {"code": code, "message": message}}, status_code=status)


class SafetyMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started, size, over = False, 0, False
        docs = scope["path"].startswith("/docs")  # la documentación interactiva solo existe fuera de producción

        async def _send(message):
            nonlocal started
            if over and not started:
                return  # la petición ya se descartó: se responde abajo
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                for k, v in HEADERS.items():
                    if not (docs and k == "Content-Security-Policy"):
                        headers[k] = v
                headers.setdefault("Cache-Control", "no-store")  # son datos personales: ningún intermediario los guarda
            await send(message)

        async def _receive():
            nonlocal size, over
            message = await receive()
            size += len(message.get("body") or b"")
            if size > MAX_BODY:
                over = True
                return {"type": "http.disconnect"}
            return message

        declared = dict(scope["headers"]).get(b"content-length", b"0")
        over = declared.isdigit() and int(declared) > MAX_BODY
        try:
            if not over:
                await self.app(scope, _receive, _send)
        except Exception as exc:
            if over and not started:
                return await self._too_large(scope, receive, send)
            # Se registra el tipo y el lugar, nunca el mensaje: podría traer montos u otros datos.
            where = [f"{f.filename.rsplit('/app/', 1)[-1]}:{f.lineno}" for f in traceback.extract_tb(exc.__traceback__) if "/app/" in f.filename]
            log.error("Error inesperado %s en %s %s (%s)", type(exc).__name__, scope["method"], scope["path"], " > ".join(where[-4:]))
            if started:
                raise
            await _error(500, "internal", "Algo falló en el servidor. Tus datos guardados no se perdieron. Intenta de nuevo en un momento.")(scope, receive, _send)
        if over and not started:
            await self._too_large(scope, receive, send)

    @staticmethod
    async def _too_large(scope, receive, send):
        response = _error(413, "too_large", "El archivo o el texto es demasiado grande")
        response.headers.update(HEADERS)
        await response(scope, receive, send)
