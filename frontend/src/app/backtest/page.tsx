"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { BacktestRequest, BacktestResult } from "@/types";
import { Card } from "@/components/ui/Card";
import { StatCard } from "@/components/ui/StatCard";
import { NumberField } from "@/components/forms/NumberField";

const usd = (n: number) =>
  n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

// Default the date range to the last 30 days.
function defaultDates() {
  const to = new Date();
  const from = new Date();
  from.setDate(from.getDate() - 30);
  return { from: from.toISOString().slice(0, 10), to: to.toISOString().slice(0, 10) };
}

export default function BacktestPage() {
  const d = defaultDates();
  const [req, setReq] = useState<BacktestRequest>({
    symbol: "BTCUSDT",
    timeframe: "15m",
    from_date: d.from,
    to_date: d.to,
    bb_period: 20,
    bb_std_dev: 2.0,
    volume_ma_period: 30,
    stop_loss_pct: 0.015,
    initial_capital: 10000,
    fee_pct: 0.001,
  });
  const [result, setResult] = useState<BacktestResult | null>(null);
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  function set<K extends keyof BacktestRequest>(k: K, v: BacktestRequest[K]) {
    setReq((r) => ({ ...r, [k]: v }));
  }

  async function run() {
    setRunning(true);
    setErr(null);
    setResult(null);
    try {
      const job = await api.startBacktest(req);
      // Poll until complete or failed (backtests run as a background task).
      let res = job;
      for (let i = 0; i < 60; i++) {
        res = await api.backtestResult(job.job_id);
        if (res.status === "complete" || res.status === "failed") break;
        await new Promise((r) => setTimeout(r, 1000));
      }
      if (res.status === "failed") {
        setErr(res.error ?? "Backtest failed.");
      } else if (res.status !== "complete") {
        setErr("Backtest timed out.");
      } else {
        setResult(res);
      }
    } catch (e) {
      setErr("Could not start backtest — is the backend running on :8000?");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-white">Backtest</h1>
        <p className="mt-1 text-sm text-muted">
          Replay the strategy over historical data. Uses the cached CSV if present, else Binance.
        </p>
      </header>

      <Card title="Parameters">
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-3">
          <label className="block">
            <span className="text-sm text-gray-300">From date</span>
            <input type="date" value={req.from_date} onChange={(e) => set("from_date", e.target.value)}
              className="mt-1 w-full rounded-md border border-border bg-bg px-3 py-2 font-mono text-sm text-white outline-none focus:border-accent" />
          </label>
          <label className="block">
            <span className="text-sm text-gray-300">To date</span>
            <input type="date" value={req.to_date} onChange={(e) => set("to_date", e.target.value)}
              className="mt-1 w-full rounded-md border border-border bg-bg px-3 py-2 font-mono text-sm text-white outline-none focus:border-accent" />
          </label>
          <NumberField label="Initial Capital (USDT)" value={req.initial_capital} step={100} min={100}
            onChange={(v) => set("initial_capital", v)} />
          <NumberField label="BB Period" value={req.bb_period} min={5} max={200}
            onChange={(v) => set("bb_period", v)} />
          <NumberField label="Std Dev" value={req.bb_std_dev} step={0.1} min={0.5} max={4}
            onChange={(v) => set("bb_std_dev", v)} />
          <NumberField label="Volume MA" value={req.volume_ma_period} min={5} max={200}
            onChange={(v) => set("volume_ma_period", v)} />
          <NumberField label="Stop Loss" value={req.stop_loss_pct} step={0.001} min={0.001} max={0.1}
            onChange={(v) => set("stop_loss_pct", v)} hint={`${(req.stop_loss_pct * 100).toFixed(2)}%`} />
          <NumberField label="Fee per side" value={req.fee_pct} step={0.0001} min={0} max={0.01}
            onChange={(v) => set("fee_pct", v)} hint={`${(req.fee_pct * 100).toFixed(2)}%`} />
        </div>

        <div className="mt-5">
          <button onClick={run} disabled={running}
            className="rounded-md bg-accent px-5 py-2 text-sm font-medium text-white transition-colors hover:bg-accent/80 disabled:opacity-40">
            {running ? "Running backtest…" : "Run backtest"}
          </button>
        </div>
        {err && <p className="mt-4 text-sm text-loss">{err}</p>}
      </Card>

      {result && result.status === "complete" && (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <StatCard label="Total P&L"
              value={`${(result.total_pnl_usdt ?? 0) >= 0 ? "+" : ""}${usd(result.total_pnl_usdt ?? 0)}`}
              sub={`${((result.total_pnl_pct ?? 0) * 100).toFixed(2)}%`}
              tone={(result.total_pnl_usdt ?? 0) >= 0 ? "profit" : "loss"} />
            <StatCard label="Win Rate" value={`${((result.win_rate ?? 0) * 100).toFixed(0)}%`}
              sub={`${result.total_trades ?? 0} trades`} />
            <StatCard label="Sharpe"
              value={result.sharpe_ratio != null ? result.sharpe_ratio.toFixed(2) : "—"} />
            <StatCard label="Max Drawdown"
              value={`${((result.max_drawdown_pct ?? 0) * 100).toFixed(2)}%`} tone="loss" />
          </div>

          <Card title={`Trades (${result.trades.length})`}>
            <p className="mb-3 text-xs text-muted">
              {result.candles_processed} candles · {usd(result.initial_capital ?? 0)} →{" "}
              {usd(result.final_capital ?? 0)} USDT · profit factor{" "}
              {result.profit_factor != null ? result.profit_factor.toFixed(2) : "—"}
            </p>
            {result.trades.length === 0 ? (
              <p className="text-sm text-muted">No trades generated in this period.</p>
            ) : (
              <div className="max-h-96 overflow-auto">
                <table className="w-full text-sm">
                  <thead className="sticky top-0 bg-bg-card">
                    <tr className="border-b border-border text-left text-xs uppercase text-muted">
                      <th className="pb-2 font-medium">Entry</th>
                      <th className="pb-2 font-medium">Exit</th>
                      <th className="pb-2 text-right font-medium">Entry $</th>
                      <th className="pb-2 text-right font-medium">Exit $</th>
                      <th className="pb-2 text-right font-medium">P&L</th>
                      <th className="pb-2 font-medium">Reason</th>
                    </tr>
                  </thead>
                  <tbody className="font-mono">
                    {result.trades.map((t, i) => {
                      const up = (t.pnl_usdt ?? 0) >= 0;
                      return (
                        <tr key={i} className="border-b border-border/40">
                          <td className="py-2 text-xs">{t.entry_time.slice(0, 16).replace("T", " ")}</td>
                          <td className="py-2 text-xs">{t.exit_time ? t.exit_time.slice(0, 16).replace("T", " ") : "—"}</td>
                          <td className="py-2 text-right">{usd(t.entry_price)}</td>
                          <td className="py-2 text-right">{t.exit_price != null ? usd(t.exit_price) : "—"}</td>
                          <td className={`py-2 text-right ${up ? "text-profit" : "text-loss"}`}>
                            {up ? "+" : ""}{usd(t.pnl_usdt ?? 0)}
                          </td>
                          <td className="py-2 text-xs text-muted">{t.exit_reason}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
