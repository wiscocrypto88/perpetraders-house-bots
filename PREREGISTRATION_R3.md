# Round 3: written down before any round 3 backtest (2026-11-27)

Goal: fill the lineup (4 passing so far) with bots that behave differently from the crypto trend bots.
Same data, costs and pass rule as round 2. Textbook settings, nothing tuned, nothing changed after a result.

## Candidates

| # | Bot | Markets | Rules |
|---|---|---|---|
| 1 | Index Trend Hold | SP500, XYZ100 | Daily, New York 16:00 closes. Long while the close is above the 200-day SMA, cash otherwise. Trades at the close. 0.5x the account per index. |
| 2 | Index Close-Near-Low | SP500, XYZ100 | Daily. Buy at the close when IBS = (close − low) / (high − low) < 0.2. Sell at the first close above the previous day's high, or after 5 days. No stop. 1x per index. |
| 3 | Turnaround Tuesday | SP500, XYZ100 | Buy at Monday's 16:00 close if Monday closed below Friday's close. Sell at Tuesday's 16:00 close. 1x per index. |
| 4 | Index Rip Seller | SP500, XYZ100 | Mirror of Index Dip Buyer: short at the close when close < 200-day SMA and RSI(2) > 90. Cover at a close below the 5-day SMA or after 10 days. 3 ATR(14) stop. 1x per index. |
| 5 | Volatility Breakout | BTC, ETH, SOL | 1h bars, UTC days. Buy when an hourly close goes above today's open + 0.5 × yesterday's range (once per day). Sell at the 00:00 UTC open. No stop. A third of the account per coin. |
| 6 | Alt Trend Rider | BNB, XRP, DOGE, ADA, AVAX, LINK, LTC | Trend Rider's exact rules, risk 0.5% per trade. |
| 7 | Crypto Daily Dip Buyer | BTC, ETH | Index Dip Buyer's rules on daily 00:00 UTC closes: close > 200-day SMA and RSI(2) < 10 → buy; exit at close > 5-day SMA or after 10 days; 3 ATR(14) stop. 0.5x per coin. |
| 8 | Weekly Momentum | BTC, ETH, SOL | Checked once a week (Monday 00:00 UTC). Long if the 12-week return is positive, short if negative; switch only when the sign changes. Size = 15% annual volatility target per coin (0.15 ÷ annualised 60-day volatility, max 1x). No stop. |

## Data, costs

As round 2: MFP Binance perp candles from Jan 2020 for crypto; HistData S&P 500 / Nasdaq-100 15m
(Nov 2010 – Oct 2026) as stand-ins for the index perps. Fees from live MFP quotes, 1 bp slippage a side,
1 bp funding per 8h (longs pay, shorts receive).

## Pass rule

1. Design period (crypto Jan 2020 – Oct 2025; indices Nov 2010 – Oct 2025): profit after all costs and
   max drawdown under 35%.
2. Only bots passing (1) are run once on Nov 2025 – today, and must make money there too.
3. A failing bot is reported as failed.

Known biases: #6's coins were picked today (survivors). #1–#4 overlap with Index Dip Buyer's markets,
so a pass there adds less variety than a crypto/index mix would. 25 bots tried after this round.
