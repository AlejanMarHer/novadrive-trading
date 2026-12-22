"""Fase 5: salud, prueba de restauración de copias y refuerzos de seguridad."""
import base64
import logging
import os
import re
from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import Settings, get_settings
from app.services import backup_service, health_service
from tests.conftest import all_routes, make_token
from tests.test_fase2_flow import API, _cdt, _ready_user, _sql, _tick, fuentes  # noqa: F401

UTC = timezone.utc


def _checks(client) -> dict:
    r = client.get(f"{API}/system/health").json()
    return {c["key"]: c for c in r["checks"]} | {"_": r["status"]}


@pytest.fixture()
def almacen(monkeypatch):
    """Almacén de copias en memoria, con una clave de cifrado de prueba."""
    store: dict[str, bytes] = {}

    def put(name, body):
        name = f"{name}-{len(store)}"
        store[name] = body
        return name

    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "falso")
    monkeypatch.setattr(backup_service, "store_put", put)
    monkeypatch.setattr(backup_service, "store_get", store.__getitem__)
    monkeypatch.setattr(get_settings(), "backup_encryption_key", base64.b64encode(os.urandom(32)).decode())
    return store


def _counts(database) -> dict:
    return {t.name: _sql(database, f"SELECT count(*) FROM {t.name}")[0][0] for t in backup_service.tables() if t.name != "audit_logs"}


# ---------- Salud ----------
def test_vigilante_externo(client, fuentes, database):  # noqa: F811
    bare = {"Authorization": ""}
    r = client.get("/health/tasks", headers=bare)
    assert r.status_code == 503 and r.json() == {"status": "atrasado"}  # aún no corre ninguna tarea
    _tick(client)
    r = client.get("/health/tasks", headers=bare)
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    _sql(database, "UPDATE source_health SET last_success_at = now() - interval '3 hours' WHERE key = 'worker'")
    assert client.get("/health/tasks", headers=bare).status_code == 503


def test_revision_de_salud(client, fuentes, almacen, database):  # noqa: F811
    c = _checks(client)
    assert c["_"] == "aviso" and c["tareas"]["status"] == "aviso" and c["telegram"]["status"] == "opcional" and "laboratorio" not in c
    _tick(client)  # hace la primera copia
    _tick(client)  # con una copia guardada, se programa su prueba
    c = _checks(client)
    assert {k for k, v in c.items() if k != "_" and v["status"] not in ("ok", "opcional")} == set(), c
    assert c["_"] == "ok"
    _sql(database, "UPDATE backup_files SET created_at = now() - interval '10 days'")
    _sql(database, "UPDATE source_health SET consecutive_failures = 9, last_success_at = now() - interval '4 days' WHERE key = 'trm'")
    _sql(database, "UPDATE job_queue SET status = 'fallida', finished_at = now() WHERE kind = 'limpieza'")
    c = _checks(client)
    assert c["copias"]["status"] == c["fuentes"]["status"] == c["_"] == "problema" and c["fallas"]["status"] == "aviso"


def test_un_problema_avisa_una_vez_por_semana(client, fuentes, almacen, database):  # noqa: F811
    _ready_user(client)
    _tick(client)
    _sql(database, "UPDATE backup_files SET created_at = now() - interval '10 days'")
    for _ in range(2):
        _sql(database, "DELETE FROM job_queue WHERE kind = 'avisos'")
        _tick(client)
    found = [a for a in client.get(f"{API}/alerts").json()["alerts"] if "atención" in a["title"]]
    assert len(found) == 1 and found[0]["link"] == "/configuracion#sistema" and found[0]["source"]


def test_espacio_de_la_base(client, monkeypatch):
    for limit, expected in ((10**12, "ok"), (1, "problema")):
        monkeypatch.setattr(health_service, "DB_LIMIT", limit)
        assert _checks(client)["espacio"]["status"] == expected


# ---------- Prueba de restauración ----------
def test_ensayo_no_toca_los_datos(client, fuentes, almacen, database):  # noqa: F811
    _tick(client)
    _ready_user(client)
    _cdt(client, 100)
    copy = client.post(f"{API}/backups").json()
    assert copy["restore"] is None
    _cdt(client, 200)  # lo registrado después de la copia debe seguir ahí
    before = _counts(database)
    r = client.post(f"{API}/backups/{copy['id']}/test").json()
    assert r["restore"]["status"] == "ok" and f"{copy['rows']} registros" in r["restore"]["detail"]
    assert _counts(database) == before
    assert _sql(database, "SELECT count(*) FROM pg_class WHERE relname LIKE 'ensayo%'")[0][0] == 0


def test_ensayo_detecta_copias_malas(client, fuentes, almacen, database, monkeypatch):  # noqa: F811
    _tick(client)
    _ready_user(client)
    copy = client.post(f"{API}/backups").json()
    test = lambda: client.post(f"{API}/backups/{copy['id']}/test").json()["restore"]  # noqa: E731
    name = _sql(database, "SELECT pathname FROM backup_files WHERE id = %s", (copy["id"],))[0][0]
    good = almacen[name]

    almacen[name] = good[:-1] + bytes([good[-1] ^ 1])
    assert test()["status"] == "error" and "cambió" in test()["detail"]
    assert _checks(client)["restauracion"]["status"] == "problema"
    del almacen[name]
    assert "almacén" in test()["detail"]
    almacen[name] = good
    monkeypatch.setattr(get_settings(), "backup_encryption_key", base64.b64encode(b"0" * 32).decode())
    assert "clave" in test()["detail"]


