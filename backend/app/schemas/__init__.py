"""Esquemas Pydantic de entrada y salida de la API. Toda entrada se valida aquí."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator



def money(default=...):
    """Monto en COP: no negativo, máximo 10 billones, 2 decimales."""
    return Field(default, ge=0, le=Decimal("1e13"), max_digits=18, decimal_places=2)

RiskProfile = Literal["conservador", "moderado_conservador", "moderado", "arriesgado"]
ProductType = Literal["cuenta_ahorro", "fondo_liquidez", "fic", "cdt", "etf", "accion", "cripto", "otro"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Perfil ----------
class ProfileOut(ORM):
    experience_level: Literal["principiante", "intermedio"]
    configured_risk_profile: RiskProfile
    risk_override_acknowledged_at: datetime | None
    emergency_months: int
    detail_mode: Literal["simple", "avanzado"]
    currency: str
    timezone: str
    reference_capital_min: Decimal
    reference_capital_max: Decimal
    diagnostic_review_months: int
    reflection_hours: int
    reflection_hours_speculative: int


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    experience_level: Literal["principiante", "intermedio"] | None = None
    configured_risk_profile: RiskProfile | None = None
    acknowledge_risk_override: bool = False
    emergency_months: int | None = Field(default=None, ge=3, le=12)
    detail_mode: Literal["simple", "avanzado"] | None = None
    reference_capital_min: Decimal | None = money(None)
    reference_capital_max: Decimal | None = money(None)
    diagnostic_review_months: int | None = Field(default=None, ge=1, le=24)
    reflection_hours: int | None = Field(default=None, ge=1, le=720)
    reflection_hours_speculative: int | None = Field(default=None, ge=24, le=720)
    # Pasar a nivel intermedio exige confirmar que se entiende la advertencia.
    acknowledge_level_change: bool = False


class MeOut(BaseModel):
    email: str
    mfa: str
    profile: ProfileOut


# ---------- Objetivos y deudas ----------
class GoalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    target_amount: Decimal = Field(gt=0, le=Decimal("1e13"), max_digits=18, decimal_places=2)
    target_date: date
    priority: int = Field(default=2, ge=1, le=3)
    current_saved: Decimal = money(Decimal("0"))
    notes: str | None = Field(default=None, max_length=2000)


class GoalOut(ORM):
    id: uuid.UUID
    name: str
    target_amount: Decimal
    target_date: date
    priority: int
    current_saved: Decimal
    notes: str | None


DebtKind = Literal["tarjeta_credito", "libre_inversion", "vehiculo", "hipotecario", "educativo", "informal", "otro"]


class DebtIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    kind: DebtKind
    balance: Decimal = money()
    rate_ea: Decimal = Field(ge=0, le=5, description="Tasa efectiva anual como fracción: 0.28 = 28 % EA")
    monthly_payment: Decimal = money()


class DebtOut(ORM):
    id: uuid.UUID
    name: str
    kind: str
    balance: Decimal
    rate_ea: Decimal
    monthly_payment: Decimal


# ---------- Diagnóstico ----------
class UpcomingExpenseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str = Field(min_length=1, max_length=120)
    amount: Decimal = Field(gt=0, le=Decimal("1e13"), max_digits=18, decimal_places=2)
    date: date


class DiagnosticIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    income_monthly_net: Decimal = money()
    income_stability: Literal["fijo", "variable", "independiente"]
    essential_expenses_monthly: Decimal = money()
    emergency_fund_current: Decimal = money()
    emergency_fund_location: str | None = Field(default=None, max_length=120)
    available_savings: Decimal = money()
    upcoming_expenses: list[UpcomingExpenseIn] = Field(default_factory=list, max_length=30)


class DiagnosticOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    inputs: dict
    result: dict
    texts: dict


# ---------- Cuestionario ----------
class QuestionnaireIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: dict[str, str] = Field(max_length=30)


class QuestionnaireOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    score: int
    max_score: int
    profile: str
    profile_description: str
    capped_by: list[str]
    effective_profile: str


# ---------- Límites ----------
class LimitsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_pct_per_asset: Decimal = Field(ge=Decimal("0.01"), le=1)
    max_pct_per_category: Decimal = Field(ge=0, le=1)
    max_per_entity_cop: Decimal = money()
    max_pct_usd: Decimal = Field(ge=0, le=1)
    max_pct_speculative: Decimal = Field(ge=0, le=Decimal("0.20"))
    max_hypothetical_loss_pct: Decimal = Field(ge=0, le=Decimal("0.5"))
    confirm: bool = Field(description="Debe ser true: el usuario confirma que leyó y acepta estos límites")

    @field_validator("confirm")
    @classmethod
    def _must_confirm(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Debes confirmar explícitamente tus límites")
        return v


# ---------- Parámetros ----------
class ParameterOut(ORM):
    key: str
    value: dict
    unit: str | None
    description: str
    source: str | None
    source_url: str | None
    verified_at: date | None
    status: str
    updated_at: datetime | None


class ParameterUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: float | dict | None
    source: str = Field(min_length=3, max_length=500)
    source_url: str | None = Field(default=None, max_length=500)
    verified_at: date

    @field_validator("source_url")
    @classmethod
    def _https(cls, v: str | None) -> str | None:
        if v and not v.startswith("https://"):
            raise ValueError("La fuente debe ser un enlace https://")
        return v


# ---------- Portafolio y diario ----------
class PositionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_type: ProductType
    name: str = Field(min_length=1, max_length=120)
    entity: str | None = Field(default=None, max_length=120)
    currency: Literal["COP", "USD"] = "COP"
    amount_invested: Decimal = money()
    rate_ea: Decimal | None = Field(default=None, ge=-1, le=5)
    start_date: date
    maturity_date: date | None = None
    current_value: Decimal | None = Field(default=None, ge=0, le=Decimal("1e13"))
    current_value_date: date | None = None
    status: Literal["activa", "cerrada"] = "activa"
    notes: str | None = Field(default=None, max_length=2000)


class PositionOut(ORM):
    id: uuid.UUID
    product_type: str
    name: str
    entity: str | None
    currency: str
    amount_invested: Decimal
    rate_ea: Decimal | None
    start_date: date
    maturity_date: date | None
    current_value: Decimal | None
    current_value_date: date | None
    status: str
    notes: str | None


class JournalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position_id: uuid.UUID | None = None
    title: str = Field(min_length=1, max_length=160)
    decision_date: date
    why: str = Field(min_length=1, max_length=4000)
    expected: str = Field(min_length=1, max_length=4000)
    exit_condition: str = Field(min_length=1, max_length=4000)


class JournalReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    milestone_months: Literal[3, 6, 12]
    what_happened: str = Field(min_length=1, max_length=4000)
    learned: str | None = Field(default=None, max_length=4000)


class JournalOut(ORM):
    id: uuid.UUID
    position_id: uuid.UUID | None
    title: str
    decision_date: date
    why: str
    expected: str
    exit_condition: str
    reviews: list
    created_at: datetime
