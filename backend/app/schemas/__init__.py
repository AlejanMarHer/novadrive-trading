"""Esquemas Pydantic de entrada y salida de la API. Toda entrada se valida aquí."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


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
    ai_enabled_at: datetime | None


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
    asset_id: uuid.UUID | None
    units: Decimal | None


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


# ---------- Fase 2: renta fija ----------
def _https(v: str | None) -> str | None:
    if v and not v.startswith("https://"):
        raise ValueError("El enlace debe empezar por https://")
    return v or None


Payment = Literal["vencimiento", "mensual", "trimestral", "semestral", "anual"]


class OfferIn(BaseModel):
    """Tasa consultada por el usuario. Si la entidad la da nominal, se convierte a EA al guardarla."""

    model_config = ConfigDict(extra="forbid")
    entity_id: uuid.UUID | None = Field(default=None, description="Entidad elegida de la lista oficial")
    entity_name: str | None = Field(default=None, min_length=2, max_length=160)
    term_days: int = Field(ge=1, le=3650)
    rate: Decimal = Field(gt=0, lt=2, description="Fracción: 0.115 = 11,5 %")
    rate_type: Literal["ea", "nominal"] = "ea"
    periods_per_year: Literal[1, 2, 4, 12] | None = None
    min_amount: Decimal | None = Field(default=None, ge=0, le=Decimal("1e13"))
    payment: Payment = "vencimiento"
    observed_at: date
    source: str = Field(min_length=3, max_length=300)
    source_url: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=2000)

    _link = field_validator("source_url")(_https)

    @model_validator(mode="after")
    def _complete(self):
        if self.entity_id is None and not self.entity_name:
            raise ValueError("Elige la entidad")
        if self.rate_type == "nominal" and self.periods_per_year is None:
            raise ValueError("Una tasa nominal necesita saber cada cuánto paga")
        return self


class OfferOut(ORM):
    id: uuid.UUID
    entity_name: str
    term_days: int
    rate_ea: Decimal
    payment: str
    observed_at: date


class CsvIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["ofertas_cdt", "indicadores"]
    text: str = Field(max_length=200_000)
    dry_run: bool = True


class IndicatorIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: Literal["inflation_12m", "policy_rate", "dtf", "trm"]
    as_of: date
    value: Decimal = Field(gt=-1, lt=20000)
    source: str = Field(min_length=3, max_length=300)
    source_url: str | None = Field(default=None, max_length=500)

    _link = field_validator("source_url")(_https)

    @model_validator(mode="after")
    def _range(self):
        if self.key == "trm":
            if not 500 < self.value < 20000:
                raise ValueError("La TRM va en pesos por dólar")
        elif not Decimal("-0.1") < self.value < 1:
            raise ValueError("El valor va como fracción: 0.0662 = 6,62 %")
        return self


class FraudCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_name: str = Field(min_length=2, max_length=160)
    rate_ea: Decimal | None = Field(default=None, gt=0, lt=100)
    term_days: int | None = Field(default=None, ge=1, le=3650)
    text: str = Field(default="", max_length=4000)


# ---------- Fases 2 y 3: guías ----------
class EtfCostsIn(BaseModel):
    """Fracciones: 0.01 = 1 %. Los consulta la persona en su plataforma."""

    model_config = ConfigDict(extra="forbid")
    commission: float = Field(ge=0, le=0.1, description="Comisión al comprar y al vender")
    fx_spread: float = Field(ge=0, le=0.1, description="Diferencia frente a la TRM al cambiar pesos por dólares, y al revés")
    custody_year: float = Field(ge=0, le=0.1, description="Custodia o administración al año")


class GuideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_type: Literal["cdt", "fondo_liquidez", "etf", "cripto"]
    amount: Decimal = Field(gt=0, le=Decimal("1e13"), max_digits=18, decimal_places=2)
    offer_id: uuid.UUID | None = None
    fund_id: int | None = None
    goal_id: uuid.UUID | None = None
    horizon_days: int = Field(default=180, ge=30, le=365)
    asset_id: uuid.UUID | None = None
    entity_id: uuid.UUID | None = Field(default=None, description="Comisionista o banco donde se haría (solo ETF)")
    platform: str | None = Field(default=None, max_length=80, description="Plataforma donde se haría (solo criptomonedas)")
    costs: EtfCostsIn | None = None


class GuideStepIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: list[str] = Field(default_factory=list, max_length=20)


class GuideAnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(max_length=60)
    option: str = Field(max_length=10)


class GuideRefreshIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: Decimal | None = Field(default=None, gt=0, le=Decimal("1e13"), max_digits=18, decimal_places=2)
    offer_id: uuid.UUID | None = None
    entity_id: uuid.UUID | None = None
    costs: EtfCostsIn | None = None


class GuideRegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: Decimal = Field(gt=0, le=Decimal("1e13"), max_digits=18, decimal_places=2)
    start_date: date
    rate_ea: Decimal | None = Field(default=None, gt=0, lt=2)
    term_days: int | None = Field(default=None, ge=1, le=3650)
    units: Decimal | None = Field(default=None, gt=0, le=Decimal("1e9"), max_digits=20, decimal_places=8)
    receipt: str | None = Field(default=None, max_length=200)
    why: str | None = Field(default=None, max_length=2000)


# ---------- Fase 2: alertas ----------
class AlertPreferencesIO(ORM):
    telegram_enabled: bool
    daily_summary: bool
    daily_summary_hour: int = Field(ge=5, le=22)
    risk_alerts: bool
    follow_up_alerts: bool
    opportunity_alerts: bool = False
    max_per_day: int = Field(ge=1, le=20)


# ---------- Fase 3 ----------
class LessonAnswersIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: dict[str, str] = Field(max_length=10)


class StockIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symbol: str = Field(min_length=1, max_length=10, pattern=r"^[A-Za-z][A-Za-z0-9.\-]*$")


class AiSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    paid_project: bool = Field(default=False, description="La persona confirma que la clave es de un proyecto con facturación")


class ExplainIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["diagnostico", "activo", "guia"]
    ref: str | None = Field(default=None, max_length=60)


# ---------- Fase 4: laboratorio especulativo ----------
Coin = Literal["BTC", "ETH"]


class LabSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    acknowledged: bool = Field(default=False, description="La persona entiende que es una simulación para aprender")


class LabRefreshIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symbol: Coin


class PracticeIn(BaseModel):
    """Práctica con dinero ficticio. La razón y el punto de salida se escriben antes de empezar."""

    model_config = ConfigDict(extra="forbid")
    symbol: Coin
    amount: Decimal = Field(ge=1000, le=Decimal("1e9"), max_digits=18, decimal_places=2)
    signal_id: uuid.UUID | None = None
    stop: float | None = Field(default=None, gt=0, le=1e9, allow_inf_nan=False)
    target: float | None = Field(default=None, gt=0, le=1e9, allow_inf_nan=False)
    reason: str = Field(min_length=5, max_length=1000)


class PracticeNoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lesson: str = Field(min_length=3, max_length=1000)
