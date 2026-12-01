# Round 10: 24/7 fast crypto bots on 1m and 5m bars (written 2026-11-28, before any run)

Wisco's brief: bots for 3 sandbox slots that trade **around the clock on 1m, 3m or 5m charts**, like perp traders do. An
earlier draft of this file (1h/15m bots) was replaced before anything ran.

## Costs
MFP's live quote on 2026-11-28 matches our model: a 3 bps fee and 1 bp slippage per side on BTC.
- **Normal:** about 0.08% per round trip.
- **Reduced Fees:** about 0.05%.
- **Order type:** market orders only. Whether limit orders get a lower fee is unknown (the public docs page returns 404).

The bots aim for moves of 2-3x their stop, so costs are a smaller share of each trade.

## Common rules
- **Data:** MFP's own Binance perp history, downloaded with `fast_data.py`:
  - 5m bars: BTC ETH SOL BNB XRP DOGE ADA AVAX LINK LTC ("10 coins").
  - 1m bars: BTC ETH SOL.
- **Trading hours:** 24/7. No session filter and no daily flat.
- **Sizing:**
  - 0.5% risk per trade on the 10-coin bots.
  - 1% on the 3-coin bots.
  - Max 3x leverage per position. One position per coin.
- **Fills:** orders fill at the next bar's open. If the stop and target are both touched in one bar, the stop counts.
- **Costs:** run twice, at normal costs and at Reduced Fees (fees and funding halved).
- **Design period:** Jan 2020 to 2025-10-31. Pass = net > 0 **and** worst drawdown better than −35%.
- **Holdout:** Nov 2025 to today, run once, only on design passers. Pass = net > 0.
- **No setting is changed after a run.**

## Candidates
1. **Trend Pullback 5m (10 coins).**
   - Trend up = the last finished 1h bar closed above its EMA 50, and that EMA is above its value 3 bars earlier.
   - Long when the 5m RSI(14) crosses back above 40 after being below 35 within the last 12 bars, while the trend is up.
   - Stop: the lowest low of the last 12 bars minus 0.5 ATR. Target: 2R. Time exit after 48 bars (4h).
   - Short: the mirror (RSI crosses below 60 after being above 65).
2. **Squeeze Breakout 5m (BTC ETH SOL).**
   - A squeeze is when the Bollinger(20, 2) width is the lowest of the last 100 bars.
   - Within 6 bars of a squeeze, a close outside the band enters in that direction.
   - Stop: the 20-bar SMA. Target: 2R. Time exit after 24 bars (2h).
3. **Momentum Burst 5m (10 coins).**
   - A bar whose close moved more than 3 ATR(14) from the previous close, on volume more than 3x its 50-bar average, enters in that direction.
   - Stop: 1.5 ATR. Target: 3R. Time exit after 12 bars (1h).
4. **Liquidation Snapback 5m (10 coins).**
   - A bar with a range above 4 ATR that closes in the top 30% of its range after trading down (close > open is not required) enters long. The mirror for shorts.
   - Stop: 0.25 ATR beyond the bar's extreme. Target: the far end of the bar's range. Time exit after 12 bars.
5. **EMA Scalper 1m (BTC ETH SOL).**
   - The classic 1m scalp: EMA 9 crosses EMA 21 in the direction of the 15m trend (the last finished 15m close vs its EMA 50).
   - Stop: 2 ATR(14 on 1m). Target: 3R. Time exit after 60 bars (1h).
   - This is the baseline: if a plain scalper can't beat costs here, that is useful to know too.

## Known weaknesses
- Every fast idea tested so far, at 5m on indices and at 15m on crypto, lost before fees.
- Expect at most 0-1 passes.

## Added before any run (Wisco asked for at least one 15m/30m bot)
6. **Breakout Hunter 30m (10 coins).**
   - Breakout Hunter's exact rules on 30m bars: long on a close above the highest high of the last 55 bars, short below the lowest low.
   - Stop 2 ATR, then trailed to the 20-bar opposite channel. Risk 0.5%.
   - Bars are resampled from the 5m download.
7. **Trend Rider 15m (BTC ETH SOL).**
   - Trend Rider's exact rules on 15m bars: EMA 20/50 cross, 2.5 ATR stop, then a 3 ATR trailing stop, reversing on the opposite cross.
   - Risk 1%.
