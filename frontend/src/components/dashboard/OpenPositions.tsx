"use client";

import useSWR from "swr";
import { fetcher } from "@/lib/api";
import type { OpenPositionRecord } from "@/types";
import { Card } from "@/components/ui/Card";

const usd = (n: number) =>
  n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function OpenPositions() {
  // Positions need the DB; poll a little slower than status.
  const { data, error } = useSWR<OpenPositionRecord[]>("/trades/open", fetcher, {
    refreshInterval: 10000,
  });

  return (
    <Card title="Open Positions">
      {error ? (
        <p className="text-sm text-muted">Unavailable (backend/DB down).</p>
      ) : !data ? (
        <p className="text-sm text-muted">Loading…</p>
      ) : data.length === 0 ? (
        <p className="text-sm text-muted">No open positions.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs uppercase text-muted">
                <th className="pb-2 font-medium">Symbol</th>
                <th className="pb-2 font-medium">Side</th>
                <th className="pb-2 text-right font-medium">Entry</th>
                <th className="pb-2 text-right font-medium">Current</th>
                <th className="pb-2 text-right font-medium">Qty</th>
                <th className="pb-2 text-right font-medium">Unrealised P&L</th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {data.map((p, i) => {
                const up = p.unrealised_pnl_usdt >= 0;
                return (
                  <tr key={i} className="border-b border-border/50">
                    <td className="py-2.5">{p.symbol}</td>
                    <td className="py-2.5">{p.side}</td>
                    <td className="py-2.5 text-right">{usd(p.entry_price)}</td>
                    <td className="py-2.5 text-right">{usd(p.current_price)}</td>
                    <td className="py-2.5 text-right">{p.quantity.toFixed(6)}</td>
                    <td
                      className={`py-2.5 text-right ${up ? "text-profit" : "text-loss"}`}
                    >
                      {up ? "+" : ""}
                      {usd(p.unrealised_pnl_usdt)} ({(p.unrealised_pnl_pct * 100).toFixed(2)}%)
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
