export type OrderSide = "BUY" | "SELL";

export interface AccountInfo {
  connected: boolean;
  mode: "mt5" | "simulator";
  login: number;
  server: string;
  currency: string;
  balance: number;
  equity: number;
  margin: number;
  free_margin: number;
  margin_level: number;
  floating_pnl: number;
  leverage: number;
  trade_allowed: boolean;
  error?: string | null;
}

export interface TickInfo {
  symbol: string;
  bid: number;
  ask: number;
  spread_points: number;
  digits: number;
  point: number;
  time: number;
}

export interface Candle {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface PositionInfo {
  ticket: number;
  symbol: string;
  side: OrderSide;
  volume: number;
  open_price: number;
  current_price: number;
  sl: number;
  tp: number;
  sl_usd?: number;
  tp_usd?: number;
  profit: number;
  swap: number;
  comment: string;
  open_time: number;
  magic: number;
}

export interface RiskStatus {
  day_start_balance: number;
  initial_account_balance: number;
  current_equity: number;
  current_balance: number;
  daily_pnl: number;
  daily_pnl_pct: number;
  daily_drawdown_pct: number;
  daily_limit_pct: number;
  remaining_daily_buffer_usd: number;
  remaining_daily_buffer_pct: number;
  overall_drawdown_pct: number;
  max_overall_drawdown_pct: number;
  is_locked_out: boolean;
  lockout_reason?: string | null;
  open_positions_count: number;
  max_open_positions: number;
  auto_close_on_daily_limit: boolean;
  lockout_on_daily_limit: boolean;
}

export interface StrategyConfig {
  id: string;
  name: string;
  strategy_type: "ai_confluence" | "ema_rsi" | "breakout";
  symbol: string;
  timeframe: "M1" | "M5" | "M15" | "H1";
  volume: number;
  sl_pips: number;
  tp_pips: number;
  fast_ema: number;
  slow_ema: number;
  rsi_period: number;
  enabled: boolean;
}

export interface StrategyRuntime {
  config: StrategyConfig;
  status: "stopped" | "running" | "paused_risk" | "error";
  last_signal?: string | null;
  last_checked_at?: string | null;
  trades_executed: number;
  last_error?: string | null;
}

export interface LogEntry {
  id: string;
  timestamp: string;
  level: "info" | "success" | "warning" | "error";
  source: string;
  message: string;
}

export interface MT5Config {
  mode: "auto" | "mt5" | "simulator";
  terminal_path?: string | null;
  login?: number | null;
  password?: string | null;
  server?: string | null;
  default_symbols: string[];
}

export interface PropFirmRules {
  firm_name: string;
  account_size: number;
  current_phase: "Phase 1" | "Phase 2" | "Funded";
  phase1_target_pct: number;
  phase2_target_pct: number;
  max_loss_pct: number;
  daily_loss_pct: number;
  guard_daily_limit_pct: number;
  profit_split_pct: number;
  payout_frequency: string;
  trading_guidelines: string[];
}

export interface AISetup {
  side: OrderSide;
  entry: number;
  sl_pips: number;
  tp_pips: number;
  sl_price: number;
  tp_price: number;
  rr: string;
  safe_lot: number;
}

export interface SRLevel {
  price: number;
  kind: "support" | "resistance";
  label: string;
}

export interface TrendPoint {
  time: number;
  value: number;
}

export interface ForecastPoint {
  time: number;
  value: number;
  upper: number;
  lower: number;
}

export interface ChartOverlays {
  sr_levels: SRLevel[];
  trendline: TrendPoint[];
  forecast_h4: ForecastPoint[];
}

export interface MtfZoneVolume {
  timeframe: string;
  supply_low: number;
  supply_high: number;
  last_volume: number;
  avg_volume: number;
  volume_ratio: number;
  volume_state: "HIGH" | "NORMAL" | "LOW";
}

export interface AIAnalysis {
  symbol: string;
  timeframe: string;
  bias: "BULLISH" | "BEARISH" | "NEUTRAL";
  confidence: number;
  rsi?: number;
  atr_pips?: number;
  spread_pips?: number;
  summary: string;
  signals: string[];
  setup: AISetup | null;
  coach_note: string;
  generated_at: string;
  overlays?: ChartOverlays;
  mtf_zones?: MtfZoneVolume[];
}

export interface NewsItem {
  title: string;
  link: string;
  pub_date: string;
  summary: string;
  source: string;
}