@pytest.mark.parametrize("damage", ["huerfano", "regla"])
def test_ensayo_revisa_relaciones_y_reglas(client, fuentes, almacen, database, damage):  # noqa: F811
    from app.core import db as core_db

    _tick(client)
    _ready_user(client)
    _cdt(client, 100)
    with core_db._session_factory()() as db:
        data = backup_service.snapshot(db)
        assert backup_service.rehearse(db, data)["portfolio_positions"] == 1
        position = data["tables"]["portfolio_positions"][0]
        if damage == "huerfano":
            position["asset_id"] = "00000000-0000-0000-0000-000000000009"
            with pytest.raises(backup_service.BackupError, match="apuntan"):
                backup_service.rehearse(db, data)
        else:
            position["amount_invested"] = "-1"
            with pytest.raises(Exception, match="ck_position_amount"):
                backup_service.rehearse(db, data)


# ---------- Seguridad ----------
def test_ninguna_ruta_responde_sin_sesion(client):
    """Recorre TODAS las rutas: solo /health y /health/tasks son públicas, y el reloj exige su propio secreto."""
    public, checked = {"/health", "/health/tasks"}, 0
    for path, _, methods in all_routes(client.app):
        if path in public or path.startswith(("/docs", "/openapi")):
            continue
        url = re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000001", path)
        for method in methods - {"HEAD", "OPTIONS"}:
            r = client.request(method, url, headers={"Authorization": ""})
            assert r.status_code == 401, f"{method} {path} respondió {r.status_code}"
            checked += 1
    assert checked > 60


def test_cabeceras_y_sin_cache(client):
    for path in ("/health", f"{API}/me", f"{API}/no-existe"):
        h = client.get(path).headers
        assert h["x-content-type-options"] == "nosniff" and h["cache-control"] == "no-store" and "default-src 'none'" in h["content-security-policy"]


def test_error_inesperado_no_muestra_ni_registra_datos(client, monkeypatch, caplog):
    from app.api import routes_user

    def broken(*_):
        raise ValueError("ahorros 15000000 de usuaria@ejemplo.com")

    monkeypatch.setattr(routes_user, "today_view", broken)
    with caplog.at_level(logging.ERROR):
        r = client.get(f"{API}/today", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 500 and r.json()["detail"]["code"] == "internal"
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"  # sin esto el navegador ocultaría el mensaje
    assert "15000000" not in r.text + caplog.text and "ValueError" in caplog.text and "/api/v1/today" in caplog.text


def test_errores_de_la_base_sin_valores(client):
    from sqlalchemy import text
    from sqlalchemy.exc import SQLAlchemyError

    from app.core.db import get_engine

    with pytest.raises(SQLAlchemyError) as e, get_engine().connect() as c:
        c.execute(text("SELECT * FROM no_existe WHERE monto = :m"), {"m": "987654321"})
    assert "987654321" not in str(e.value)


def test_registro_oculta_datos_en_el_detalle_del_error():
    from app.core.logging import RedactFormatter

    try:
        raise RuntimeError("fallo con usuaria@ejemplo.com y token=abc123")
    except RuntimeError:
        import sys

        rec = logging.LogRecord("x", 40, "f", 1, "falló", (), sys.exc_info())
    out = RedactFormatter("%(message)s").format(rec)
    assert "RuntimeError" in out and "usuaria@" not in out and "abc123" not in out


def test_peticion_demasiado_grande(client):
    r = client.post(f"{API}/journal", content=b"x" * (2 * 1024 * 1024 + 1), headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["detail"]["code"] == "too_large"

    def chunks():  # sin declarar el tamaño
        for _ in range(40):
            yield b"x" * 65536

    assert client.post(f"{API}/journal", content=chunks(), headers={"Content-Type": "application/json"}).status_code == 413


def test_limite_de_peticiones_no_acumula_memoria(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.core import ratelimit

    monkeypatch.setattr(ratelimit, "MAX_CLIENTS", 3)
    app = FastAPI()
    app.get("/x")(lambda: 1)
    layer = ratelimit.RateLimitMiddleware(app, per_minute=2)
    clock = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: clock[0])
    c = TestClient(layer)
    codes = [c.get("/x", headers={"X-Forwarded-For": "1.1.1.1"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    for i in range(20):
        clock[0] += 61
        c.get("/x", headers={"X-Forwarded-For": f"2.2.2.{i}"})
    assert len(layer.hits) <= 3


def test_configuracion_insegura_no_arranca():
    base = dict(
        _env_file=None, environment="production", database_url="x", allowed_emails="a@b.co", supabase_url="https://x.supabase.co", require_mfa=True,
        frontend_origin="https://app.ejemplo.com", cron_secret="s" * 32,
    )
    assert Settings(**base).problems() == []
    for change in ({"require_mfa": False}, {"frontend_origin": "http://app.ejemplo.com"}, {"cron_secret": "corto"}, {"allowed_emails": ""}):
        assert Settings(**base | change).problems(), change


def test_actividad_propia_y_sin_detalle(client):
    client.put(f"{API}/profile", json={"detail_mode": "avanzado"})
    items = client.get(f"{API}/activity").json()
    assert items[0]["action"] == "actualizar" and set(items[0]) == {"id", "action", "entity", "created_at"}
    other = {"Authorization": f"Bearer {make_token(sub='00000000-0000-0000-0000-0000000000aa')}"}
    assert [i["action"] for i in client.get(f"{API}/activity", headers=other).json()] == ["crear"]


def test_ultima_prueba_vieja_se_avisa(client, almacen, fuentes, database):  # noqa: F811
    _tick(client)
    _tick(client)
    old = datetime.now(UTC) - timedelta(days=50)
    _sql(database, "UPDATE backup_files SET restore_tested_at = %s", (old,))
    assert _checks(client)["restauracion"]["status"] == "aviso"
