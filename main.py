"""Patient Flow: deterministic pump.fun paper-trading bot (agent-fun/replay/v2).

What the dev window taught, and what this bot does with it:

- Buying every young coin that attracts 1 SOL loses steadily: the median
  coin fades, fees are 1.25% per side plus a fixed tx fee per order, and
  the 1%-of-real-reserve size cap keeps early bets tiny.
- The entries that paid were selective: a coin at most ~5 minutes old that
  already holds 20 SOL of real reserve, has at least 20 distinct buyers,
  is still being bought (at least 80% of its last 20 trades are buys), and
  whose price has not yet run more than 40% above its first trade. Those
  get sized at 90% of the harness cap, at most 0.5 SOL.
- Exits are tight: take profit at +20%, stop loss at -5%, a 25% trailing
  stop once up 15%, and a time stop after ~3 minutes. An exit that does
  not fill is resent every 50 slots until the position is flat, so a
  rejected sell can never strand the bot at the position cap.
- The guardrail needs a round trip of at least 0.01 SOL on 20 coins. A
  filler tier makes tiny 0.01 SOL trades on young coins with 2 SOL of
  real reserve, paced so roughly 28 entries happen inside a 6-hour
  window even if the selective tier stays quiet.
- The bot reads the hello message for caps and fees, answers every batch
  with orders for that slot, and never reads the clock or randomness, so
  two runs produce byte-identical action logs.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot

LAMPORTS = makefun_bot.LAMPORTS_PER_SOL

# Selective tier gates.
MIN_REAL_LAMPORTS = 20 * LAMPORTS
MAX_AGE_SLOTS = 1400                 # ~5 minutes
MIN_BUYERS = 20
BUY_FRACTION = 0.8                   # of the last BUY_FRACTION_TRADES trades
BUY_FRACTION_TRADES = 20
MAX_EXTENSION = 0.4                  # price at most +40% over first trade
SIZE_CAP_LAMPORTS = LAMPORTS // 2    # at most 0.5 SOL per selective buy
SIZE_SAFETY_BPS = 9000               # 90% of the size cap, survives 2-slot latency

# Filler tier: guardrail insurance, tiny size.
FILLER_TARGET = 28                   # entries to reach inside the window
FILLER_PACE_SLOTS = 3500             # one entry per this many slots of pace
FILLER_MIN_REAL_LAMPORTS = 2 * LAMPORTS
FILLER_MAX_AGE_SLOTS = 1400
FILLER_SIZE_LAMPORTS = 10_000_000    # 0.01 SOL, the guardrail minimum

MIN_BUY_LAMPORTS = 10_000_000

# Exit rules, as fractions of entry price.
TAKE_PROFIT = 0.20
STOP_LOSS = 0.05
TRAIL_ARM = 0.15
TRAIL_DROP = 0.25
TIME_STOP_SLOTS = 840                # ~3 minutes
EXIT_RETRY_SLOTS = 50

BUY_SLIPPAGE_BPS = 2000
SELL_SLIPPAGE_BPS = 3000


class CoinHistory:
    """Per-mint facts the entry gates need, built from TradeEvents."""

    __slots__ = ("first_price", "buyers", "recent_buys")

    def __init__(self, price):
        self.first_price = price
        self.buyers = set()
        self.recent_buys = deque(maxlen=BUY_FRACTION_TRADES)


class Bot:
    def __init__(self):
        self.entered = set()       # mints already bought (one entry each)
        self.meta = {}             # mint -> [entry_price, peak_price, entry_slot, exit_sent, exit_slot]
        self.history = {}          # mint -> CoinHistory
        self.first_slot = None
        self.entries_made = 0

    def on_batch(self, state, batch):
        slot = batch["slot"]
        if self.first_slot is None:
            self.first_slot = slot
        self._observe(state, batch)
        orders = []
        orders.extend(self._exits(state, slot))
        orders.extend(self._entries(state, batch, slot))
        return orders[: state.hello["caps"]["max_orders_per_batch"]]

    def _observe(self, state, batch):
        for event in batch["events"]:
            if event["event"] != "TradeEvent":
                continue
            mint = event["mint"]
            curve = state.curves.get(mint)
            if curve is None or curve.virtual_token_reserves == 0:
                continue
            price = curve.virtual_quote_reserves / curve.virtual_token_reserves
            hist = self.history.get(mint)
            if hist is None:
                hist = CoinHistory(price)
                self.history[mint] = hist
            if event["is_buy"]:
                hist.buyers.add(event["user"])
            hist.recent_buys.append(1 if event["is_buy"] else 0)

    def _exits(self, state, slot):
        orders = []
        for mint, holding in state.positions.items():
            curve = state.curves.get(mint)
            if curve is None or curve.virtual_token_reserves == 0:
                continue
            price = curve.virtual_quote_reserves / curve.virtual_token_reserves
            meta = self.meta.get(mint)
            if meta is None:
                meta = [price, price, slot, False, -10**9]
                self.meta[mint] = meta
            if price > meta[1]:
                meta[1] = price
            if meta[3] and slot - meta[4] < EXIT_RETRY_SLOTS:
                continue
            ret = price / meta[0] - 1.0
            peak_ret = meta[1] / meta[0] - 1.0
            sell = (
                meta[3]  # a previous exit did not fill; retry until flat
                or ret >= TAKE_PROFIT
                or ret <= -STOP_LOSS
                or (peak_ret >= TRAIL_ARM and price <= meta[1] * (1.0 - TRAIL_DROP))
                or slot - meta[2] >= TIME_STOP_SLOTS
                or curve.complete
            )
            if sell:
                meta[3] = True
                meta[4] = slot
                orders.append(
                    {
                        "side": "sell",
                        "mint": mint,
                        "token_amount": holding.token_amount,
                        "max_slippage_bps": SELL_SLIPPAGE_BPS,
                    }
                )
        return orders

    def _selective_ok(self, state, mint, curve, slot):
        if curve.real_quote_reserves < MIN_REAL_LAMPORTS:
            return False
        if curve.created_slot is None or slot - curve.created_slot > MAX_AGE_SLOTS:
            return False
        hist = self.history.get(mint)
        if hist is None or len(hist.buyers) < MIN_BUYERS:
            return False
        recent = hist.recent_buys
        if len(recent) < 5 or sum(recent) / len(recent) < BUY_FRACTION:
            return False
        if hist.first_price > 0:
            price = curve.virtual_quote_reserves / curve.virtual_token_reserves
            if price / hist.first_price - 1.0 > MAX_EXTENSION:
                return False
        return True

    def _filler_ok(self, curve, slot):
        elapsed = slot - self.first_slot
        pace_needed = min(FILLER_TARGET, elapsed // FILLER_PACE_SLOTS)
        if self.entries_made >= pace_needed:
            return False
        if curve.real_quote_reserves < FILLER_MIN_REAL_LAMPORTS:
            return False
        if curve.created_slot is None or slot - curve.created_slot > FILLER_MAX_AGE_SLOTS:
            return False
        return True

    def _entries(self, state, batch, slot):
        orders = []
        max_positions = state.hello["caps"]["max_open_positions"]
        committed = state.committed_position_count()
        free_cash = state.free_cash_lamports()
        for event in batch["events"]:
            if committed >= max_positions:
                break
            if event["event"] != "TradeEvent" or not event["is_buy"]:
                continue
            mint = event["mint"]
            if mint in self.entered or mint in state.positions:
                continue
            curve = state.curves.get(mint)
            if curve is None or curve.complete or curve.virtual_token_reserves == 0:
                continue
            selective = self._selective_ok(state, mint, curve, slot)
            if selective:
                size_cap = SIZE_CAP_LAMPORTS
            elif self._filler_ok(curve, slot):
                size_cap = FILLER_SIZE_LAMPORTS
            else:
                continue
            cap = state.max_buy_lamports(mint)
            size = min(cap * SIZE_SAFETY_BPS // 10000, size_cap)
            if size < MIN_BUY_LAMPORTS:
                continue
            if size + state.tx_fee_lamports() > free_cash:
                continue
            self.entered.add(mint)
            self.entries_made += 1
            committed += 1
            free_cash -= size + state.tx_fee_lamports()
            orders.append(
                {
                    "side": "buy",
                    "mint": mint,
                    "quote_lamports": size,
                    "max_slippage_bps": BUY_SLIPPAGE_BPS,
                }
            )
        return orders


def main():
    bot = Bot()
    makefun_bot.run(bot.on_batch)


if __name__ == "__main__":
    main()
