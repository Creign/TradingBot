"use client";

import { useState } from "react";
import useSWR, { mutate } from "swr";
import { api, fetcher } from "@/lib/api";
import type { BotStatus } from "@/types";
import { StateBadge } from "@/components/ui/Badge";

function fmtUptime(seconds?: number | null): string {
  if (!seconds || seconds <= 0) return "—";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

export function BotControl() {
  const { data, error, isLoading } = useSWR<BotStatus>("/bot/status", fetcher, {
    refreshInterval: 5000, // poll every 5s for live status
  });
  const [busy, setBusy] = useState(false);

  async function command(cmd: "start" | "stop" | "pause" | "resume") {
    setBusy(true);
    try {
      await api.sendBotCommand(cmd);
      await mutate("/bot/status"); // refresh immediately
    } catch (e) {
      console.error("bot command failed", e);
    } finally {
      setBusy(false);
    }
  }

  if (error)
    return (
      <div className="rounded-lg border border-loss/30 bg-loss/10 p-5 text-sm text-loss">
        Cannot reach backend. Is it running on :8000?
      </div>
    );

  const state = data?.state ?? "stopped";
  const running = state === "running";
  const paused = state === "paused";

  const btn =
    "rounded-md px-3 py-1.5 text-sm font-medium transition-colors disabled:opacity-40";

  return (
    <div className="rounded-lg border border-border bg-bg-card p-5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="text-sm font-medium uppercase tracking-wide text-muted">
            Bot Status
          </span>
          {isLoading ? (
            <span className="text-sm text-muted">…</span>
          ) : (
            <StateBadge state={state} />
          )}
        </div>
        <div className="flex gap-2">
          {!running && (
            <button
              onClick={() => command(state === "paused" ? "resume" : "start")}
              disabled={busy}
              className={`${btn} bg-profit/20 text-profit hover:bg-profit/30`}
            >
              {paused ? "Resume" : "Start"}
            </button>
          )}
          {running && (
            <button
              onClick={() => command("pause")}
              disabled={busy}
              className={`${btn} bg-yellow-500/20 text-yellow-400 hover:bg-yellow-500/30`}
            >
              Pause
            </button>
          )}
          {state !== "stopped" && (
            <button
              onClick={() => command("stop")}
              disabled={busy}
              className={`${btn} bg-bg-hover text-gray-300 hover:bg-border`}
            >
              Stop
            </button>
          )}
        </div>
      </div>

      <div className="mt-4 grid grid-cols-3 gap-4 text-sm">
        <div>
          <p className="text-muted">Uptime</p>
          <p className="mt-0.5 font-mono">{fmtUptime(data?.uptime_seconds)}</p>
        </div>
        <div>
          <p className="text-muted">Cycles run</p>
          <p className="mt-0.5 font-mono">{data?.current_cycle ?? 0}</p>
        </div>
        <div>
          <p className="text-muted">Circuit breaker</p>
          <p
            className={`mt-0.5 font-mono ${
              data?.circuit_breaker_active ? "text-loss" : "text-profit"
            }`}
          >
            {data?.circuit_breaker_active ? "TRIPPED" : "OK"}
          </p>
        </div>
      </div>

      {data && !data.active_strategy && (
        <p className="mt-4 rounded-md border border-yellow-500/30 bg-yellow-500/10 p-3 text-sm text-yellow-400">
          {data.strategy_message}
        </p>
      )}

      {data?.last_error && (
        <p className="mt-3 truncate text-xs text-loss" title={data.last_error}>
          Last error: {data.last_error}
        </p>
      )}
    </div>
  );
}
