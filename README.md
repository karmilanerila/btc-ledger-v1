# BTC Ledger — Trend Rider

[![make.fun](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?ref=h379tqrk)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/karmilanerila/btc-ledger-v1/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?ref=h379tqrk)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/karmilanerila/btc-ledger-v1/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?ref=h379tqrk)

Entry for the [BTC Ledger bounty](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?ref=h379tqrk): trade ETH, SOL and RAY against BTC on 15-minute candles, keep the most BTC. $50 pot, top 3 paid.

`main.py` (Python 3.13, standard library only) reads one candle JSON per
line on stdin and answers one decision JSON per line: `hold`, or
`buy`/`sell` with a percent of total holdings. It is a selective trend
rider: it buys the risk-adjusted momentum leader with everything once,
only when short, medium and 12-hour momentum all agree across the
market, and exits only on a wide 4% trailing stop — never on a dip,
because 15-minute returns mean-revert. Full reasoning, measurements and
validation in [STRATEGY.md](STRATEGY.md).

Practice window (kit `grade-local`, run twice, deterministic): score
**1.0417 BTC** (final 1.0784 BTC, worst drawdown 3.41%, 1 trade, 0
rejected), vs the house momentum baseline's 0.6209. Flat regimes stay in
cash at exactly 1.0000.

SPDX-License-Identifier: MIT
