# TR7: choices left open for the boss

Nothing here is built. TR1's verdict still stands: the strategy loses money
after costs, so these choices make the bot safer, not profitable.

## A. Should the kill switch also sell?

Today it stops the bot, cancels open orders and says how much BTC is still held.

| Option | Good | Risk |
|---|---|---|
| **A1. Don't sell** (today) | Never sells at a bad moment by surprise | The BTC has no stop-loss until someone sells it or restarts the bot |
| **A2. Always sell at market** | One press ends all exposure | Can lock in a loss in a crash; the sale can fail exactly when Binance is struggling |
| **A3. Ask each time**: "Stop only" or "Stop and sell" | The boss decides with the position on screen | One more choice under stress; needs a small change to the page and API |

## B. Should the stop-loss live on Binance?

The bot checks the 1.5% stop every 15 minutes, against the close of the last
finished candle. That price can itself be up to 15 minutes old, so a fall can go
unseen for up to about 30 minutes. If the bot, the Mac or the internet is down,
there is no stop at all. TR1's average stopped trade lost 2.0%; that figure
includes fees and slippage as well as the late check.

| Option | Good | Risk |
|---|---|---|
| **B1. Keep it** | Matches the backtests | Late stops, and none while the bot is down |
| **B2. Check the live price every minute** | Small change, no resting orders | Still nothing while the bot is down; more stops on brief dips |
| **B3. Stop order on Binance, sells at market** | Works while the bot is down | Fill price isn't guaranteed in a fast fall |
| **B4. Stop order on Binance with a limit price** | Fill price has a floor | In a crash it may not fill at all, leaving the BTC unprotected |

For B3 and B4:

- The stop order locks the BTC. A normal exit must cancel it first, which leaves
  a moment with no stop, and the stop can fill while it is being cancelled.
- The kill switch cancels every open order, so it would remove the stop too. That
  ties this choice to A.
- The bot must notice when the stop filled by itself, also after a restart.
- Check that BTCUSDT accepts the order type before building it. This wasn't checked.

B2 to B4 stop trades at different moments than the strategy that was tested, so
they need a new backtest first. TR1 only has 15-minute candles, and its data is
no longer unseen.

## C. BTC the bot didn't buy

The bot can't tell its own BTC from the boss's in the same account. At start it
warns about BTC it has no record of, and never sells that. But if the boss sells
the bot's BTC by hand while holding other BTC, the bot will later sell the same
amount from what is left. The clean answer is a separate Binance sub-account.
