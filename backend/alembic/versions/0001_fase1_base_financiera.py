"""Fase 1 – Mi base financiera: tablas del usuario, portafolio manual, diario, parámetros, auditoría y RLS.

Revision ID: 0001
Revises:
Create Date: 2026-12-15
"""
import datetime as _dt
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

MONEY = sa.Numeric(18, 2)
RATE = sa.Numeric(10, 6)
JSONB = postgresql.JSONB(astext_type=sa.Text())

# Tablas y permisos del rol de la API. audit_logs es solo-inserción (append-only).
TABLE_GRANTS = {
    "investor_profiles": "SELECT, INSERT, UPDATE",
    "financial_diagnostics": "SELECT, INSERT",
    "goals": "SELECT, INSERT, UPDATE, DELETE",
    "debts": "SELECT, INSERT, UPDATE, DELETE",
    "risk_questionnaire_responses": "SELECT, INSERT",
    "user_limits": "SELECT, INSERT, UPDATE",
    "learning_progress": "SELECT, INSERT, DELETE",
    "portfolio_positions": "SELECT, INSERT, UPDATE, DELETE",
    "decision_journal": "SELECT, INSERT, UPDATE",
    "app_parameters": "SELECT, UPDATE",
    "audit_logs": "SELECT, INSERT",
}


