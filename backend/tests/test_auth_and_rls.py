"""Autenticación (JWT de Supabase, allowlist, MFA) y RLS con denegación por defecto."""
import uuid

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy.engine import make_url

from tests.conftest import make_token


def test_health_sin_autenticacion(client):
    r = client.get("/health", headers={"Authorization": ""})
    assert r.status_code == 200 and r.json() == {"status": "ok"}


@pytest.mark.parametrize(
    "token,status,code",
    [
        ("", 401, "missing_token"),
        ("no-es-un-jwt", 401, "invalid_token"),
        (lambda: make_token(email="intruso@ejemplo.com"), 403, "not_allowed"),
        (lambda: make_token(aal="aal1"), 403, "mfa_required"),
        (lambda: make_token(exp_delta=-120), 401, "token_expired"),
        (lambda: make_token(key=ec.generate_private_key(ec.SECP256R1())), 401, "invalid_token"),
        (lambda: make_token(aud="otra-audiencia"), 401, "invalid_token"),
        (lambda: make_token(iss="https://otro.supabase.co/auth/v1"), 401, "invalid_token"),
        (lambda: jwt.encode({"sub": str(uuid.uuid4()), "email": "usuaria@ejemplo.com", "aud": "authenticated", "aal": "aal2", "exp": 9999999999}, "x" * 32, algorithm="HS256"), 401, "invalid_token"),
    ],
)
def test_rechazos_de_autenticacion(client, token, status, code):
    tok = token() if callable(token) else token
    r = client.get("/api/v1/me", headers={"Authorization": f"Bearer {tok}" if tok else ""})
    assert r.status_code == status, r.text
    assert r.json()["detail"]["code"] == code


@pytest.mark.parametrize("path", ["/api/v1/glossary", "/api/v1/questionnaire", "/api/v1/today", "/api/v1/system/status"])
def test_todas_las_rutas_exigen_sesion(client, path):
    assert client.get(path, headers={"Authorization": ""}).status_code == 401


def test_acceso_permitido_y_correo_sin_distinguir_mayusculas(client):
    r = client.get("/api/v1/me", headers={"Authorization": f"Bearer {make_token(email='Usuaria@Ejemplo.com')}"})
    assert r.status_code == 200
    body = r.json()
    assert body["mfa"] == "aal2"
    assert body["profile"]["experience_level"] == "principiante"
    assert body["profile"]["configured_risk_profile"] == "moderado_conservador"
    assert body["profile"]["emergency_months"] == 6


def test_cors_solo_frontend(client):
    ok = client.options("/api/v1/me", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    bad = client.options("/api/v1/me", headers={"Origin": "https://malicioso.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers


def _owner(database):
    u = make_url(database["owner_url"])
    return psycopg.connect(host=u.host, port=u.port, user=u.username, password=u.password, dbname=u.database, autocommit=True)


def _app(database):
    u = make_url(database["app_url"])
    return psycopg.connect(host=u.host, port=u.port, user=u.username, password=u.password, dbname=u.database, autocommit=True)


def test_rls_activado_en_todas_las_tablas(database):
    with _owner(database) as c:
        rows = c.execute(
            "SELECT relname, relrowsecurity FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'"
        ).fetchall()
        assert rows and all(rls for _, rls in rows), rows
        bypass = c.execute("SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = 'app_backend'").fetchone()
        assert bypass == (False, False)


@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_roles_publicos_de_supabase_sin_acceso(database, role):
    with _owner(database) as c:
        tables = [r[0] for r in c.execute("SELECT relname FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='r'")]
        for t in tables:
            c.execute(f"SET ROLE {role}")
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                c.execute(f"SELECT 1 FROM public.{t} LIMIT 1")
            c.execute("RESET ROLE")


@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_sin_secuencias_ni_privilegios_por_defecto_publicos(database, role):
    """Las secuencias y las tablas futuras tampoco quedan abiertas (Supabase las abre por defecto)."""
    with _owner(database) as c:
        seqs = c.execute(
            "SELECT count(*) FROM information_schema.role_usage_grants WHERE object_schema='public' AND grantee=%s", (role,)
        ).fetchone()[0]
        assert seqs == 0
        defaults = c.execute(
            "SELECT count(*) FROM pg_default_acl d JOIN pg_namespace n ON n.oid=d.defaclnamespace, "
            "aclexplode(d.defaclacl) a WHERE n.nspname='public' AND a.grantee=(SELECT oid FROM pg_roles WHERE rolname=%s)",
            (role,),
        ).fetchone()[0]
        assert defaults == 0


def test_rls_deniega_aunque_se_otorgue_un_permiso_por_error(database):
    """Defensa en profundidad: sin política para `authenticated`, RLS devuelve cero filas."""
    with _owner(database) as c:
        c.execute("INSERT INTO goals (user_id, name, target_amount, target_date) VALUES (gen_random_uuid(), 'x', 1, '2030-01-01')")
        c.execute("GRANT SELECT ON goals TO authenticated")
        try:
            c.execute("SET ROLE authenticated")
            assert c.execute("SELECT count(*) FROM goals").fetchone()[0] == 0
            c.execute("RESET ROLE")
        finally:
            c.execute("RESET ROLE")
            c.execute("REVOKE SELECT ON goals FROM authenticated")
            c.execute("DELETE FROM goals WHERE name = 'x'")


def test_rol_de_la_api_con_privilegios_minimos(database):
    with _app(database) as c:
        assert c.execute("SELECT count(*) FROM app_parameters").fetchone()[0] >= 9
        c.execute("INSERT INTO audit_logs (action, entity) VALUES ('prueba', 'prueba')")
        for stmt in (
            "UPDATE audit_logs SET action = 'x'",  # auditoría append-only
            "DELETE FROM audit_logs",
            "DELETE FROM financial_diagnostics",  # historial de diagnósticos append-only
            "DELETE FROM app_parameters",
            "CREATE TABLE public.intrusa (id int)",
            "DROP TABLE goals",
        ):
            with pytest.raises((psycopg.errors.InsufficientPrivilege, psycopg.errors.DependentObjectsStillExist)):
                c.execute(stmt)


def test_modelos_coinciden_con_migraciones(database):
    """Alembic es la fuente de verdad; los modelos SQLAlchemy no deben divergir."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine

    from app.core.db import normalize_url
    from app.models import Base

    engine = create_engine(normalize_url(database["owner_url"]))
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    engine.dispose()
    assert diff == [], diff
