"""Restaura una copia cifrada en una base VACÍA recién migrada.

Uso (desde backend/):
    alembic upgrade head
    BACKUP_ENCRYPTION_KEY=… MIGRATIONS_DATABASE_URL=… python -m app.tools.restore_backup copia.iia
"""
from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import normalize_url
from app.services.backup_service import BackupError, decrypt, restore


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    settings = get_settings()
    engine = create_engine(normalize_url(settings.migrations_database_url), connect_args={"prepare_threshold": None})
    try:
        data = decrypt(Path(sys.argv[1]).read_bytes(), settings)
        with Session(engine) as db:
            counts = restore(db, data)
    except BackupError as exc:
        print(f"No se pudo restaurar: {exc}")
        return 1
    print(f"Copia del {data['created_at']} restaurada:")
    for name, n in counts.items():
        print(f"  {name}: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
