# Ledger Trend Bot v3

[![make.fun](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/dekakz/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-kuzu-deka-v3/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/dekakz/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-kuzu-deka-v3/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

An early-entry trend-following bot for the [BTC Ledger](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
bounty: it starts with 1 BTC of paper money and trades ETH, SOL and RAY
against BTC on 15-minute candles, scored on the BTC it keeps times one
minus its worst drawdown.

v3 closes v2's gap: it buys 1% below its 48-candle average (confirmed for
two steps), so it is invested at the start of a rally instead of a few
steps in, while keeping v2's tight 3% drawdown cap. Practice score
1,063,152,250,189 pBTC against v2's 1,061,225,521,051 and v1's
1,059,153,919,026; day 3 1.0335 against v2's 1.0108, second half 1.0693
against v2's 1.0610.

## How it decides

- **Early trend entry.** An asset is bought when its latest close sits
  above 99% of its 48-candle (12-hour) moving average, confirmed for two
  steps running.
- **One third each.** Every buy spends 33% of the bot's marked equity.
- **Wide exits.** A position is sold only when its close falls 5% under its
  48-candle average, or 5% under the highest close since it was opened.
- **Drawdown cap.** At a 3% equity drawdown the bot sells everything and
  stops opening new positions until the drawdown is back under 1% (plus a
  16-step pause).

See [STRATEGY.md](STRATEGY.md) for the full note and the backtest summary.

## Running it

The bot is `main.py` (Python 3.13, standard library only). It reads one JSON
candle per line on stdin and answers each line with exactly one JSON
decision on stdout:

```sh
python3 main.py
```

```json
{"asset":"ETH","t":1796084100000,"open":"28057093146","high":"28057093146","low":"27900000000","close":"28010000000","volume":"0"}
```

```json
{"action":"buy","pct":33}
```

It is deterministic: no randomness, no clock, no network, no file reads.
