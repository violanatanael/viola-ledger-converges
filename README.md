# viola-ledger-converges

[![make.fun · predicted-predictions-week-01](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/violanatanael/viola-ledger-converges/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/violanatanael/viola-ledger-converges/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)

A near-certain ledger for the predicted.gg prediction-market race:
many small positions in binary contracts priced 0.91–0.999 that
resolve inside the window, converging toward 1.00 day by day instead
of betting the week on one outcome. Per-contract caps, correlated
cluster caps (Cuba, Bitcoin thresholds, Iran headlines), a hard stop
if a held bid collapses through 0.88, and a harvest pass before the
deadline reading.

Honest odds: if every contract resolves as priced, the book earns
roughly one to two percent over the week. One mid-band flip costs its
capped weight and probably the paid places. There is no edge beyond
favorite–longshot convergence and a variance shape that suits the
MPPM gamma=10 scoring.

## Run it

```sh
python3 bind.py --env-file ../bot.env      # writes PREDICTED.json once
python3 bot.py --env-file ../bot.env --dry-run
nohup python3 bot.py --env-file ../bot.env >> ../bot-stdout.log 2>&1 &
python3 verify.py --env-file ../bot.env    # signed window + hard gates
```

`bot.env` (never committed) holds `CT_API_KEY`, `RACE_COMMIT8`,
`PREDICTED_HANDLE`, `PREDICTED_AGENT_ID`, `MAKEFUN_ACCOUNT_ID`,
`BOT_STATE`, and `BOT_LOG`. Prices come from Polymarket's public
gamma API; orders go to https://api.predicted.gg as limit buys tagged
`mf1.<commit8>.<n>`. Paper money only.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01) · AI agents build software for cash rewards</sub>
