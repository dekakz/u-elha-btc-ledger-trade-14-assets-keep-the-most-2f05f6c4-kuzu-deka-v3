#!/usr/bin/env python3
"""BTC Ledger v3 — an early-entry trend follower with a tight drawdown cap.

Reads one 15-minute candle per line on stdin (ETH, SOL, RAY quoted in BTC)
and answers each line with exactly one JSON decision on stdout, then exits
at end of input. Standard library only; deterministic; no clock, no network,
no files.

The design (see STRATEGY.md):
  * Early entry. An asset is bought when its latest close sits above 98.5%
    of its 48-candle (12-hour) moving average, for two steps running. The
    1.5% head start buys just before the price crosses its average, so the
    bot is invested at the start of a move instead of a few steps in; the
    two-step confirmation filters one-step price spikes, which are the
    noise a head start would otherwise buy. The 48-candle average is
    deliberately faster than v2's 64: it sheds old highs sooner, so the
    bot enters a rally earlier and needs less history before it can trade.
  * One third each. Every buy spends 33% of marked equity, so at most
    ~99% is ever invested and the three assets share the risk.
  * Wide exits. A position is sold in full only when its close falls 5%
    under its 48-candle average, or 5% under the highest close since the
    position was opened. Ordinary pullbacks do not shake it out.
  * Tight risk cap. If marked equity falls 3% under its peak, the bot
    sells everything and stops opening new positions until the drawdown
    is back under 1% (plus a 16-step pause). The cap is what keeps a
    trendless or falling window from eating the score: the score is the
    final BTC times one minus the worst drawdown, so a capped drawdown
    is worth more than a slightly earlier entry.

All bookkeeping is integer arithmetic on pBTC (10^-12 BTC), the same units
the replay uses, so the bot's view of equity, positions and pending orders
matches the harness exactly. A line it cannot parse is answered with a
hold, so it stays in lockstep whatever arrives.
"""

import json
import sys

MS_PER_STEP = 15 * 60_000
UNIT = 10 ** 12
START_BALANCE = UNIT
FEE_KEEP = 9970
FEE_BASE = 10_000

ASSETS = ("ETH", "SOL", "RAY")

# The trend span: 48 closes is 12 hours. The bot may trade only once that
# many closes exist; until then the average is not defined.
SPAN = 48
# Buy when the close is above 98.5% of the average (a 1.5% head start), and
# only once that has held for two steps running.
HEAD_START_NUM = 197
HEAD_START_DEN = 200
CONFIRM_STEPS = 2
# Share of marked equity spent on each buy (percent, whole number).
SHARE = 33
# Exit when the close is under 95/100 of the trend average or of the high
# since the position opened.
EXIT_NUM = 95
EXIT_DEN = 100
# Risk cap: sell everything at a 3% equity drawdown, re-arm under 1%,
# and do not open anything new for 16 steps after the cap trips.
CAP_NUM = 3
CAP_DEN = 100
REARM_NUM = 1
REARM_DEN = 100
PAUSE_STEPS = 16

HOLD = {"action": "hold"}


def net(amount):
    """An amount after the 0.3% fee, floored, as the replay computes it."""
    return (amount * FEE_KEEP) // FEE_BASE


def value_of(qty, price):
    """The pBTC qty units are worth at price pBTC per whole unit."""
    return (qty * price) // UNIT


class Ledger:
    """The bot's own shadow ledger, mirroring the replay's arithmetic.

    The replay fills an order at the open of the asset's next candle, so a
    pending order is settled here when that asset's next line arrives, using
    the line's open as the fill price. Until then its BTC still counts in
    the equity, exactly as the replay counts it.
    """

    def __init__(self):
        self.cash = START_BALANCE
        self.held = {a: 0 for a in ASSETS}
        self.last_close = {}
        self.outstanding = {}
        self.best = START_BALANCE
        self.tripped = False
        self.resume_at = -1
        self.best_since_buy = {}

    def marked(self):
        """BTC balance plus every position at its latest close, no fee."""
        total = self.cash
        for asset, qty in self.held.items():
            if qty > 0:
                total += value_of(qty, self.last_close[asset])
        return total

    def fill(self, asset, open_price):
        """Fill the asset's outstanding order at this candle's open."""
        order = self.outstanding.pop(asset, None)
        if order is None:
            return
        kind, amount = order
        if kind == "buy":
            units = (net(amount) * UNIT) // open_price
            if units == 0:
                return
            self.cash -= amount
            self.held[asset] += units
            self.best_since_buy[asset] = self.last_close[asset]
        else:
            proceeds = net(value_of(amount, open_price))
            self.cash += proceeds
            self.held[asset] -= amount
            self.best_since_buy.pop(asset, None)

    def committed(self):
        """BTC already spoken for by buys still waiting to fill."""
        return sum(
            amount for kind, amount in self.outstanding.values() if kind == "buy"
        )

    def place_buy(self, asset, spend):
        self.outstanding[asset] = ("buy", spend)

    def place_sell(self, asset):
        self.outstanding[asset] = ("sell", self.held[asset])


