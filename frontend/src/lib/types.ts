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
  usd_share: number | null;
  trm: { value: number; as_of: string; status: Freshness } | null;
  volatile_share: number;
  maturities: { id: string; name: string; maturity_date: string; days: number }[];
  warnings: { code: string; entity?: string; amount?: number; excess?: number; name?: string; share?: number }[];
  speculative_plans: { position_id: string; name: string; change: number; why: string | null; exit_condition: string | null }[];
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
  status: "verificado" | "pendiente_verificar" | "sugerido" | "sin_valor" | "automatico";
  updated_at: string | null;
}

// ---------- Fase 2 ----------
export type Freshness = "vigente" | "desactualizada" | "no_disponible" | "manual";

export interface Source {
  key: string;
  label: string;
  url: string;
  status: Freshness;
  data_as_of: string | null;
  last_success_at: string | null;
  last_error: string | null;
  failures: number;
}

export interface SystemStatus {
  database: string;
  phase: number;
  external_sources: Source[];
  worker: { last_run_at: string | null; ok: boolean; last_error: string | null };
  telegram_configured: boolean;
  backups_configured: boolean;
  parameters_pending: string[];
  server_time: string;
}

export interface Health {
  status: "ok" | "aviso" | "problema";
  checks: { key: string; label: string; status: "ok" | "opcional" | "aviso" | "problema"; message: string; link: string | null }[];
}

export interface Entity {
  known: boolean;
  id?: string;
  name?: string;
  type_name?: string;
  official_name?: string;
  website?: string | null;
  supervised: boolean | null;
  fogafin: boolean | null;
  sfc_checked_at: string | null;
  fogafin_checked_at: string | null;
  fogafin_since?: string | null;
}

export interface Outcome {
  capital: number;
  gross_interest: number;
  withholding: number;
  gmf: number;
  final_amount: number;
  net_gain: number;
  net_ea: number;
  real_gain: number | null;
  real_ea?: number | null;
}

export interface Offer {
  id: string;
  entity_name: string;
  term_days: number;
  rate_ea: number;
  min_amount: number | null;
  payment: string;
  observed_at: string;
  source: string;
  source_url: string | null;
  status: Freshness;
  below_minimum: boolean;
  entity: Entity;
  reference: { term_label: string; rate_ea: number; entity_rate_ea: number | null; as_of: string; status: Freshness } | null;
  outcome: Outcome;
  coverage: { limit: number | null; already: number; total: number; excess: number | null };
  fraud: { level: "alto" | "medio" | "sin_senales"; signals: { code: string }[] };
}

export interface Comparison {
  amount: number;
  offers: Offer[];
  inflation: { value: number | null; status: Freshness; as_of: string | null; source: string | null };
  tax: { withholding_rate: number; gmf_rate: number; unverified: string[] };
}

export interface ReferenceTable {
  terms: { term_key: string; label: string; rate_ea: number; entities: { name: string; rate_ea: number; amount_cop: number }[] }[];
  as_of: string | null;
  window_start: string | null;
  source: string | null;
  source_url: string | null;
  status: Freshness;
}

export interface Fund {
  id: number;
  name: string;
  entity_name: string;
  participation: number;
  fund_value_cop: number;
  investors: number | null;
  return_monthly: number | null;
  return_semester: number | null;
  return_annual: number | null;
}

export interface Funds {
  as_of: string | null;
  status: Freshness;
  source: string | null;
  source_url: string | null;
  total: number;
  funds: Fund[];
}

export interface Indicator {
  key: string;
  label: string;
  value: number | null;
  as_of?: string | null;
  source?: string | null;
  source_url?: string | null;
  status: Freshness;
}

export interface AlertItem {
  id: string;
  kind: "prioritaria" | "seguimiento" | "riesgo" | "resumen" | "sistema";
  title: string;
  body: string;
  link: string | null;
  source: string | null;
  data_as_of: string | null;
  created_at: string;
  read: boolean;
  delivery: { status: string; detail: string | null; sent_at: string | null } | null;
}

