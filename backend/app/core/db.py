from __future__ import annotations

from collections.abc import Iterator
import os
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings


def normalize_url(url: str) -> str:
    """Acepta postgres:// o postgresql:// y fuerza el driver psycopg (v3)."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    # El pooler de Supabase en modo transacción no admite sentencias preparadas.
    connect_args = {"prepare_threshold": None}
    # `hide_parameters`: si una consulta falla, el error no arrastra los montos ni los textos de la persona a los registros.
    if os.environ.get("VERCEL"):
        # En funciones serverless cada instancia vive poco: el pooler de Supabase hace el trabajo
        # y la app no mantiene conexiones abiertas entre peticiones.
        return create_engine(normalize_url(settings.database_url), poolclass=NullPool, connect_args=connect_args, hide_parameters=True)
    return create_engine(
        normalize_url(settings.database_url),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=2,
        connect_args=connect_args,
        hide_parameters=True,
    )


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_db() -> Iterator[Session]:
    session = _session_factory()()
    try:
        yield session
    finally:
        session.close()
