"""Quita a anon/authenticated los privilegios que Supabase concede por defecto en el esquema public.

Supabase configura privilegios por defecto que dan acceso a anon y authenticated sobre las tablas y
secuencias nuevas. La 0001 ya los revoca tabla por tabla; esta migración también los quita de las
secuencias (p. ej. la de audit_logs) y de los privilegios por defecto, para que una tabla futura
quede cerrada aunque una migración olvide revocarlos.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-22
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$ DECLARE r text; BEGIN
          FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
              EXECUTE 'REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM ' || quote_ident(r);
              EXECUTE 'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM ' || quote_ident(r);
              EXECUTE 'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM ' || quote_ident(r);
              EXECUTE 'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM ' || quote_ident(r);
            END IF;
          END LOOP;
        END $$;
        """
    )


def downgrade() -> None:
    # No se restauran privilegios públicos: la denegación por defecto es intencional.
    pass
