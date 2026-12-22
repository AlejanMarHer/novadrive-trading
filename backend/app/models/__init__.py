"""Modelos SQLAlchemy. El esquema real lo define Alembic (única fuente de verdad, incluida RLS);
estos modelos deben coincidir con las migraciones (hay una prueba que lo verifica)."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Money = Numeric(18, 2)
Rate = Numeric(10, 6)
BigMoney = Numeric(22, 2)
TS = DateTime(timezone=True)


class Base(DeclarativeBase):
    pass


def _uuid() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class InvestorProfile(Base):
    __tablename__ = "investor_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    experience_level: Mapped[str] = mapped_column(String(20), default="principiante")
    configured_risk_profile: Mapped[str] = mapped_column(String(30), default="moderado_conservador")
    risk_override_acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    emergency_months: Mapped[int] = mapped_column(Integer, default=6)
    detail_mode: Mapped[str] = mapped_column(String(10), default="simple")
    currency: Mapped[str] = mapped_column(String(3), default="COP")
    timezone: Mapped[str] = mapped_column(String(40), default="America/Bogota")
    reference_capital_min: Mapped[Decimal] = mapped_column(Money, default=Decimal("5000000"))
    reference_capital_max: Mapped[Decimal] = mapped_column(Money, default=Decimal("20000000"))
    diagnostic_review_months: Mapped[int] = mapped_column(Integer, default=6)
    reflection_hours: Mapped[int] = mapped_column(Integer, default=24)
    reflection_hours_speculative: Mapped[int] = mapped_column(Integer, default=72)
    ai_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # el usuario aceptó usar IA
    lab_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # activó el laboratorio especulativo
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class FinancialDiagnostic(Base):
    """Historial de diagnósticos: cada cálculo se guarda como una fila nueva (append-only)."""
    __tablename__ = "financial_diagnostics"
    __table_args__ = (Index("ix_financial_diagnostics_user_id", "user_id", "created_at"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    inputs: Mapped[dict] = mapped_column(JSONB)
    result: Mapped[dict] = mapped_column(JSONB)
    traffic_light: Mapped[str] = mapped_column(String(10))
    investable_capital: Mapped[Decimal] = mapped_column(Money)
    created_at: Mapped[datetime] = _created()


class Goal(Base):
    __tablename__ = "goals"
    __table_args__ = (Index("ix_goals_user_id", "user_id"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(String(120))
    target_amount: Mapped[Decimal] = mapped_column(Money)
    target_date: Mapped[date] = mapped_column(Date)
    priority: Mapped[int] = mapped_column(Integer, default=2)
    current_saved: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Debt(Base):
    __tablename__ = "debts"
    __table_args__ = (Index("ix_debts_user_id", "user_id"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(30))
    balance: Mapped[Decimal] = mapped_column(Money)
    rate_ea: Mapped[Decimal] = mapped_column(Rate)
    monthly_payment: Mapped[Decimal] = mapped_column(Money)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class RiskQuestionnaireResponse(Base):
    __tablename__ = "risk_questionnaire_responses"
    __table_args__ = (Index("ix_risk_questionnaire_responses_user_id", "user_id", "created_at"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    questionnaire_version: Mapped[int] = mapped_column(Integer)
    answers: Mapped[dict] = mapped_column(JSONB)
    score: Mapped[int] = mapped_column(Integer)
    profile: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = _created()


class UserLimits(Base):
    __tablename__ = "user_limits"
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    max_pct_per_asset: Mapped[Decimal] = mapped_column(Rate)
    max_pct_per_category: Mapped[Decimal] = mapped_column(Rate)
    max_per_entity_cop: Mapped[Decimal] = mapped_column(Money)
    max_pct_usd: Mapped[Decimal] = mapped_column(Rate)
    max_pct_speculative: Mapped[Decimal] = mapped_column(Rate)
    max_hypothetical_loss_pct: Mapped[Decimal] = mapped_column(Rate)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class LearningProgress(Base):
    __tablename__ = "learning_progress"
    __table_args__ = (Index("ix_learning_progress_user_id", "user_id"), UniqueConstraint("user_id", "item_key", name="uq_learning_item"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    item_key: Mapped[str] = mapped_column(String(80))
    completed_at: Mapped[datetime] = _created()


class PortfolioPosition(Base):
    __tablename__ = "portfolio_positions"
    __table_args__ = (Index("ix_portfolio_positions_user_id", "user_id"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    product_type: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(120))
    entity: Mapped[str | None] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3), default="COP")
    amount_invested: Mapped[Decimal] = mapped_column(Money)
    rate_ea: Mapped[Decimal | None] = mapped_column(Rate)
    start_date: Mapped[date] = mapped_column(Date)
    maturity_date: Mapped[date | None] = mapped_column(Date)
    current_value: Mapped[Decimal | None] = mapped_column(Money)
    current_value_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="activa")
    notes: Mapped[str | None] = mapped_column(Text)
    asset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("assets.id", ondelete="SET NULL"), index=True)
    units: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class DecisionJournalEntry(Base):
    """Diario de decisiones: lo registrado no se edita; solo se agregan revisiones posteriores."""
    __tablename__ = "decision_journal"
    __table_args__ = (Index("ix_decision_journal_user_id", "user_id"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    position_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("portfolio_positions.id", ondelete="SET NULL"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    decision_date: Mapped[date] = mapped_column(Date)
    why: Mapped[str] = mapped_column(Text)
    expected: Mapped[str] = mapped_column(Text)
    exit_condition: Mapped[str] = mapped_column(Text)
    reviews: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = _created()


class AppParameter(Base):
    __tablename__ = "app_parameters"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB)  # {"v": valor}
    unit: Mapped[str | None] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    verified_at: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(25))  # verificado | pendiente_verificar | sugerido | sin_valor | automatico
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_created_at", "created_at"),)
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(80))
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = _created()


def _updated() -> Mapped[datetime]:
    return mapped_column(TS, server_default=func.now(), onupdate=func.now(), nullable=False)


def _big_id() -> Mapped[int]:
    return mapped_column(BigInteger, Identity(), primary_key=True)


# ---------- Fase 2: datos de mercado ----------
class SourceHealth(Base):
    __tablename__ = "source_health"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    last_attempt_at: Mapped[datetime | None] = mapped_column(TS)
    last_success_at: Mapped[datetime | None] = mapped_column(TS)
    data_as_of: Mapped[date | None] = mapped_column(Date)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = _updated()


class MacroIndicator(Base):
    __tablename__ = "macro_indicators"
    __table_args__ = (UniqueConstraint("key", "as_of", "value", name="uq_macro_key_date_value"),)
    id: Mapped[int] = _big_id()
    key: Mapped[str] = mapped_column(String(40))
    as_of: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    source: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    method: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = _created()


class CdtReferenceRate(Base):
    """Promedios ponderados reportados a la SFC. No son ofertas."""
    __tablename__ = "cdt_reference_rates"
    __table_args__ = (UniqueConstraint("as_of", "scope", "entity_type", "entity_code", "term_key", name="uq_cdt_ref"),)
    id: Mapped[int] = _big_id()
    as_of: Mapped[date] = mapped_column(Date)
    window_start: Mapped[date] = mapped_column(Date)
    scope: Mapped[str] = mapped_column(String(10))
    entity_type: Mapped[int] = mapped_column(Integer, default=0)
    entity_code: Mapped[int] = mapped_column(Integer, default=0)
    entity_name: Mapped[str | None] = mapped_column(String(200))
    term_key: Mapped[str] = mapped_column(String(12))
    rate_ea: Mapped[Decimal] = mapped_column(Rate)
    amount_cop: Mapped[Decimal] = mapped_column(BigMoney)
    source: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class LiquidityFund(Base):
    __tablename__ = "liquidity_funds"
    __table_args__ = (
        UniqueConstraint(
            "as_of", "entity_type", "entity_code", "fund_code", "compartment", "participation", name="uq_liquidity_fund"
        ),
    )
    id: Mapped[int] = _big_id()
    as_of: Mapped[date] = mapped_column(Date)
    entity_type: Mapped[int] = mapped_column(Integer)
    entity_code: Mapped[int] = mapped_column(Integer)
    entity_name: Mapped[str] = mapped_column(String(250))
    fund_code: Mapped[int] = mapped_column(Integer)
    compartment: Mapped[int] = mapped_column(Integer)
    participation: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(300))
    subtype: Mapped[str] = mapped_column(String(80))
    fund_value_cop: Mapped[Decimal | None] = mapped_column(BigMoney)
    investors: Mapped[int | None] = mapped_column(Integer)
    return_monthly: Mapped[Decimal | None] = mapped_column(Rate)
    return_semester: Mapped[Decimal | None] = mapped_column(Rate)
    return_annual: Mapped[Decimal | None] = mapped_column(Rate)
    source: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class RegulatedEntity(Base):
    __tablename__ = "regulated_entities"
    __table_args__ = (UniqueConstraint("entity_type", "entity_code", name="uq_regulated_entity"),)
    id: Mapped[uuid.UUID] = _uuid()
    entity_type: Mapped[int] = mapped_column(Integer)
    entity_code: Mapped[int] = mapped_column(Integer)
    type_name: Mapped[str] = mapped_column(String(80))
    display_name: Mapped[str] = mapped_column(String(160))
    sfc_name: Mapped[str | None] = mapped_column(Text)
    fogafin_name: Mapped[str | None] = mapped_column(Text)
    website: Mapped[str | None] = mapped_column(String(200))
    sfc_supervised: Mapped[bool] = mapped_column(Boolean, default=False)
    sfc_checked_at: Mapped[date | None] = mapped_column(Date)
    fogafin_registered: Mapped[bool] = mapped_column(Boolean, default=False)
    fogafin_registered_on: Mapped[date | None] = mapped_column(Date)
    fogafin_checked_at: Mapped[date | None] = mapped_column(Date)
    updated_at: Mapped[datetime] = _updated()


class CdtOffer(Base):
    """Oferta que el usuario consultó por su cuenta. No se edita: una tasa nueva es un registro nuevo."""
    __tablename__ = "cdt_offers_manual"
    __table_args__ = (Index("ix_cdt_offers_manual_user_id", "user_id"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    entity_name: Mapped[str] = mapped_column(String(160))
    entity_type: Mapped[int | None] = mapped_column(Integer)
    entity_code: Mapped[int | None] = mapped_column(Integer)
    term_days: Mapped[int] = mapped_column(Integer)
    rate_ea: Mapped[Decimal] = mapped_column(Rate)
    min_amount: Mapped[Decimal | None] = mapped_column(Money)
    payment: Mapped[str] = mapped_column(String(12), default="vencimiento")
    observed_at: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(300))
    source_url: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    method: Mapped[str] = mapped_column(String(10), default="manual")
    archived_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = _created()


# ---------- Fase 2: guías ----------
class DecisionGuide(Base):
    __tablename__ = "decision_guides"
    __table_args__ = (Index("ix_decision_guides_user_id", "user_id"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    product_type: Mapped[str] = mapped_column(String(30))
    template_version: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    subject: Mapped[dict] = mapped_column(JSONB)  # copia de la oferta o el fondo, con fuente y fecha
    amount: Mapped[Decimal] = mapped_column(Money)
    goal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("goals.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(12), default="en_curso")
    current_step: Mapped[int] = mapped_column(Integer, default=1)
    steps: Mapped[dict] = mapped_column(JSONB, default=dict)
    reflection_until: Mapped[datetime | None] = mapped_column(TS)
    position_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("portfolio_positions.id", ondelete="SET NULL"), index=True)
    completed_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


class ComprehensionCheck(Base):
    __tablename__ = "comprehension_checks"
    __table_args__ = (Index("ix_comprehension_checks_guide_id", "guide_id"),)
    id: Mapped[int] = _big_id()
    guide_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("decision_guides.id", ondelete="CASCADE"))
    question_key: Mapped[str] = mapped_column(String(60))
    answer: Mapped[str] = mapped_column(String(60))
    correct: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = _created()


# ---------- Fase 2: alertas ----------
class AlertPreferences(Base):
    __tablename__ = "alert_preferences"
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    telegram_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    daily_summary: Mapped[bool] = mapped_column(Boolean, default=True)
    daily_summary_hour: Mapped[int] = mapped_column(Integer, default=8)
    risk_alerts: Mapped[bool] = mapped_column(Boolean, default=True)
    follow_up_alerts: Mapped[bool] = mapped_column(Boolean, default=True)
    opportunity_alerts: Mapped[bool] = mapped_column(Boolean, default=False)
    max_per_day: Mapped[int] = mapped_column(Integer, default=5)
    updated_at: Mapped[datetime] = _updated()


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key", name="uq_alert_dedupe"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str | None] = mapped_column(Text)
    data_as_of: Mapped[datetime | None] = mapped_column(TS)
    dedupe_key: Mapped[str] = mapped_column(String(160))
    read_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = _created()


class AlertDelivery(Base):
    __tablename__ = "alert_deliveries"
    __table_args__ = (UniqueConstraint("alert_id", "channel", name="uq_delivery_alert_channel"),)
    id: Mapped[int] = _big_id()
    alert_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("alerts.id", ondelete="CASCADE"))
    channel: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(12))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    detail: Mapped[str | None] = mapped_column(Text)
    provider_message_id: Mapped[str | None] = mapped_column(String(40))
    sent_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


# ---------- Fase 2: operación ----------
class Job(Base):
    __tablename__ = "job_queue"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_job_dedupe"),
        Index("ix_job_queue_status_run_after", "status", "run_after"),
    )
    id: Mapped[int] = _big_id()
    kind: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(12), default="pendiente")
    run_after: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    locked_at: Mapped[datetime | None] = mapped_column(TS)
    last_error: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = _created()


class JobRun(Base):
    __tablename__ = "job_runs"
    __table_args__ = (Index("ix_job_runs_started_at", "started_at"),)
    id: Mapped[int] = _big_id()
    job_id: Mapped[int | None] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(12))
    detail: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(TS)
    finished_at: Mapped[datetime | None] = mapped_column(TS)


class BackupFile(Base):
    __tablename__ = "backup_files"
    id: Mapped[uuid.UUID] = _uuid()
    pathname: Mapped[str | None] = mapped_column(String(200))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(String(64))
    row_counts: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(12))
    detail: Mapped[str | None] = mapped_column(Text)
    # Resultado de la última prueba de restauración de esta copia (Fase 5).
    restore_status: Mapped[str | None] = mapped_column(String(12))
    restore_detail: Mapped[str | None] = mapped_column(Text)
    restore_tested_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = _created()


# ---------- Fase 3: ETF, uso de APIs e IA ----------
class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (UniqueConstraint("symbol", name="uq_asset_symbol"),)
    id: Mapped[uuid.UUID] = _uuid()
    symbol: Mapped[str] = mapped_column(String(12))
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(10))
    category: Mapped[str] = mapped_column(String(40))
    broad: Mapped[bool] = mapped_column(Boolean, default=False)  # ETF amplio: el único tipo con guía para invertir
    cik: Mapped[str | None] = mapped_column(String(10))
    expense_ratio: Mapped[Decimal | None] = mapped_column(Rate)
    expense_source: Mapped[str | None] = mapped_column(Text)
    expense_url: Mapped[str | None] = mapped_column(Text)
    expense_as_of: Mapped[date | None] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    origin: Mapped[str] = mapped_column(String(10), default="sistema")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


class PriceHistory(Base):
    """Cierres diarios en dólares, sin dividendos. Append-only."""
    __tablename__ = "price_history"
    __table_args__ = (UniqueConstraint("asset_id", "series", "as_of", name="uq_price_asset_series_date"),)
    id: Mapped[int] = _big_id()
    asset_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("assets.id", ondelete="CASCADE"))
    series: Mapped[int] = mapped_column(Integer, default=1)
    as_of: Mapped[date] = mapped_column(Date)
    close: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    volume: Mapped[int | None] = mapped_column(BigInteger)
    source: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class Evaluation(Base):
    """Medidas calculadas por el motor con toda la historia (dividendos incluidos, en pesos)."""
    __tablename__ = "evaluations"
    __table_args__ = (UniqueConstraint("asset_id", "as_of", "model_version", name="uq_evaluation"),)
    id: Mapped[int] = _big_id()
    asset_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("assets.id", ondelete="CASCADE"))
    as_of: Mapped[date] = mapped_column(Date)
    model_version: Mapped[int] = mapped_column(Integer)
    metrics: Mapped[dict] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class Fundamental(Base):
    __tablename__ = "fundamentals"
    __table_args__ = (UniqueConstraint("asset_id", "as_of", "filed_at", name="uq_fundamentals"),)
    id: Mapped[int] = _big_id()
    asset_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("assets.id", ondelete="CASCADE"))
    as_of: Mapped[date] = mapped_column(Date)
    filed_at: Mapped[date] = mapped_column(Date)
    metrics: Mapped[dict] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class ApiUsage(Base):
    __tablename__ = "api_usage"
    __table_args__ = (Index("ix_api_usage_provider_created", "provider", "created_at"),)
    id: Mapped[int] = _big_id()
    provider: Mapped[str] = mapped_column(String(20))
    operation: Mapped[str] = mapped_column(String(40))
    credits: Mapped[int] = mapped_column(Integer, default=0)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(12))
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class AiExplanation(Base):
    __tablename__ = "ai_explanations"
    __table_args__ = (UniqueConstraint("user_id", "cache_key", name="uq_ai_explanation"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    cache_key: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(20))
    content: Mapped[dict] = mapped_column(JSONB)
    model: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = _created()


# ---------- Fase 4: laboratorio especulativo ----------
class Candle(Base):
    """Velas cerradas de Binance, en USDT. Se guardan solo por un tiempo según la temporalidad."""
    __tablename__ = "candles"
    symbol: Mapped[str] = mapped_column(String(10), primary_key=True)
    timeframe: Mapped[str] = mapped_column(String(4), primary_key=True)
    open_time: Mapped[datetime] = mapped_column(TS, primary_key=True)
    open: Mapped[float] = mapped_column(Double)
    high: Mapped[float] = mapped_column(Double)
    low: Mapped[float] = mapped_column(Double)
    close: Mapped[float] = mapped_column(Double)
    volume: Mapped[float] = mapped_column(Double)


class MarketQuote(Base):
    """Capitalización y precio de CoinGecko, y cuánto se aparta del de Binance en ese momento."""
    __tablename__ = "market_quotes"
    __table_args__ = (UniqueConstraint("symbol", "as_of", name="uq_market_quote"),)
    id: Mapped[int] = _big_id()
    symbol: Mapped[str] = mapped_column(String(10))
    as_of: Mapped[datetime] = mapped_column(TS)
    price_usd: Mapped[float] = mapped_column(Double)
    market_cap_usd: Mapped[float | None] = mapped_column(Double)
    rank: Mapped[int | None] = mapped_column(Integer)
    change_24h: Mapped[float | None] = mapped_column(Double)
    divergence: Mapped[float | None] = mapped_column(Double)
    source: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class Signal(Base):
    """Señal en simulación. Lo emitido no se puede cambiar (permiso por columnas): solo se anota cómo terminó."""
    __tablename__ = "signals"
    __table_args__ = (
        UniqueConstraint("symbol", "timeframe", "strategy", "version", "candle_time", name="uq_signal"),
        Index("ix_signals_emitted", "emitted_at"),
    )
    id: Mapped[uuid.UUID] = _uuid()
    symbol: Mapped[str] = mapped_column(String(10))
    timeframe: Mapped[str] = mapped_column(String(4))
    strategy: Mapped[str] = mapped_column(String(20))
    version: Mapped[int] = mapped_column(Integer)
    params: Mapped[dict] = mapped_column(JSONB)
    candle_time: Mapped[datetime] = mapped_column(TS)
    emitted_at: Mapped[datetime] = mapped_column(TS)
    price: Mapped[float] = mapped_column(Double)
    zone_low: Mapped[float] = mapped_column(Double)
    zone_high: Mapped[float] = mapped_column(Double)
    stop: Mapped[float] = mapped_column(Double)
    target: Mapped[float] = mapped_column(Double)
    valid_until: Mapped[datetime] = mapped_column(TS)
    expires_at: Mapped[datetime] = mapped_column(TS)
    context: Mapped[dict] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="abierta")
    checked_to: Mapped[datetime] = mapped_column(TS)
    closed_at: Mapped[datetime | None] = mapped_column(TS)
    exit_price: Mapped[float | None] = mapped_column(Double)
    result: Mapped[float | None] = mapped_column(Double)
    created_at: Mapped[datetime] = _created()


class BacktestResult(Base):
    __tablename__ = "backtest_results"
    __table_args__ = (UniqueConstraint("symbol", "timeframe", "strategy", "version", "data_to", name="uq_backtest"),)
    id: Mapped[int] = _big_id()
    symbol: Mapped[str] = mapped_column(String(10))
    timeframe: Mapped[str] = mapped_column(String(4))
    strategy: Mapped[str] = mapped_column(String(20))
    version: Mapped[int] = mapped_column(Integer)
    data_to: Mapped[datetime] = mapped_column(TS)
    params: Mapped[dict] = mapped_column(JSONB)
    result: Mapped[dict] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class PracticePosition(Base):
    """Práctica con dinero ficticio. Nunca representa dinero real."""
    __tablename__ = "practice_positions"
    __table_args__ = (Index("ix_practice_user", "user_id", "opened_at"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    symbol: Mapped[str] = mapped_column(String(10))
    signal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("signals.id", ondelete="SET NULL"), index=True)
    opened_at: Mapped[datetime] = mapped_column(TS)
    amount_cop: Mapped[Decimal] = mapped_column(Money)
    entry_price: Mapped[float] = mapped_column(Double)
    stop: Mapped[float] = mapped_column(Double)
    target: Mapped[float | None] = mapped_column(Double)
    trm_open: Mapped[float] = mapped_column(Double)
    reason: Mapped[str] = mapped_column(Text)
    costs: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(10), default="abierta")
    checked_to: Mapped[datetime] = mapped_column(TS)
    closed_at: Mapped[datetime | None] = mapped_column(TS)
    exit_price: Mapped[float | None] = mapped_column(Double)
    trm_close: Mapped[float | None] = mapped_column(Double)
    result: Mapped[float | None] = mapped_column(Double)
    result_cop: Mapped[Decimal | None] = mapped_column(Money)
    lesson: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
