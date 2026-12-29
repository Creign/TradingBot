"use client";

import { useState } from "react";
import useSWR, { mutate } from "swr";
import { api, fetcher } from "@/lib/api";
import type { BotStatus } from "@/types";
import { StateBadge } from "@/components/ui/Badge";

export default function KillSwitchPage() {
  const { data } = useSWR<BotStatus>("/bot/status", fetcher, {
    refreshInterval: 5000,
  });
  const [confirming, setConfirming] = useState(false);
  const [killing, setKilling] = useState(false);
  const [result, setResult] = useState<string | null>(null);

  async function kill() {
    setKilling(true);
    setResult(null);
    try {
      const status = await api.killBot();
      await mutate("/bot/status");
      setResult(
        status.last_error
          ? `Bot stopped. ${status.last_error}`
          : "Bot stopped. All open orders cancelled.",
      );
    } catch (e) {
      setResult("Kill request failed — check the backend and your exchange manually.");
    } finally {
      setKilling(false);
      setConfirming(false);
    }
  }

  const state = data?.state ?? "stopped";

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-white">Kill Switch</h1>
        <p className="mt-1 text-sm text-muted">
          Emergency stop. Halts the bot immediately and cancels every open order on Binance.
          It does not sell BTC the bot already holds.
        </p>
      </header>

      <div className="rounded-lg border border-border bg-bg-card p-5">
        <div className="flex items-center justify-between">
          <span className="text-sm text-muted">Current state</span>
          <StateBadge state={state} />
        </div>
        {data?.open_position && (
          <p className="mt-3 text-sm text-yellow-400">
            ⚠ Open position: {data.open_position.side} {data.open_position.quantity} {data.open_position.symbol}
            {" "}@ {data.open_position.entry_price}
          </p>
        )}
      </div>

      <div className="rounded-lg border border-loss/40 bg-loss/5 p-8 text-center">
        <p className="mb-1 text-lg font-semibold text-white">Stop everything now</p>
        <p className="mb-6 text-sm text-muted">
          Use this if something looks wrong. It bypasses the normal stop flow to
          ensure orders are cancelled even if the bot is stuck.
        </p>

        {!confirming ? (
          <button
            onClick={() => setConfirming(true)}
            disabled={state === "stopped"}
            className="mx-auto flex h-32 w-32 items-center justify-center rounded-full bg-loss text-lg font-bold text-white shadow-lg transition-transform hover:scale-105 disabled:cursor-not-allowed disabled:opacity-30"
          >
            KILL
          </button>
        ) : (
          <div className="space-y-4">
            <p className="text-sm font-medium text-loss">
              Are you sure? This cancels all open orders. It does not sell held BTC.
            </p>
            <div className="flex justify-center gap-3">
              <button
                onClick={kill}
                disabled={killing}
                className="rounded-md bg-loss px-6 py-2.5 text-sm font-bold text-white transition-colors hover:bg-loss/80 disabled:opacity-40"
              >
                {killing ? "Stopping…" : "Yes, kill the bot"}
              </button>
              <button
                onClick={() => setConfirming(false)}
                disabled={killing}
                className="rounded-md bg-bg-hover px-6 py-2.5 text-sm text-gray-300 transition-colors hover:bg-border"
              >
                Cancel
              </button>
            </div>
          </div>
        )}

        {state === "stopped" && !result && (
          <p className="mt-4 text-xs text-muted">Bot is already stopped.</p>
        )}
        {result && (
          <p className="mt-6 text-sm text-gray-200">{result}</p>
        )}
      </div>
    </div>
  );
}
