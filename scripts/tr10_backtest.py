from __future__ import annotations
"""
TR10: when to trade, tested once on unused prices (see docs/tr10/PLAN.md).

Usage:
    python scripts/tr10_backtest.py check   # download, check quality, write quality.json; runs no rule
    python scripts/tr10_backtest.py run     # the single run, writes results.json; refuses a second time

Public files only: no keys, no orders.
"""
import csv
import datetime
import hashlib
import json
import os
import sys
import time
import urllib.error

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path[:0] = [os.path.join(ROOT, "backend"), os.path.join(ROOT, "scripts")]

from app.backtest import data_loader, timing_study as ts               # noqa: E402
from app.backtest.forward import DAY_MS, day                           # noqa: E402
import fetch_public_klines as klines                                   # noqa: E402

OUT = os.path.join(ROOT, "docs", "tr10")
TAG = "1d_tr10"
BTC, BTC_FIRST, BTC_SCORED, BTC_LAST = "BTCUSD", "2012-01-01", "2013-01-01", "2017-07-31"
ETH, ETH_FIRST, ETH_SCORED, ETH_LAST = "ETHUSDT", "2017-08-17", "2018-08-12", "2019-12-31"
BITSTAMP = "https://www.bitstamp.net/api/v2/ohlc/btcusd/?step=86400&limit=1000&start={start}"
COINMETRICS = ("https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&metrics=PriceUSD"
               f"&frequency=1d&start_time={BTC_FIRST}&end_time={BTC_LAST}&page_size=10000")
BLOCKCHAIN = "https://api.blockchain.info/charts/market-price?timespan=all&sampled=false&format=json"


def ms(date):
    return int(datetime.datetime.strptime(date + "+0000", "%Y-%m-%d%z").timestamp() * 1000)


def parse_bitstamp(blob):
    return [{"open_time": int(r["timestamp"]) * 1000, "close_time": int(r["timestamp"]) * 1000 + DAY_MS - 1,
             **{k: float(r[k]) for k in ("open", "high", "low", "close", "volume")}}
            for r in json.loads(blob)["data"]["ohlc"]]


def fetch_bitstamp(get):
    """Daily candles from BTC_FIRST to BTC_LAST, in pages; nothing is repaired."""
    candles, start, last = [], ms(BTC_FIRST), ms(BTC_LAST)
    while start <= last:
        page = [c for c in parse_bitstamp(get(BITSTAMP.format(start=start // 1000))) if c["open_time"] >= start]
        if not page:
            break
        candles += [c for c in page if c["open_time"] <= last]
        start = max(c["open_time"] for c in page) + DAY_MS
    return candles


def parse_coinmetrics(blob):
    reply = json.loads(blob)
    if reply.get("next_page_token"):
        raise SystemExit("Stopped: Coin Metrics sent only part of the prices.")
    return {r["time"][:10]: float(r["PriceUSD"]) for r in reply["data"] if r.get("PriceUSD")}


def parse_blockchain(blob):
    return {day(v["x"] * 1000): float(v["y"]) for v in json.loads(blob)["values"] if v["y"]}


def fetch_reference(get):
    """The plan's second source, or its named fallback if the first can't be had without a key."""
    try:
        return "Coin Metrics", parse_coinmetrics(get(COINMETRICS))
    except urllib.error.HTTPError as e:
        print(f"Coin Metrics refused ({e}); using Blockchain.com, as the plan says.")
        return "Blockchain.com", parse_blockchain(get(BLOCKCHAIN))


def sha(symbol):
    with open(data_loader.csv_path(symbol, TAG), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def save(name, content):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w") as f:
        json.dump(content, f, indent=1)
    print(json.dumps(content, indent=1))


def check(get, download):
    btc_raw = fetch_bitstamp(get)
    source, reference = fetch_reference(get)
    eth_raw = [c for m in klines.months(ETH_FIRST[:7], ETH_LAST[:7]) for c in download("monthly", ETH, "1d", m)]
    report = {}
    for symbol, raw, first, last, allowed, ref in (
            (BTC, btc_raw, BTC_FIRST, BTC_LAST, ts.MAX_NO_TRADE_DAYS, reference),
            (ETH, eth_raw, ETH_FIRST, ETH_LAST, 0, None)):
        candles = ts.drop_no_trade_days(raw)
        data_loader.write_to_csv(symbol, TAG, candles)
        report[symbol] = {"first": first, "last": last, **ts.quality(candles, ms(first), ms(last), allowed, ref),
                          "sha256": sha(symbol)}
    report[BTC]["second_source"] = source
    path = data_loader.csv_path("BTCUSD_REFERENCE", TAG)
    with open(path, "w", newline="") as f:
        csv.writer(f).writerows([("date", "price"), *sorted(reference.items())])
    save("quality.json", report)


def run():
    if os.path.exists(os.path.join(OUT, "results.json")):
        raise SystemExit("Stopped: the single run is already done.")
    with open(os.path.join(OUT, "quality.json")) as f:
        checked = json.load(f)
    if not checked[BTC]["passed"]:
        raise SystemExit("Stopped: the BTC prices failed the quality check, so there is nothing to run.")
    if any(checked[s]["passed"] and sha(s) != checked[s]["sha256"] for s in (BTC, ETH)):
        raise SystemExit("Stopped: a price file changed after the quality check.")
    btc = data_loader.load_from_csv(BTC, TAG)
    main = ts.study(btc, BTC_SCORED, BTC_LAST)
    early = ts.study(btc, BTC_SCORED, "2014-12-31")
    late = ts.study(btc, "2015-01-01", BTC_LAST)
    eth = ts.study(data_loader.load_from_csv(ETH, TAG), ETH_SCORED, ETH_LAST) if checked[ETH]["passed"] else None
    save("results.json", {"answers": ts.answers(main, eth, early), "BTC": ts.public(main),
                          "ETH": eth and ts.public(eth), "BTC 2013-2014": ts.public(early),
                          "BTC 2015 on": ts.public(late)})


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        check(lambda url: (time.sleep(1), klines.get(url))[1], klines.download)
    elif sys.argv[1:] == ["run"]:
        run()
    else:
        raise SystemExit(__doc__)
