# Round 8: fast intraday bots on the index perps (written 2026-11-28, before any run)

Goal: bots that trade several times a week on a low timeframe, where costs are small enough to leave an edge.

## Common rules
- **Markets:** MFP's S&P 500 (`hyperliquid|xyz:SP500`) and Nasdaq-100 (`composite|XYZ100`) perps. History is HistData ES/NQ cash-index 5m bars (Nov 2010 to Oct 2026), the same stand-ins used since round 2.
- **Timeframe:** 5-minute bars. Time windows are New York time, weekdays only.
- **Session:** bars run 09:30-16:00. Every position is closed on the bar ending 15:55 (`flat`).
- **VWAP:** session VWAP from 09:30. The data has no volume, so it's an equal-weighted average of (H+L+C)/3, as in Noise Band.
- **ATR:** ATR(14) on 5m bars.
- **Fills:** orders fill at the next bar's open. If the stop and target are both touched in the same bar, the stop counts first.
- **Sizing:** risk 1% of equity per trade, at most 3x leverage per position. One position per market at a time.
- **Costs:** run twice.
  - Normal: 0.25 bp fee per side, 1 bp slippage per side, funding 1 bp per 8 hours with longs paying.
  - **Reduced Fees:** fee and funding halved.

## The 4 bots
1. **VWAP Pullback.** Trend-day dip buying.
   - From 10:00 to 15:00, the trend is up when the last 6 closes are all above VWAP and VWAP is above its value 6 bars ago.
   - Long when a bar's low touches VWAP and it closes above VWAP. Stop: that bar's low minus 0.25 ATR. Target: 2R.
   - Short: the mirror.
   - At most 1 trade a day per market.
2. **Overnight Range Breakout.**
   - The range is the high and low from 18:00 the previous evening to 09:30.
   - From 09:35 to 12:00, long on the first 5m close above the overnight high, short on the first close below the overnight low.
   - Stop: 1.5 ATR. Target: 2R.
   - At most 1 trade a day per market.
3. **Quiet-Day VWAP Fade.**
   - Only on quiet days: the previous session's range (09:30-16:00 high minus low) is below the median of the previous 20 sessions.
   - From 10:30 to 15:00, let `band` = 2 × the standard deviation of (close − VWAP) over the last 24 bars.
   - Short when the close is above VWAP + band. Long when the close is below VWAP − band.
   - Target: VWAP at the time of entry. Stop: 1 band beyond entry.
   - At most 2 trades a day per market.
4. **Opening Drive.**
   - At the 10:00 close, measure the move from the 09:30 open.
   - If it's more than +0.4% and the close is in the top quarter of the 09:30-10:00 range, go long.
   - If it's less than −0.4% and the close is in the bottom quarter, go short.
   - Stop: the midpoint of the 09:30-10:00 range. Target: 2R. Otherwise closed at 15:55.
   - At most 1 trade a day per market.

## Test
- **Design period:** Nov 2010 to 2025-10-31. Pass = net > 0 **and** worst drawdown better than −35%.
- **Holdout:** Nov 2025 to 2026-10-23, run **once**, only on design passers. Pass = net > 0.
- **No setting is changed after a run.**
- A bot that passes only at Reduced Fees costs is reported as "passes only with Reduced Fees".

## Known prior results
Many intraday NQ/ES ideas have already failed on 15 years of this data:
- IB breakouts and fades
- sweep → CISD
- the 16th-candle fade
- opening-range breakouts (round 1 Session Opener)

The Noise boundary breakout was the best of them and was flat in its holdout. A low pass rate is expected.
