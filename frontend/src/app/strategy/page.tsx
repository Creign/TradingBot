"use client";

import { useEffect, useState } from "react";
import useSWR from "swr";
import { api, fetcher } from "@/lib/api";
import type { StrategyConfig, StrategyInfo, SignalPreview } from "@/types";
import { Card } from "@/components/ui/Card";
import { NumberField } from "@/components/forms/NumberField";

const SIGNAL_TONE: Record<string, string> = {
  long: "text-profit",
  short: "text-loss",
  neutral: "text-muted",
};

export default function StrategyPage() {
  // Load current config from the backend.
  const { data, error, mutate } = useSWR<StrategyInfo>("/strategy/", fetcher);

  // Local editable copy of the form.
  const [form, setForm] = useState<StrategyConfig | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  // Preview state (fetched on demand, not polled).
  const [preview, setPreview] = useState<SignalPreview | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  useEffect(() => {
    if (data && !form) setForm(data);
  }, [data, form]);

  function set<K extends keyof StrategyConfig>(key: K, value: StrategyConfig[K]) {
    setForm((f) => (f ? { ...f, [key]: value } : f));
    setSaved(false);
  }

  async function save() {
    if (!form) return;
    setSaving(true);
    setSaved(false);
    try {
      const updated = await api.updateStrategy(form);
      await mutate(updated, false);
      setSaved(true);
    } catch (e) {
      console.error("save failed", e);
    } finally {
      setSaving(false);
    }
  }

  async function runPreview() {
    setPreviewing(true);
    setPreviewError(null);
    try {
      setPreview(await api.previewSignal());
    } catch (e) {
      setPreviewError("Preview failed — is the backend reachable?");
    } finally {
      setPreviewing(false);
    }
  }

  if (error)
    return (
      <div className="mx-auto max-w-3xl">
        <p className="rounded-lg border border-loss/30 bg-loss/10 p-5 text-sm text-loss">
          Cannot load strategy config. Is the backend running on :8000?
        </p>
      </div>
    );

  if (!form)
    return <p className="text-sm text-muted">Loading strategy…</p>;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-white">Strategy</h1>
        <p className="mt-1 text-sm text-muted">
          The 15-minute Bollinger rule is retired: it loses money after costs. Of the settings
          below, only the stop-loss still matters, for a position that is already open.
        </p>
      </header>

      {data && !data.active_strategy && (
        <p className="rounded-md border border-yellow-500/30 bg-yellow-500/10 p-3 text-sm text-yellow-400">
          {data.strategy_message}
        </p>
      )}

      <Card title="Bollinger Band Parameters (retired rule)">
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
          <NumberField
            label="BB Period"
            value={form.bb_period}
            min={5}
            max={200}
            onChange={(v) => set("bb_period", v)}
            hint="SMA lookback window (default 20)"
          />
          <NumberField
            label="Std Dev Multiplier"
            value={form.bb_std_dev}
            step={0.1}
            min={0.5}
            max={4}
            onChange={(v) => set("bb_std_dev", v)}
            hint="Entry threshold in σ (default 2.0)"
          />
          <NumberField
            label="Volume MA Period"
            value={form.volume_ma_period}
            min={5}
            max={200}
            onChange={(v) => set("volume_ma_period", v)}
            hint="Volume filter window (default 30)"
          />
          <NumberField
            label="Stop Loss"
            value={form.stop_loss_pct}
            step={0.001}
            min={0.001}
            max={0.1}
            onChange={(v) => set("stop_loss_pct", v)}
            hint={`As a decimal — ${(form.stop_loss_pct * 100).toFixed(2)}% (default 1.5%)`}
          />
        </div>

        <div className="mt-5 flex items-center gap-3 border-t border-border pt-5 text-sm text-muted">
          <span>Pair: <span className="font-mono text-gray-300">{form.symbol}</span></span>
          <span>·</span>
          <span>Timeframe: <span className="font-mono text-gray-300">{form.timeframe}</span></span>
        </div>

        <div className="mt-5 flex items-center gap-3">
          <button
            onClick={save}
            disabled={saving}
            className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-accent/80 disabled:opacity-40"
          >
            {saving ? "Saving…" : "Save changes"}
          </button>
          {data && (
            <button
              onClick={() => { setForm(data); setSaved(false); }}
              className="rounded-md bg-bg-hover px-4 py-2 text-sm text-gray-300 transition-colors hover:bg-border"
            >
              Reset
            </button>
          )}
          {saved && <span className="text-sm text-profit">✓ Saved</span>}
        </div>
      </Card>

      <Card title="Signal Preview (research only)">
        <p className="mb-4 text-sm text-muted">
          What the retired rule would say about current market data. The bot does not act on it.
        </p>
        <button
          onClick={runPreview}
          disabled={previewing}
          className="rounded-md bg-bg-hover px-4 py-2 text-sm text-gray-200 transition-colors hover:bg-border disabled:opacity-40"
        >
          {previewing ? "Running…" : "Run preview"}
        </button>

        {previewError && (
          <p className="mt-4 text-sm text-loss">{previewError}</p>
        )}

        {preview && (
          <div className="mt-4 space-y-3">
            <div className="flex items-center gap-3">
              <span className="text-sm text-muted">Signal:</span>
              <span className={`font-mono text-lg font-semibold uppercase ${SIGNAL_TONE[preview.direction]}`}>
                {preview.direction}
              </span>
              <span className="text-xs text-muted">
                (confidence {(preview.confidence * 100).toFixed(0)}%)
              </span>
            </div>
            <p className="text-sm text-gray-300">{preview.reason}</p>
            {Object.keys(preview.metadata).length > 0 && (
              <dl className="grid grid-cols-2 gap-x-6 gap-y-1.5 border-t border-border pt-3 text-sm sm:grid-cols-3">
                {Object.entries(preview.metadata).map(([k, v]) => (
                  <div key={k} className="flex justify-between">
                    <dt className="text-muted">{k}</dt>
                    <dd className="font-mono text-gray-300">{String(v)}</dd>
                  </div>
                ))}
              </dl>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}
