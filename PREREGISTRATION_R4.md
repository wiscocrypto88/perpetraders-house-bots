# Round 4: written down before any round 4 backtest (2026-11-27)

Rounds 1-3: 25 bots, 4 pass, 3 of them crypto trend bots. Round 4 uses information the earlier rounds didn't:
MFP's non-crypto markets (metals, oil, forex, Japan 225, stocks) and perp funding rates.

## New data

- **Daily prices from Yahoo Finance** (2010 → today) as stand-ins for MFP markets with short history:
  gold GC=F → XAUUSDT, silver SI=F → XAGUSDT, copper HG=F → COPPERUSDT, Brent BZ=F → xyz:BRENTOIL,
  Nikkei ^N225 → xyz:JP225, EURUSD=X, JPY=X (USDJPY), GBPUSD=X, AUDUSD=X, CAD=X (USDCAD), CHF=X (USDCHF),
  AAPL, AMZN, MSFT. Futures series include small roll jumps; percent moves otherwise match.
- **Hyperliquid hourly funding rates** (May 2023 → today) for BTC ETH SOL BNB XRP DOGE ADA AVAX LINK LTC,
  as the crowding signal. (Binance and Bybit block this location.) Prices stay MFP's Binance candles.

## Candidates (textbook settings, no tuning)

| # | Bot | Markets | Rules |
|---|---|---|---|
| 1 | Macro Trend Rider | gold, silver, copper, Brent, JP225, 6 forex pairs (11) | Trend Rider's rules on daily bars (20/50 EMA cross, 2.5 ATR stop, 3 ATR trail, reverse on opposite cross). Risk 0.5% per trade. |
| 2 | Macro Breakout Hunter | same 11 | Breakout Hunter's rules on daily bars (55-day channel break, 2 ATR stop, 20-day opposite-channel trail). Risk 0.5%. |
| 3 | Gold Dip Buyer | gold | Index Dip Buyer's rules on daily bars (above 200-day SMA and RSI(2) < 10 → buy; exit close > 5-day SMA or 10 days; 3 ATR stop). 1x. |
| 4 | Big Tech Dip Buyer | AAPL, AMZN, MSFT | Same rules. 0.5x per stock. |
| 5 | Funding Fade | BTC, ETH, SOL | 4h bars. Signal: 24h average funding. When it enters the top 5% of its trailing 90 days → short; bottom 5% → long. Exit after 3 days. Stop 2 ATR(14). Risk 1%. |
| 6 | Funding Spread | 10 coins | Market-neutral. Every Monday 00:00 UTC rank by 7-day average funding: long the 3 lowest, short the 3 highest, a sixth of the account each, rebalanced weekly. |
| 7 | Alt Long/Short Momentum | 10 coins | Market-neutral. Every Monday: long the 3 best 4-week returns, short the 3 worst, a sixth of the account each, rebalanced weekly. |
| 8 | ETH/BTC Trend | ETH, BTC | Daily. ETH/BTC ratio above its 50-day SMA → long ETH and short BTC; below → the reverse. Half the account per leg. |

## Periods and pass rule

- Design: Yahoo markets Jan 2010 – Oct 2025; crypto Jan 2020 – Oct 2025; funding bots May 2023 – Oct 2025
  (only 2.5 years, so a pass there is weaker evidence).
- Holdout: Nov 2025 – today, run once, only for design passers.
- Pass = profit after all costs and max drawdown under 35% in the design period, then profit in the holdout.
- Costs as before (forex/indices/stocks 0.25 bps, metals 0.5 bps, crypto 3 bps; 1 bp slippage; 1 bp funding
  per 8h on crypto, Hyperliquid and index perps; none on metals and forex).

Known biases: #6 and #7's coins were picked today (survivors). 33 bots tried after this round.
