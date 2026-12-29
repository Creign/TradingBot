"""Tests for the TR12 command, on made-up prices only.  The study itself is tested in test_timing_study.py."""

import json
import os
import random
import sys

import pytest

from app.backtest import data_loader
from app.backtest import forward_rules as fr
from app.backtest import timing_study as ts
from app.backtest.forward import DAY_MS, day

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "scripts"))
import tr12_backtest as cmd   # noqa: E402


def walk(first, last, seed, swing=0.05):
    rng, price, out = random.Random(seed), 100.0, []
    for t in range(cmd.ms(first), cmd.ms(last) + 1, DAY_MS):
        open_, close = price * (1 + rng.gauss(0, 0.003)), price * (1 + rng.gauss(0.001, swing))
        out.append({"open_time": t, "open": open_, "high": max(open_, close), "low": min(open_, close),
                    "close": close, "volume": 1.0, "close_time": t + DAY_MS - 1})
        price = close
    return out


@pytest.fixture
def files(tmp_path, monkeypatch):
    """Made-up monthly files; SOL's include its half listing day, as Binance's do."""
    monkeypatch.setattr(data_loader, "_HISTORICAL_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(cmd, "OUT", str(tmp_path / "out"))
    monkeypatch.setattr(fr, "timing_luck", lambda days, targets: 0.5)      # slow, tested with TR8

    class Files:
        candles = {cmd.SOL: walk("2020-08-11", cmd.LAST, 1), cmd.ETH: walk(cmd.FIRST[cmd.ETH], cmd.LAST, 2)}

        def download(self, period, symbol, interval, month):
            assert (period, interval) == ("monthly", "1d")
            return [c for c in self.candles[symbol] if day(c["open_time"]).startswith(month)]

        def read(self, name):
            return json.loads((tmp_path / "out" / name).read_text())
    return Files()


def test_check_then_one_run_over_the_plans_days(files):
    cmd.check(files.download)
    q = files.read("quality.json")
    assert q["SOLUSDT"]["passed"] and q["ETHUSDT"]["passed"]
    assert q["SOLUSDT"]["candles"] == 360 + 1942               # the listing day is left out
    assert not os.path.exists(os.path.join(cmd.OUT, "results.json"))
    cmd.run()
    r = files.read("results.json")
    assert {k: (r[k]["first"], r[k]["last"], r[k]["days"]) for k in
            ("SOL", "ETH", "SOL to 2025-03", "SOL from 2025-04")} == {
        "SOL": ("2021-08-07", "2026-11-30", 1942), "ETH": ("2020-01-01", "2026-11-30", 2526),
        "SOL to 2025-03": ("2021-08-07", "2025-03-31", 1333), "SOL from 2025-04": ("2025-04-01", "2026-11-30", 609)}
    assert abs(r["daily_return_correlation"]) < 0.1             # two unrelated made-up coins
    for k, x in r["small_account_trades"]["SOL"].items():
        assert x["trades"] == r["SOL"]["results"]["primary"][k]["trades"] >= x["under_minimum"]
    with pytest.raises(SystemExit, match="already done"):
        cmd.run()


def test_a_missing_or_empty_day_fails_the_check(files):
    del files.candles[cmd.SOL][500]
    files.candles[cmd.ETH][500]["volume"] = 0.0
    cmd.check(files.download)
    q = files.read("quality.json")
    assert not q["SOLUSDT"]["passed"] and not q["ETHUSDT"]["passed"]
    with pytest.raises(SystemExit, match="failed the quality check"):
        cmd.run()


def test_run_refuses_changed_prices(files):
    cmd.check(files.download)
    data_loader.write_to_csv(cmd.SOL, cmd.TAG, files.candles[cmd.SOL])
    with pytest.raises(SystemExit, match="changed after"):
        cmd.run()


def figures(end, drop, trades=40):
    x = lambda e, d: {"end_value": e, "max_drawdown_pct": d, "trades": trades}   # noqa: E731
    level = {"Holding": x(100.0, 80.0), **{k: x(end, drop) for k in ts.TIMING_RULES},
             **{f"split matching {k}": x(100.0, 60.0) for k in ts.TIMING_RULES}}
    return {"results": {"primary": level, "stress": level}, "_days": [], "_targets": dict.fromkeys(ts.TIMING_RULES)}


def test_the_best_answer_is_weak_evidence(monkeypatch):
    monkeypatch.setattr(fr, "timing_luck", lambda days, targets: 0.0)
    good, bad = figures(100.0, 60.0), figures(99.0, 60.0)
    assert {a["beats holding"]["answer"] for a in cmd.answers(good, good, good).values()} == {cmd.YES}
    out = cmd.answers(good, good, bad)                          # C fails on the days its paper didn't cover
    assert [out[k]["beats split"]["answer"] for k in ts.TIMING_RULES] == [cmd.YES, cmd.YES, "not enough evidence"]
    assert out["C"]["beats split"]["conditions"]["also met from 2025-04-01 alone"] is False
    assert cmd.answers(good, bad, good)["B"]["beats split"]["answer"] == "not enough evidence"
    assert cmd.answers(good, None, good)["B"]["beats split"]["answer"] == "not enough evidence"
    assert cmd.answers(bad, good, good)["B"]["beats split"]["answer"] == "no"


def test_small_orders_and_correlation_by_hand():
    days = [{**c, "open": 100.0, "close": 100.0} for c in walk("2021-01-01", "2021-01-04", 1)]
    # 10,000 at 3% is a 300 USDT order, or 3 USDT on a 100 USDT account; the next one is about 7.
    s = {"_days": days, "_targets": {"B": [0.03, 0.10, 0.10, 0.10]}}
    assert cmd.small_orders(s)["B"] == {"under_minimum": 1, "trades": 2}
    path = [{"open_time": i, "close": p} for i, p in enumerate((100.0, 110.0, 99.0, 104.0))]
    double = [{"open_time": 0, "close": 100.0}]
    for a, b in zip(path, path[1:]):
        double.append({"open_time": b["open_time"], "close": double[-1]["close"] * (2 * b["close"] / a["close"] - 1)})
    assert cmd.correlation(path, double) == 1.0
