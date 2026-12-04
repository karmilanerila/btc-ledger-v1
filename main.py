#!/usr/bin/env python3
"""BTC Ledger trend rider: trade ETH, SOL and RAY against BTC on 15-minute
candles quoted in pBTC, one decision line per candle line.

Design (from the practice window, 1 Dec 00:15Z - 4 Dec 00:00Z, 288 steps):
- The three assets move together (log-return correlations 0.49-0.78) and the
  15-minute returns are slightly mean-reverting at lag 1-2, so one-candle
  direction following churns: the house momentum baseline pays 0.23 BTC in
  fees over the window and scores 0.62. Multi-bar momentum does predict:
  a 4-bar return above +1% is followed by a +1.6% mean 16-bar return
  (77% hit rate), while a negative 16-bar return is followed by a bounce,
  so exits must never fire on a dip.
- Entry is therefore slow and selective, the exit is only a wide trailing
  stop: buy the risk-adjusted leader (16-bar log return divided by its
  16-bar realized volatility) with everything once, when the 4-bar and
  16-bar momentum are both above +1%, the leader's 12-hour return is
  positive, the market's 12-hour return averages above +0.5%, and at
  least two of the three assets have a positive 12-hour return. That
  combination fires once on the practice window, at the start of the
  sustained leg, and stays in cash through the flat first two days.
- Exit is a 4% trailing stop below the peak close since entry, or a
  12-hour return below -1% (the trend is truly dead). No exit on a short
  pullback: selling a dip locks the loss and misses the bounce. After a
  sell the asset rests 8 bars before it may be bought again. No buys in
  the last 8 steps: an order there fills too late to earn its fee back.
- Fee-aware: a round trip costs 60 bps, so a trade must ride a move
  several times that. One concentrated position, no rotation (rotation
  across 0.5-0.8-correlated assets is pure churn), no staging (a half
  position left in cash during a rally is a leak).

The bot keeps its own shadow ledger in exact integer pBTC: pending buys
and sells fill at the next candle's open with the 0.3% fee, exactly as
the replay does, so the percent it asks for is computed on the same
total holdings the replay sees. A buy is only asked for what the shadow
BTC balance can still afford after buys already waiting to fill, so it
is never rejected for insufficient funds.

Deterministic: standard library only, no randomness, no clock, no
network, no floats in any money math (prices and balances are integers;
momentum uses math.log on integer ratios, same input gives same output).
Reads lines until stdin closes, then exits.
"""

import json
import math
import sys

# --- tuned constants (walk-forward + Monte Carlo + worst-case, see STRATEGY.md)
LOOKBACK = 16        # bars for the trend momentum (4 hours)
LOOKBACK_SHORT = 4   # bars for the confirmation momentum (1 hour)
LOOKBACK_LONG = 48   # bars for the regime filter (12 hours)
ENTRY_SHORT = 0.010  # 4-bar log return must clear +1.0%
ENTRY_LONG = 0.010   # 16-bar log return must clear +1.0%
MARKET_SHORT = 0.005  # average 16-bar return across assets must clear +0.5%
MARKET_LONG = 0.005   # average 12-hour return must clear +0.5%
BREADTH_MIN = 2       # at least this many assets with a positive 12-hour return
STOP = 0.04           # trailing stop: 4% below the peak close since entry
DEAD = -0.01          # 12-hour return below -1%: the trend is dead, exit
COOLDOWN = 8          # bars to rest an asset after selling it
END_BUY = 280         # no buys after this step (288 steps in the window)
MIN_PCT = 20          # protocol minimum trade size, percent of holdings
STEP_MS = 15 * 60_000

ASSETS = ("ETH", "SOL", "RAY")
START_PBTC = 10 ** 12
HOLD = '{"action":"hold"}'

closes = {a: [] for a in ASSETS}
latest = {}
btc = START_PBTC
qty = {a: 0 for a in ASSETS}
pending = []  # [asset, side, amount, step decided]
step = -1
last_t = None
peak = {a: 0 for a in ASSETS}
cool_until = {a: -1 for a in ASSETS}
leader = None


