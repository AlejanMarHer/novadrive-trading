"""Fase 2 – Renta fija guiada: datos de mercado, entidades, ofertas, guías, alertas, cola de tareas y backups.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-22
"""
import datetime as _dt
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

MONEY = sa.Numeric(18, 2)
RATE = sa.Numeric(10, 6)
JSONB = postgresql.JSONB(astext_type=sa.Text())
TS = sa.DateTime(timezone=True)

# Datos de mercado: solo inserción (append-only) para la API; las guías y alertas no se borran.
TABLE_GRANTS = {
    "source_health": "SELECT, INSERT, UPDATE",
    "macro_indicators": "SELECT, INSERT",
    "cdt_reference_rates": "SELECT, INSERT",
    "liquidity_funds": "SELECT, INSERT",
    "regulated_entities": "SELECT, INSERT, UPDATE",
    "cdt_offers_manual": "SELECT, INSERT, UPDATE",
    "decision_guides": "SELECT, INSERT, UPDATE",
    "comprehension_checks": "SELECT, INSERT",
    "alert_preferences": "SELECT, INSERT, UPDATE",
    "alerts": "SELECT, INSERT, UPDATE",
    "alert_deliveries": "SELECT, INSERT, UPDATE",
    "job_queue": "SELECT, INSERT, UPDATE, DELETE",
    "job_runs": "SELECT, INSERT, UPDATE, DELETE",
    "backup_files": "SELECT, INSERT, UPDATE",
}


def _created():
    return sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False)


def _updated():
    return sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False)


def _uuid_pk():
    return sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def _big_pk():
    return sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True)


