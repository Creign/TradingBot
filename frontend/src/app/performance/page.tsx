"use client";

import useSWR from "swr";
import {
  LineChart, Line, BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, Cell, CartesianGrid,
} from "recharts";
import { fetcher } from "@/lib/api";
import type { PerformanceSummary } from "@/types";
import { Card } from "@/components/ui/Card";
import { StatCard } from "@/components/ui/StatCard";

const usd = (n: number) =>
  n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export default function PerformancePage() {
  const { data, error } = useSWR<PerformanceSummary>("/performance/", fetcher, {
    refreshInterval: 30000,
  });

  if (error)
    return (
      <p className="rounded-lg border border-loss/30 bg-loss/10 p-5 text-sm text-loss">
        Cannot load performance. Is the backend running on :8000?
      </p>
    );

  // Build a cumulative equity curve from the daily P&L series.
  const daily = data?.daily_pnl ?? [];
  let running = 0;
  const equity = daily.map((d) => {
    running += d.pnl_usdt;
    return { date: d.date.slice(5), cumulative: Number(running.toFixed(2)) };
  });
  const bars = daily.map((d) => ({ date: d.date.slice(5), pnl: d.pnl_usdt }));

  const total = data?.total_pnl_usdt ?? 0;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-white">Performance</h1>
        <p className="mt-1 text-sm text-muted">All-time, computed from closed trades.</p>
      </header>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="Total P&L"
          value={data ? `${total >= 0 ? "+" : ""}${usd(total)}` : "—"}
          sub={data ? `${(data.total_pnl_pct * 100).toFixed(2)}%` : undefined}
          tone={total > 0 ? "profit" : total < 0 ? "loss" : "default"}
        />
        <StatCard
          label="Win Rate"
          value={data ? `${(data.win_rate * 100).toFixed(0)}%` : "—"}
          sub={data ? `${data.winning_trades}W / ${data.losing_trades}L` : undefined}
        />
        <StatCard
          label="Sharpe"
          value={data?.sharpe_ratio != null ? data.sharpe_ratio.toFixed(2) : "—"}
        />
        <StatCard
          label="Max Drawdown"
          value={data ? `${(data.max_drawdown_pct * 100).toFixed(2)}%` : "—"}
          tone={data && data.max_drawdown_pct > 0 ? "loss" : "default"}
        />
      </div>

      {daily.length === 0 ? (
        <Card title="Equity Curve">
          <p className="py-12 text-center text-sm text-muted">
            No closed trades yet. Charts populate as the bot trades.
          </p>
        </Card>
      ) : (
        <>
          <Card title="Cumulative P&L (Equity Curve)">
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={equity} margin={{ top: 8, right: 12, left: 8, bottom: 8 }}>
                  <CartesianGrid stroke="#1f2733" strokeDasharray="3 3" />
                  <XAxis dataKey="date" tick={{ fill: "#7d8590", fontSize: 11 }} tickLine={false} axisLine={{ stroke: "#1f2733" }} />
                  <YAxis tick={{ fill: "#7d8590", fontSize: 11 }} tickLine={false} axisLine={false} />
                  <Tooltip
                    contentStyle={{ background: "#11161f", border: "1px solid #1f2733", borderRadius: 8, fontSize: 12 }}
                    labelStyle={{ color: "#7d8590" }}
                    formatter={(v: number) => [`${usd(v)} USDT`, "Cumulative"]}
                  />
                  <Line type="monotone" dataKey="cumulative" stroke="#3b82f6" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card title="Daily P&L">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={bars} margin={{ top: 8, right: 8, left: 8, bottom: 8 }}>
                    <XAxis dataKey="date" tick={{ fill: "#7d8590", fontSize: 11 }} tickLine={false} axisLine={{ stroke: "#1f2733" }} />
                    <YAxis tick={{ fill: "#7d8590", fontSize: 11 }} tickLine={false} axisLine={false} />
                    <Tooltip
                      contentStyle={{ background: "#11161f", border: "1px solid #1f2733", borderRadius: 8, fontSize: 12 }}
                      labelStyle={{ color: "#7d8590" }}
                      formatter={(v: number) => [`${usd(v)} USDT`, "P&L"]}
                    />
                    <Bar dataKey="pnl" radius={[3, 3, 0, 0]}>
                      {bars.map((r, i) => (
                        <Cell key={i} fill={r.pnl >= 0 ? "#16c784" : "#ea3943"} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card title="Detailed Metrics">
              <dl className="space-y-3 text-sm">
                {([
                  ["Total trades", String(data?.total_trades ?? 0)],
                  ["Profit factor", data?.profit_factor != null ? data.profit_factor.toFixed(2) : "—"],
                  ["Avg win", data ? `+${usd(data.avg_win_usdt)}` : "—"],
                  ["Avg loss", data ? usd(data.avg_loss_usdt) : "—"],
                  ["Best trade", data ? `+${usd(data.best_trade_pnl_usdt)}` : "—"],
                  ["Worst trade", data ? usd(data.worst_trade_pnl_usdt) : "—"],
                ] as [string, string][]).map(([k, v]) => (
                  <div key={k} className="flex justify-between border-b border-border/50 pb-2">
                    <dt className="text-muted">{k}</dt>
                    <dd className="font-mono text-gray-200">{v}</dd>
                  </div>
                ))}
              </dl>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
