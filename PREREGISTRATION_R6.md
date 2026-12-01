# Round 6: EXECUTER v3A (written 2026-11-28, before any run in our engine)

Source: Wisco's TradingView script "EXECUTER v3A - HIGH WIN RATE STRATEGY", USER;d4bdfa5b880a41bfaaf8c300e8f86aa2.
A copy is in `tv-strategies/EXECUTER_v3A.pine`.

**Why this one:** of 20 strategies quick-tested in TradingView (BTC perp 15m, Jan 2023 to Oct 2025, default
settings), it was the only one whose average trade (+0.11%) beat MFP's round-trip cost (about 0.08%).
Results are in `tv-strategies/quicktest_btc15m.csv`. It was picked as the best of 20, so a lucky pick is
possible. The holdout below is the check.

## Rules (script defaults, unchanged)
- **Markets and bars:** BTC, ETH and SOL perps, 15m bars.
- **Trend:** EMA(200). Trend up = close above EMA200 and EMA200 above its value 5 bars ago. Trend down = the mirror.
- **Momentum:** EMA(9) above EMA(21) for longs, below for shorts. The close must also be on the same side of EMA200.
- **Entry:** long when trend up and momentum long, short on the mirror.
  - Only when flat.
  - The signal bar must open inside the 09:30-16:00 session. The script uses the exchange's own time zone, which is **UTC** on Binance perps; that's how it ran in the TradingView quick-test, so UTC is kept here.
  - More than 10 bars must have passed since the previous entry signal.
  - The order fills at the next bar's open.
- **Stop:** EMA200's value on the signal bar.
- **Target:** close + 1.5 × (close − stop). Both are fixed once placed.
- **Exit:** stop or target only. There's no session exit and no time exit.

## Our standard settings (same as rounds 1-5)
- **Sizing:** risk 1% of equity per trade, at most 3x leverage per position. The script's own 10%-of-equity sizing is not used.
- **Costs:** 3 bps fee per side, 1 bp slippage per side, funding 1 bp per 8 hours with longs paying. If both the stop and the target are touched in the same bar, the stop counts.

## Test
- **Design period:** Jan 2020 to 2025-10-31. Pass = net profit > 0 **and** worst drawdown better than −35%.
- **Holdout:** Nov 2025 to today. Run **once**, only if the design period passes. Pass = net profit > 0.
- **No setting is changed after a run.**
