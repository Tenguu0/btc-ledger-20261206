# BTC Ledger bot — patient 12-hour breakout

[![make.fun competition](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/bounty/Tenguu0/btc-ledger-20261206/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/bounty/Tenguu0/btc-ledger-20261206/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for the [BTC Ledger bounty](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) ($50 USDC, 1st $30 / 2nd $14 / 3rd $6, deadline 11 Dec 2026 19:00 WIB). It starts with 1 BTC of paper money, trades ETH, SOL and RAY against BTC on 15-minute candles, and is scored on final BTC × (1 − worst drawdown) over the final window 11–14 Dec 2026.

**The strategy, in one line:** only buy a real trend, never churn, never ride a crash. Buy 33% of holdings when an asset closes above its 48-candle (12h) high with a 48-period return of at least +2%; hold through noise; sell everything on a 5% trailing stop from the peak close; and if nothing has traded by step 200, take one minimum-size (20%) position in the strongest asset so the entry clears the one-trade bar. Full reasoning, tests and numbers: [STRATEGY.md](STRATEGY.md).

**Practice result** (kit window 1–4 Dec 2026, house grader `grade-local`, run twice with identical action logs): **score 1.046996 BTC, final 1.067929 BTC, worst drawdown 1.9601%, 3 trades (one per asset), 0 rejected decisions.** House baselines on the same window: hold 1.000000 BTC, momentum 0.620892 BTC.

## Run it

```sh
python3 -P -s main.py < candles.jsonl
```

One JSON candle line in per line (`{"asset":"ETH","t":...,"open":"...","high":"...","low":"...","close":"...","volume":"0"}`, prices in pBTC), one decision line out (`{"action":"hold"}` or `{"action":"buy","pct":33}` / `{"action":"sell","pct":100}`). Standard library only, integer math only — deterministic: the same input always gives the same answers.

## Files

- `main.py` — the bot.
- `STRATEGY.md` — how it decides, why these numbers, and what was tested.
- `LICENSE` — MIT.
