#!/usr/bin/env python3
"""Trend-following BTC ledger bot for make.fun.

Protocol (agent-fun/btc-ledger/v1): newline-delimited JSON, one closed
15-minute candle per line on stdin, exactly one decision line on stdout
per input line, flushed at once. Prices are integer strings in pBTC
per whole unit; volume is always "0".

Strategy, per asset (ETH, SOL, RAY quoted in BTC):
  - Keep the last closes. Compare a fast average (last 4 closes) with a
    slow average (last 16 closes) using exact integer arithmetic.
  - Buy 40% of total holdings when the fast average crosses above the
    slow average and the bot holds none of the asset.
  - Sell 100% when the fast average crosses below the slow average
    while holding, or when the close falls more than 8% below the peak
    close seen since the buy (stop-loss, to cap drawdown: the score is
    final BTC times (1 - worst drawdown)).
  - Otherwise hold. Positions are tracked the same way the replay
    fills them: an order decided on a line fills at that asset's next
    candle open, i.e. when the next line for the asset closes exactly
    one step (15 minutes) later; a later next line means the order was
    rejected and nothing changed.
Standard library only, no network, no fitted parameters beyond the
two window lengths and the stop-loss.
"""

import json
import sys

STEP_MS = 15 * 60_000
FAST_N = 4
SLOW_N = 16
BUY_PCT = 20
SELL_PCT = 100
STOP_LOSS_NUM = 92  # sell when close * 100 < peak * 92
HOLD = {"action": "hold"}

# asset -> {"closes": [int], "held": bool, "pending": (side, t) or None,
#           "prev_fast_gt_slow": bool or None, "peak": int or None}
views = {}


def decide(line):
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return HOLD
    if not isinstance(c, dict):
        return HOLD
    asset, t, open_, close = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
    if not isinstance(asset, str) or type(t) is not int:
        return HOLD
    if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
            and isinstance(close, str) and close.isascii() and close.isdigit()):
        return HOLD
    if len(open_) > 20 or len(close) > 20:
        return HOLD
    view = views.setdefault(asset, {"closes": [], "held": False,
                                    "pending": None, "prev": None,
                                    "peak": None})
    pending = view["pending"]
    if pending is not None and t == pending[1] + STEP_MS:
        view["held"] = pending[0] == "buy"
        if view["held"]:
            view["peak"] = int(close)
    view["pending"] = None
    k = int(close)
    closes = view["closes"]
    closes.append(k)
    if len(closes) > SLOW_N:
        del closes[:-SLOW_N]
    if view["held"]:
        if view["peak"] is None or k > view["peak"]:
            view["peak"] = k
    fast_gt_slow = None
    if len(closes) >= SLOW_N:
        # fast = sum(last 4)/4, slow = sum(last 16)/16
        # fast > slow  <=>  sum4 * 4 > sum16
        fast_gt_slow = sum(closes[-FAST_N:]) * FAST_N > sum(closes)
    prev = view["prev"]
    view["prev"] = fast_gt_slow
    if fast_gt_slow is None:
        return HOLD
    # Stop-loss first: protect the score's drawdown term.
    if view["held"] and view["peak"] is not None and k * 100 < view["peak"] * STOP_LOSS_NUM:
        view["pending"] = ("sell", t)
        view["peak"] = None
        # Do not re-buy this asset until the fast average has fallen back
        # below the slow one: re-entering right after a stop-loss just
        # re-buys the same falling trend.
        view["blocked"] = True
        return {"action": "sell", "pct": SELL_PCT}
    if fast_gt_slow is False:
        view["blocked"] = False
    if prev is not None:
        if fast_gt_slow and not view["held"] and not view.get("blocked"):
            view["pending"] = ("buy", t)
            return {"action": "buy", "pct": BUY_PCT}
        if prev and not fast_gt_slow and view["held"]:
            view["pending"] = ("sell", t)
            view["peak"] = None
            return {"action": "sell", "pct": SELL_PCT}
    return HOLD


def main():
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
