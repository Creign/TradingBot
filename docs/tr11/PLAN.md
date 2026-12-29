# TR11 plan: forward test of the same rules on Ethereum and Solana (committed before the start date)

**Question:** on new prices, does any of the rules already followed on BTC give a clearly smaller drop than holding the coin, at a similar return, after costs, on **both** ETH and SOL? And for the rules that time their exposure, is that better than simply holding less of the coin?

This is a calculation on downloaded prices. It places no orders, on paper or live. **Nothing below changes after the start date.** Any change before then is a new commit that says why.

**What was known when this was written:** the boss picked both coins today, after both had already survived and grown for years. TR10's results were known too: no rule beat holding BTC, and the trend mix (C) came closest to beating its fixed split. No rule or setting was picked or changed because of that: every rule from TR5 and TR8 is followed. No rule has been run on SOL. On ETH they have been run only by TR10, up to 2019-12-31.

## Rules: unchanged, nothing tuned per coin
| Rule | Defined in |
|---|---|
| 100-day average, all in or all out | `docs/tr5/PLAN.md` at `ec6c39f`, section "Rule" |
| A: half coin, half USDT, rebalanced yearly | `docs/tr8/PLAN.md` at `fd388c9` |
| B: less when prices swing (25% yearly volatility) | same |
| C: mix of nine trend lengths | same |

Read "the coin" wherever those plans say BTC. The code is their own functions, unchanged.

ETH and SOL swing more than BTC, so the 25% volatility target will hold less of them. That is the rule working as written, and it isn't adjusted.

## Start, fills and costs: same as TR5 and TR8
- **First forward day: 2027-01-01, 00:00 UTC.** 10,000 USDT of pretend capital for each rule on each coin, so eight separate accounts. At that open each takes the share it calls for after the 2026-12-31 close.
- Decide at a daily close, trade at the next day's open. Long only, no leverage, no stop-loss order, USDT earns 0%.
- 0.1% fee and 0.02% slippage per side (primary). Stress case: 0.05% slippage. SOL and ETH may cost more to trade than BTC. The same assumption is kept so results compare, and it isn't measured.
- Costs come out of the amount being traded, and what is still held is valued as if sold at the last close, both as in TR8's plan.

## Data
Binance public daily 1d spot files for **ETHUSDT** and **SOLUSDT**, UTC, each checked against its published SHA-256, in TR11's own files. No key or sign-in.
- Closes from 2025-01-01 to 2026-12-31 only warm up the rules. No return is worked out or shown for them.
- Only finished UTC days are used. If yesterday's file isn't published yet for one coin, both coins are reported up to the last day they share.
- Any other missing day, or a bad candle, in either coin stops the update and leaves both coins' results unchanged. Nothing is filled in.
- **If Binance stops trading a coin, or renames it, before a verdict day:**
  - Every rule without a verdict yet gets this as its final result: **"not enough evidence: <coin> stopped trading on <date>"**. The date is the coin's last full trading day. Verdicts already given stay.
  - Both coins' figures up to the last day they share stay in the status, and the stopped coin's last closing price is named. A coin that fails is never dropped from the results, and no other coin takes its place.
  - The missing file first stops the update, like any missing day. The stop is recorded by hand in `docs/tr11/stopped.json`, in its own commit that names Binance's notice, and only when Binance has announced it. Tracking of both coins ends there.

## What each rule is compared with
Over the same days, start, capital and costs, for each coin:
1. **Holding the coin**, bought at the first open.
2. **For the 100-day rule, B and C, a fixed split with the same average exposure**, worked out exactly as in TR8's plan.

Shown for each: return after costs, max drawdown, average share and number of trades.

**BTC beside them, for information only.** BTC's figures are copied from TR5's and TR8's own results files and never worked out again here. Each is shown with its own "data through" date. If a file is missing, the status says so. BTC decides nothing in this test.

## Verdict: one per rule, for both coins together, on a fixed day
A rule must meet everything **on ETH and on SOL**. There is no separate verdict per coin, so nobody can pick the coin that happened to work.

| Rule | Verdict uses days up to the close of | Forward days | Minimum activity, on each coin |
|---|---|---|---|
| A | 2028-12-31 | 731 | none |
| C | 2028-12-31 | 731 | 30 completed trades, counted as in TR8 |
| 100-day | 2030-12-31 | 1,461 | 15 completed trades (a buy later sold) |
| B | 2030-12-31 | 1,461 | 10 share changes after the first open |

- A, B and C keep TR8's days and minimums.
- **The 100-day rule differs from TR5 here.** TR5 waits until both 730 days and 30 completed trades are reached, which may take four to five years or more. This test needs one fixed day, and at about 5 to 6 trades a year on BTC, 30 trades would rarely be reached by then. 15 completed trades is the same activity as TR10's minimum of 30 buys and sells. The price of that is weaker evidence.
- Before its day a rule reads **"not enough evidence yet"**, whatever the numbers look like. The verdict is never judged earlier, moved, or judged again.

**Pass mark at 0.02% slippage, on each coin (TR8's mark):**
1. Max drawdown at most **75%** of holding's.
2. End value at least **80%** of holding's.
3. 100-day, B and C only: against the fixed split with the same average exposure, max drawdown **no larger** and end value **no lower**.

Missing any of these on either coin is a **fail**. If the mark is met on both coins, these must also hold on both, or the verdict is **not enough evidence**:
1. Minimum activity is met.
2. The whole pass mark is also met at 0.05% slippage.
3. 100-day, B and C only: **timing beats luck.** TR8's check, sliding the targets in force: at most **1.67%** of shifted calendars match or beat the real one on both end value and drawdown.

## Many rules, three coins
- **ETH, SOL and BTC move closely together, so this is not three independent tests.** In our own data ETH's and BTC's daily returns had a correlation of 0.83 to 0.84 (TR2). SOL's hasn't been measured here, but it is expected to be high. If a rule does well on all three, that is much closer to one good result than to three.
- Six timing results are being followed (three rules on two coins). Asking for a pass on both coins makes that three claims, so the usual 5% luck limit is shared by three: 1.67% each. Needing both coins makes a lucky pass rarer still, but because the coins move together it helps less than it seems.
- TR5 has its own 5% limit and TR8 has 5% in total. Across TR5, TR8 and TR11, the chance that at least one rule passes its luck check without skill is up to about **15%**. A single pass among them should be read with that in mind.
- A makes no timing claim. A pass for A is not evidence of an edge.
- All verdicts are reported together, passes and fails alike. The best scoring rule or coin isn't called the winner.
- Nothing found in TR12 or any other study changes this plan or its verdicts.

## Small orders, for information only
Binance refuses spot orders under **5 USDT** on these pairs (the limit as given when this was written). The rules are followed as if every order fills, as in TR5 and TR8. Beside that, the status counts for each rule and coin how many of its trades would have been under 5 USDT **on an account that started with 100 USDT**, meaning each trade's amount divided by 100.
- 100 USDT is an example of a small account, not advice and not the boss's figure.
- It counts trades only. It doesn't work out what skipping them would do to the return, and it plays no part in any verdict.

## What to expect
- **A strong rise in a coin makes every rule here likely to fail**, because they hold less than 100%. A fall makes the first two marks easy, which is why the fixed split matters.
- Needing both coins and beating luck at 1.67% is a high bar. The most likely results are "fail" and "not enough evidence".
- Two to four years is about one market cycle or less. A pass means "better on this mark, in this period", not "made money", and would not approve paper or live trading.
