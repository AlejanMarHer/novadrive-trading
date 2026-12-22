"""Copias de seguridad cifradas (AES-256-GCM) en un almacén privado, y exportación legible.

Formato del archivo: b"IIA1" + 12 bytes de nonce + texto cifrado de un JSON comprimido con gzip.
Restauración: `python -m app.tools.restore_backup` (ver docs/despliegue.md).
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import insert, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import BackupFile, Base

MAGIC = b"IIA1"
# La cola es temporal; las tasas y los fondos son públicos y se vuelven a descargar.
SKIPPED = {
    "job_queue", "job_runs", "backup_files", "source_health", "cdt_reference_rates", "liquidity_funds",
    "price_history", "evaluations", "fundamentals", "ai_explanations", "candles", "market_quotes", "backtest_results",
}
# Tablas que la migración ya deja con filas: al restaurar, la copia manda sobre las que comparten clave.
SEEDED = {"app_parameters": "key", "assets": "symbol"}


class BackupError(Exception):
    pass


def tables():
    return [t for t in Base.metadata.sorted_tables if t.name not in SKIPPED]


def _plain(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, (Decimal, uuid.UUID)):
        return str(v)
    return v


def snapshot(db: Session) -> dict:
    data = {t.name: [{k: _plain(v) for k, v in row._mapping.items()} for row in db.execute(select(t))] for t in tables()}
    return {"format": 1, "created_at": datetime.now(timezone.utc).isoformat(), "tables": data}


def _key(settings: Settings) -> bytes:
    try:
        key = base64.b64decode(settings.backup_encryption_key, validate=True)
    except ValueError as exc:
        raise BackupError("BACKUP_ENCRYPTION_KEY no es base64 válido") from exc
    if len(key) != 32:
        raise BackupError("BACKUP_ENCRYPTION_KEY debe tener 32 bytes en base64")
    return key


def encrypt(data: dict, settings: Settings) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(12)
    plain = gzip.compress(json.dumps(data, ensure_ascii=False).encode())
    return MAGIC + nonce + AESGCM(_key(settings)).encrypt(nonce, plain, MAGIC)


def decrypt(blob: bytes, settings: Settings) -> dict:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if blob[:4] != MAGIC:
        raise BackupError("El archivo no es una copia de esta app")
    try:
        return json.loads(gzip.decompress(AESGCM(_key(settings)).decrypt(blob[4:16], blob[16:], MAGIC)))
    except InvalidTag as exc:
        raise BackupError("La clave no corresponde a esta copia o el archivo está dañado") from exc


def restore(db: Session, data: dict) -> dict[str, int]:
    """Carga una copia en una base recién migrada y vacía. No mezcla: si ya hay datos del usuario, se niega."""
    if data.get("format") != 1:
        raise BackupError("Formato de copia desconocido")
    counts = {}
    for t in tables():
        if t.name not in SEEDED and db.execute(select(t).limit(1)).first():
            raise BackupError(f"La tabla {t.name} ya tiene datos. Restaura en una base vacía")
    for t in tables():
        rows = data["tables"].get(t.name, [])
        if t.name in SEEDED and rows:
            natural = SEEDED[t.name]
            db.execute(t.delete().where(t.c[natural].in_([r[natural] for r in rows])))
        if rows:
            db.execute(insert(t), [{k: _typed(t.c[k], v) for k, v in r.items() if k in t.c} for r in rows])
            if "id" in t.c and t.c.id.type.python_type is int:  # la numeración sigue después del último registro
                db.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}', 'id'), (SELECT max(id) FROM {t.name}))"))
        counts[t.name] = len(rows)
    db.commit()
    return counts


def _typed(column, value):
    if value is None:
        return None
    py = column.type.python_type
    if py is datetime:
        return datetime.fromisoformat(value)
    if py is date:
        return date.fromisoformat(value)
    if py is Decimal:
        return Decimal(value)
    if py is uuid.UUID:
        return uuid.UUID(value)
    return value


# ---------- Almacén privado (Vercel Blob) ----------
def storage_ready() -> bool:
    return bool(os.environ.get("BLOB_READ_WRITE_TOKEN") or os.environ.get("BLOB_STORE_ID"))


def store_put(pathname: str, body: bytes) -> str:
    from vercel.blob import sync as blob

    return blob.put_blob(pathname, body, access="private", content_type="application/octet-stream", add_random_suffix=True).pathname


def store_get(pathname: str) -> bytes:
    from vercel.blob import sync as blob

    return blob.get_blob(pathname, access="private").body


def run(db: Session, settings: Settings) -> BackupFile:
    """Crea una copia, la sube y comprueba que lo guardado se puede leer y descifrar."""
    row = BackupFile(status="error", row_counts={})
    db.add(row)
    try:
        if not settings.backup_encryption_key:
            raise BackupError("Falta BACKUP_ENCRYPTION_KEY")
        if not storage_ready():
            raise BackupError("Falta conectar el almacén privado")
        data = snapshot(db)
        body = encrypt(data, settings)
        row.pathname = store_put(f"copias/{datetime.now(timezone.utc):%Y-%m-%d}.iia", body)
        if decrypt(store_get(row.pathname), settings)["tables"] != data["tables"]:
            raise BackupError("La copia guardada no coincide con los datos")
        row.size_bytes, row.sha256 = len(body), hashlib.sha256(body).hexdigest()
        row.row_counts = {k: len(v) for k, v in data["tables"].items()}
        row.status = "ok"
    except BackupError as exc:
        row.detail = str(exc)
    except Exception as exc:  # errores del almacén: se guarda el tipo, no el mensaje (podría traer una URL firmada)
        row.detail = f"El almacén falló ({type(exc).__name__})"
    db.commit()
    db.refresh(row)
    return row
