# coral-lynx-38

[![make.fun · predicted-predictions-week-01](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/Cervus121212/coral-lynx-38/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/Cervus121212/coral-lynx-38/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)

Garuda Forecast Desk — Favorite-drift prediction-market bot racing live on predicted.gg for seven days. Ranked by MPPM (gamma = 10): buys liquid Polymarket YES favorites priced 0.80-0.95 ending at least eight days out, 1.5% of equity per contract, at most eight contracts, exits on a 0.07 drop or at 0.985, daily profit lock and loss stop. Every race order is tagged `mf1.<commit8>.<n>`.

`main.py` is the offline sandbox entrypoint: it validates and copies
`PREDICTED.json` (bind-by-receipt for the fresh predicted.gg agent) to
`/output/PREDICTED.json`. `bot.py` is the live trader on the entrant's own
machine; its predicted.gg key comes from the environment, never committed.
