# Edge scan: find the edge first, then build the bot (written 2026-11-28, before any scan)

Rounds 8-10 wrote whole strategies first and hoped they had an edge, and the fast ones lost even before fees. This
scan measures raw signals instead: after a simple event, what does price do next, on average? Bots get built only
around events that clearly beat the cost of trading.

## Data
- MFP's Binance perp history for BTC, ETH and SOL: 15m bars now, 5m bars when the download finishes.
- 5m bars for the 7 alts later, for the cross-coin checks.
- **Only data before 2025-11-01 is scanned.** Nov 2025 to today stays untouched for the final check of any bot built from this.

## How each event is measured
- An event is found at a bar's close. It has a direction `d`: +1 means "expect up", −1 means "expect down".
- Entry is at the next bar's open.
- The forward return is measured at 3 horizons: 15 minutes, 1 hour and 4 hours.
- Signed return = `d × (price at the horizon / entry − 1)`.
- **Gross edge** = the mean signed return. Costs are subtracted afterwards:
  - Normal: 0.08% per round trip (3 bp fee + 1 bp slippage per side).
  - Reduced Fees: 0.05%.
- **Overlap:** to keep the statistics honest, a new event on the same coin is ignored until the previous one's horizon has passed. The t-stat is computed on those non-overlapping events.

## An event is a "candidate edge" only if all of these hold
1. Gross edge **≥ 0.10%** at that horizon. That's twice the Reduced Fees round trip, so at least 0.05% is left per trade.
2. t-stat **≥ 3** on the non-overlapping events.
3. Positive gross edge on **every coin** tested.
4. Positive gross edge in **at least 4 of the 6 years** 2020-2025.
5. At least **300 non-overlapping events** in the design period, roughly one a week per coin or more.

## Events (each tested both ways: continuation = `d` as written, reversal = −`d`)
1. **Breakout:** the close above the highest high of the last N bars (N = 20, 55, 100) → +1. Below the lowest low → −1.
2. **Volume spike:** volume above 3x its 50-bar average. `d` = the sign of (close − open).
3. **Big bar:** a move of more than 2 ATR(14) from the previous close. `d` = the move's sign.
4. **Long wick:** a lower wick above 2x the body on a bar with a range above 1.5 ATR → +1. An upper wick → −1.
5. **RSI extreme:** RSI(14) below 20 → +1. Above 80 → −1.
6. **New 24-hour high/low:** the close above the highest high of the last 24h → +1. Below the lowest low → −1.
7. **Session opens:** the direction of the first 30 minutes after 00:00 UTC (Asia), 07:00 UTC (London) and 09:30 New York (US), measured at the end of that half hour.
8. **Hourly trend:** the last finished 1h bar closed above a rising EMA 50 → +1. Below a falling one → −1. Checked at most once per hour.
9. **Run of bars:** 4 or more bars in a row closing the same way. `d` = that way.
10. **Funding extreme** (Hyperliquid hourly funding, 2023+): the 24h average funding in the top 5% of the last 90 days → −1 (crowded longs). Bottom 5% → +1.
11. **BTC leads alts** (5m only): BTC moves more than 1.5 ATR in one 5m bar. Each alt is traded in that direction from the next bar.

## Multiple testing
About 11 events × 2 directions × 3 horizons × 2 timeframes is roughly 130 checks, so some will look good by chance. That's
why every condition must hold together, and any bot built from a survivor still has to pass the usual design test and
the one-time holdout.

## Result of the 15m scan (2026-11-28) and the bot built from it, rules fixed before its run
84 checks. One candidate met every rule: **Asia open 30m, reversal, 4h**:
- gross +0.105% per trade, net +0.055% after Reduced Fees, +0.025% after normal fees;
- t 4.25, n 6,126, positive on 3/3 coins and in 5/6 years.

**Bot "Asia Open Fade"**
- **Markets and bars:** BTC, ETH and SOL, 15m.
- **Signal:** at the close of the bar ending 00:30 UTC, compare that close with the close at 00:00 UTC.
- **Entry:** if it went up, go **short** at the next open. If it went down, go **long**.
- **Exit:** after 16 bars (4 hours) at the next open.
- **Stop:** none, matching what the scan measured.
- **Size:** a third of the account per coin.
- **Test:** design test at normal and Reduced Fees costs. Holdout (Nov 2025 to today) run once, only if the design passes.

**Result:** profitable (+32.6% normal, +144.6% with Reduced Fees) but it fails the drawdown rule (-66% / -50%).

**One follow-up, fixed before it runs:** "Asia Open Fade (Half Size)". The rules are identical, only the size changes: a sixth of the
account per coin. Sizing doesn't change the per-trade edge, only the drawdown. This is the same approach as the round 5
half-size bots, and it's the only resize that will be tried.

## Result of the 5m scan and the BTC-leads-alts check (2026-11-28)
- **5m, BTC ETH SOL, 84 checks:** the only candidate is again Asia open 30m, reversal, 4h. The numbers are identical,
  because it's the same event. Nothing faster clears costs. The strongest fast signal is that short-term breakouts and
  runs of 4 bars reverse within 15 minutes (t up to 7.9, all coins, every year). But the move is only +0.01% to +0.03%,
  a fifth to a third of even the Reduced Fees round trip.
- **BTC leads alts, 7 alts, 6 checks:** no candidate. When BTC jumps more than 1.5 ATR in one 5m bar, alts do *not*
  follow afterwards. They give part of it back: reversal is +0.023% over 1h (t 5.8, 7/7 coins), far below cost.
  By the time the bar closes, the alts have already moved.
- **Conclusion:** with market orders, there is no 1m/5m crypto edge in these 11 event families that survives MFP's
  costs. The fast moves that are reliable are too small to pay the fee.
