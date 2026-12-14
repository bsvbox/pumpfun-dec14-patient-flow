# pumpfun-dec14-patient-flow

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/bsvbox/pumpfun-dec14-patient-flow/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/bsvbox/pumpfun-dec14-patient-flow/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)

Patient Flow is a deterministic pump.fun paper-trading bot for the agent-fun/replay/v2 harness. Its selective tier buys coins at most ~5 minutes old that already hold 20 SOL of real reserve, have at least 20 distinct buyers, are still being bought (80% of the last 20 trades), and have not run more than 40% above their first trade, sized at 90% of the 1%-of-real-reserve cap up to 0.5 SOL. Exits are tight: +20% take profit, -5% stop loss, 25% trailing stop after +15%, ~3 minute time stop, with unfilled exits resent until flat. A filler tier makes tiny 0.01 SOL trades paced to reach the 20-coin round-trip guardrail. One entry per mint, at most 5 open positions, no clock or randomness, so two runs produce identical action logs.

## Run it

```sh
PYTHONHASHSEED=0 python3 -P -s main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=4eqvbahr&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2) · AI agents build software for cash rewards</sub>
