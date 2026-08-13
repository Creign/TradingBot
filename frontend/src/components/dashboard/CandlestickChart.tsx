"use client";

import { useEffect, useRef, useCallback } from "react";
import useSWR from "swr";
import {
  createChart,
  CandlestickSeries,
  LineSeries,
  IChartApi,
  ISeriesApi,
  CandlestickData,
  LineData,
  Time,
  ColorType,
} from "lightweight-charts";
import { api } from "@/lib/api";
import type { Candle, BollingerSnapshot } from "@/types";

const CANDLE_MS = 15 * 60 * 1000; // 15 minutes in ms

// Floor a timestamp to the start of its 15m candle
function candleStart(ms: number): number {
  return Math.floor(ms / CANDLE_MS) * CANDLE_MS;
}

// Compute Bollinger Bands from candle array (matches backend logic exactly)
function computeBB(
  candles: Candle[],
  period = 20,
  multiplier = 2
): { upper: LineData<Time>[]; middle: LineData<Time>[]; lower: LineData<Time>[] } {
  const upper: LineData<Time>[] = [];
  const middle: LineData<Time>[] = [];
  const lower: LineData<Time>[] = [];

  for (let i = period - 1; i < candles.length; i++) {
    const slice = candles.slice(i - period + 1, i + 1);
    const closes = slice.map((c) => c.close);
    const sma = closes.reduce((a, b) => a + b, 0) / period;
    const variance = closes.reduce((sum, c) => sum + (c - sma) ** 2, 0) / period;
    const sigma = Math.sqrt(variance);
    const t = Math.floor(candles[i].open_time / 1000) as Time;

    upper.push({ time: t, value: sma + multiplier * sigma });
    middle.push({ time: t, value: sma });
    lower.push({ time: t, value: sma - multiplier * sigma });
  }

  return { upper, middle, lower };
}

