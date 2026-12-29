// Types mirroring the FastAPI response schemas.
// Keep in sync with backend/app/api/routes/*.py.

export type BotStateValue = "running" | "stopped" | "paused" | "error";

export interface OpenPositionInfo {
  symbol: string;
  side: string;
  entry_price: number;
  quantity: number;
  entry_time: string;
  order_id?: string | null;
}

export interface BotStatus {
  state: BotStateValue;
  uptime_seconds?: number | null;
  current_cycle?: number | null;
  circuit_breaker_active: boolean;
  last_error?: string | null;
  last_cycle_time?: string | null;
  open_position?: OpenPositionInfo | null;
  active_strategy: string | null;
  strategy_message: string;
}

export interface Ticker {
  symbol: string;
  price: number;
  price_change_24h_pct: number;
  high_24h: number;
  low_24h: number;
  volume_24h: number;
}

export interface DailyPnL {
  date: string;
  pnl_usdt: number;
  pnl_pct: number;
  trade_count: number;
}

export interface PerformanceSummary {
  total_pnl_usdt: number;
  total_pnl_pct: number;
  win_rate: number;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  avg_win_usdt: number;
  avg_loss_usdt: number;
  profit_factor: number | null;
  sharpe_ratio: number | null;
  max_drawdown_pct: number;
  best_trade_pnl_usdt: number;
  worst_trade_pnl_usdt: number;
  daily_pnl: DailyPnL[];
}

export interface OpenPositionRecord {
  symbol: string;
  side: string;
  entry_price: number;
  quantity: number;
  entry_time: string;
  unrealised_pnl_usdt: number;
  unrealised_pnl_pct: number;
  current_price: number;
}

export interface Candle {
  open_time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  close_time: number;
}

export interface BollingerSnapshot {
  upper_band: number;
  middle_band: number;
  lower_band: number;
  current_price: number;
  std_dev: number;
  signal: "long" | "short" | "neutral";
}

export interface StrategyConfig {
  symbol: string;
  timeframe: string;
  bb_period: number;
  bb_std_dev: number;
  volume_ma_period: number;
  stop_loss_pct: number;
}

export interface StrategyInfo extends StrategyConfig {
  active_strategy: string | null;
  strategy_message: string;
}

export interface SignalPreview {
  direction: "long" | "short" | "neutral";
  reason: string;
  confidence: number;
  metadata: Record<string, number | boolean>;
}

export interface TradeRecord {
  id: number;
  symbol: string;
  side: string;
  entry_price: number;
  exit_price: number | null;
  quantity: number;
  entry_time: string;
  exit_time: string | null;
  pnl_usdt: number | null;
  pnl_pct: number | null;
  exit_reason: string | null;
  status: string;
}

export interface TradeListResponse {
  total: number;
  page: number;
  page_size: number;
  trades: TradeRecord[];
}

export type BacktestStatusValue = "pending" | "running" | "complete" | "failed";

export interface BacktestRequest {
  symbol: string;
  timeframe: string;
  from_date: string;
  to_date: string;
  bb_period: number;
  bb_std_dev: number;
  volume_ma_period: number;
  stop_loss_pct: number;
  initial_capital: number;
  fee_pct: number;
}

export interface BacktestTrade {
  entry_time: string;
  exit_time: string | null;
  side: string;
  entry_price: number;
  exit_price: number | null;
  quantity: number;
  pnl_usdt: number | null;
  pnl_pct: number | null;
  exit_reason: string | null;
}

export interface BacktestResult {
  job_id: string;
  status: BacktestStatusValue;
  error?: string | null;
  symbol?: string | null;
  timeframe?: string | null;
  initial_capital?: number | null;
  final_capital?: number | null;
  candles_processed?: number | null;
  total_pnl_usdt?: number | null;
  total_pnl_pct?: number | null;
  win_rate?: number | null;
  total_trades?: number | null;
  profit_factor?: number | null;
  sharpe_ratio?: number | null;
  max_drawdown_pct?: number | null;
  trades: BacktestTrade[];
}
