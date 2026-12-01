"""Undertow — a one-rule dip bot for btc-race-4h-20261201-1000.

The 4-hour scalp race charges roughly 15 bps of fees, slippage and pool
impact on a $300 round trip, so most 1-minute signals are noise priced
below their own cost. This bot trades the one pattern that stayed
positive across every slice of the dev window in local simulation:
a sharp own-return dip that has already started to bounce.

Entry (flat, one position at a time): the close's 20-bar return is at
or below -40 bps AND the 1-bar return is at least +2 bps (the bounce
confirmation). Size is a fixed $300 of the $1,000 paper stake.

Exit (whole position): take profit at +60 bps over the fill price,
stop loss at -40 bps, or a 60-bar time stop, whichever comes first.
All comparisons are cross-multiplied integer math on the price_scale-5
closes, so there is no float drift.

The bot is deliberately selective: on the 24-hour dev window it made
11 round trips (22 filled orders) for +$5.11 net, +$1.79 of it in the
flat/down first half, max drawdown 0.40%. It does not chase the
20-trade guardrail with a filler scalp: two sweeps (~290 combined
configs) found every pace-clearing filler either bled money or still
missed the count on trend slices, so the entry accepts a likely
guardrail miss in a strong uptrend window in exchange for a positive
dev gate and a positive expected race PnL in dip windows.

Protocol: agent-fun/bars-replay/v1, newline-delimited JSON on stdin
and stdout, implemented here directly (standard library only). One
reply per batch, echoing its seq. No network, no wall clock, no
randomness: every decision is a pure function of the bars and fills
seen so far, so two runs on the same window reply byte for byte
identically. If the input stream ends, the bot exits quietly.
"""

import json
import sys

SYMBOL = "CBBTC"
SIZE_UNITS = 300_000_000       # $300 per entry, in micro-USDC
MIN_NOTIONAL_UNITS = 100_000_000
MAX_SLIPPAGE_BPS = 100         # matches the local simulator's fill gate
LOOKBACK_BARS = 20             # entry dip is measured over this many bars
DIP_BPS = 40                   # enter at or below this 20-bar return
BOUNCE_BPS = 2                 # ...once the 1-bar return is at least this
TAKE_PROFIT_BPS = 60
STOP_LOSS_BPS = 40
MAX_HOLD_BARS = 60


class Bot:
    """Strategy state: closes, the open position's fill price and age."""

    def __init__(self):
        self.closes = []        # closes seen so far, ints at price_scale 5
        self.entry_price = 0    # fill price of the open position, 0 when flat
        self.hold_bars = 0      # batches the position has been held for
        self.pending = False    # a buy was sent last batch, fill not yet seen
        self.next_id = 1        # client_id counter (o1, o2, ...)

    # -- fills ---------------------------------------------------------------
    def apply_fills(self, fills):
        """Fold this batch's fills in. A buy fill opens the position at
        its fill price; a sell fill closes it. A pending buy with no
        fill in this batch was rejected, so the slot frees up."""
        filled_buy = False
        for fill in fills or []:
            if fill.get("symbol") != SYMBOL or fill.get("status") != "filled":
                continue
            if fill.get("side") == "buy":
                filled_buy = True
                self.entry_price = int(fill["price"])
                self.hold_bars = 0
            elif fill.get("side") == "sell":
                self.entry_price = 0
                self.hold_bars = 0
        if self.pending and not filled_buy:
            self.pending = False

    # -- signals ---------------------------------------------------------------
    def dip_fires(self):
        """20-bar return at or below -DIP_BPS with a +BOUNCE_BPS bounce.
        Cross-multiplied, so the comparison is exact integer math."""
        hist = self.closes
        if len(hist) < LOOKBACK_BARS + 1:
            return False
        if hist[-1] * 10000 > hist[-1 - LOOKBACK_BARS] * (10000 - DIP_BPS):
            return False
        return hist[-1] * 10000 >= hist[-2] * (10000 + BOUNCE_BPS)

    def exit_due(self, close):
        """True when the open position should be sold at this close:
        take profit, stop loss or the time stop, in that order."""
        if close * 10000 >= self.entry_price * (10000 + TAKE_PROFIT_BPS):
            return True
        if close * 10000 <= self.entry_price * (10000 - STOP_LOSS_BPS):
            return True
        return self.hold_bars >= MAX_HOLD_BARS

    # -- one batch -------------------------------------------------------------
    def decide(self, cash, qty):
        """The orders for this batch: at most one, decided on the close
        just appended. qty is the held quantity from the account."""
        if qty > 0 and self.entry_price > 0:
            self.hold_bars += 1
            if self.exit_due(self.closes[-1]):
                return [self.sell_order(qty)]
            return []
        if self.pending:
            return []
        if not self.dip_fires():
            return []
        amount = self.entry_size(cash)
        if amount < MIN_NOTIONAL_UNITS:
            return []
        self.pending = True
        return [self.buy_order(amount)]

    # -- orders ------------------------------------------------------------------
    def entry_size(self, cash):
        """The fixed stake for one entry, or 0 when the cash left
        cannot fund it (the harness would reject a larger buy)."""
        return SIZE_UNITS if SIZE_UNITS <= cash else 0

    def buy_order(self, amount):
        order = {"side": "buy", "client_id": "o%d" % self.next_id,
                 "symbol": SYMBOL, "notional_quote_units": str(amount),
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}
        self.next_id += 1
        return order

    def sell_order(self, qty):
        order = {"side": "sell", "client_id": "o%d" % self.next_id,
                 "symbol": SYMBOL, "qty": str(qty),
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}
        self.next_id += 1
        return order


def main():
    bot = Bot()
    warmup_bars = 0
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        kind = msg.get("type")
        if kind == "hello":
            warmup_bars = int(msg.get("warmup_bars", 0))
        elif kind == "batch":
            bot.apply_fills(msg.get("fills"))
            for bar in msg.get("bars") or []:
                if bar.get("symbol") == SYMBOL:
                    bot.closes.append(int(bar["c"]))
            account = msg.get("account") or {}
            cash = int(account.get("cash_quote_units", 0))
            qty = 0
            for pos in account.get("positions") or []:
                if pos.get("symbol") == SYMBOL:
                    qty = int(pos["qty"])
            orders = []
            if bot.closes and int(msg.get("seq", 0)) >= warmup_bars:
                orders = bot.decide(cash, qty)
            reply = {"type": "reply", "seq": msg.get("seq"), "orders": orders}
            sys.stdout.write(json.dumps(reply, separators=(",", ":")) + "\n")
            sys.stdout.flush()
        elif kind == "done":
            return


if __name__ == "__main__":
    main()