def _created():
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _updated():
    return sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _uuid_pk():
    return sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def upgrade() -> None:
    op.create_table(
        "investor_profiles",
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("experience_level", sa.String(20), nullable=False, server_default="principiante"),
        sa.Column("configured_risk_profile", sa.String(30), nullable=False, server_default="moderado_conservador"),
        sa.Column("risk_override_acknowledged_at", sa.DateTime(timezone=True)),
        sa.Column("emergency_months", sa.Integer(), nullable=False, server_default="6"),
        sa.Column("detail_mode", sa.String(10), nullable=False, server_default="simple"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="COP"),
        sa.Column("timezone", sa.String(40), nullable=False, server_default="America/Bogota"),
        sa.Column("reference_capital_min", MONEY, nullable=False, server_default="5000000"),
        sa.Column("reference_capital_max", MONEY, nullable=False, server_default="20000000"),
        sa.Column("diagnostic_review_months", sa.Integer(), nullable=False, server_default="6"),
        sa.Column("reflection_hours", sa.Integer(), nullable=False, server_default="24"),
        sa.Column("reflection_hours_speculative", sa.Integer(), nullable=False, server_default="72"),
        _created(),
        _updated(),
        sa.CheckConstraint("experience_level IN ('principiante','intermedio')", name="ck_profile_level"),
        sa.CheckConstraint(
            "configured_risk_profile IN ('conservador','moderado_conservador','moderado','arriesgado')",
            name="ck_profile_risk",
        ),
        sa.CheckConstraint("emergency_months BETWEEN 3 AND 12", name="ck_profile_emergency_months"),
        sa.CheckConstraint("detail_mode IN ('simple','avanzado')", name="ck_profile_detail"),
    )
    op.create_table(
        "financial_diagnostics",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("inputs", JSONB, nullable=False),
        sa.Column("result", JSONB, nullable=False),
        sa.Column("traffic_light", sa.String(10), nullable=False),
        sa.Column("investable_capital", MONEY, nullable=False),
        _created(),
        sa.CheckConstraint("traffic_light IN ('rojo','amarillo','verde')", name="ck_diag_light"),
    )
    op.create_index("ix_financial_diagnostics_user_id", "financial_diagnostics", ["user_id", "created_at"])
    op.create_table(
        "goals",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("target_amount", MONEY, nullable=False),
        sa.Column("target_date", sa.Date(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("current_saved", MONEY, nullable=False, server_default="0"),
        sa.Column("notes", sa.Text()),
        _created(),
        _updated(),
        sa.CheckConstraint("target_amount > 0", name="ck_goal_amount"),
        sa.CheckConstraint("priority BETWEEN 1 AND 3", name="ck_goal_priority"),
        sa.CheckConstraint("current_saved >= 0", name="ck_goal_saved"),
    )
    op.create_index("ix_goals_user_id", "goals", ["user_id"])
    op.create_table(
        "debts",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("balance", MONEY, nullable=False),
        sa.Column("rate_ea", RATE, nullable=False),
        sa.Column("monthly_payment", MONEY, nullable=False),
        _created(),
        _updated(),
        sa.CheckConstraint("balance >= 0 AND monthly_payment >= 0 AND rate_ea >= 0", name="ck_debt_nonneg"),
    )
    op.create_index("ix_debts_user_id", "debts", ["user_id"])
    op.create_table(
        "risk_questionnaire_responses",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("questionnaire_version", sa.Integer(), nullable=False),
        sa.Column("answers", JSONB, nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("profile", sa.String(30), nullable=False),
        _created(),
    )
    op.create_index("ix_risk_questionnaire_responses_user_id", "risk_questionnaire_responses", ["user_id", "created_at"])
    op.create_table(
        "user_limits",
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("max_pct_per_asset", RATE, nullable=False),
        sa.Column("max_pct_per_category", RATE, nullable=False),
        sa.Column("max_per_entity_cop", MONEY, nullable=False),
        sa.Column("max_pct_usd", RATE, nullable=False),
        sa.Column("max_pct_speculative", RATE, nullable=False),
        sa.Column("max_hypothetical_loss_pct", RATE, nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        _updated(),
    )
    op.create_table(
        "learning_progress",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("item_key", sa.String(80), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "item_key", name="uq_learning_item"),
    )
    op.create_index("ix_learning_progress_user_id", "learning_progress", ["user_id"])
    op.create_table(
        "portfolio_positions",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("product_type", sa.String(30), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("entity", sa.String(120)),
        sa.Column("currency", sa.String(3), nullable=False, server_default="COP"),
        sa.Column("amount_invested", MONEY, nullable=False),
        sa.Column("rate_ea", RATE),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("maturity_date", sa.Date()),
        sa.Column("current_value", MONEY),
        sa.Column("current_value_date", sa.Date()),
        sa.Column("status", sa.String(10), nullable=False, server_default="activa"),
        sa.Column("notes", sa.Text()),
        _created(),
        _updated(),
        sa.CheckConstraint(
            "product_type IN ('cuenta_ahorro','fondo_liquidez','fic','cdt','etf','accion','cripto','otro')",
            name="ck_position_type",
        ),
        sa.CheckConstraint("status IN ('activa','cerrada')", name="ck_position_status"),
        sa.CheckConstraint("amount_invested >= 0", name="ck_position_amount"),
    )
    op.create_index("ix_portfolio_positions_user_id", "portfolio_positions", ["user_id"])
    op.create_table(
        "decision_journal",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("position_id", sa.Uuid(), sa.ForeignKey("portfolio_positions.id", ondelete="SET NULL")),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("decision_date", sa.Date(), nullable=False),
        sa.Column("why", sa.Text(), nullable=False),
        sa.Column("expected", sa.Text(), nullable=False),
        sa.Column("exit_condition", sa.Text(), nullable=False),
        sa.Column("reviews", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        _created(),
    )
    op.create_index("ix_decision_journal_user_id", "decision_journal", ["user_id"])
    op.create_table(
        "app_parameters",
        sa.Column("key", sa.String(80), primary_key=True),
        sa.Column("value", JSONB, nullable=False),
        sa.Column("unit", sa.String(20)),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source", sa.Text()),
        sa.Column("source_url", sa.Text()),
        sa.Column("verified_at", sa.Date()),
        sa.Column("status", sa.String(25), nullable=False),
        _updated(),
        sa.CheckConstraint(
            "status IN ('verificado','pendiente_verificar','sugerido','sin_valor')", name="ck_param_status"
        ),
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("user_id", sa.Uuid()),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("entity", sa.String(60), nullable=False),
        sa.Column("entity_id", sa.String(80)),
        sa.Column("details", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        _created(),
    )
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    _seed_parameters()
    _security()


def _security() -> None:
    """Defensa en profundidad: RLS activado en todas las tablas, denegación por defecto.

    - `anon` y `authenticated` (roles de Supabase/PostgREST) no tienen ningún permiso ni política:
      aunque alguien use la clave pública de Supabase, no puede leer ni escribir nada.
    - `app_backend` (NOLOGIN) es el rol de la API. El usuario de conexión (`app_api`) se crea a mano
      con contraseña (ver docs/despliegue.md) y recibe `GRANT app_backend TO app_api`.
    """
    op.execute(
        """
        DO $$ BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_backend') THEN
            CREATE ROLE app_backend NOLOGIN NOBYPASSRLS;
          END IF;
        END $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO app_backend")
    # La tabla de control de Alembic tampoco debe quedar expuesta por la API pública de Supabase.
    op.execute("ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON public.alembic_version FROM PUBLIC")
    op.execute(
        """
        DO $$ DECLARE r text; BEGIN
          FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
              EXECUTE 'REVOKE ALL ON public.alembic_version FROM ' || quote_ident(r);
            END IF;
          END LOOP;
        END $$;
        """
    )
    for table, grants in TABLE_GRANTS.items():
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL ON public.{table} FROM PUBLIC")
        op.execute(
            f"""
            DO $$ DECLARE r text; BEGIN
              FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                  EXECUTE 'REVOKE ALL ON public.{table} FROM ' || quote_ident(r);
                END IF;
              END LOOP;
            END $$;
            """
        )
        op.execute(f"GRANT {grants} ON public.{table} TO app_backend")
        op.execute(
            f"CREATE POLICY app_backend_all ON public.{table} AS PERMISSIVE FOR ALL TO app_backend USING (true) WITH CHECK (true)"
        )


PARAMETERS = [
    # key, value, unit, description, source, source_url, verified_at, status
    (
        "fogafin_coverage_cop", 50000000, "cop",
        "Cobertura del seguro de depósitos de Fogafín por persona y por entidad inscrita.",
        "Fogafín – Seguro de Depósitos (ABC del proceso de pago); confirmado en prensa de nov. 2026",
        "https://www.fogafin.gov.co/", "2026-12-15", "verificado",
    ),
    (
        "gmf_rate", 0.004, "fraccion",
        "Gravamen a los Movimientos Financieros (4 por mil).",
        "Estatuto Tributario, art. 872", "https://normograma.dian.gov.co/", None, "pendiente_verificar",
    ),
    (
        "withholding_rate_cdt", 0.04, "fraccion",
        "Retención en la fuente sobre rendimientos de CDT/CDAT. El Decreto 572 de 2025 la fijó en 4 %; la DIAN informó "
        "la suspensión provisional de los arts. 2 a 8 de ese decreto. Confirmar la tarifa vigente con un contador.",
        "Decreto 572 de 2025 (art. 1) y comunicado DIAN 070 de 2026",
        "https://normograma.dian.gov.co/dian/compilacion/docs/decreto_0572_2025.htm", None, "pendiente_verificar",
    ),
    (
        "cdt_reference_rate_ea", None, "fraccion",
        "Tasa EA de referencia de CDT (promedio reportado). Se usa para comparar deudas vs. inversión. "
        "En la Fase 2 se actualiza desde BanRep/SFC; mientras tanto regístrala con su fuente y fecha.",
        None, None, None, "sin_valor",
    ),
    (
        "inflation_12m", None, "fraccion",
        "Inflación anual (IPC, últimos 12 meses). En la Fase 2 se actualiza desde BanRep/DANE.",
        None, None, None, "sin_valor",
    ),
    (
        "debt_priority_margin", 0.02, "fraccion",
        "Margen sobre la tasa de referencia de CDT a partir del cual una deuda se considera cara.",
        "Valor inicial sugerido – revísalo", None, None, "sugerido",
    ),
    (
        "etf_ranges_by_profile",
        {"conservador": [0.0, 0.1], "moderado_conservador": [0.1, 0.3], "moderado": [0.3, 0.5], "arriesgado": [0.5, 0.7]},
        "rango",
        "Rango de la parte de largo plazo (>5 años) que podría ir a ETF amplios, por perfil. Solo con semáforo verde.",
        "Valor inicial sugerido – revísalo", None, None, "sugerido",
    ),
    (
        "starter_fund_months", 1, "meses",
        "Meses de gastos del fondo de emergencia inicial antes de priorizar el pago de deudas caras.",
        "Valor inicial sugerido – revísalo", None, None, "sugerido",
    ),
    (
        "maturity_reminder_days", 15, "dias",
        "Días antes del vencimiento de una inversión para mostrar el recordatorio.",
        "Valor inicial sugerido – revísalo", None, None, "sugerido",
    ),
]


def _seed_parameters() -> None:
    """Inserta los parámetros iniciales. Funciona igual en línea y con `alembic upgrade --sql`
    (el JSON va como texto convertido a jsonb, que se puede escribir como literal)."""
    table = sa.table(
        "app_parameters",
        sa.column("key", sa.String),
        sa.column("value", JSONB),
        sa.column("unit", sa.String),
        sa.column("description", sa.Text),
        sa.column("source", sa.Text),
        sa.column("source_url", sa.Text),
        sa.column("verified_at", sa.Date),
        sa.column("status", sa.String),
    )
    for key, value, unit, desc, source, url, verified, status in PARAMETERS:
        op.execute(
            table.insert().values(
                key=key,
                value=sa.cast(sa.literal(json.dumps({"v": value}), sa.Text), JSONB),
                unit=unit,
                description=desc,
                source=source,
                source_url=url,
                verified_at=_dt.date.fromisoformat(verified) if verified else None,
                status=status,
            )
        )


def downgrade() -> None:
    for table in reversed(list(TABLE_GRANTS)):
        op.execute(f"DROP TABLE IF EXISTS public.{table} CASCADE")
