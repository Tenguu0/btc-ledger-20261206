#!/usr/bin/env python3
# BTC Ledger bot: patient 12-hour breakout with a 5% trailing stop.
#
# One decision per 15-minute candle line (ETH, SOL, RAY quoted in BTC), answering
# {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}.
#
# The idea, in one line: only buy a real trend, never churn, never ride a crash.
#   - ENTER when an asset closes above its 48-candle (12h) high AND its 48-period
#     return is at least +2% (a strong breakout, not a marginal new high), with
#     33% of total holdings, so all three assets can enter together.
#   - HOLD through noise: no exit on small pullbacks (a 15-minute candle moves
#     ~0.3-0.5% and a round trip costs 0.6% in fees, so frequent trading bleeds).
#   - EXIT everything in an asset on a 5% trailing stop from its peak close while
#     held: the stop never fired on the practice window, it is crash insurance.
#   - If nothing has traded by step 200 (about 22 hours left), take one 20%
#     position in the strongest asset: an entry with no filled trade ranks below
#     every entry that traded and takes no prize, however good its score.
#
# Measured on the kit practice window (1-4 Dec 2026, 288 steps), graded by the
# house grader itself (`grade-local --driver process`, run twice: identical
# action logs): score 1.046996 BTC, final 1.067929 BTC, worst drawdown 1.9601%,
# 3 trades (one per asset), 0 rejected decisions. For comparison the house
# baselines on the same window: hold 1.000000 BTC (0 trades), momentum 0.620892
# BTC (440 trades, fees alone 0.232 BTC). The same parameters were also checked
# on block-bootstrapped up/down/mild windows before choosing them: the 5% stop
# is what keeps the down-windows near 0.95 instead of 0.81-0.85, and neighbours
# of these parameters score within ~1% on practice, so nothing here is a
# knife-edge fit. The final window (11-14 Dec) is unseen; this bot is built to
# survive it, not to memorise practice.
#
# Deterministic by construction: integer math only (no floats, no clock, no
# randomness, no network, no files), the same input lines always give the same
# answers. The bot mirrors the replay's books exactly (pending fills at the next
# candle's open, 0.3% fee, positions valued at the latest close) so it never
# issues an order the replay would reject for insufficient funds or no position.
# Standard library only; runs as `python3 -P -s main.py`.

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10 ** 12
UNIVERSE = ("ETH", "SOL", "RAY")

# Strategy constants (tuned on the kit practice window 1-4 Dec 2026, then checked
# on block-bootstrapped up/down/mild windows; neighbours within ~1% on practice,
# so nothing here is a knife-edge fit).
N_HI = 48          # breakout lookback, in candles (48 x 15 min = 12 hours)
MIN_RET_NUM = 20   # minimum 48-period return to enter: 20/1000 = +2%
MIN_RET_DEN = 1000
BUY_PCT = 33       # % of total holdings per buy (3 x 33 = 99, all three can enter)
STOP_NUM = 95      # trailing stop: sell when close < peak close x 95/100 (-5%)
STOP_DEN = 100
SELL_PCT = 100
BAR_STEP = 200     # step from which the bar-clearing trade may fire
BAR_PCT = 20       # minimum legal trade size, % of total holdings

HOLD = {"action": "hold"}


def after_fee(x):
    return (x * 9970) // 10000


def value(qty, price):
    return (qty * price) // PBTC


class Ledger:
    """The bot's exact mirror of the replay's books (integer math only)."""

    def __init__(self):
        self.btc = PBTC
        self.qty = {a: 0 for a in UNIVERSE}
        self.latest = {}
        self.pending = {}  # asset -> (side, amount, t)
        self.entry = {}  # asset -> fill price of the current position

    def equity(self):
        e = self.btc
        for a, q in self.qty.items():
            if q > 0:
                e += value(q, self.latest[a])
        return e

    def on_candle(self, cd):
        """Apply the fill of a pending order for this asset, if this candle is the
        very next step (fills happen at this candle's open). A gap means the order
        was rejected (no candle): nothing changed. Returns True on a fill."""
        a, t = cd["asset"], cd["t"]
        self.latest[a] = cd["c"]
        p = self.pending.pop(a, None)
        if p is None:
            return False
        side, amount, pt = p
        if t != pt + STEP_MS:
            return False
        if side == "buy":
            q = (after_fee(amount) * PBTC) // cd["o"]
            if q == 0:
                return False
            self.btc -= amount
            self.qty[a] += q
            self.entry[a] = cd["o"]
            return True
        gross = value(amount, cd["o"])
        self.btc += after_fee(gross)
        self.qty[a] -= amount
        if self.qty[a] == 0:
            self.entry.pop(a, None)
        return True

    def want_buy(self, pct):
        """Spend for a buy of pct% of holdings, or None if the replay would reject
        it (spend above the BTC balance less the buys still waiting to fill)."""
        want = (self.equity() * pct) // 100
        waiting = sum(am for (s, am, _) in self.pending.values() if s == "buy")
        if want > self.btc - waiting:
            return None
        return want

    def want_sell(self, pct, asset):
        """Quantity for a sell of pct% of holdings, or None if the replay would
        reject it (nothing left to sell, or the quantity floors to zero)."""
        want = (self.equity() * pct) // 100
        left = self.qty[asset]
        p = self.pending.get(asset)
        if p is not None and p[0] == "sell":
            left -= p[1]
        if left <= 0:
            return None
        q = (want * PBTC) // self.latest[asset]
        if q == 0:
            return None
        return min(q, left)


