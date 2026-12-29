"""Tests for the TR11 forward test on ETH and SOL, on made-up prices only."""

import json
import os
import random
import sys
import urllib.error

import pytest

from app.backtest import coin_rules as cr
from app.backtest import data_loader, forward
from app.backtest import forward_rules as fr

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "scripts"))
import tr11_forward as cmd   # noqa: E402

DAY_MS = 86_400_000
W = fr.WARMUP_DAYS
ETH, SOL = cr.COINS


def walk(n, seed=1, start=100.0, first=0, swing=0.04):
    rng, price, out = random.Random(seed), start, []
    for i in range(first, first + n):
        open_, close = price * (1 + rng.gauss(0, 0.002)), price * (1 + rng.gauss(0, swing))
        t = fr.WARMUP_START_MS + i * DAY_MS
        out.append({"open_time": t, "open": open_, "high": max(open_, close), "low": min(open_, close),
                    "close": close, "volume": 1.0, "close_time": t + DAY_MS - 1})
        price = close
    return out


def pair(n, **kw):
    return {ETH: walk(n, seed=3, **kw), SOL: walk(n, seed=4, **kw)}


# ── Rules are TR5's and TR8's ────────────────────────────────────────────────

def test_plan_values():
    days = {k: r["verdict_day"] for k, r in cr.evaluate(pair(W - 1))["rules"].items()}
    assert days == {"100-day": "2030-12-31", "A": "2028-12-31", "B": "2030-12-31", "C": "2028-12-31"}
    assert cr.MIN_ACTIVITY == {"100-day": 15, "A": 0, "B": 10, "C": 30}
    assert cr.MAX_LUCK == pytest.approx(0.0167, abs=1e-4)