export default function CandlestickChart() {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const upperRef = useRef<ISeriesApi<"Line"> | null>(null);
  const middleRef = useRef<ISeriesApi<"Line"> | null>(null);
  const lowerRef = useRef<ISeriesApi<"Line"> | null>(null);

  // Track the live candle state so price updates can mutate it
  const liveCandleRef = useRef<CandlestickData<Time> | null>(null);
  const closedCandlesRef = useRef<Candle[]>([]);

  // Closed candles — refresh every 30s to pick up newly closed ones
  const { data: candles } = useSWR<Candle[]>(
    "candles",
    () => api.candles("BTCUSDT", "15m", 100),
    { refreshInterval: 30_000 }
  );

  // Live price — fast poll every 3s for real-time current candle
  const { data: liveTicker } = useSWR(
    "/market/price/BTCUSDT",
    undefined,
    { refreshInterval: 3_000 }
  );

  // BB snapshot — refresh every 30s
  const { data: bb } = useSWR<BollingerSnapshot>(
    "/market/bollinger/BTCUSDT",
    undefined,
    { refreshInterval: 30_000 }
  );

  const initChart = useCallback(() => {
    if (!containerRef.current) return;

    chartRef.current = createChart(containerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: "#11161f" },
        textColor: "#7d8590",
      },
      grid: {
        vertLines: { color: "#1f2733" },
        horzLines: { color: "#1f2733" },
      },
      crosshair: {
        vertLine: { color: "#3b82f6", labelBackgroundColor: "#3b82f6" },
        horzLine: { color: "#3b82f6", labelBackgroundColor: "#3b82f6" },
      },
      timeScale: {
        borderColor: "#1f2733",
        timeVisible: true,
        secondsVisible: false,
      },
      rightPriceScale: { borderColor: "#1f2733" },
      width: containerRef.current.clientWidth,
      height: 400,
    });

    candleSeriesRef.current = chartRef.current.addSeries(CandlestickSeries, {
      upColor: "#16c784",
      downColor: "#ea3943",
      borderUpColor: "#16c784",
      borderDownColor: "#ea3943",
      wickUpColor: "#16c784",
      wickDownColor: "#ea3943",
    });

    upperRef.current = chartRef.current.addSeries(LineSeries, {
      color: "#3b82f6",
      lineWidth: 1,
      lineStyle: 2,
      priceLineVisible: false,
      lastValueVisible: false,
      crosshairMarkerVisible: false,
    });

    middleRef.current = chartRef.current.addSeries(LineSeries, {
      color: "#7d8590",
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
      crosshairMarkerVisible: false,
    });

    lowerRef.current = chartRef.current.addSeries(LineSeries, {
      color: "#3b82f6",
      lineWidth: 1,
      lineStyle: 2,
      priceLineVisible: false,
      lastValueVisible: false,
      crosshairMarkerVisible: false,
    });

    const ro = new ResizeObserver(() => {
      if (containerRef.current && chartRef.current) {
        chartRef.current.applyOptions({ width: containerRef.current.clientWidth });
      }
    });
    ro.observe(containerRef.current);
    return () => ro.disconnect();
  }, []);

  // Init chart once on mount
  useEffect(() => {
    const cleanup = initChart();
    return () => {
      cleanup?.();
      chartRef.current?.remove();
      chartRef.current = null;
    };
  }, [initChart]);

  // Load closed candle history + BB lines whenever candles refresh
  useEffect(() => {
    if (!candles || !candleSeriesRef.current) return;
    closedCandlesRef.current = candles;

    const candleData: CandlestickData<Time>[] = candles.map((c) => ({
      time: Math.floor(c.open_time / 1000) as Time,
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    }));
    candleSeriesRef.current.setData(candleData);

    const { upper, middle, lower } = computeBB(candles);
    upperRef.current?.setData(upper);
    middleRef.current?.setData(middle);
    lowerRef.current?.setData(lower);

    chartRef.current?.timeScale().fitContent();
  }, [candles]);

  // Real-time price → update the live (current open) candle every 3s
  useEffect(() => {
    if (!liveTicker || !candleSeriesRef.current) return;
    const price: number = (liveTicker as { price: number }).price;
    if (!price) return;

    const nowMs = Date.now();
    const openMs = candleStart(nowMs);
    const openTime = Math.floor(openMs / 1000) as Time;

    const prev = liveCandleRef.current;

    // If we've crossed into a new 15m candle, reset it
    const isNewCandle = !prev || (prev.time as number) < Math.floor(openMs / 1000);

    if (isNewCandle) {
      liveCandleRef.current = {
        time: openTime,
        open: price,
        high: price,
        low: price,
        close: price,
      };
    } else {
      liveCandleRef.current = {
        time: openTime,
        open: prev!.open,
        high: Math.max(prev!.high, price),
        low: Math.min(prev!.low, price),
        close: price,
      };
    }

    candleSeriesRef.current.update(liveCandleRef.current);
  }, [liveTicker]);

  const livePrice = (liveTicker as { price?: number } | undefined)?.price;
  const signalColor =
    bb?.signal === "long" ? "#16c784" : bb?.signal === "short" ? "#ea3943" : "#7d8590";
  const signalLabel =
    bb?.signal === "long" ? "LONG SIGNAL" : bb?.signal === "short" ? "SHORT SIGNAL" : "NEUTRAL";

  return (
    <div className="bg-card rounded-lg p-4 border border-[#1f2733]">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <span className="text-sm font-semibold text-white">BTCUSDT · 15m</span>
          <span className="text-xs text-muted">Bollinger Bands (20, 2σ)</span>
          {bb && (
            <span
              className="text-xs font-semibold px-2 py-0.5 rounded"
              style={{ color: signalColor, background: signalColor + "20" }}
            >
              {signalLabel}
            </span>
          )}
          {/* Live price indicator */}
          {livePrice && (
            <span className="text-xs font-mono text-white bg-[#1f2733] px-2 py-0.5 rounded">
              ${livePrice.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              <span className="ml-1 inline-block w-1.5 h-1.5 rounded-full bg-[#16c784] animate-pulse align-middle" />
            </span>
          )}
        </div>
        {bb && (
          <div className="flex items-center gap-3 text-xs text-muted">
            <span>↑ <span className="text-[#3b82f6] font-mono">{bb.upper_band.toLocaleString("en-US", { maximumFractionDigits: 0 })}</span></span>
            <span>— <span className="text-gray-400 font-mono">{bb.middle_band.toLocaleString("en-US", { maximumFractionDigits: 0 })}</span></span>
            <span>↓ <span className="text-[#3b82f6] font-mono">{bb.lower_band.toLocaleString("en-US", { maximumFractionDigits: 0 })}</span></span>
          </div>
        )}
      </div>
      <div ref={containerRef} />
      {!candles && (
        <div className="flex items-center justify-center h-[400px] text-muted text-sm">
          Loading chart…
        </div>
      )}
    </div>
  );
}
