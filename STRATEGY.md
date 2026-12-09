# BTC Ledger — Strategy

## What the bot does

Trend-following bot for the BTC Ledger bounty. It reads one closed
15-minute candle per line on stdin (newline-delimited JSON, prices as
integer strings in pBTC per whole unit) and writes exactly one
decision per line on stdout, flushed immediately. It trades ETH, SOL
and RAY, each quoted in BTC, starting from 1.0 BTC of paper money.
Every trade pays a 0.3% fee. An order decided on one line fills at
that asset's next candle open; if the next line for the asset is not
exactly one step (15 minutes) later, the order was rejected and
nothing changes.

## The rule

Per asset, keep the last closes and compare two moving averages,
computed with exact integer arithmetic:

- **Fast average:** mean of the last 4 closes.
- **Slow average:** mean of the last 16 closes.

- **Buy:** when the fast average is above the slow average and the
  bot holds none of the asset, buy **20% of total holdings**.
  (Only one open position per asset at a time.)
- **Sell:** when the fast average falls back below the slow average
  while holding, sell **100%** of the position.
- **Stop-loss:** while holding, track the highest close since the
  buy. If the close falls more than **8% below that peak**, sell
  100% immediately — this caps the drawdown, because the score is
  final BTC × (1 − worst drawdown).
- **Re-buy block:** after a stop-loss, do not buy the asset again
  until the fast average has fallen back below the slow average.
  Re-entering straight after a stop-loss just re-buys the same
  falling trend.
- Otherwise **hold**.

No position is held through a trend reversal, and no trade is made
while the averages have not yet formed (fewer than 16 closes seen).

## Why this shape

The score rewards ending with more BTC *and* keeping the worst
drawdown shallow, so the strategy is deliberately small and slow:
20% entries limit how much any one trend can hurt, the 8%
stop-loss bounds the loss on a failed entry, and the 4/16
crossover only trades sustained moves instead of every wiggle.
There are no fitted parameters beyond the two window lengths and
the stop-loss level, and the bot uses only the Python standard
library — no network, no external data, no look-ahead.

## Backtest (development window only)

Replayed with the kit's own rules (fills at next open, 0.3% fee,
equity/drawdown scoring) on the kit's development dataset
(288 steps, 4–7 December 2026):

| | Final BTC | Worst drawdown | Score | Trades |
|---|---:|---:|---:|---:|
| This bot | 0.996143 | 4.63% | 0.950 | 73 |
| House momentum baseline | 0.788 | 21.2% | 0.621 | 440 |

The bot beat the baseline clearly on that window, mainly by
trading far less and cutting losses early. The final window
(11–14 December) is different, unseen data — a trend-following
bot can lose in a choppy market, and nothing here promises a
profit.
