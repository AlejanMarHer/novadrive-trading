"""Fase 3 – ETF, puntuación, lecciones y explicaciones con IA.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22
"""
import datetime as _dt
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

RATE = sa.Numeric(10, 6)
JSONB = postgresql.JSONB(astext_type=sa.Text())
TS = sa.DateTime(timezone=True)

# Precios, reportes y evaluaciones: solo inserción (append-only).
TABLE_GRANTS = {
    "assets": "SELECT, INSERT, UPDATE",
    "price_history": "SELECT, INSERT",
    "evaluations": "SELECT, INSERT",
    "fundamentals": "SELECT, INSERT",
    "api_usage": "SELECT, INSERT, UPDATE, DELETE",
    "ai_explanations": "SELECT, INSERT",
}


def _created():
    return sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False)


def _updated():
    return sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False)


def _uuid_pk():
    return sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def _big_pk():
    return sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True)


def _asset_fk():
    return sa.Column("asset_id", sa.Uuid(), sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "assets",
        _uuid_pk(),
        sa.Column("symbol", sa.String(12), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("broad", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("cik", sa.String(10)),
        sa.Column("expense_ratio", RATE),
        sa.Column("expense_source", sa.Text()),
        sa.Column("expense_url", sa.Text()),
        sa.Column("expense_as_of", sa.Date()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("origin", sa.String(10), nullable=False, server_default="sistema"),
        _created(),
        _updated(),
        sa.CheckConstraint("kind IN ('etf','accion')", name="ck_asset_kind"),
        sa.CheckConstraint("origin IN ('sistema','usuario')", name="ck_asset_origin"),
        sa.CheckConstraint("expense_ratio IS NULL OR (expense_ratio >= 0 AND expense_ratio < 0.1)", name="ck_asset_expense"),
        sa.UniqueConstraint("symbol", name="uq_asset_symbol"),
    )
    op.create_table(
        "price_history",
        _big_pk(),
        _asset_fk(),
        # Después de una división de acciones los precios cambian de escala: empieza una serie nueva.
        sa.Column("series", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("close", sa.Numeric(18, 6), nullable=False),
        sa.Column("volume", sa.BigInteger()),
        sa.Column("source", sa.Text(), nullable=False),
        _created(),
        sa.CheckConstraint("close > 0", name="ck_price_positive"),
        sa.UniqueConstraint("asset_id", "series", "as_of", name="uq_price_asset_series_date"),
    )
    op.create_table(
        "evaluations",
        _big_pk(),
        _asset_fk(),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("model_version", sa.Integer(), nullable=False),
        sa.Column("metrics", JSONB, nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text()),
        _created(),
        sa.UniqueConstraint("asset_id", "as_of", "model_version", name="uq_evaluation"),
    )
    op.create_table(
        "fundamentals",
        _big_pk(),
        _asset_fk(),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("filed_at", sa.Date(), nullable=False),
        sa.Column("metrics", JSONB, nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text()),
        _created(),
        sa.UniqueConstraint("asset_id", "as_of", "filed_at", name="uq_fundamentals"),
    )
    op.create_table(
        "api_usage",
        _big_pk(),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("operation", sa.String(40), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens_in", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens_out", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Numeric(12, 6), nullable=False, server_default="0"),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("detail", sa.Text()),
        _created(),
        sa.CheckConstraint("status IN ('reservado','ok','error','rechazado')", name="ck_usage_status"),
    )
    op.create_index("ix_api_usage_provider_created", "api_usage", ["provider", "created_at"])
    op.create_table(
        "ai_explanations",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("cache_key", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("content", JSONB, nullable=False),
        sa.Column("model", sa.String(60), nullable=False),
        _created(),
        sa.UniqueConstraint("user_id", "cache_key", name="uq_ai_explanation"),
    )

    op.add_column("investor_profiles", sa.Column("ai_enabled_at", TS))
    op.add_column("alert_preferences", sa.Column("opportunity_alerts", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("portfolio_positions", sa.Column("asset_id", sa.Uuid(), sa.ForeignKey("assets.id", ondelete="SET NULL")))
    op.add_column("portfolio_positions", sa.Column("units", sa.Numeric(20, 8)))
    op.create_check_constraint("ck_position_units", "portfolio_positions", "units IS NULL OR units > 0")
    op.drop_constraint("ck_guide_product", "decision_guides", type_="check")
    op.create_check_constraint("ck_guide_product", "decision_guides", "product_type IN ('cdt','fondo_liquidez','etf')")

    _security()
    _seed()


def _security() -> None:
    """Mismo patrón de siempre: RLS, nada para roles públicos y permisos mínimos para app_backend."""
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
VERIFIED_ON = _dt.date(2026, 12, 22)
PARAMETERS = [
    # key, value, unit, description, source, source_url, status
    ("etf_stale_days", 6, "dias", "Días que el precio de un ETF se considera al día (cubre fines de semana largos).", SUGGESTED, None, "sugerido"),
    ("etf_min_history_years", 8, "anios", "Años de historia mínimos para calcular escenarios de un ETF.", SUGGESTED, None, "sugerido"),
    ("etf_min_traded_usd", 10_000_000, "usd", "Dólares negociados al día por debajo de los cuales un activo se excluye por ser difícil de vender.", SUGGESTED, None, "sugerido"),
    ("opportunity_threshold", 85, "puntos", "Puntuación desde la que se avisa una oportunidad, si activas esos avisos.", SUGGESTED, None, "sugerido"),
    ("market_daily_credits", 22, "consultas", "Tope propio de consultas de precios al día. El plan gratuito de Alpha Vantage da 25.", SUGGESTED, None, "sugerido"),
    ("ai_monthly_cap_usd", 5, "usd", "Tope de gasto mensual en IA. Al llegar, las explicaciones usan plantillas sin costo.", SUGGESTED, None, "sugerido"),
    ("ai_daily_calls", 40, "veces", "Explicaciones con IA por día como máximo.", SUGGESTED, None, "sugerido"),
    ("ai_price_input_usd", 0.30, "usd", "Precio de cada millón de tokens que se envían a la IA (gemini-3.5-flash-lite). Sirve para cuidar el tope de gasto.", "Google – precios de la API de Gemini", "https://aistudio.google.com/docs/pricing", "verificado"),
    ("ai_price_output_usd", 2.50, "usd", "Precio de cada millón de tokens que escribe la IA (gemini-3.5-flash-lite).", "Google – precios de la API de Gemini", "https://aistudio.google.com/docs/pricing", "verificado"),
    (
        "us_dividend_withholding", 0.30, "fraccion",
        "Lo que Estados Unidos retiene de los dividendos que paga un ETF de ese país a una persona residente en Colombia (tarifa general para quien no tiene un convenio que la reduzca). Confírmalo con un contador.",
        "IRS – retención a extranjeros no residentes", "https://www.irs.gov/individuals/international-taxpayers/nra-withholding", "pendiente_verificar",
    ),
    (
        "capital_gains_tax_rate", 0.15, "fraccion",
        "Impuesto de ganancia ocasional en Colombia sobre lo ganado al vender después de dos años o más. Confírmalo con un contador.",
        "Estatuto Tributario, artículo 314 (Ley 2277 de 2022)", "http://www.secretariasenado.gov.co/senado/basedoc/estatuto_tributario.html", "pendiente_verificar",
    ),
]

# symbol, name, kind, category, broad. El costo anual se llena solo con un dato verificado (ver docs/proveedores.md).
ASSETS: list[tuple] = [
    ("VT", "Vanguard Total World Stock ETF", "etf", "mundo", True, None, 0.0006, "Vanguard", "https://investor.vanguard.com/investment-products/etfs/profile/vt", "2026-02-27"),
    ("VTI", "Vanguard Morningstar Total Stock Market ETF", "etf", "eeuu", True, None, 0.0003, "Vanguard", "https://investor.vanguard.com/investment-products/etfs/profile/vti", "2026-04-28"),
    ("VOO", "Vanguard S&P 500 ETF", "etf", "eeuu", True, None, 0.0003, "Vanguard", "https://investor.vanguard.com/investment-products/etfs/profile/voo", "2026-04-28"),
    ("IVV", "iShares Core S&P 500 ETF", "etf", "eeuu", True, None, 0.0003, "iShares (BlackRock)", "https://www.ishares.com/us/products/239726/ishares-core-sp-500-etf", "2026-12-21"),
    ("VXUS", "Vanguard Total International Stock ETF", "etf", "internacional", True, None, 0.0005, "Vanguard", "https://investor.vanguard.com/investment-products/etfs/profile/vxus", "2026-02-27"),
    ("BND", "Vanguard Total Bond Market ETF", "etf", "bonos", True, None, 0.0003, "Vanguard", "https://investor.vanguard.com/investment-products/etfs/profile/bnd", "2026-04-28"),
    ("EEM", "iShares MSCI Emerging Markets ETF", "etf", "emergentes", True, None, 0.0072, "iShares (BlackRock)", "https://www.ishares.com/us/products/239637/ishares-msci-emerging-markets-etf", "2026-12-21"),
    ("QQQ", "Invesco QQQ Trust", "etf", "tecnologia", False, None, None, None, None, None),
]


def _seed() -> None:
    table = sa.table(
        "app_parameters",
        sa.column("key", sa.String), sa.column("value", JSONB), sa.column("unit", sa.String), sa.column("description", sa.Text),
        sa.column("source", sa.Text), sa.column("source_url", sa.Text), sa.column("verified_at", sa.Date), sa.column("status", sa.String),
    )
    for key, value, unit, desc, source, url, status in PARAMETERS:
        op.execute(
            table.insert().values(
                key=key, value=sa.cast(sa.literal(json.dumps({"v": value}), sa.Text), JSONB), unit=unit, description=desc,
                source=source, source_url=url, verified_at=VERIFIED_ON if status == "verificado" else None, status=status,
            )
        )
    assets = sa.table(
        "assets", sa.column("symbol", sa.String), sa.column("name", sa.String), sa.column("kind", sa.String), sa.column("category", sa.String),
        sa.column("broad", sa.Boolean), sa.column("cik", sa.String), sa.column("expense_ratio", RATE), sa.column("expense_source", sa.Text),
        sa.column("expense_url", sa.Text), sa.column("expense_as_of", sa.Date),
    )
    for symbol, name, kind, category, broad, cik, ratio, source, url, as_of in ASSETS:
        op.execute(
            assets.insert().values(
                symbol=symbol, name=name, kind=kind, category=category, broad=broad, cik=cik, expense_ratio=ratio, expense_source=source,
                expense_url=url, expense_as_of=_dt.date.fromisoformat(as_of) if as_of else None,
            )
        )


def downgrade() -> None:
    op.execute("DELETE FROM decision_guides WHERE product_type = 'etf'")
    op.drop_constraint("ck_guide_product", "decision_guides", type_="check")
    op.create_check_constraint("ck_guide_product", "decision_guides", "product_type IN ('cdt','fondo_liquidez')")
    op.drop_constraint("ck_position_units", "portfolio_positions", type_="check")
    op.drop_column("portfolio_positions", "units")
    op.drop_column("portfolio_positions", "asset_id")
    op.drop_column("alert_preferences", "opportunity_alerts")
    op.drop_column("investor_profiles", "ai_enabled_at")
    keys = ", ".join(f"'{p[0]}'" for p in PARAMETERS)
    op.execute(f"DELETE FROM app_parameters WHERE key IN ({keys})")
    for table in reversed(list(TABLE_GRANTS)):
        op.execute(f"DROP TABLE IF EXISTS public.{table} CASCADE")
