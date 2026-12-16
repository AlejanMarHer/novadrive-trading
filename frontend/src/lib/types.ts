// Tipos de las respuestas del backend (solo lo que usa la interfaz).

export type Light = "rojo" | "amarillo" | "verde";

export interface Action {
  code: string;
  title: string;
  text: string;
  link: string;
}

export interface Profile {
  experience_level: "principiante" | "intermedio";
  configured_risk_profile: string;
  risk_override_acknowledged_at: string | null;
  emergency_months: number;
  detail_mode: "simple" | "avanzado";
  currency: string;
  timezone: string;
  reference_capital_min: string;
  reference_capital_max: string;
  diagnostic_review_months: number;
  reflection_hours: number;
  reflection_hours_speculative: number;
}

export interface Me {
  email: string;
  mfa: string;
  profile: Profile;
}

export interface Today {
  primary_action: Action;
  summary: { traffic_light: Light | null; investable_capital: number | null; diagnostic_date: string | null };
}

export interface Goal {
  id: string;
  name: string;
  target_amount: string;
  target_date: string;
  priority: number;
  current_saved: string;
  notes: string | null;
}

export interface Debt {
  id: string;
  name: string;
  kind: string;
  balance: string;
  rate_ea: string;
  monthly_payment: string;
}

export interface UpcomingExpense {
  description: string;
  amount: number;
  date: string;
}

export interface DiagnosticInputs {
  income_monthly_net: number;
  income_stability: "fijo" | "variable" | "independiente";
  essential_expenses_monthly: number;
  emergency_fund_current: number;
  emergency_fund_location: string;
  available_savings: number;
  upcoming_expenses: UpcomingExpense[];
}

export interface DebtRow {
  id: string;
  name: string;
  kind: string;
  balance: number;
  rate_ea: number;
  is_expensive: boolean | null;
  annual_interest_cost: number;
  annual_reference_return: number | null;
  annual_difference: number | null;
}

export interface BucketGoal {
  id: string;
  name: string;
  horizon: string;
  need: number;
  assigned: number;
  target_date: string;
}

export interface DiagnosticResult {
  computed_on: string;
  next_review: string;
  cash_flow: { income: number; essential_expenses: number; debt_payments: number; monthly_surplus: number };
  emergency_fund: { months_target: number; target: number; current: number; gap: number; months_covered: number | null };
  debts: DebtRow[];
  debt_rule: { reference_rate_ea: number | null; margin: number; threshold_ea: number | null };
  upcoming_expenses_12m: number;
  available_savings: number;
  waterfall: { code: string; need: number; assigned: number; missing: number }[];
  investable_capital: number;
  profile: { effective: string; source: string; configured: string; questionnaire: string | null };
  traffic_light: Light;
  buckets: {
    corto: { amount: number; vehicle: string; goals: BucketGoal[]; unassigned: number };
    mediano: { amount: number; vehicle: string; goals: BucketGoal[] };
    largo: { amount: number; vehicle: string; goals: BucketGoal[]; etf_pct_range: [number, number]; etf_amount_range: [number, number] };
  };
}

export interface DiagnosticTexts {
  traffic_light: { title: string; text: string };
  reasons: string[];
  warnings: string[];
  waterfall: Record<string, string>;
  vehicles: Record<string, string>;
  primary_action: Action;
  profile_description: string;
}

export interface Diagnostic {
  id: string;
  created_at: string;
  inputs: DiagnosticInputs;
  result: DiagnosticResult;
  texts: DiagnosticTexts;
}

export interface Question {
  id: string;
  text: string;
  options: { id: string; text: string }[];
}

export interface Questionnaire {
  title: string;
  intro: string;
  questions: Question[];
}

export interface QuestionnaireResult {
  score: number;
  max_score: number;
  profile: string;
  profile_description: string;
  effective_profile: string;
  created_at: string;
}

export interface GlossaryTerm {
  key: string;
  term: string;
  short: string;
  body: string;
  example: string;
}

export interface Position {
  id: string;
  product_type: string;
  name: string;
  entity: string | null;
  currency: "COP" | "USD";
  amount_invested: string;
  rate_ea: string | null;
  start_date: string;
  maturity_date: string | null;
  current_value: string | null;
  current_value_date: string | null;
  status: "activa" | "cerrada";
  notes: string | null;
}

export interface PortfolioSummary {
  total: number;
  count: number;
  by_type: Record<string, { amount: number; share: number }>;
  deposits_by_entity: Record<string, number>;
  usd_total: number;
  usd_count: number;
  volatile_share: number;
  maturities: { id: string; name: string; maturity_date: string; days: number }[];
  warnings: { code: string; entity?: string; amount?: number; excess?: number; name?: string; share?: number }[];
  note: string;
}

export interface JournalEntry {
  id: string;
  position_id: string | null;
  title: string;
  decision_date: string;
  why: string;
  expected: string;
  exit_condition: string;
  reviews: { milestone_months: number; what_happened: string; learned: string | null; recorded_at: string }[];
  review_dates: Record<string, string>;
  created_at: string;
}

export interface LimitItem {
  key: string;
  title: string;
  unit: "pct" | "cop";
  explanation: string;
  min: number | null;
  max: number | null;
  suggested: number | null;
  value: number | null;
}

export interface Limits {
  label: string;
  confirmed: boolean;
  confirmed_at: string | null;
  items: LimitItem[];
}

export interface Parameter {
  key: string;
  value: { v: unknown };
  unit: string | null;
  description: string;
  source: string | null;
  source_url: string | null;
  verified_at: string | null;
  status: "verificado" | "pendiente_verificar" | "sugerido" | "sin_valor";
  updated_at: string | null;
}

export const PROFILE_LABELS: Record<string, string> = {
  conservador: "Conservador",
  moderado_conservador: "Moderado-conservador",
  moderado: "Moderado",
  arriesgado: "Arriesgado",
};

export const PRODUCT_LABELS: Record<string, string> = {
  cuenta_ahorro: "Cuenta de ahorros",
  fondo_liquidez: "Fondo de liquidez",
  fic: "Fondo de inversión colectiva",
  cdt: "CDT",
  etf: "ETF",
  accion: "Acción",
  cripto: "Criptoactivo",
  otro: "Otro",
};

export const DEBT_LABELS: Record<string, string> = {
  tarjeta_credito: "Tarjeta de crédito",
  libre_inversion: "Crédito de libre inversión",
  vehiculo: "Crédito de vehículo",
  hipotecario: "Crédito hipotecario",
  educativo: "Crédito educativo",
  informal: "Préstamo informal",
  otro: "Otra deuda",
};