@pytest.mark.parametrize("n", [W, W + 1, W + 370])
def test_everything_equals_tr5s_and_tr8s_own_reports(n):
    candles = walk(n, seed=3)
    ours = cr.evaluate({ETH: candles, SOL: walk(n, seed=4)})["coins"][ETH]
    tr8 = fr.evaluate(candles)
    tr5 = forward.evaluate(candles[(forward.WARMUP_START_MS - fr.WARMUP_START_MS) // DAY_MS:])
    for k in "ABC":
        for field in ("activity", "share_pct", "trade_at_next_open_to_pct"):
            assert ours["rules"][k][field] == tr8["rules"][k][field], (k, field)
    assert ours["rules"]["100-day"]["activity"] == tr5["completed_trades"]
    next_side = ours["rules"]["100-day"]["trade_at_next_open_to_pct"]
    if next_side is not None:
        assert next_side == (100.0 if tr5["last_signal"]["next_open"] == "BTC" else 0.0)
    if n == W:
        assert ours["results"] is None
        return
    names = {**{k: k for k in "ABC"}, "holding": "holding BTC", "100-day": "TR5's 100-day rule",
             "split matching B": "split matching B", "split matching C": "split matching C"}
    for level, theirs in tr8["results"].items():
        for name, their in names.items():
            expected = {k: v for k, v in theirs[their].items() if k != "start_share_pct"}
            assert ours["results"][level][name] == expected
        split = ours["results"][level]["split matching 100-day"]
        assert split["average_share_pct"] == ours["results"][level]["100-day"]["average_share_pct"]


def test_warm_up_shows_no_result():
    report = cr.evaluate(pair(W - 3))
    text = cr.status_text(report, [])
    assert report["forward_days"] == 0 and "no return or drawdown to show" in text
    for c in report["coins"].values():
        assert c["results"] is None and all(not r["trades"] for r in c["rules"].values())


def test_past_trades_do_not_change_when_the_future_does():
    cut = W + 200
    a = pair(cut + 150)
    b = {coin: c[:cut] + walk(150, seed=8, start=c[cut - 1]["close"], first=cut, swing=0.01) for coin, c in a.items()}
    cutoff = fr.day(a[ETH][cut]["open_time"])
    ra, rb = (cr.evaluate(x)["coins"] for x in (a, b))
    for coin in cr.COINS:
        for k in cr.NAMES:
            pa, pb = ([t for t in r[coin]["rules"][k]["trades"] if t["date"] < cutoff] for r in (ra, rb))
            assert pa == pb
        assert ra[coin]["rules"]["C"]["trades"] != rb[coin]["rules"]["C"]["trades"]


def test_small_orders_are_counted_on_a_100_usdt_account():
    # 100 USDT is a hundredth of the pretend account, so the 5 USDT minimum is 500 there.
    trades = [{"btc": 4.99, "price": 100.0}, {"btc": 5.0, "price": 100.0}, {"btc": 0.1, "price": 100.0}]
    assert cr._small_orders(trades) == 2


# ── One verdict for both coins ───────────────────────────────────────────────

@pytest.fixture
def judged(monkeypatch):
    """Verdicts from chosen marks, luck and activity instead of real figures."""
    def judge(rule="C", marks=None, luck=None, active=None, stress=True):
        monkeypatch.setitem(cr.VERDICT_DAYS, rule, 5)
        coins = pair(W + 5)
        which = {id(c[W]): coin for coin, c in coins.items()}
        monkeypatch.setattr(cr, "decisions", lambda c: {
            "coin": which[id(c[W])], "targets": dict.fromkeys(cr.NAMES, [0.0] * 5),
            "activity": {rule: (active or {}).get(which[id(c[W])], cr.MIN_ACTIVITY[rule])}})
        monkeypatch.setattr(cr, "results", lambda c, d, s: (d["coin"], s))
        monkeypatch.setattr(cr, "pass_mark_met", lambda r, k: (
            (marks or {}).get(r[0], True) if r[1] == cr.PRIMARY else stress))
        monkeypatch.setattr(fr, "timing_luck", lambda days, t: (luck or {}).get(which[id(days[0])], 0.016))
        return cr.verdict(coins, rule)["result"]
    return judge


def test_a_pass_needs_both_coins(judged):
    assert judged() == "pass"
    assert judged(marks={SOL: False}) == "fail" and judged(marks={ETH: False}) == "fail"
    assert judged(luck={SOL: 0.017}) == "not enough evidence"
    assert judged(active={ETH: 29}) == "not enough evidence"
    assert judged(stress=False) == "not enough evidence"
    assert judged("100-day", active={SOL: 14}) == "not enough evidence"
    assert judged("A", luck={SOL: 1.0}) == "pass"          # A makes no timing claim


def test_verdict_comes_once_on_its_day_and_does_not_move(monkeypatch):
    monkeypatch.setitem(cr.VERDICT_DAYS, "C", 60)
    monkeypatch.setitem(cr.VERDICT_DAYS, "A", 60)
    coins = pair(W + 90)
    cut = lambda n: {coin: c[:W + n] for coin, c in coins.items()}   # noqa: E731
    assert cr.verdict(cut(59), "C") is None
    late_sol = {ETH: coins[ETH], SOL: coins[SOL][:W + 59]}
    assert cr.verdict(late_sol, "C") is None                         # waits for the slower coin
    assert cr.verdict(cut(60), "C") == cr.verdict(coins, "C")
    assert cr.evaluate(coins)["rules"]["B"]["status"] == "not enough evidence yet"


# ── Command ──────────────────────────────────────────────────────────────────

@pytest.fixture
def market(tmp_path, monkeypatch):
    monkeypatch.setattr(data_loader, "_HISTORICAL_DIR", str(tmp_path / "data"))
    out = tmp_path / "out"

    class Market:
        candles = pair(W + 40)
        asked = []

        def fetch(self, coin, date):
            self.asked.append((coin, date))
            found = [c for c in self.candles[coin] if fr.day(c["open_time"]) == date]
            if not found:
                raise urllib.error.HTTPError(date, 404, "Not Found", {}, None)
            return found

        def update(self, days_finished, files=None):
            now = fr.WARMUP_START_MS + days_finished * DAY_MS + 3_600_000
            cmd.update(str(out), now, self.fetch, files or {})
            return self.files()

        def files(self):
            return {p.name: p.read_bytes() for p in out.iterdir() if p.name != "stopped.json"}

        def saved(self):
            return [len(data_loader.load_from_csv(coin, cmd.CACHE)) for coin in cr.COINS]

        def stop(self, coin, date):
            out.mkdir(exist_ok=True)
            (out / "stopped.json").write_text(json.dumps({coin: date}))

    m = Market()
    m.asked = []
    return m


def test_repeat_run_and_steps_give_identical_files(market):
    market.update(W + 5)
    first = market.update(W + 30)
    market.asked.clear()
    assert market.update(W + 30) == first and market.asked == []
    for coin in cr.COINS:
        os.remove(data_loader.csv_path(coin, cmd.CACHE))
    assert market.update(W + 30) == first
    assert set(first) == {"results.json", "STATUS.md"}


def test_both_coins_are_shown_to_the_last_shared_day(market):
    market.candles[SOL] = market.candles[SOL][:W + 9]
    report = json.loads(market.update(W + 10)["results.json"])
    assert report["data_through"] == "2027-01-09" and report["forward_days"] == 9


@pytest.mark.parametrize("coin", cr.COINS)
def test_a_missing_day_in_one_coin_changes_neither(market, coin):
    before = market.update(W + 10)
    market.candles[coin].pop(W + 15)
    with pytest.raises(SystemExit, match=f"{coin} 2027-01-16"):
        market.update(W + 30)
    assert market.files() == before and market.saved() == [W + 10] * 2


@pytest.mark.parametrize("coin", cr.COINS)
@pytest.mark.parametrize("change", [{"low": 0.0}, {"high": 0.01}, {"volume": 0.0}, {"close": float("nan")},
                                    {"open_time": fr.WARMUP_START_MS}, {"close_time": 0}])
def test_a_bad_candle_in_one_coin_changes_neither(market, coin, change):
    before = market.update(W + 10)
    market.candles[coin][W + 12].update(change)
    real = market.fetch
    market.fetch = lambda c, date: ([market.candles[coin][W + 12]] if (c, date) == (coin, "2027-01-13")
                                    else real(c, date))
    with pytest.raises(SystemExit, match="2027-01-13"):
        market.update(W + 30)
    assert market.files() == before and market.saved() == [W + 10] * 2


def test_a_gap_in_the_saved_candles_stops(market):
    market.update(W + 10)
    saved = data_loader.load_from_csv(SOL, cmd.CACHE)
    data_loader.write_to_csv(SOL, cmd.CACHE, saved[:50] + saved[51:])
    with pytest.raises(SystemExit, match="saved SOLUSDT candles"):
        market.update(W + 10)


def test_a_coin_that_stops_trading_stays_in_the_results(market, monkeypatch):
    monkeypatch.setitem(cr.VERDICT_DAYS, "A", 10)          # A already has its verdict by then
    market.candles[SOL] = market.candles[SOL][:W + 20]
    with pytest.raises(SystemExit, match="SOLUSDT 2027-01-21"):
        market.update(W + 30)                              # first it stops, like any missing day
    market.stop(SOL, "2027-01-20")
    files = market.update(W + 30)
    report, text = json.loads(files["results.json"]), files["STATUS.md"].decode()
    said = "not enough evidence: SOLUSDT stopped trading on 2027-01-20"
    assert [report["rules"][k]["status"] for k in ("100-day", "B", "C")] == [said] * 3
    assert report["rules"]["A"]["status"] in ("pass", "fail", "not enough evidence")
    assert report["data_through"] == "2027-01-20" and set(report["coins"]) == {ETH, SOL}
    assert f"Its last close was {market.candles[SOL][-1]['close']:,.2f} USDT" in text
    assert market.update(W + 38) == files                  # tracking has ended for both


def test_stopped_file_must_name_a_followed_coin(market):
    market.stop("DOGEUSDT", "2027-01-20")
    with pytest.raises(SystemExit, match="doesn't follow"):
        market.update(W + 10)


def test_btc_is_copied_from_tr5s_and_tr8s_files(market, tmp_path):
    figures = lambda r, d: {"return_pct": r, "max_drawdown_pct": d}   # noqa: E731
    tr5, tr8 = tmp_path / "tr5.json", tmp_path / "tr8.json"
    tr5.write_text(json.dumps({"data_through": "2027-01-08", "results": {"slippage 0.02%": {
        "rule": figures(1.5, 2.5), "holding BTC": figures(-3.25, 4.0)}}}))
    tr8.write_text(json.dumps({"data_through": "2026-12-31", "results": None}))
    text = market.update(W + 10, {"TR5": str(tr5), "TR8": str(tr8)})["STATUS.md"].decode()
    assert "| 100-day average (TR5) | 2027-01-08 | +1.50% | 2.50% |" in text
    assert "| Rule C (TR8) | 2026-12-31 | none yet | none yet |" in text
    text = market.update(W + 10, {"TR5": str(tmp_path / "gone.json")})["STATUS.md"].decode()
    assert "TR5: results file not found" in text


def test_results_files_point_at_the_running_tests():
    files = cmd.results_files()
    assert files["TR5"].endswith(os.path.join("docs", "tr5", "results.json"))
    assert cmd.WORKTREES not in files["TR5"]