export interface GuideSummary {
  id: string;
  product_type: "cdt" | "fondo_liquidez" | "etf" | "cripto";
  title: string;
  amount: number;
  status: "en_curso" | "completada" | "cerrada";
  current_step: number;
  reflection_until: string | null;
  position_id: string | null;
  updated_at: string;
}

export interface GuideCheck {
  code: string;
  level: "ok" | "aviso" | "bloquea";
  text: string;
  link?: string | null;
}

export interface GuideStep<T = unknown> {
  n: number;
  title: string;
  state: "hecho" | "actual" | "pendiente";
  content: T | null;
}

export interface Guide extends GuideSummary {
  steps: GuideStep[];
  blockers: { step: number; text: string; link?: string | null }[];
  subject: { entity_name: string; term_days?: number; rate_ea?: number; name?: string; symbol?: string };
}

export const PAYMENT_LABELS: Record<string, string> = {
  vencimiento: "Al vencimiento",
  mensual: "Cada mes",
  trimestral: "Cada 3 meses",
  semestral: "Cada 6 meses",
  anual: "Cada año",
};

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

// ---------- Fase 3 ----------
export type AssetClass = "cdt" | "etf" | "accion";

export interface Score {
  total: number;
  category: "prioritaria" | "interesante" | "en_observacion" | "no_prioritaria";
  label: string;
  text: string;
  phrase: string;
  confidence: "alta" | "media" | "baja";
  confidence_text: string;
  compared_text?: string;
  criteria: { key: string; label: string; weight: number; points: number | null }[];
}

export interface OpportunityItem {
  class: AssetClass;
  horizon: "corto" | "mediano" | "largo";
  risk: "bajo" | "medio" | "alto";
  id: string;
  symbol: string | null;
  name: string;
  category_label: string;
  broad?: boolean;
  has_guide: boolean;
  own?: boolean;
  price?: { close: number; as_of: string; source: string; status: Freshness; kind: string } | null;
  expense_ratio?: number | null;
  rate_ea?: number;
  net_ea?: number;
  observed_at?: string;
  evaluated_on?: string | null;
  evaluation_status?: Freshness;
  metrics?: (Record<string, number> & { from: string; to: string }) | null;
  crisis?: { symbol: string | null; fall: number; text: string } | null;
  excluded: { code: string; text: string }[];
  score: Score | null;
}

export interface Opportunities {
  classes: { key: AssetClass; title: string; items: OpportunityItem[] }[];
  traffic_light: Light | null;
  market_ready: boolean;
  inflation_status: Freshness;
}

export interface EtfScenario extends Outcome {
  key: "pesimista" | "base" | "optimista";
  costs: number;
  inflation: number | null;
}

export interface AssetDetail extends OpportunityItem {
  amount: number;
  window_years: number;
  taxes: { dividend: number; gains: number; unverified: string[] };
  expense: { ratio: number | null; source: string | null; url: string | null; as_of: string | null } | null;
  source: string | null;
  source_url: string | null;
  chart: { d: string; v: number }[];
  scenarios: EtfScenario[];
  worst_amount: number | null;
  fundamentals: (Record<string, number | null> & { as_of: string; filed_at: string; source: string; source_url: string }) | null;
}

export interface Lesson {
  key: string;
  title: string;
  summary: string;
  glossary: string[];
  unlocks: string | null;
  paragraphs: string[];
  example: string;
  completed_at: string | null;
  quiz: { key: string; text: string; options: { key: string; text: string }[] }[];
}

export interface Explained {
  by: "ia" | "plantilla";
  content: { resumen: string; puntos: string[]; ojo: string };
  facts: string[];
  note: string | null;
}

export interface Usage {
  market: { used_today: number; daily_cap: number; configured: boolean };
  reports: { configured: boolean };
  ai: { spent_month_usd: number; monthly_cap_usd: number; calls_month: number; tokens_in: number; tokens_out: number; state: "lista" | "sin_clave" | "sin_permiso" | "sin_precio"; enabled: boolean; model: string };
}