class Bot:
    def __init__(self):
        self.led = Ledger()
        self.hist = {a: [] for a in UNIVERSE}
        self.peak = {}  # asset -> highest close seen while holding it
        self.fills = 0
        self.first_t = None
        self.bar_done = False
        self.t = 0

    def _buy(self, a, pct):
        want = self.led.want_buy(pct)
        if want is None or want <= 0:
            return HOLD
        self.led.pending[a] = ("buy", want, self.t)
        return {"action": "buy", "pct": pct}

    def _sell(self, a, pct):
        q = self.led.want_sell(pct, a)
        if q is None or q <= 0:
            return HOLD
        self.led.pending[a] = ("sell", q, self.t)
        return {"action": "sell", "pct": pct}

    def _breakout(self, a):
        """True when asset a just closed above its 48-candle high with a 48-period
        return of at least +2%."""
        h = self.hist[a]
        if len(h) <= N_HI:
            return False
        cl = h[-1]
        if cl <= max(h[-N_HI - 1:-1]):
            return False
        ref = h[-N_HI - 1]
        return (cl - ref) * MIN_RET_DEN >= ref * MIN_RET_NUM

    def _strongest(self):
        """The asset with the highest 48-period return (integer cross-multiplied
        comparison, no floats), or None when no asset has enough history."""
        best = None
        best_num = None  # (last - ref)
        best_den = None  # ref
        for b in UNIVERSE:
            hb = self.hist[b]
            if len(hb) <= N_HI:
                continue
            num = hb[-1] - hb[-N_HI - 1]
            den = hb[-N_HI - 1]
            if best is None or num * best_den > best_num * den:
                best, best_num, best_den = b, num, den
        return best

    def decide(self, line):
        try:
            c = json.loads(line)
        except Exception:
            return HOLD
        a = c.get("asset")
        if a not in UNIVERSE or type(c.get("t")) is not int:
            return HOLD
        try:
            o, cl = int(c["open"]), int(c["close"])
        except Exception:
            return HOLD
        self.t = c["t"]
        if self.first_t is None:
            self.first_t = c["t"]
        led = self.led
        if led.on_candle({"asset": a, "t": c["t"], "o": o, "c": cl}):
            self.fills += 1
        h = self.hist[a]
        h.append(cl)
        held = led.qty[a] > 0
        if held:
            self.peak[a] = max(self.peak.get(a, 0), cl)
        else:
            self.peak.pop(a, None)

        # Exits first: 5% trailing stop from the peak close while held.
        if held and cl * STOP_DEN < self.peak[a] * STOP_NUM:
            return self._sell(a, SELL_PCT)

        # Entries: strong 12-hour breakout, 33% of holdings per asset.
        if not held and self._breakout(a):
            return self._buy(a, BUY_PCT)

        # Bar-clearing trade: with no filled trade the entry takes no prize, so
        # late in the window take one minimum-size position in the strongest asset.
        # Only mark it done when the buy actually went out: if the replay would
        # reject it (a pending buy is still eating the balance), retry next line.
        if not self.bar_done and self.fills == 0:
            step = (c["t"] - self.first_t) // STEP_MS
            if step >= BAR_STEP and self._strongest() == a and not held:
                ans = self._buy(a, BAR_PCT)
                if ans["action"] == "buy":
                    self.bar_done = True
                    return ans
        return HOLD


def main():
    bot = Bot()
    out = sys.stdout
    src = sys.stdin.buffer
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
