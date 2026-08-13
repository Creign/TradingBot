"use client";

import useSWR from "swr";
import { fetcher } from "@/lib/api";
import type { Ticker, DailyPnL, PerformanceSummary } from "@/types";
import { StatCard } from "@/components/ui/StatCard";
import { BotControl } from "@/components/dashboard/BotControl";
import { OpenPositions } from "@/components/dashboard/OpenPositions";
import { DailyPnLChart } from "@/components/dashboard/DailyPnLChart";
import dynamic from "next/dynamic";

const CandlestickChart = dynamic(
  () => import("@/components/dashboard/CandlestickChart"),
  { ssr: false }
);

const usd = (n: number) =>
  n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export default function DashboardPage() {
  // Live price ticker — fast poll. Market endpoints work without the DB.
  const { data: ticker } = useSWR<Ticker>("/market/ticker/BTCUSDT", fetcher, {
    refreshInterval: 5000,
  });
  // Today's P&L and all-time performance need the DB.
  const { data: today } = useSWR<DailyPnL>("/performance/today", fetcher, {
    refreshInterval: 15000,
  });
  const { data: perf } = useSWR<PerformanceSummary>("/performance/", fetcher, {
    refreshInterval: 30000,
  });

  const priceChange = ticker?.price_change_24h_pct ?? 0;
  const todayPnl = today?.pnl_usdt ?? 0;
  const totalPnl = perf?.total_pnl_usdt ?? 0;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="flex items-baseline justify-between">
        <h1 className="text-2xl font-semibold text-white">Dashboard</h1>
        <p className="text-xs text-muted">Auto-refreshing · BTCUSDT</p>
      </header>

      {/* Headline stat tiles */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="BTC Price"
          value={ticker ? `$${usd(ticker.price)}` : "—"}
          sub={ticker ? `${priceChange >= 0 ? "+" : ""}${priceChange.toFixed(2)}% 24h` : undefined}
          tone={priceChange >= 0 ? "profit" : "loss"}
        />
        <StatCard
          label="Today's P&L"
          value={today ? `${todayPnl >= 0 ? "+" : ""}${usd(todayPnl)}` : "—"}
          sub={today ? `${today.trade_count} trades` : undefined}
          tone={todayPnl > 0 ? "profit" : todayPnl < 0 ? "loss" : "default"}
        />
        <StatCard
          label="Total P&L"
          value={perf ? `${totalPnl >= 0 ? "+" : ""}${usd(totalPnl)}` : "—"}
          sub={perf ? `${(perf.total_pnl_pct * 100).toFixed(2)}% all-time` : undefined}
          tone={totalPnl > 0 ? "profit" : totalPnl < 0 ? "loss" : "default"}
        />
        <StatCard
          label="Win Rate"
          value={perf ? `${(perf.win_rate * 100).toFixed(0)}%` : "—"}
          sub={perf ? `${perf.total_trades} closed trades` : undefined}
        />
      </div>

      <BotControl />

      <CandlestickChart />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <DailyPnLChart />
        <DailyStats perf={perf} />
      </div>

      <OpenPositions />
    </div>
  );
}

// Compact secondary metrics derived from the performance summary.
function DailyStats({ perf }: { perf?: PerformanceSummary }) {
  const rows: [string, string][] = [
    ["Sharpe ratio", perf?.sharpe_ratio != null ? perf.sharpe_ratio.toFixed(2) : "—"],
    ["Max drawdown", perf ? `${(perf.max_drawdown_pct * 100).toFixed(2)}%` : "—"],
    ["Profit factor", perf?.profit_factor != null ? perf.profit_factor.toFixed(2) : "—"],
    ["Avg win", perf ? `+${usd(perf.avg_win_usdt)}` : "—"],
    ["Avg loss", perf ? usd(perf.avg_loss_usdt) : "—"],
    ["Best / worst", perf ? `${usd(perf.best_trade_pnl_usdt)} / ${usd(perf.worst_trade_pnl_usdt)}` : "—"],
  ];
  return (
    <div className="rounded-lg border border-border bg-bg-card p-5">
      <h2 className="mb-4 text-sm font-medium uppercase tracking-wide text-muted">
        Performance Metrics
      </h2>
      <dl className="space-y-3">
        {rows.map(([k, v]) => (
          <div key={k} className="flex justify-between text-sm">
            <dt className="text-muted">{k}</dt>
            <dd className="font-mono text-gray-200">{v}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
