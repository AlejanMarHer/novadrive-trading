"""Modelos SQLAlchemy. El esquema real lo define Alembic (única fuente de verdad, incluida RLS);
estos modelos deben coincidir con las migraciones (hay una prueba que lo verifica)."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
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
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class DecisionJournalEntry(Base):
    """Diario de decisiones: lo registrado no se edita; solo se agregan revisiones posteriores."""
    __tablename__ = "decision_journal"
    __table_args__ = (Index("ix_decision_journal_user_id", "user_id"),)
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    position_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("portfolio_positions.id", ondelete="SET NULL"))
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
    status: Mapped[str] = mapped_column(String(25))  # verificado | pendiente_verificar | sugerido | sin_valor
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

