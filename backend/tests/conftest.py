"""Pruebas contra PostgreSQL real (RLS y JSONB son específicos de Postgres).

Variables:
  TEST_ADMIN_DATABASE_URL  conexión del rol dueño (crea la BD de pruebas y migra).
                           Por defecto postgresql://postgres@127.0.0.1:5433/postgres
  REQUIRE_TEST_DB=1        falla (en vez de saltar) si no hay PostgreSQL. Se usa en CI.
Las pruebas puramente cuantitativas no necesitan base de datos.
"""
from __future__ import annotations

import json
import os
import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

ADMIN_URL = os.environ.get("TEST_ADMIN_DATABASE_URL", "postgresql://postgres@127.0.0.1:5433/postgres")
TEST_DB = os.environ.get("TEST_DB_NAME", "iia_pytest")  # un nombre por proceso permite correr archivos en paralelo
APP_PASSWORD = "clave-solo-para-pruebas"
ALLOWED = "usuaria@ejemplo.com"
SUPABASE_URL = "https://proyecto-prueba.supabase.co"

_KEY = ec.generate_private_key(ec.SECP256R1())
_KID = "kid-prueba"


def _jwks() -> str:
    pub = jwt.algorithms.ECAlgorithm.to_jwk(_KEY.public_key(), as_dict=True)
    pub.update({"kid": _KID, "alg": "ES256", "use": "sig"})
    return json.dumps({"keys": [pub]})


def make_token(email: str = ALLOWED, aal: str = "aal2", sub: str | None = None, exp_delta: int = 3600, key=None, **extra) -> str:
    now = int(time.time())
    claims = {
        "sub": sub or str(uuid.UUID(int=1)),
        "email": email,
        "aal": aal,
        "aud": "authenticated",
        "role": "authenticated",
        "iss": f"{SUPABASE_URL}/auth/v1",
        "iat": now,
        "exp": now + exp_delta,
        **extra,
    }
    return jwt.encode(claims, key or _KEY, algorithm="ES256", headers={"kid": _KID})


def all_routes(app) -> list[tuple[str, str, set[str]]]:
    """(ruta, nombre, métodos) de TODA la API, incluidas las que no salen en la documentación.

    FastAPI guarda cada grupo de rutas anidado: recorrer solo `app.routes` deja casi todas por fuera. Por eso se
    comprueba que no falte ninguna de las que la propia app declara.
    """
    from app.main import API_PREFIX

    def walk(routes, prefix=""):
        for r in routes:
            inner = getattr(r, "original_router", None)
            if inner is not None:
                yield from walk(inner.routes, API_PREFIX)
            else:
                yield prefix + getattr(r, "path", "") if not getattr(r, "path", "").startswith(API_PREFIX) else r.path, getattr(r, "name", "") or "", set(getattr(r, "methods", None) or ())

    found = list(walk(app.routes))
    missing = set(app.openapi()["paths"]) - {path for path, _, _ in found}
    assert not missing, f"Rutas sin revisar: {missing}"
    return found