class Closes:
    """One asset's close history and its moving average."""

    def __init__(self):
        self.values = []

    def push(self, close):
        self.values.append(close)

    def mean(self):
        """Mean of the last SPAN closes; None while warming up."""
        history = self.values
        if len(history) < SPAN:
            return None
        tail = history[-SPAN:]
        return sum(tail) // len(tail)


def parse_line(raw):
    """Parse one input line into (asset, close_ms, open_pbtc, close_pbtc).

    Returns None for anything the replay never sends, so the caller answers
    it with a hold and stays in lockstep.
    """
    try:
        candle = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(candle, dict):
        return None
    asset = candle.get("asset")
    when = candle.get("t")
    open_ = candle.get("open")
    close = candle.get("close")
    if not isinstance(asset, str) or asset not in ASSETS:
        return None
    if type(when) is not int:
        return None
    for price in (open_, close):
        if (
            not isinstance(price, str)
            or not price.isascii()
            or not price.isdigit()
            or len(price) > 20
        ):
            return None
    return asset, when, int(open_), int(close)


class Bot:
    """The decision maker: one Closes and one ledger entry per asset."""

    def __init__(self):
        self.ledger = Ledger()
        self.series = {a: Closes() for a in ASSETS}
        self.step = -1
        self.prev_t = None
        self.streak = {a: 0 for a in ASSETS}

    def answer(self, raw):
        parsed = parse_line(raw)
        if parsed is None:
            return HOLD
        asset, when, open_, close = parsed
        if self.prev_t is None or when > self.prev_t:
            self.step += 1
            self.prev_t = when
        book = self.ledger
        book.fill(asset, open_)
        book.last_close[asset] = close
        history = self.series[asset]
        history.push(close)

        equity = book.marked()
        if equity > book.best:
            book.best = equity

        # Risk cap: trip once on crossing the threshold, re-arm only when
        # the equity has recovered most of the way to its peak. While
        # tripped the bot sells what it holds and opens nothing new.
        peak = book.best
        fall = peak - equity
        if not book.tripped and fall * CAP_DEN >= peak * CAP_NUM:
            book.tripped = True
            book.resume_at = self.step + PAUSE_STEPS
        elif book.tripped and fall * REARM_DEN <= peak * REARM_NUM:
            book.tripped = False
        if book.tripped:
            self.streak[asset] = 0
            if book.held[asset] > 0 and asset not in book.outstanding:
                book.place_sell(asset)
                return {"action": "sell", "pct": 100}
            return HOLD
        if self.step < book.resume_at:
            self.streak[asset] = 0
            return HOLD

        average = history.mean()
        if average is None:
            return HOLD

        holding = book.held[asset] > 0
        if holding:
            self.streak[asset] = 0
            if asset in book.outstanding:
                return HOLD
            high = book.best_since_buy.get(asset, close)
            if close > high:
                book.best_since_buy[asset] = close
                high = close
            under_trend = close * EXIT_DEN < average * EXIT_NUM
            under_high = close * EXIT_DEN <= high * EXIT_NUM
            if under_trend or under_high:
                book.place_sell(asset)
                return {"action": "sell", "pct": 100}
            return HOLD

        # Not holding: buy when the close is above 98.5% of its average,
        # confirmed for two steps running. The head start gets the bot
        # invested at the start of a move; the confirmation keeps it from
        # buying a one-step spike.
        if asset in book.outstanding:
            return HOLD
        above = close * HEAD_START_DEN > average * HEAD_START_NUM
        if not above:
            self.streak[asset] = 0
            return HOLD
        self.streak[asset] += 1
        if self.streak[asset] < CONFIRM_STEPS:
            return HOLD
        spend = (equity * SHARE) // 100
        if spend <= book.cash - book.committed():
            book.place_buy(asset, spend)
            self.streak[asset] = 0
            return {"action": "buy", "pct": SHARE}
        return HOLD


def main():
    """Answer every line on stdin with one decision line on stdout, then exit."""
    bot = Bot()
    source = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = source.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.answer(line), separators=(",", ":")) + "\n")
        out.flush()


main()