def apply_fill(asset, open_px):
    """Apply this asset's pending orders at this candle's open, as the
    replay does: a buy spends its reserved amount (fee 0.3%), a sell banks
    its quantity at the open (fee 0.3%)."""
    global btc
    for order in list(pending):
        if order[0] != asset:
            continue
        pending.remove(order)
        if order[1] == "buy":
            bought = (order[2] * 9970 // 10000) * 10 ** 12 // open_px
            if bought > 0:
                btc -= order[2]
                qty[asset] += bought
        else:
            gross = order[2] * open_px // 10 ** 12
            btc += gross * 9970 // 10000
            qty[asset] -= order[2]


def equity():
    """Total holdings: BTC balance plus positions at their latest close."""
    total = btc
    for asset in ASSETS:
        if qty[asset] > 0:
            total += qty[asset] * latest[asset] // 10 ** 12
    return total


def log_return(asset, bars):
    """Log return over the last `bars` closes, or None when too short."""
    history = closes[asset]
    if len(history) <= bars:
        return None
    return math.log(history[-1] / history[-1 - bars])


def realized_vol(asset, bars=LOOKBACK):
    """Realized volatility (std of 1-bar log returns) over `bars` bars."""
    history = closes[asset]
    if len(history) <= bars:
        return None
    rets = [math.log(history[i] / history[i - 1])
            for i in range(len(history) - bars, len(history))]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / len(rets)
    return math.sqrt(var) or 1e-9


def decide_buy_pct():
    """Percent of holdings the shadow BTC balance can still afford, after
    buys already waiting to fill. Below the protocol minimum: no buy."""
    reserved = sum(o[2] for o in pending if o[1] == "buy")
    afford = btc - reserved
    if afford <= 0:
        return 0
    return min(100, afford * 100 // max(1, equity()))


def answer(action, pct=None):
    if pct is None:
        return HOLD
    return json.dumps({"action": action, "pct": pct}, separators=(",", ":"))


def main():
    global step, last_t, btc, leader
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
            asset = data["asset"]
            t = int(data["t"])
            open_px = int(data["open"])
            close_px = int(data["close"])
        except Exception:
            sys.stdout.write(HOLD + "\n")
            sys.stdout.flush()
            continue
        if asset not in closes:
            sys.stdout.write(HOLD + "\n")
            sys.stdout.flush()
            continue
        if last_t is not None and t < last_t:
            # A line from the past (never sent by the replay): answer hold
            # without appending it, so it cannot corrupt the momentum.
            sys.stdout.write(HOLD + "\n")
            sys.stdout.flush()
            continue
        if last_t is None or t != last_t:
            # A new step: freeze the risk-adjusted leader for the whole
            # step from the closes as of the previous step, so at most one
            # asset is bought per step.
            step += 1
            last_t = t
            pending[:] = [o for o in pending if o[3] >= step - 1]
            mom = {a: log_return(a, LOOKBACK) for a in ASSETS}
            if all(v is not None for v in mom.values()):
                leader = max(ASSETS,
                             key=lambda a: mom[a] / realized_vol(a))
            else:
                leader = None
        apply_fill(asset, open_px)
        closes[asset].append(close_px)
        latest[asset] = close_px
        if len(closes[asset]) > 96:
            closes[asset] = closes[asset][-96:]
        out = HOLD
        held = qty[asset] > 0
        if held and close_px > peak[asset]:
            peak[asset] = close_px
        mom_long = log_return(asset, LOOKBACK)
        mom_short = log_return(asset, LOOKBACK_SHORT)
        mom_12h = log_return(asset, LOOKBACK_LONG)
        if mom_long is None or mom_short is None or mom_12h is None:
            sys.stdout.write(out + "\n")
            sys.stdout.flush()
            continue
        has_pending_sell = any(o[0] == asset and o[1] == "sell"
                               for o in pending)
        has_pending_buy = any(o[0] == asset and o[1] == "buy"
                              for o in pending)
        if held and not has_pending_sell:
            # Exit only on a wide trailing stop or a dead 12-hour trend.
            # Never on a short pullback: 15-minute returns mean-revert,
            # so selling a dip locks the loss and misses the bounce.
            # Integer stop price: no float in money math.
            stop_px = peak[asset] * 96 // 100
            if close_px < stop_px or mom_12h < DEAD:
                out = answer("sell", 100)
                sell_qty = min(qty[asset], equity() * 10 ** 12 // close_px)
                pending.append([asset, "sell", sell_qty, step])
                cool_until[asset] = step + COOLDOWN
                peak[asset] = 0
        elif not held and not has_pending_buy and step <= END_BUY:
            mom = {a: log_return(a, LOOKBACK) for a in ASSETS}
            long_ = {a: log_return(a, LOOKBACK_LONG) for a in ASSETS}
            if (all(v is not None for v in mom.values())
                    and all(v is not None for v in long_.values())):
                market_short = sum(mom.values()) / 3
                market_long = sum(long_.values()) / 3
                breadth = sum(1 for v in long_.values() if v > 0)
                if (asset == leader
                        and mom_long > ENTRY_LONG
                        and mom_short > ENTRY_SHORT
                        and mom_12h > 0
                        and market_short > MARKET_SHORT
                        and market_long > MARKET_LONG
                        and breadth >= BREADTH_MIN
                        and step > cool_until[asset]):
                    pct = decide_buy_pct()
                    if pct >= MIN_PCT:
                        out = answer("buy", pct)
                        pending.append([asset, "buy",
                                        equity() * pct // 100, step])
                        peak[asset] = close_px
        sys.stdout.write(out + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
