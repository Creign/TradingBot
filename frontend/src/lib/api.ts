// Thin typed client over the FastAPI backend.
// All calls go through API_BASE so switching environments is one env var.

import type {
  BotStatus, Ticker, PerformanceSummary, DailyPnL,
  OpenPositionRecord, BollingerSnapshot, StrategyConfig, StrategyInfo, SignalPreview,
  TradeListResponse, BacktestRequest, BacktestResult, Candle,
} from "@/types";

const API_BASE =
  (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000") + "/api/v1";

class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new ApiError(res.status, text);
  }
  return res.json() as Promise<T>;
}

// SWR-compatible fetcher (used with keys that are API paths).
export const fetcher = <T>(path: string) => request<T>(path);

export const api = {
  botStatus: () => request<BotStatus>("/bot/status"),
  sendBotCommand: (command: "start" | "stop" | "pause" | "resume") =>
    request<BotStatus>("/bot/command", {
      method: "POST",
      body: JSON.stringify({ command }),
    }),
  killBot: () => request<BotStatus>("/bot/kill", { method: "POST" }),

  ticker: (symbol = "BTCUSDT") => request<Ticker>(`/market/ticker/${symbol}`),
  bollinger: (symbol = "BTCUSDT") =>
    request<BollingerSnapshot>(`/market/bollinger/${symbol}`),

  performanceToday: () => request<DailyPnL>("/performance/today"),
  performance: () => request<PerformanceSummary>("/performance/"),

  openPositions: () => request<OpenPositionRecord[]>("/trades/open"),

  getStrategy: () => request<StrategyInfo>("/strategy/"),
  updateStrategy: (config: StrategyConfig) =>
    request<StrategyInfo>("/strategy/", {
      method: "PUT",
      body: JSON.stringify(config),
    }),
  previewSignal: () => request<SignalPreview>("/strategy/preview"),

  trades: (page = 1, pageSize = 50, status?: string) => {
    const qs = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
    if (status) qs.set("status", status);
    return request<TradeListResponse>(`/trades/?${qs.toString()}`);
  },

  candles: (symbol = "BTCUSDT", timeframe = "15m", limit = 100) =>
    request<Candle[]>(`/market/candles/${symbol}?timeframe=${timeframe}&limit=${limit}`),

  startBacktest: (req: BacktestRequest) =>
    request<BacktestResult>("/backtest/", {
      method: "POST",
      body: JSON.stringify(req),
    }),
  backtestResult: (jobId: string) => request<BacktestResult>(`/backtest/${jobId}`),
};

export { ApiError, API_BASE };
