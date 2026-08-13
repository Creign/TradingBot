"use client";

import useSWR from "swr";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell,
} from "recharts";
import { fetcher } from "@/lib/api";
import type { PerformanceSummary } from "@/types";
import { Card } from "@/components/ui/Card";

export function DailyPnLChart() {
  const { data, error } = useSWR<PerformanceSummary>("/performance/", fetcher, {
    refreshInterval: 30000,
  });

  const rows = data?.daily_pnl ?? [];

  return (
    <Card title="Daily P&L">
      {error ? (
        <p className="text-sm text-muted">Unavailable (backend/DB down).</p>
      ) : rows.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted">
          No closed trades yet. The chart populates as the bot trades.
        </p>
      ) : (
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} margin={{ top: 8, right: 8, left: 8, bottom: 8 }}>
              <XAxis
                dataKey="date"
                tick={{ fill: "#7d8590", fontSize: 11 }}
                tickFormatter={(d: string) => d.slice(5)}
                axisLine={{ stroke: "#1f2733" }}
                tickLine={false}
              />
              <YAxis
                tick={{ fill: "#7d8590", fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                contentStyle={{
                  background: "#11161f",
                  border: "1px solid #1f2733",
                  borderRadius: 8,
                  fontSize: 12,
                }}
                labelStyle={{ color: "#7d8590" }}
                formatter={(v: number) => [`${v.toFixed(2)} USDT`, "P&L"]}
              />
              <Bar dataKey="pnl_usdt" radius={[3, 3, 0, 0]}>
                {rows.map((r, i) => (
                  <Cell key={i} fill={r.pnl_usdt >= 0 ? "#16c784" : "#ea3943"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}
