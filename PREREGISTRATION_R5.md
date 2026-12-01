# Round 5: pre-registration (written 2026-11-28, before any round 5 run)

Same test as rounds 2-4:
- **Design period:** Jan 2020 to 2025-10-31. Pass = net profit > 0 **and** worst drawdown better than −35%.
- **Holdout:** Nov 2025 to today. It is run **once**, and only on bots that passed the design period. Pass = net profit > 0.
- **Costs:** fees 3 bps a side on crypto (0.25 bp on index perps), 1 bp slippage a side, funding 1 bp per 8 hours (longs pay).
- **Account:** $100,000.

**Sizing, unless a bot says otherwise:**
- Bots with a stop risk 1% of equity per trade, with at most 3x leverage per position.
- Bots without a stop put 1/3 of the account per coin.

No setting is changed after a run. A bot that fails stays failed.

## A. Half-size versions (5)

These bots failed rounds 2-4 **only** on drawdown, and their holdout has never been run. Each keeps its exact rules, entries and exits. Only the money per trade is halved: every order's `notional` or `risk` is multiplied by 0.5.

| Bot | Original design result |
|---|---|
| Index Close-Near-Low (Half Size) | +989%, DD −57% |
| Trend Hold (Half Size) | +1,417%, DD −52% |
| Alt Long/Short Momentum (Half Size) | +757%, DD −39% |
| Weekly Momentum (Half Size) | +386%, DD −62% |
| Turn of the Month (Half Size) | +80%, DD −37% |

Known bias: these 5 were chosen after seeing their design results. The holdout is the check.

## B. Nasdaq Lead (1, new idea)

- **Thesis:** BTC/ETH/SOL now move with the Nasdaq. The correlation of daily returns was 0.77 over the last 6 weeks and 0.48 in 2025. This bot asks whether a big Nasdaq day carries into crypto's overnight session, when the index is closed.
- **Markets and bars:** BTC, ETH, SOL on 15m bars.
- **Signal:** at the close of the bar ending 16:00 New York on a stock trading day, take the Nasdaq 100's return for that day (Yahoo ^NDX daily close vs the previous close).
  - Above +1%: go long.
  - Below −1%: go short.
- **Exit:** at the close of the bar ending 09:30 New York on the next stock trading day, so Friday signals are held over the weekend.
- **Size:** 1/3 of the account per coin, no stop.

## C. Wisco's Pine strategies, ported to crypto perps (9)

**Common rules:**
- **Markets:** BTC, ETH, SOL.
- **Bars:** 15m. This is the finest history available. The originals ran on 1m-5m charts, so this is a known change.
- **Settings:** each script's **default inputs**, with New York session times as in the scripts.
- **Prices:** levels that were written in index points or ticks are converted to the same fraction of price, using tick = 0.25 / 20,000 of price.

**Running method:**
- Strategies that already have a checked Python port from earlier research reuse it. Their trade lists are costed by `ledger.py` with the costs and sizing above. Drawdown is measured on closed trades.
- New ports run in the bot engine.

| # | Strategy (file) | Port | Rules used (script defaults) |
|---|---|---|---|
| 1 | DMI/ADX Trend (DMI_ADX_Strategy.pine) | engine | +DI/−DI cross in the cross direction, with ADX ≥ 20, DI spread > 10 and close on the right side of the 50 EMA. Stop 2 ATR(14) from entry. Exit when ADX falls 30% from its peak since entry. 5-bar cooldown. Risk 1% × trend-score multiplier (0.5 / 1 / 1.5). |
| 2 | The Lion (TheLion_Strategy_WISCO.pine) | engine | HalfTrend(2) side + PSAR(0.02, 0.02, 0.2) side + StochRSI K>D + candle colour, 9 quiet bars. Stop = PSAR dot. Target 2R. Entries 09:30-15:30 NY, flat on the bar ending 16:00 (the 15:55 rule on 15m). Opposite signals are ignored. |
| 3 | Ichimoku "The Strategy" (Ichimoku_Strategy_MNQ.pine) | engine | Default signal "Price X Kumo", both sides, no pyramiding: long while close > cloud top, short while close < cloud bottom, reversing on the opposite state. The weekly-ATR partial take-profit / stop scale-outs are **not ported**. No stop, 1/3 of the account per coin. |
| 4 | SPADES (SPADES.pine) | reuse `Strategy_Review/SPADES/stress.py` | Defaults (`DEF`): sweep + structure shift, weekly/monthly/AMD bias, 2R, max 4 a day. Already lost on BTC 2020-23. ETH/SOL are new. |
| 5 | GPS (GPS_Wisco_Strategy.pine) | reuse `GPS/research/signals.py` + `sim.py` | Defaults; half at 1R, half at 2R, stop to entry after T1, flat 15:55 NY. |
| 6 | Fib-RC (FibRC_Strat_original.pine) | reuse `Strategy_Review/FibRC/fibrc.py` + `harness/tvsim.py` | `SCRIPT_DEFAULTS`: NY sessions, HTF 15m structure, Fib −0.27 target, max 5 a day, close at session end. |
| 7 | Seasons (Seasons_Strategy_WISCO.pine) | reuse `Strategy_Review/research/seasons_port.py` | Season taken from the Nasdaq 100 vs its 200-day average and the VIX, as in the script. Plays the crypto coin in the NY session. No stop. |
| 8 | IB + Cam Pivots (IB_Cam_Pivots_Strategy_Wisco.pine = MamaWick_Strat.pine, same code) | new port of `Hyperprop/test/ibcam_ref.py` logic | IB 09:30-10:30 fade and Camarilla H3/L3 fade with close confirmation, ORB fade. Grade ≥ 2 (A/B), half at T1, rest at T3, stop to BE after T1, flat 15:55 NY. |
| 9 | Sweep → CISD (memory spec, 2026-10-15 measurement) | engine | 09:30-11:00 NY. A sweep of the midnight open, PDH/PDL, Asia (20:00-00:00) H/L or London (02:00-05:00) H/L that closes back through the level arms the setup. Entry: the first close beyond the CISD level (the highest open of the bearish run into the low, mirrored for shorts) before 11:00, filled at the next bar's open. This is the spec's "confirmed" stage; the engine has no resting stop-entry orders, and the live runner doesn't either. Each level counts once per day per side. Stop 1 tick past the sweep extreme. Target 2R. Flat 16:00. One trade at a time. |

**Left out, with reasons:**
- **Noise Breakout:** already ran on BTC in the New York session in round 1 (Noise Band v3) and lost. Its holdout is used up.
- **16th Candle Reversal:** needs the :16 one-minute candle. Only 15m crypto history is available.
- **TRIAD:** needs 1m, 5m and 15m together. It is built from Quantum Shift (measured: no edge) and P2P (sweep → FVG inversion, close to #9).
- **ICT Strategy Suite:** places zero trades (broken).
- **FVG flowchart:** saved for round 6, together with the rest of Wisco's strategies.

## Picking for the 5 free sandbox accounts

If more than 5 bots pass the holdout:
1. First, prefer bots least correlated with the 5 running bots.
2. Then rank by holdout return.
