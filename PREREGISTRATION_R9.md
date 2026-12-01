# Round 9: known market effects, chosen to differ from the running bots (written 2026-11-28, before any run)

The goal is 3 more bots for the sandbox. Ideas are taken from effects that have held up in our tests or in published
research, and preferably ones that don't act like the crypto trend bots already running.

## Common rules
These match rounds 5 and 8:
- **Costs:** run twice, at normal costs and at Reduced Fees (fees and funding halved).
- **Sizing:** 1% risk per trade when there is a stop, max 3x leverage.
- **Index bots:** HistData ES/NQ 5m stand-ins for the S&P 500 / Nasdaq-100 perps. New York time, weekdays.
- **Crypto bots:** MFP's Binance BTC/ETH/SOL perp history (15m or 1h).
- **Design period:** to 2025-10-31. Pass = net > 0 **and** worst drawdown better than −35%.
- **Holdout:** Nov 2025 to the end of the data, run once, only on design passers. Pass = net > 0.
- **No setting is changed after a run.**

## Candidates

1. **Last Half Hour (index, 5m).**
   - Source: Gao, Han, Li and Zhou (2018), "Market intraday momentum": the move from the previous close to 10:00 predicts the move in the last 30 minutes.
   - At the 15:30 close, go long if the previous 16:00 close → 10:00 move is positive, short if negative.
   - Stop: 2 ATR, as a safety. No target. Exit at 15:55.
   - Every day.
2. **Gap Fade (index, 5m).**
   - Opening gaps tend to partly fill.
   - At the close of the 09:30 bar: if today's open is more than 0.5% above the previous 16:00 close, short. If more than 0.5% below, long.
   - Target: the previous close. Stop: the 09:30 bar's high (short) or low (long) plus 1 ATR. Exit by 15:55.
3. **Power Hour (index, 5m).**
   - At the 15:00 close: if the day is up more than 0.5% from the 09:30 open and the close is above VWAP, long. If it's down more than 0.5% and below VWAP, short.
   - Stop: 1.5 ATR. No target. Exit at 15:55.
4. **Crypto Opening Drive (BTC/ETH/SOL, 15m).**
   - Opening Drive (round 8) applied to crypto, which now moves with the Nasdaq.
   - At 10:00 New York: if the coin moved more than 0.8% since the 09:30 bar's open and closes in the top quarter of the 09:30-10:00 range, long. The mirror for shorts.
   - Stop: the middle of that range. Target: 2R. Exit at 15:55.
   - Weekdays only.
5. **Crypto Turn of the Month (BTC/ETH, 1h).**
   - Long from 00:00 UTC on the last calendar day of the month to 00:00 UTC on the 4th day of the next month.
   - No stop. Half the account per coin.

## Known overlaps
- Last Half Hour and Power Hour trade the same window: the last part of the day.
- Crypto Turn of the Month is the calendar idea behind the passing index bot, applied to crypto.