def upgrade() -> None:
    op.create_table(
        "source_health",
        sa.Column("key", sa.String(40), primary_key=True),
        sa.Column("last_attempt_at", TS),
        sa.Column("last_success_at", TS),
        sa.Column("data_as_of", sa.Date()),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text()),
        _updated(),
    )
    op.create_table(
        "macro_indicators",
        _big_pk(),
        sa.Column("key", sa.String(40), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(18, 6), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text()),
        sa.Column("method", sa.String(10), nullable=False),
        _created(),
        sa.CheckConstraint("method IN ('api','csv','manual')", name="ck_macro_method"),
        sa.UniqueConstraint("key", "as_of", "value", name="uq_macro_key_date_value"),
    )
    op.create_table(
        "cdt_reference_rates",
        _big_pk(),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("window_start", sa.Date(), nullable=False),
        sa.Column("scope", sa.String(10), nullable=False),
        sa.Column("entity_type", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("entity_code", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("entity_name", sa.String(200)),
        sa.Column("term_key", sa.String(12), nullable=False),
        sa.Column("rate_ea", RATE, nullable=False),
        sa.Column("amount_cop", sa.Numeric(22, 2), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text()),
        _created(),
        sa.CheckConstraint("scope IN ('sistema','entidad')", name="ck_cdt_ref_scope"),
        sa.UniqueConstraint("as_of", "scope", "entity_type", "entity_code", "term_key", name="uq_cdt_ref"),
    )
    op.create_table(
        "liquidity_funds",
        _big_pk(),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("entity_type", sa.Integer(), nullable=False),
        sa.Column("entity_code", sa.Integer(), nullable=False),
        sa.Column("entity_name", sa.String(250), nullable=False),
        sa.Column("fund_code", sa.Integer(), nullable=False),
        sa.Column("compartment", sa.Integer(), nullable=False),
        sa.Column("participation", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("subtype", sa.String(80), nullable=False),
        sa.Column("fund_value_cop", sa.Numeric(22, 2)),
        sa.Column("investors", sa.Integer()),
        sa.Column("return_monthly", RATE),
        sa.Column("return_semester", RATE),
        sa.Column("return_annual", RATE),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text()),
        _created(),
        sa.UniqueConstraint(
            "as_of", "entity_type", "entity_code", "fund_code", "compartment", "participation", name="uq_liquidity_fund"
        ),
    )
    op.create_table(
        "regulated_entities",
        _uuid_pk(),
        sa.Column("entity_type", sa.Integer(), nullable=False),
        sa.Column("entity_code", sa.Integer(), nullable=False),
        sa.Column("type_name", sa.String(80), nullable=False),
        sa.Column("display_name", sa.String(160), nullable=False),
        sa.Column("sfc_name", sa.Text()),
        sa.Column("fogafin_name", sa.Text()),
        sa.Column("website", sa.String(200)),
        sa.Column("sfc_supervised", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("sfc_checked_at", sa.Date()),
        sa.Column("fogafin_registered", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("fogafin_registered_on", sa.Date()),
        sa.Column("fogafin_checked_at", sa.Date()),
        _updated(),
        sa.UniqueConstraint("entity_type", "entity_code", name="uq_regulated_entity"),
    )
    op.create_table(
        "cdt_offers_manual",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("entity_name", sa.String(160), nullable=False),
        sa.Column("entity_type", sa.Integer()),
        sa.Column("entity_code", sa.Integer()),
        sa.Column("term_days", sa.Integer(), nullable=False),
        sa.Column("rate_ea", RATE, nullable=False),
        sa.Column("min_amount", MONEY),
        sa.Column("payment", sa.String(12), nullable=False, server_default="vencimiento"),
        sa.Column("observed_at", sa.Date(), nullable=False),
        sa.Column("source", sa.String(300), nullable=False),
        sa.Column("source_url", sa.Text()),
        sa.Column("notes", sa.Text()),
        sa.Column("method", sa.String(10), nullable=False, server_default="manual"),
        sa.Column("archived_at", TS),
        _created(),
        sa.CheckConstraint("term_days BETWEEN 1 AND 3650", name="ck_offer_term"),
        sa.CheckConstraint("rate_ea > 0 AND rate_ea < 5", name="ck_offer_rate"),
        sa.CheckConstraint("payment IN ('vencimiento','mensual','trimestral','semestral','anual')", name="ck_offer_payment"),
        sa.CheckConstraint("method IN ('csv','manual')", name="ck_offer_method"),
    )
    op.create_index("ix_cdt_offers_manual_user_id", "cdt_offers_manual", ["user_id"])
    op.create_table(
        "decision_guides",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("product_type", sa.String(30), nullable=False),
        sa.Column("template_version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("subject", JSONB, nullable=False),
        sa.Column("amount", MONEY, nullable=False),
        sa.Column("goal_id", sa.Uuid(), sa.ForeignKey("goals.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(12), nullable=False, server_default="en_curso"),
        sa.Column("current_step", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("steps", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("reflection_until", TS),
        sa.Column("position_id", sa.Uuid(), sa.ForeignKey("portfolio_positions.id", ondelete="SET NULL")),
        sa.Column("completed_at", TS),
        _created(),
        _updated(),
        sa.CheckConstraint("product_type IN ('cdt','fondo_liquidez')", name="ck_guide_product"),
        sa.CheckConstraint("status IN ('en_curso','completada','cerrada')", name="ck_guide_status"),
        sa.CheckConstraint("current_step BETWEEN 1 AND 10", name="ck_guide_step"),
    )
    op.create_index("ix_decision_guides_user_id", "decision_guides", ["user_id"])
    op.create_table(
        "comprehension_checks",
        _big_pk(),
        sa.Column("guide_id", sa.Uuid(), sa.ForeignKey("decision_guides.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_key", sa.String(60), nullable=False),
        sa.Column("answer", sa.String(60), nullable=False),
        sa.Column("correct", sa.Boolean(), nullable=False),
        _created(),
    )
    op.create_index("ix_comprehension_checks_guide_id", "comprehension_checks", ["guide_id"])
    op.create_table(
        "alert_preferences",
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("telegram_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("daily_summary", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("daily_summary_hour", sa.Integer(), nullable=False, server_default="8"),
        sa.Column("risk_alerts", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("follow_up_alerts", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("max_per_day", sa.Integer(), nullable=False, server_default="5"),
        _updated(),
        sa.CheckConstraint("daily_summary_hour BETWEEN 0 AND 23", name="ck_alert_hour"),
        sa.CheckConstraint("max_per_day BETWEEN 1 AND 20", name="ck_alert_max"),
    )
    op.create_table(
        "alerts",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("link", sa.String(200)),
        sa.Column("source", sa.Text()),
        sa.Column("data_as_of", TS),
        sa.Column("dedupe_key", sa.String(160), nullable=False),
        sa.Column("read_at", TS),
        _created(),
        sa.CheckConstraint("kind IN ('prioritaria','seguimiento','riesgo','resumen','sistema')", name="ck_alert_kind"),
        sa.UniqueConstraint("user_id", "dedupe_key", name="uq_alert_dedupe"),
    )
    op.create_table(
        "alert_deliveries",
        _big_pk(),
        sa.Column("alert_id", sa.Uuid(), sa.ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(12), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("detail", sa.Text()),
        sa.Column("provider_message_id", sa.String(40)),
        sa.Column("sent_at", TS),
        _created(),
        _updated(),
        sa.CheckConstraint("channel IN ('telegram')", name="ck_delivery_channel"),
        sa.CheckConstraint("status IN ('enviando','enviada','error','omitida')", name="ck_delivery_status"),
        sa.UniqueConstraint("alert_id", "channel", name="uq_delivery_alert_channel"),
    )
    op.create_table(
        "job_queue",
        _big_pk(),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("payload", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("dedupe_key", sa.String(160), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="pendiente"),
        sa.Column("run_after", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("locked_at", TS),
        sa.Column("last_error", sa.Text()),
        sa.Column("finished_at", TS),
        _created(),
        sa.CheckConstraint("status IN ('pendiente','en_curso','hecha','fallida')", name="ck_job_status"),
        sa.UniqueConstraint("dedupe_key", name="uq_job_dedupe"),
    )
    op.create_index("ix_job_queue_status_run_after", "job_queue", ["status", "run_after"])
    op.create_table(
        "job_runs",
        _big_pk(),
        sa.Column("job_id", sa.BigInteger()),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("detail", sa.Text()),
        sa.Column("started_at", TS, nullable=False),
        sa.Column("finished_at", TS),
    )
    op.create_index("ix_job_runs_started_at", "job_runs", ["started_at"])
    op.create_table(
        "backup_files",
        _uuid_pk(),
        sa.Column("pathname", sa.String(200)),
        sa.Column("size_bytes", sa.BigInteger()),
        sa.Column("sha256", sa.String(64)),
        sa.Column("row_counts", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("detail", sa.Text()),
        _created(),
        sa.CheckConstraint("status IN ('ok','error')", name="ck_backup_status"),
    )

    _security()
    op.drop_constraint("ck_param_status", "app_parameters", type_="check")
    op.create_check_constraint(
        "ck_param_status",
        "app_parameters",
        "status IN ('verificado','pendiente_verificar','sugerido','sin_valor','automatico')",
    )
    _seed_parameters()


def _security() -> None:
    """Mismo patrón que la 0001: RLS, nada para roles públicos y permisos mínimos para app_backend."""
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


SUGGESTED = "Valor inicial sugerido – revísalo"
PARAMETERS = [
    # key, value, unit, description, source, source_url, verified_at, status
    (
        "withholding_rate_fund", 0.07, "fraccion",
        "Retención en la fuente sobre rendimientos de fondos de inversión colectiva. La tarifa depende del origen del "
        "rendimiento (7 % general; 4 % si viene de títulos de renta fija). Se usa la más alta por prudencia; confírmala con la fiduciaria.",
        "Tabla de retención 2026 (fuente secundaria); Decreto 1625 de 2016",
        "https://www.gerencie.com/tabla-de-retencion-en-la-fuente-2026.html", None, "pendiente_verificar",
    ),
    ("cdt_offer_stale_days", 7, "dias", "Días que una oferta de CDT registrada se considera vigente.", SUGGESTED, None, None, "sugerido"),
    ("inflation_stale_days", 45, "dias", "Días que el dato de inflación se considera al día (el DANE publica cada mes).", SUGGESTED, None, None, "sugerido"),
    (
        "inflation_scenario_delta", 0.02, "fraccion",
        "Cuánto se aleja la inflación del dato actual en los escenarios pesimista y optimista. Es un supuesto, no un pronóstico.",
        SUGGESTED, None, None, "sugerido",
    ),
    (
        "suspicious_rate_margin", 0.05, "fraccion",
        "Diferencia sobre el promedio oficial a partir de la cual una tasa se marca como inusualmente alta.",
        SUGGESTED, None, None, "sugerido",
    ),
]


def _seed_parameters() -> None:
    table = sa.table(
        "app_parameters",
        sa.column("key", sa.String), sa.column("value", JSONB), sa.column("unit", sa.String), sa.column("description", sa.Text),
        sa.column("source", sa.Text), sa.column("source_url", sa.Text), sa.column("verified_at", sa.Date), sa.column("status", sa.String),
    )
    for key, value, unit, desc, source, url, verified, status in PARAMETERS:
        op.execute(
            table.insert().values(
                key=key, value=sa.cast(sa.literal(json.dumps({"v": value}), sa.Text), JSONB), unit=unit, description=desc,
                source=source, source_url=url, verified_at=_dt.date.fromisoformat(verified) if verified else None, status=status,
            )
        )
    # Solo si el usuario no ha registrado un valor propio.
    op.execute(
        table.update()
        .where(table.c.key == "inflation_12m", table.c.status == "sin_valor")
        .values(
            value=sa.cast(sa.literal(json.dumps({"v": 0.0662}), sa.Text), JSONB),
            description="Inflación anual (IPC, últimos 12 meses). Se actualiza cada mes a mano o por CSV con el dato del DANE.",
            source="DANE – IPC de noviembre de 2026 (publicado el 7 de diciembre de 2026)",
            source_url="https://www.dane.gov.co/files/operaciones/IPC/nov2026/bol-IPC-nov2026.pdf",
            verified_at=_dt.date(2026, 12, 7),
            status="pendiente_verificar",
        )
    )
    op.execute(
        table.update()
        .where(table.c.key == "cdt_reference_rate_ea")
        .values(
            description="Tasa EA de referencia de CDT a 360 días: promedio ponderado de lo que las entidades reportaron a la "
            "Superintendencia Financiera. Se actualiza sola; no es una oferta. Se usa para comparar deudas con inversión."
        )
    )


def downgrade() -> None:
    op.execute("UPDATE app_parameters SET status = 'pendiente_verificar' WHERE status = 'automatico'")
    keys = ", ".join(f"'{p[0]}'" for p in PARAMETERS)
    op.execute(f"DELETE FROM app_parameters WHERE key IN ({keys})")
    op.drop_constraint("ck_param_status", "app_parameters", type_="check")
    op.create_check_constraint(
        "ck_param_status", "app_parameters", "status IN ('verificado','pendiente_verificar','sugerido','sin_valor')"
    )
    for table in reversed(list(TABLE_GRANTS)):
        op.execute(f"DROP TABLE IF EXISTS public.{table} CASCADE")