// ---------- Laboratorio especulativo ----------
export type Coin = "BTC" | "ETH";
export type Frame = "5m" | "15m" | "1h" | "4h" | "1d";
export interface LabLock { open: boolean; requirements: { key: string; done: boolean; text: string; have: number | null; need: number | null; link: string | null }[] }
export interface LabCoin {
  symbol: Coin; name: string; asset_id: string; status: "casi_en_vivo" | "retrasada" | "desactualizada" | "sin_datos"; status_label: string;
  price: number | null; as_of: string | null; change_24h: number | null; source: string; source_url: string; loading: Frame[];
  market: { check: "coincide" | "difiere" | "sin_comprobar"; source: string; source_url: string; as_of: string | null; market_cap_usd: number | null; rank: number | null; price_usd: number | null; divergence: number | null };
  timeframes: { key: Frame; label: string; direction: string | null; direction_label: string }[];
}
export interface LabBalance { start: number; result: number; in_use: number; free: number }
export interface LabOverview {
  enabled: boolean; level: string; title: string; label: string; intro: string[]; accept: string; coins: LabCoin[];
  locks: { crypto_guide: LabLock; intermediate: LabLock & { current: boolean } }; practice: LabBalance; trm: number | null;
}
export type Candle = [t: number, o: number, h: number, l: number, c: number, v: number];
export interface LabChart {
  symbol: Coin; timeframe: Frame; label: string; note: string; source: string; source_url: string; as_of: string | null; stale: boolean; candles: Candle[];
  lines: Partial<Record<"ema20" | "ema50" | "ema200", (number | null)[]>>;
  reading: { direction: string; adx: number; rsi: number; atr_pct: number; macd: number; macd_signal: number; ema20: number; ema50: number; ema200: number; sma20: number; band_low: number; band_high: number; volume_ratio: number | null;
    support: { price: number; touches: number }[]; resistance: { price: number; touches: number }[]; text: { label: string; conclusion: string; lines: string[] } } | null;
}
export interface LabSignal {
  id: string; symbol: Coin; timeframe: Frame; timeframe_label: string; strategy: string; strategy_name: string; emitted_at: string; price: number; zone_low: number; zone_high: number;
  stop: number; first_target: number; target: number; reward_risk: number; risk_pct: number; valid_until: string; expires_at: string; active: boolean; why: string; risks: string[];
  backtest: { label: string; text: string; trades: number | null }; status: "abierta" | "objetivo" | "salida" | "tiempo"; closed_at: string | null; exit_price: number | null; result: number | null;
}
export interface LabTradeStats { trades: number; win_rate: number | null; average_win: number | null; average_loss: number | null; expectancy: number | null; profit_factor: number | null }
export interface LabSignals {
  open: LabSignal[]; closed: LabSignal[];
  history: { since: string | null; closed: number; needed: number; total: LabTradeStats; strategies: (LabTradeStats & { key: string; name: string; text: string; enough: boolean })[] };
}
interface Performance { total_return: number; cagr: number; volatility: number; sharpe: number | null; sortino: number | null; max_drawdown: number }
export interface LabTest {
  strategy: string; name: string; text: string; verdict: string; verdict_label: string; verdict_text: string; from: string; to: string; computed_at: string;
  metrics: Performance & LabTradeStats & { exposure: number; worst_trade: number }; hold: Performance; folds: number; positive_folds: number;
  cop: { strategy: number; hold: number; cdt: number | null; cdt_rate: number | null; cdt_as_of: string | null; years: number } | null; curve: [t: number, strategy: number, hold: number][]; costs: { commission: number; slippage: number };
}
export interface LabTests { symbol: Coin; note: string; source: string; source_url: string; timeframes: { key: Frame; label: string; note: string; train_days: number; test_days: number; items: LabTest[] }[] }
export interface LabPractice {
  id: string; symbol: Coin; opened_at: string; entry_price: number; stop: number; target: number | null; reason: string; status: "abierta" | "objetivo" | "salida" | "manual"; closed_at: string | null;
  exit_price: number | null; result: number | null; result_cop: number | null; lesson: string | null; signal_id: string | null; amount: number; worst_cop: number;
  now: { price: number; as_of: string; result: number; result_cop: number } | null;
}
export interface LabPractices { balance: LabBalance; items: LabPractice[] }
