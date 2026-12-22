"""Investment Intelligence AI – API.

PROHIBICIÓN ABSOLUTA: esta API no ejecuta operaciones financieras (compra, venta, retiro ni transferencia).
Una prueba automática recorre todas las rutas y falla si encuentra alguna.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api import (
    routes_alerts, routes_finance, routes_guides, routes_internal, routes_lab, routes_market, routes_opportunities, routes_portfolio, routes_system, routes_user,
)
from app.core.config import get_settings
from app.core.db import get_db
from app.core.logging import setup_logging
from app.core.ratelimit import RateLimitMiddleware
from app.core.safety import SafetyMiddleware
from app.core.security import get_current_user
from app.providers.base import ProviderError
from app.services import health_service
from app.services.guide_service import GuideError
from app.services.practice_service import LabError

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    setup_logging()
    settings = get_settings()
    problems = settings.problems()
    if problems:
        logging.getLogger("app").warning("Configuración incompleta: %s", "; ".join(problems))
        if settings.environment == "production":
            raise RuntimeError("Configuración insegura o incompleta en producción: " + "; ".join(problems))

    app = FastAPI(
        title="Investment Intelligence AI",
        version="0.5.0",
        description="API privada de apoyo a decisiones de inversión. No ejecuta operaciones financieras.",
        docs_url="/docs" if settings.environment != "production" else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.environment != "production" else None,
    )
    app.add_middleware(SafetyMiddleware)  # la más interna: hasta los errores salen con las cabeceras de CORS
    app.add_middleware(RateLimitMiddleware, per_minute=settings.rate_limit_per_minute)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.frontend_origin.split(",") if o.strip()],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        max_age=600,
    )

    @app.get("/health", tags=["sistema"])
    def health():
        """Sin autenticación y sin datos: solo indica que el proceso está vivo (para el monitoreo)."""
        return {"status": "ok"}

    @app.get("/health/tasks", tags=["sistema"])
    def health_tasks(response: Response, db: Session = Depends(get_db)):
        """Para el vigilante externo: ¿responde la base y corrieron las tareas hace poco? No muestra ningún otro dato."""
        try:
            ok = health_service.heartbeat_ok(db, datetime.now(timezone.utc))[0]
        except SQLAlchemyError:
            ok = False
        response.status_code = 200 if ok else 503
        return {"status": "ok" if ok else "atrasado"}

    for module in (routes_user, routes_finance, routes_portfolio, routes_market, routes_opportunities, routes_guides, routes_lab, routes_alerts, routes_system):
        # Toda ruta bajo /api/v1 exige sesión válida, allowlist y MFA (incluso el contenido educativo).
        app.include_router(module.router, prefix=API_PREFIX, dependencies=[Depends(get_current_user)])
    # Única excepción: el reloj de Vercel no tiene sesión y se identifica con CRON_SECRET (ADR 0009).
    app.include_router(routes_internal.router, prefix=API_PREFIX)

    @app.exception_handler(ProviderError)
    def provider_error(_, exc: ProviderError):
        return JSONResponse({"detail": {"code": "source_down", "message": f"{exc}. Intenta más tarde."}}, status_code=503)

    @app.exception_handler(LabError)
    @app.exception_handler(GuideError)
    def guide_error(_, exc: GuideError | LabError):
        return JSONResponse({"detail": {"code": exc.code, "message": exc.message}}, status_code=exc.status)

    return app


app = create_app()
