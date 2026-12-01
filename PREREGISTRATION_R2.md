# Round 2: written down before any round 2 backtest (2026-11-27)

Goal: replace the round 1 failures with different styles and markets. Breakout Hunter and Trend Rider stay.

## Candidates (rules fixed now, textbook settings, no tuning)

| # | Bot | Markets | Rules |
|---|---|---|---|
| 1 | Index Trend Rider | SP500, XYZ100 | Trend Rider's exact rules (4h, 20/50 EMA cross, 2.5 ATR stop, 3 ATR trail), risk 1%. |
| 2 | Index Breakout Hunter | SP500, XYZ100 | Breakout Hunter's exact rules (4h, 55-bar channel break, 2 ATR stop, 20-bar trail), risk 1%. |
| 3 | Index Dip Buyer | SP500, XYZ100 | Daily, New York 16:00 closes. Buy when close > 200-day SMA and RSI(2) < 10. Exit when close > 5-day SMA or after 10 days. 3 ATR(14) emergency stop. 1x the account per position. |
| 4 | Turn of the Month | SP500, XYZ100 | Long from the open of the last trading day of the month to the close of the 3rd trading day of the next. 1x per position. |
| 5 | Overnight Drift | SP500, XYZ100 | Weekdays: buy at the 16:00 New York close, sell at the 9:30 open. 1x per position. |
| 6 | Trend Hold | BTC, ETH | Daily, long only. Hold while close > 50-day SMA and above its close 20 days ago, else cash. 0.5x the account per coin. |
| 7 | Alt Breakout Hunter | BNB, XRP, DOGE, ADA, AVAX, LINK, LTC | Breakout Hunter's exact rules, risk 0.5% per trade (7 markets). |

## Data

- Crypto: MFP's Binance perp candles from Jan 2020.
- SP500 / XYZ100: MFP's own history is 2 months, so the backtest uses HistData's S&P 500 and Nasdaq-100 cash
  index (15m, Nov 2010 – Oct 23 2026) as stand-ins. Percent moves match; price levels differ.

## Costs

As round 1, plus funding on the index perps: longs pay 1 bp per 8 hours (Wisco's past MFP index positions
show about 0.4–0.7 bps, so this is on the expensive side).

## Pass rule

1. Design period (crypto Jan 2020 – Oct 2025; indices Nov 2010 – Oct 2025): makes money after all costs,
   max drawdown under 35%.
2. Only bots passing (1) are then run once on Nov 2025 – today, and must make money there too.
3. Nothing is changed after seeing a result. A failing bot is reported as failed.

Known bias: #7's coins were picked today (survivors). It can short, which helps, but treat a pass with caution.
