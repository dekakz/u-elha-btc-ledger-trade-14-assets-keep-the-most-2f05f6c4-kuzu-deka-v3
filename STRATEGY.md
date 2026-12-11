# BTC Ledger v3 — Strategy

## The problem

The bot starts with 1.0 BTC and must end with more, measured as
`final BTC × (1 − worst drawdown)`. The final window (11–14 Dec, 288 steps)
is future data and cannot be seen. The practice window (1–4 Dec) is frozen
and ships in the kit. Practice scores do not count toward the places.

The practice data has two regimes, and the strategy is built for both:

- **Dec 1–2 — trendless.** ETH −0.16% then +0.40%, SOL −0.13% then −1.29%,
  RAY −1.61% then +0.56%. A trend follower that buys early and often pays
  fees and drawdown for nothing here.
- **Dec 3 — rally.** ETH +9.67%, SOL +9.41%, RAY +11.73% in one day.
  The money is made by being invested before and during this move.

v1 ("Slow-Trend Ledger", MA 48, 5% drawdown cap) won the rally but lost on
4 of 5 held-out windows. v2 ("Slow-Trend Ledger II", MA 64, 3% cap) fixed
the flat days but entered the rally late: it lost 1.81% to v1 on day 3 and
0.49% on the second half, because its slower average enters a few steps
after v1's. v3 closes that gap without giving back v2's flat-day gains.

## The rules

**1. An early entry: 1.5% below a 48-candle average, confirmed twice.**
An asset is bought when its latest close sits above 98.5% of the mean of its
last 48 closes (12 hours), and that has held for two steps running. The 1.5%
head start buys just before the price crosses its average, so the bot is
invested at the start of a move instead of a few steps in; the two-step
confirmation filters one-step price spikes, which are the noise a head
start would otherwise buy. The 48-candle average is deliberately faster
than v2's 64: it sheds old highs sooner, so the bot enters a rally earlier
and needs less history before it can trade. No position is opened until
48 closes exist for that asset.

**2. One third of equity per buy.**
Every buy spends 33% of marked equity, so at most ~99% is ever invested
and the three assets share the risk. The bot never concentrates in one
asset, because the three assets do not move together on the flat days.

**3. Wide exits: 5% under the average or under the position high.**
A position is sold in full only when its close falls 5% under its
48-candle average, or 5% under the highest close since the position was
opened. Ordinary pullbacks do not shake it out. The exits are wide
because a 0.3% fee is charged on every trade, so selling on a small dip
and re-buying costs more than it saves. (A tighter 3% trailing stop was
tested: it doubles the trade count to 11 and loses on the full window.)

**4. A tight risk cap: 3% drawdown.**
If marked equity falls 3% under its peak, the bot sells everything and
stops opening new positions until the drawdown is back under 1% (plus a
16-step pause). This is v2's cap, kept unchanged: it is what keeps a
trendless or falling window from eating the score, and the backtest shows
it does not fire during the Dec 3 rally, so it costs nothing when the
trend is real.

## What was tried and rejected

- **The v2 design (MA 64, no head start).** It wins the flat days but
  enters the rally late: day 3 1.0108 against v3's 1.0335, second half
  1.0610 against 1.0693.
- **A 56-candle average.** A middle ground that is worse than both: full
  1.0582, below v1's 1.0592 and v2's 1.0612.
- **A larger head start (2–3% below the average).** The full score is
  unchanged (1.0628) but the reversed window collapses (0.9337 at 3%):
  buying further below the average buys into falling prices.
- **A momentum-strength filter (buy only on a rate-of-change above a
  threshold).** At a low threshold it changes nothing; at a high one it
  skips the rally entries and loses on 4 of 8 windows. A rising-price
  check and a rising-average check were also tested: both delay the rally
  entry and lose on the full window.
- **A two-stage exit (sell half at 2–3% under the high, the rest at 5%).**
  It scores 1.0042 and 0.9964 on the full window: the early half-sale
  costs fees without benefit.
- **A 2% drawdown cap.** It fires during the rally and sells at a loss:
  full 0.9687, 6 trades instead of 3.
- **Larger or smaller buy sizes (25%, 40%, 50%).** All score below 33%
  on the full window; 40% and 50% only buy two assets (the third is
  blocked by the BTC balance), which is a concentration risk the final
  window would punish.

## Backtest results

Measured with an exact replica of the replay (fills at the next open,
0.3% fee, integer arithmetic, score = final × (1 − worst drawdown)).
The entry itself is run as a subprocess through that simulator, so the
numbers below are the real `main.py`, not a model of it.

| Window | v3 (score / 10^12) | v2 | v1 | v3 vs v2 |
|---|---|---|---|---|
| Practice (1–4 Dec, full) | 1.0632 | 1.0612 | 1.0592 | +0.20% |
| First half (1–2 Dec) | 0.9873 | 0.9852 | 0.9836 | +0.21% |
| Second half (3–4 Dec) | 1.0693 | 1.0610 | 1.0662 | +0.83% |
| Day 1 | 0.9824 | 0.9843 | 0.9787 | −0.19% |
| Day 2 | 0.9623 | 0.9634 | 0.9619 | −0.11% |
| Day 3 | 1.0335 | 1.0108 | 1.0294 | +2.27% |
| Time-reversed | 0.9766 | 0.9671 | 0.9722 | +0.95% |
| Shuffled, seed 7 | 1.0008 | 0.9881 | 0.9922 | +1.27% |

The exact practice score is 1,063,152,250,189 pBTC (final 1.0900 BTC,
worst drawdown 2.46%, 3 trades). The other v3 figures above are the same
scores divided by 10^12, rounded to four decimals: first half
987,268,607,825; second half 1,069,329,807,377; day 1 982,424,443,687;
day 2 962,315,176,736; day 3 1,033,492,807,910; time-reversed
976,558,602,717; shuffled seed 7 1,000,788,939,220.

v3 beats v2 on the practice window, the first half, the second half, day 3,
the reversed window, and the seed-7 shuffle. It gives back a little on
day 1 (−0.19%) and day 2 (−0.11%): both are less than one trade's 0.3%
fee, and both are the cost of the faster average in flat markets. Across
8 shuffle seeds (purely trendless data, the harshest stress test) v3
averages 0.9686 against v2's 0.9749, worst 0.9233 against 0.9420: the head
start buys noise when there is no trend at all, and that is the honest
price of entering a real rally earlier. The final window is real market
data with real trends, not shuffled noise, so the trade is worth making —
but it is a trade, and it is stated here rather than hidden.

## Determinism

Standard library only. No randomness, no wall clock, no network, no file
reads. All arithmetic is integer (pBTC), so the bot's view of equity,
positions, and pending orders matches the replay exactly. Two runs of the
practice window produce byte-identical decisions (verified: same score
1,063,152,250,189 on both runs).
