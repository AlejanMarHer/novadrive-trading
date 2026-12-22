"""Fase 4 – Laboratorio especulativo: velas, señales en simulación, pruebas con historia y práctica con dinero ficticio.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-22
"""
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

JSONB = postgresql.JSONB(astext_type=sa.Text())
TS = sa.DateTime(timezone=True)
NUM = sa.Double()

# Lo que se emite no se puede reescribir: solo se actualiza el desenlace (permiso por columnas).
OUTCOME = "status, checked_to, closed_at, exit_price, result"
TABLE_GRANTS = {
    "candles": "SELECT, INSERT, DELETE",
    "market_quotes": "SELECT, INSERT, DELETE",
    "signals": f"SELECT, INSERT, UPDATE ({OUTCOME})",
    "backtest_results": "SELECT, INSERT",
    "practice_positions": f"SELECT, INSERT, UPDATE ({OUTCOME}, trm_close, result_cop, lesson)",
}
SYMBOLS = "symbol IN ('BTC','ETH')"
FRAMES = "timeframe IN ('5m','15m','1h','4h','1d')"


def _created():
    return sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False)


def _uuid_pk():
    return sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def _big_pk():
    return sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True)


def upgrade() -> None:
    op.create_table(
        "candles",
        sa.Column("symbol", sa.String(10), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("open_time", TS, nullable=False),
        *(sa.Column(c, NUM, nullable=False) for c in ("open", "high", "low", "close", "volume")),
        sa.PrimaryKeyConstraint("symbol", "timeframe", "open_time", name="candles_pkey"),
        sa.CheckConstraint(SYMBOLS, name="ck_candle_symbol"),
        sa.CheckConstraint(FRAMES, name="ck_candle_timeframe"),
        sa.CheckConstraint("low > 0 AND low <= open AND low <= close AND high >= open AND high >= close AND volume >= 0", name="ck_candle_values"),
    )
    op.create_table(
        "market_quotes",
        _big_pk(),
        sa.Column("symbol", sa.String(10), nullable=False),
        sa.Column("as_of", TS, nullable=False),
        sa.Column("price_usd", NUM, nullable=False),
        sa.Column("market_cap_usd", NUM),
        sa.Column("rank", sa.Integer()),
        sa.Column("change_24h", NUM),
        sa.Column("divergence", NUM),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text()),
        _created(),
        sa.UniqueConstraint("symbol", "as_of", name="uq_market_quote"),
        sa.CheckConstraint(SYMBOLS, name="ck_quote_symbol"),
        sa.CheckConstraint("price_usd > 0", name="ck_quote_price"),
    )
    op.create_table(
        "signals",
        _uuid_pk(),
        sa.Column("symbol", sa.String(10), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("strategy", sa.String(20), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("params", JSONB, nullable=False),
        sa.Column("candle_time", TS, nullable=False),
        sa.Column("emitted_at", TS, nullable=False),
        sa.Column("price", NUM, nullable=False),
        sa.Column("zone_low", NUM, nullable=False),
        sa.Column("zone_high", NUM, nullable=False),
        sa.Column("stop", NUM, nullable=False),
        sa.Column("target", NUM, nullable=False),
        sa.Column("valid_until", TS, nullable=False),
        sa.Column("expires_at", TS, nullable=False),
        sa.Column("context", JSONB, nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="abierta"),
        sa.Column("checked_to", TS, nullable=False),
        sa.Column("closed_at", TS),
        sa.Column("exit_price", NUM),
        sa.Column("result", NUM),
        _created(),
        sa.UniqueConstraint("symbol", "timeframe", "strategy", "version", "candle_time", name="uq_signal"),
        sa.CheckConstraint(SYMBOLS, name="ck_signal_symbol"),
        sa.CheckConstraint(FRAMES, name="ck_signal_timeframe"),
        sa.CheckConstraint("stop > 0 AND stop < price AND price < target", name="ck_signal_plan"),
        sa.CheckConstraint("status IN ('abierta','objetivo','salida','tiempo')", name="ck_signal_status"),
        sa.CheckConstraint("(status = 'abierta') = (closed_at IS NULL)", name="ck_signal_closed"),
    )
    op.create_index("ix_signals_emitted", "signals", ["emitted_at"])
    op.create_table(
        "backtest_results",
        _big_pk(),
        sa.Column("symbol", sa.String(10), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("strategy", sa.String(20), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("data_to", TS, nullable=False),
        sa.Column("params", JSONB, nullable=False),
        sa.Column("result", JSONB, nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        _created(),
        sa.UniqueConstraint("symbol", "timeframe", "strategy", "version", "data_to", name="uq_backtest"),
        sa.CheckConstraint(SYMBOLS, name="ck_backtest_symbol"),
    )
    op.create_table(
        "practice_positions",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("symbol", sa.String(10), nullable=False),
        sa.Column("signal_id", sa.Uuid(), sa.ForeignKey("signals.id", ondelete="SET NULL")),
        sa.Column("opened_at", TS, nullable=False),
        sa.Column("amount_cop", sa.Numeric(18, 2), nullable=False),
        sa.Column("entry_price", NUM, nullable=False),
        sa.Column("stop", NUM, nullable=False),
        sa.Column("target", NUM),
        sa.Column("trm_open", NUM, nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("costs", JSONB, nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="abierta"),
        sa.Column("checked_to", TS, nullable=False),
        sa.Column("closed_at", TS),
        sa.Column("exit_price", NUM),
        sa.Column("trm_close", NUM),
        sa.Column("result", NUM),
        sa.Column("result_cop", sa.Numeric(18, 2)),
        sa.Column("lesson", sa.Text()),
        _created(),
        sa.CheckConstraint(SYMBOLS, name="ck_practice_symbol"),
        sa.CheckConstraint("amount_cop > 0", name="ck_practice_amount"),
        sa.CheckConstraint("stop > 0 AND stop < entry_price AND (target IS NULL OR target > entry_price)", name="ck_practice_plan"),
        sa.CheckConstraint("status IN ('abierta','objetivo','salida','manual')", name="ck_practice_status"),
        sa.CheckConstraint("(status = 'abierta') = (closed_at IS NULL)", name="ck_practice_closed"),
    )
    op.create_index("ix_practice_user", "practice_positions", ["user_id", "opened_at"])

    op.add_column("investor_profiles", sa.Column("lab_enabled_at", TS))
    op.drop_constraint("ck_asset_kind", "assets", type_="check")
    op.create_check_constraint("ck_asset_kind", "assets", "kind IN ('etf','accion','cripto')")
    op.drop_constraint("ck_guide_product", "decision_guides", type_="check")
    op.create_check_constraint("ck_guide_product", "decision_guides", "product_type IN ('cdt','fondo_liquidez','etf','cripto')")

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
PARAMETERS = [
    # key, value, unit, description
    ("lab_practice_days", 30, "dias", "Días de práctica simulada que se piden antes de abrir la guía de criptomonedas."),
    ("lab_practice_closed", 5, "veces", "Prácticas terminadas que se piden antes de abrir la guía de criptomonedas."),
    ("lab_prospective_days", 90, "dias", "Días de historial de señales hacia adelante que se piden para pasar a nivel intermedio."),
    ("lab_prospective_signals", 30, "veces", "Señales terminadas que se piden para pasar a nivel intermedio y para sacar conclusiones de una estrategia."),
    ("lab_practice_capital_cop", 1_000_000, "cop", "Dinero ficticio con el que empieza la práctica del laboratorio."),
    ("lab_commission", 0.001, "fraccion", "Comisión por operación que se supone en las simulaciones. Compárala con la de tu plataforma."),
    ("lab_slippage", 0.0005, "fraccion", "Diferencia supuesta entre el precio que ves y el que consigues."),
    ("lab_max_divergence", 0.02, "fraccion", "Diferencia máxima entre Binance y CoinGecko. Si se supera, no se emiten señales."),
    ("lab_fall_alert", 0.25, "fraccion", "Caída de una inversión en cripto desde la que se te muestra tu plan original."),
]


def _seed() -> None:
    table = sa.table(
        "app_parameters",
        sa.column("key", sa.String), sa.column("value", JSONB), sa.column("unit", sa.String), sa.column("description", sa.Text),
        sa.column("source", sa.Text), sa.column("status", sa.String),
    )
    for key, value, unit, desc in PARAMETERS:
        op.execute(
            table.insert().values(
                key=key, value=sa.cast(sa.literal(json.dumps({"v": value}), sa.Text), JSONB), unit=unit, description=desc, source=SUGGESTED, status="sugerido",
            )
        )
    op.execute(
        "INSERT INTO assets (symbol, name, kind, category, broad) VALUES "
        "('BTC', 'Bitcoin', 'cripto', 'cripto', false), ('ETH', 'Ethereum', 'cripto', 'cripto', false)"
    )


def downgrade() -> None:
    op.execute("DELETE FROM decision_guides WHERE product_type = 'cripto'")
    op.drop_constraint("ck_guide_product", "decision_guides", type_="check")
    op.create_check_constraint("ck_guide_product", "decision_guides", "product_type IN ('cdt','fondo_liquidez','etf')")
    op.execute("DELETE FROM assets WHERE kind = 'cripto'")
    op.drop_constraint("ck_asset_kind", "assets", type_="check")
    op.create_check_constraint("ck_asset_kind", "assets", "kind IN ('etf','accion')")
    op.drop_column("investor_profiles", "lab_enabled_at")
    keys = ", ".join(f"'{p[0]}'" for p in PARAMETERS)
    op.execute(f"DELETE FROM app_parameters WHERE key IN ({keys})")
    for table in reversed(list(TABLE_GRANTS)):
        op.execute(f"DROP TABLE IF EXISTS public.{table} CASCADE")
