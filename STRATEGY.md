# BTC Ledger — Strategy

Entry for `u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4`
(BTC Ledger: Trade 14 Assets, Keep the Most BTC). One bot, `main.py`
(Python 3.13, standard library only), one decision per 15-minute candle.

## The game

Start with 1 BTC of paper money. Each step sends one candle per asset
(ETH, SOL, RAY, in that order), quoted in pBTC. Answer `hold`, or
`buy`/`sell` with a whole-number percent (20–100) of total holdings.
Orders fill at the next candle's open with a 0.3% fee; a round trip
costs 60 bps. At the end every position is liquidated at its latest
close with the same fee. Score = final BTC × (1 − worst drawdown),
exact integer math. At least one filled trade is required to be
prize-eligible.

## What the practice window taught

Practice window: 1 Dec 00:15Z – 4 Dec 00:00Z, 288 steps, same pools as
the final. Measured on it (all numbers from the kit's own data):

- The three assets move together: log-return correlations ETH–SOL 0.78,
  ETH–RAY 0.49, SOL–RAY 0.60. Rotation between them is mostly churn.
- 15-minute returns are slightly mean-reverting at lag 1–2
  (autocorrelation −0.13 to −0.16). One-candle direction following
  fights that: the house momentum baseline makes 440 trades, pays
  0.2324 BTC in fees, finishes at 0.7880 BTC with a 21.2% drawdown,
  score **0.6209**. Churn is the enemy, not the trend.
- Multi-bar momentum does predict. A 4-bar return above +1% is followed
  by a +1.62% mean 16-bar return (77% hit rate); a 16-bar return above
  +1% by +1.47% (79% hit). But a negative 16-bar return is also followed
  by a positive forward return (+0.69%): dips bounce. So exits must
  never fire on a dip.
- The window itself is flat, flat, then a rally (regimes of 96 steps:
  ETH −0.16% / +0.40% / +9.67%). Buy-and-hold ETH scores 1.0753 on it.
  A strategy that trades the flat regimes loses; one that catches the
  rally's sustained leg wins. The rally's first leg (~step 205) is a
  false start that pulls back to zero; the sustained leg starts ~step 230,
  when all three assets jump together.

## The strategy

**Enter slow, exit only on a wide stop.**

1. **Leader, frozen per step.** At each new step, rank the assets by
   16-bar log return divided by 16-bar realized volatility (risk-adjusted
   momentum) and freeze that leader for the whole step, so at most one
   asset is bought per step.
2. **Enter only when everything agrees.** The leader's 4-bar return and
   16-bar return must both clear +1.0%; the leader's 12-hour return must
   be positive; the market's 16-bar average must clear +0.5%; the
   market's 12-hour average must clear +0.5%; and at least two of the
   three assets must have a positive 12-hour return (a genuine trend is
   broad; a single-asset spike is noise). Then buy 100% of holdings at
   once — no staging, a half position left in cash during a rally is a
   leak — but only what the shadow BTC balance can afford after buys
   already waiting to fill.
3. **Exit on a 4% trailing stop** below the peak close since entry, or
   when the 12-hour return falls below −1% (the trend is truly dead).
   Never on a short pullback. After a sell, the asset rests 8 bars.
4. **No buys in the last 8 steps** (288-step window): an order there
   fills too late to earn its 0.3% fee back.

**Shadow ledger.** The bot tracks its own BTC balance, quantities and
latest closes in exact integer pBTC. Pending orders fill at the next
candle's open with the 0.3% fee, exactly as the replay does, so the
percent it asks for is computed on the same total holdings the replay
sees. A buy is only asked for what the shadow balance can afford after
reserved buys, so it is never rejected for insufficient funds. A stale
pending order (its asset had no candle at the next step) is dropped.

**Determinism.** Standard library only; no randomness, no clock, no
network. Money math is integer pBTC throughout (the trailing stop is
`peak * 96 // 100`). Momentum uses `math.log` on integer ratios — same
input, same output, every run. One JSON line out per line in, flushed;
malformed or out-of-order lines are answered `hold`.

## Validation (Gate 2: walk-forward + Monte Carlo + worst-case)

Local simulator replicating the kit's ledger exactly (integer pBTC,
verified to reproduce the house momentum baseline's grade-local numbers
to the pBTC: score 0.6209, final 0.7880, DD 21.20%, 440 trades), plus
`grade-local` on the kit:

| Test | Score | Final | Worst DD | Trades |
|---|---|---|---|---|
| Practice window (full 288) | **1.0417** | 1.0784 | 3.41% | 1 |
| Regime 1 (steps 0–95, flat) | 1.0000 | 1.0000 | 0.00% | 0 |
| Regime 2 (steps 96–191, flat) | 1.0000 | 1.0000 | 0.00% | 0 |
| Regime 3 (steps 192–287, rally) | 1.0022 | 1.0375 | 3.41% | 1 |
| Flat market (all closes constant) | 1.0000 | 1.0000 | 0.00% | 0 |
| Mirrored window (a −10% crash) | 0.9245 | 0.9666 | 4.36% | 3 |
| 2× volatility (same directions) | 0.9662 | — | — | — |
| Block bootstrap, 50 windows | median 0.977 / mean 1.003 / p5 0.929 / max 1.202 | | | |
| Shuffled returns, 50 windows | median 0.993 / mean 0.985 / p5 0.883 | | | |

Notes:

- The practice-window score (1.0417) is below buy-and-hold ETH (1.0753)
  on that window, by design: the entry waits for confirmation and
  enters at the sustained leg (~step 230), and the ride is in RAY, whose
  pullback costs more drawdown than ETH's smooth climb. What it buys is
  protection: in flat regimes it stays in cash at exactly 1.0000, and in
  the mirrored crash it finishes at 0.9666 while buy-and-hold ETH
  finishes at 0.9131. The final window (11–14 Dec) is unobserved; the
  trade is upside in a rally for survival in a fall.
- Worst case is a sustained crash: one bounce trade is taken and
  stopped out, score 0.9245. That is the known cost of being long-only
  with a trend filter in a falling market; the filter keeps it to a
  single trade (no repeated stop-outs: breadth + market 12-hour gates
  block re-entry into a falling market).
- `grade-local` (kit, process driver, run twice): score
  1,041,669,733,950 pBTC, final 1,078,404,764,093 pBTC, drawdown
  34,064 ppm, 1 trade, 0 rejected, `l1.reproduced: true`, no flags.

## What was rejected during design

- One-candle momentum (house baseline): 0.6209 — churn.
- Staged entry (50% + 50% on confirmation): the top-up never fires on
  fast legs, leaving half the capital in cash during the rally.
- Rotation on momentum gaps: pure churn across 0.5–0.8-correlated
  assets; dropped.
- Hair-trigger exits (momentum < 0, 4-bar < −0.8%): sell the dip, miss
  the bounce; dropped.
- Early 50% position before confirmation: adds churn in flat regimes
  and crash exposure; dropped (full-window 1.0300, mirrored crash
  0.8820 — worse on both).
- 50/50 split across the top two leaders: lower drawdown (2.39%) but
  lower final (1.0469); the concentrated leader wins on score.
- Tighter stop (3%): chops the rally (1.0377); wider (5%): same as 4%
  on practice, worse on 2× volatility.
