"use client";

import { useState } from "react";
import useSWR from "swr";
import { fetcher } from "@/lib/api";
import type { TradeListResponse } from "@/types";
import { Card } from "@/components/ui/Card";

const usd = (n: number) =>
  n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const PAGE_SIZE = 50;

export default function TradesPage() {
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState<"" | "open" | "closed">("");

  const key = `/trades/?page=${page}&page_size=${PAGE_SIZE}${filter ? `&status=${filter}` : ""}`;
  const { data, error } = useSWR<TradeListResponse>(key, fetcher, { refreshInterval: 15000 });

  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white">Trades</h1>
          <p className="mt-1 text-sm text-muted">Full trade log, newest first.</p>
        </div>
        <div className="flex gap-1 rounded-md border border-border bg-bg-card p-1 text-sm">
          {([["", "All"], ["open", "Open"], ["closed", "Closed"]] as const).map(([v, label]) => (
            <button key={v} onClick={() => { setFilter(v); setPage(1); }}
              className={`rounded px-3 py-1 transition-colors ${filter === v ? "bg-accent-muted text-white" : "text-muted hover:text-gray-200"}`}>
              {label}
            </button>
          ))}
        </div>
      </header>

      <Card>
        {error ? (
          <p className="text-sm text-loss">Cannot load trades. Is the backend running on :8000?</p>
        ) : !data ? (
          <p className="text-sm text-muted">Loading…</p>
        ) : data.trades.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted">No trades yet.</p>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs uppercase text-muted">
                    <th className="pb-2 font-medium">ID</th>
                    <th className="pb-2 font-medium">Symbol</th>
                    <th className="pb-2 font-medium">Side</th>
                    <th className="pb-2 text-right font-medium">Entry</th>
                    <th className="pb-2 text-right font-medium">Exit</th>
                    <th className="pb-2 text-right font-medium">Qty</th>
                    <th className="pb-2 text-right font-medium">P&L</th>
                    <th className="pb-2 font-medium">Reason</th>
                    <th className="pb-2 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody className="font-mono">
                  {data.trades.map((t) => {
                    const up = (t.pnl_usdt ?? 0) >= 0;
                    return (
                      <tr key={t.id} className="border-b border-border/40">
                        <td className="py-2.5">{t.id}</td>
                        <td className="py-2.5">{t.symbol}</td>
                        <td className="py-2.5">{t.side}</td>
                        <td className="py-2.5 text-right">{usd(t.entry_price)}</td>
                        <td className="py-2.5 text-right">{t.exit_price != null ? usd(t.exit_price) : "—"}</td>
                        <td className="py-2.5 text-right">{t.quantity.toFixed(6)}</td>
                        <td className={`py-2.5 text-right ${t.pnl_usdt == null ? "text-muted" : up ? "text-profit" : "text-loss"}`}>
                          {t.pnl_usdt == null ? "—" : `${up ? "+" : ""}${usd(t.pnl_usdt)}`}
                        </td>
                        <td className="py-2.5 text-xs text-muted">{t.exit_reason ?? "—"}</td>
                        <td className="py-2.5">
                          <span className={`rounded px-1.5 py-0.5 text-xs ${t.status === "open" ? "bg-accent-muted text-accent" : "bg-bg-hover text-muted"}`}>
                            {t.status}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="mt-4 flex items-center justify-between text-sm text-muted">
              <span>{data.total} total trades</span>
              <div className="flex items-center gap-2">
                <button onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={page <= 1}
                  className="rounded border border-border px-3 py-1 disabled:opacity-30 hover:bg-bg-hover">Prev</button>
                <span>Page {page} / {totalPages}</span>
                <button onClick={() => setPage((p) => Math.min(totalPages, p + 1))} disabled={page >= totalPages}
                  className="rounded border border-border px-3 py-1 disabled:opacity-30 hover:bg-bg-hover">Next</button>
              </div>
            </div>
          </>
        )}
      </Card>
    </div>
  );
}