def _db_url(base: str, dbname: str, user: str | None = None, password: str | None = None) -> str:
    from sqlalchemy.engine import make_url

    u = make_url(base).set(database=dbname)
    if user:
        u = u.set(username=user, password=password)
    return u.render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def database():
    import psycopg
    from sqlalchemy.engine import make_url

    admin = make_url(ADMIN_URL)
    conninfo = dict(host=admin.host, port=admin.port, user=admin.username, password=admin.password, dbname=admin.database)
    try:
        conn = psycopg.connect(**{k: v for k, v in conninfo.items() if v is not None}, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        if os.environ.get("REQUIRE_TEST_DB") == "1":  # en CI no se permite saltar estas pruebas
            raise
        pytest.skip("PostgreSQL de pruebas no disponible (TEST_ADMIN_DATABASE_URL)")
    with conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{TEST_DB}"')
        # Roles que existen en Supabase, para comprobar la denegación por defecto.
        for role in ("anon", "authenticated"):
            conn.execute(f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='{role}') THEN CREATE ROLE {role} NOLOGIN; END IF; END $$;")
        conn.execute(
            f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='app_api') THEN "
            f"CREATE ROLE app_api LOGIN PASSWORD '{APP_PASSWORD}'; END IF; END $$;"
        )

    # Igual que en Supabase: privilegios por defecto que abren las tablas y secuencias nuevas a
    # anon y authenticated. Las migraciones deben cerrarlas igualmente.
    with psycopg.connect(**{**{k: v for k, v in conninfo.items() if v is not None}, "dbname": TEST_DB}, autocommit=True) as c:
        c.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO anon, authenticated")
        c.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO anon, authenticated")

    owner_url = _db_url(ADMIN_URL, TEST_DB)
    from alembic import command
    from alembic.config import Config

    here = os.path.dirname(os.path.dirname(__file__))
    cfg = Config(os.path.join(here, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(here, "alembic"))
    cfg.set_main_option("sqlalchemy.url", owner_url.replace("%", "%%"))
    command.upgrade(cfg, "head")

    with psycopg.connect(**{**{k: v for k, v in conninfo.items() if v is not None}, "dbname": TEST_DB}, autocommit=True) as c:
        c.execute("GRANT app_backend TO app_api")
        c.execute(f"GRANT CONNECT ON DATABASE \"{TEST_DB}\" TO app_api")
        # Valores sembrados por las migraciones: cada prueba empieza con ellos.
        parameters = c.execute("SELECT value::text, source, source_url, verified_at, status, key FROM app_parameters").fetchall()
        assets = [r[0] for r in c.execute("SELECT symbol FROM assets")]
    app_url = _db_url(ADMIN_URL, TEST_DB, user="app_api", password=APP_PASSWORD)
    return {"owner_url": owner_url, "app_url": app_url, "alembic_cfg": cfg, "parameters": parameters, "assets": assets}


@pytest.fixture(scope="session")
def app_settings(database):
    os.environ.update(
        {
            "ENVIRONMENT": "test",
            "DATABASE_URL": database["app_url"],
            "SUPABASE_URL": SUPABASE_URL,
            "SUPABASE_JWKS_JSON": _jwks(),
            "ALLOWED_EMAILS": ALLOWED,
            "REQUIRE_MFA": "true",
            "FRONTEND_ORIGIN": "http://localhost:3000",
            "RATE_LIMIT_PER_MINUTE": "100000",
            "CRON_SECRET": "secreto-de-cron-solo-para-pruebas",
            "TELEGRAM_BOT_TOKEN": "",
            "TELEGRAM_CHAT_ID": "",
            "BACKUP_ENCRYPTION_KEY": "",
            "ALPHA_VANTAGE_API_KEY": "",
            "GEMINI_API_KEY": "",
            "SEC_EDGAR_USER_AGENT": "",
            "COINGECKO_API_KEY": "",
        }
    )
    from app.core import config, db

    config.get_settings.cache_clear()
    db.get_engine.cache_clear()
    db._session_factory.cache_clear()
    return config.get_settings()


@pytest.fixture()
def client(app_settings, database):
    import psycopg
    from fastapi.testclient import TestClient
    from sqlalchemy.engine import make_url

    # Cada prueba empieza con datos de usuario vacíos (los parámetros sembrados se restauran aparte).
    u = make_url(database["owner_url"])
    with psycopg.connect(host=u.host, port=u.port, user=u.username, password=u.password, dbname=u.database, autocommit=True) as c:
        tables = [r[0] for r in c.execute("SELECT relname FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='r'")]
        # Los activos sembrados se conservan (`assets` no se puede truncar sin arrastrar lo que la referencia).
        c.execute("TRUNCATE " + ", ".join(t for t in tables if t not in ("alembic_version", "app_parameters", "assets")))
        c.execute("DELETE FROM assets WHERE symbol <> ALL(%s)", (database["assets"],))
        for row in database["parameters"]:
            c.execute(
                "UPDATE app_parameters SET value = %s::jsonb, source = %s, source_url = %s, verified_at = %s, status = %s WHERE key = %s", row
            )

    from app.main import create_app

    with TestClient(create_app()) as c:
        c.headers["Authorization"] = f"Bearer {make_token()}"
        yield c
