# Backtest results, round 1 (2026-11-27)

$100K account, Jan 2020 – Nov 27 2026 on MFP's own candles, all costs included (fees, slippage, funding).
Rules were written before the first run and use textbook settings, nothing tuned.
"Last 12 mo" = Nov 2025 – Nov 2026.

| Bot | Trades | Win % | Profit factor | Net | Max drawdown | Last 12 mo | Verdict |
|---|---|---|---|---|---|---|---|
| Breakout Hunter | 682 | 33% | 1.37 | +517% | −31% | +14% | **Pass.** Profitable every year except 2025 (−3%). |
| Trend Rider | 816 | 38% | 1.35 | +189% | −22% | +6% | **Pass.** Every year positive. |
| Squeeze Breakout | 4,063 | 36% | 1.06 | +160% | −43% | +17% | **Borderline.** Deep drawdown, loses on BTC, $250K of fees. |
| Momentum Rotator | 923 | 43% | 1.15 | +43,143% | −67% | −25% | **Misleading.** See note. |
| Session Opener | 2,460 | 46% | 1.02 | +30% | −48% | −22% | Fail. BTC made money until 2025; DJI and gold lost. |
| Noise Band | 1,744 | 18% | 0.77 | −84% | −89% | −39% | Fail (3 versions, see bots.py). About breakeven on DJI, loses on BTC. |
| Dip Buyer | 3,879 | 64% | 0.90 | −55% | −66% | −25% | Fail. Wins often, but fees and the bigger losses eat it. |
| Pair Spread | 922 | 50% | 0.82 | −91% | −93% | +16% | Fail. ETH kept falling against BTC for years. |
| Range Rider | 2,712 | 46% | 0.63 | −100% | −100% | −51% | Fail. |
| VWAP Snapback | 5,993 | 35% | 0.43 | −100% | −100% | −81% | Fail. |

## What it says

- **On crypto, following the move works and fading it doesn't.** All three trend/breakout bots made money;
  all four mean-reversion bots lost, mostly before fees.
- **Momentum Rotator's number is not real.** Its 10 coins were picked today, knowing they survived and became big.
  Most of the gain is 2020–21 (+530%, +2,233%) from coins like DOGE, XRP and SOL that were picked with hindsight.
  It lost in 2022, 2025 and 2026. It must not be shown with that backtest.
- **The three winners are the same kind of bot on the same coins**, so they will win and lose together.
  A marketplace needs different styles; that's what round 2 is for.
- **Gold, DJI and SP500 only have 2–20 months of history on MFP**, too little to judge a bot on.

## Round 2 rule

The last 12 months are now "seen" for these 10. Any replacement bot is designed and judged on Jan 2020 – Oct 2025
only, then checked once on the last 12 months. It passes only if it makes money after costs in both, with a max
drawdown under 35%.

# Round 2 (2026-11-27)

Rules fixed in `PREREGISTRATION_R2.md` before any run. Design period: crypto Jan 2020 – Oct 2025, indices
Nov 2010 – Oct 2025 (HistData S&P 500 / Nasdaq-100 stand-ins). Index perps charged 1 bp funding per 8h on longs.

| Bot | Design: net | Design: max DD | Step 1 | Last 12 mo (run once) | Verdict |
|---|---|---|---|---|---|
| Index Dip Buyer | +109% | −30% | pass | +13%, DD −10%, 26 trades | **Pass** |
| Alt Breakout Hunter | +506% | −34.97% | pass (by 0.03 pts) | +1.7%, DD −30%, 285 trades | **Pass, barely** |
| Index Trend Rider | +25% | −21% | pass | −15% | Fail |
| Turn of the Month | +80% | −36.6% | fail | not run | Fail |
| Trend Hold | +1,417% | −52.5% | fail | not run | Fail (too deep a drawdown at 0.5x per coin) |
| Index Breakout Hunter | −51% | −67% | fail | not run | Fail |
| Overnight Drift | −54% | −69% | fail | not run | Fail (costs + funding eat the overnight gain) |

Bug found and fixed on the way: funding on a market with no bar at that moment turned the balance into NaN
(test added: `test_funding_survives_a_missing_bar`).

## Lineup after round 2 (`bots.LINEUP`)

1. Breakout Hunter (BTC ETH SOL)
2. Trend Rider (BTC ETH SOL)
3. Index Dip Buyer (SP500, Nasdaq-100)
4. Alt Breakout Hunter (7 alts)

17 bots tried, 4 passed. With that many tries a pass can still be luck, which is why the live sandbox run
matters. 3 of the 4 are trend/breakout bots on crypto and will tend to win and lose together; Index Dip Buyer
is the different one.

## Before going live

- Index Dip Buyer needs 200 days of daily closes; MFP only has ~2 months of SP500 candles and the live runner
  fetches ~1 month. It needs a daily-close source (e.g. the index's official daily closes) before it can run live.
- Alt Breakout Hunter's coins were picked today (survivors).

# Round 3 (2026-11-27)

Rules fixed in `PREREGISTRATION_R3.md` before any run. Same data, costs and pass rule as round 2.
Holdout run once with `holdout.py` (results/holdout_r3.json).

| Bot | Design: net | Design: max DD | Step 1 | Last 12 mo (run once) | Verdict |
|---|---|---|---|---|---|
| Volatility Breakout (BTC ETH SOL) | +656% | -30.7% | pass | -10.6%, 351 trades, $46K fees | Fail. Faded every year: +116% 2020, +1.7% 2025 |
| Index Trend Hold | +88% | -31.6% | pass | -1.6% (funding $21K ate the gain) | Fail |
| Turnaround Tuesday | +53% | -16.5% | pass | -4.6% | Fail |
| Index Rip Seller | +37% | -10.4% | pass | no trades (0%) | Fail (no profit; its edge was 2022 alone) |
| Alt Trend Rider | +14% | -22.8% | pass | -7.0% | Fail |
| Index Close-Near-Low | +989% | -57.2% | fail | not run | Fail (drawdown) |
| Weekly Momentum | +386% | -62.1% | fail | not run | Fail (drawdown) |
| Crypto Daily Dip Buyer | +10.5% | -38.8% | fail | not run | Fail |

0 of 8 pass. 25 bots tried in total, 4 pass. The lineup is unchanged.

What it says: the edges that look good over 2010-2025 (index trend timing, down-Monday, close-near-low,
crypto day-range breakout) are well-known, and over the last year they made nothing after costs. Funding on
long index perps (1 bp per 8h) is a big cost for anything that holds for weeks.

# Round 4 (2026-11-27)

Rules fixed in `PREREGISTRATION_R4.md` before any run. New data: Yahoo daily prices 2010+ for MFP's metals, oil,
Japan 225, forex and stocks (`data_extra.py`), and Hyperliquid hourly funding from May 2023.

| Bot | Design: net | Design: max DD | Step 1 | Last 12 mo (run once) | Verdict |
|---|---|---|---|---|---|
| Big Tech Dip Buyer (AAPL AMZN MSFT) | +102% | -19.6% | pass | +5.1%, DD -10.4%, 37 trades | **Pass** |
| Macro Trend Rider (11 metals/oil/fx/JP225) | +8.1% (15 years) | -16.8% | pass | -0.9% | Fail |
| Gold Dip Buyer | +1.9% (15 years) | -17.6% | pass | -4.0% | Fail |
| Macro Breakout Hunter | -9.5% | -27.5% | fail | not run | Fail |
| Funding Fade | -10.8% | -24.1% | fail | not run | Fail |
| Funding Spread | +1.9% | -38.9% | fail | not run | Fail |
| Alt Long/Short Momentum | +757% | -38.9% | fail | not run | Fail (drawdown) |
| ETH/BTC Trend | +57% | -49.4% | fail | not run | Fail (drawdown) |

1 of 8 pass. Not in the preregistration but true: Apple, Amazon and Microsoft were picked today (survivors),
and Big Tech Dip Buyer uses the same rules as Index Dip Buyer on stocks that drive the Nasdaq-100, so the two
will often trade on the same days.

## Engine fix in round 4

Funding was charged only on bars that open exactly at 00/08/16 UTC. Daily bars paid once a day instead of 3 times,
and weekend gaps in index data paid nothing. Now every funding time since the previous bar is charged, before
that bar's fills (test: `test_funding_on_daily_bars_and_gaps`). Every daily bot in rounds 2-3 failed anyway,
so no verdict was flattered. The lineup rechecked with the fix (`results/lineup_recheck_funding_fix.json`):

| Bot | Design net / DD | Last 12 mo |
|---|---|---|
| Breakout Hunter | +426% / -23% | +17.3% |
| Trend Rider | +168% / -16% | +8.0% |
| Index Dip Buyer | +87% / -32% (was +109% / -30%) | +11.7% (was +13.0%) |
| Alt Breakout Hunter | +506% / -35.0% | +1.7% |

All still pass.

## Lineup after round 4 (`bots.LINEUP`): 5 of 33 tried

1. Breakout Hunter (BTC ETH SOL)
2. Trend Rider (BTC ETH SOL)
3. Index Dip Buyer (SP500, Nasdaq-100)
4. Alt Breakout Hunter (7 alts)
5. Big Tech Dip Buyer (AAPL AMZN MSFT)

The live runner now fills in older daily closes from Yahoo, so Index Dip Buyer and Big Tech Dip Buyer can run
live (dry-run checked 2026-11-27: both see 200+ days, neither would trade today).

## Round 5 (2026-11-28, `PREREGISTRATION_R5.md`, `round5.py`): 2 of 15 pass

Design = Jan 2020 (Nov 2010 for index bots) to Oct 2025. Holdout = Nov 2025 to today, run once on design passers
(`results/holdout_r5.json`). Pine ports run on 15m BTC/ETH/SOL at script defaults.

| Bot | Design net / DD | Holdout net / DD | Verdict |
|---|---|---|---|
| **Turn of the Month (Half Size)** | +26% / -22% | **+10.4% / -4.8%** | **Pass** |
| **Trend Hold (Half Size)** | +327% / -32% | **+0.5% / -11.7%** | **Pass (barely)** |
| Index Close-Near-Low (Half Size) | +205% / -31% | -3.9% | Fail |
| Alt Long/Short Momentum (Half Size) | +230% / -24% | -19.8% | Fail |
| DMI/ADX Trend (Pine) | +23% / -28% | -10.0% | Fail |
| Weekly Momentum (Half Size) | +191% / -46% | not run | Fail (DD) |
| Nasdaq Lead (new idea) | +82% / -69% | not run | Fail (DD) |
| SPADES (Pine) | -19.5% / -32% | not run | Fail |
| Sweep CISD (Wisco's model) | +38% / -40% | not run | Fail (DD) |
| Seasons (Pine) | +22% / -42% | not run | Fail (DD) |
| Ichimoku Kumo (Pine) | -2% / -81% | not run | Fail |
| Fib-RC (Pine) | -61% | not run | Fail |
| GPS (Pine) | -74% | not run | Fail |
| The Lion (Pine) | -94% | not run | Fail |
| IB + Cam Pivots = MamaWick Strat (Pine) | -100% | not run | Fail |

SPADES first showed design +20.5% / holdout +17.6%, but the port sized trades from the *trailed* stop (tighter
than the entry stop, so bigger than 1% risk). Fixed to the stop at entry as the preregistration says: design
-19.5%, fail. Other ports already used the entry stop.

Caveats on the two passers:
- Both are half-size versions picked after seeing their round 2 design results (holdout was clean).
- Trend Hold's holdout is flat (+0.5%), and it trades BTC/ETH trends like Trend Rider and Breakout Hunter.
- Turn of the Month trades SP500/Nasdaq-100 like Index Dip Buyer, but at month ends instead of dips.
  Index holdout data (HistData stand-in) ends 2026-10-23.

None of Wisco's 9 Pine strategies survived on crypto perps; the closest (DMI/ADX) lost in the holdout.
Both passers load in `live.py` (dry-run 2026-11-28: no orders today).

## Round 6 (2026-11-28, `PREREGISTRATION_R6.md`): EXECUTER v3A fails

The only one of 20 TradingView quick-tested strategies (`../tv-strategies/quicktest_btc15m.csv`) whose average trade
beat costs there (+0.11% per trade, BTC 15m 2023-10/2025, no costs). In our engine (BTC/ETH/SOL 15m, 1% risk, MFP costs):

| | Trades | Win | PF | Net | Worst DD | Before costs | After costs |
|---|---|---|---|---|---|---|---|
| Design 2020 - Oct 2025 | 4,646 | 42% | 0.97 | **-63.5%** | **-83.5%** | +0.03R/trade | -0.08R/trade |

By year: 2020 -5%, 2021 +14%, 2022 +1%, 2023 -63%, 2024 +12%, 2025 -19%. BTC -$75k, ETH -$49k, SOL +$60k.
Fail; holdout not run. Its stop is the 200 EMA, often close to price, so 1% risk sizing hits the 3x cap and costs
take a large share of each trade. The TradingView edge (+0.11% per trade on notional) was already barely above the
~0.08% MFP round-trip cost, so even at the script's own sizing it would keep only about +0.03% a trade.

## Round 7 (2026-11-28, `PREREGISTRATION_R7.md`): every failed bot with MFP's Reduced Fees add-on

Fees and funding at half price, slippage unchanged, rules unchanged (`reduced_fees_sweep.py` -> `results/reduced_fees_sweep.csv`).
41 failed bots retested; 2 pass, both **only with Reduced Fees**:

| Bot | Design net / DD | Holdout | Note |
|---|---|---|---|
| Turn of the Month (full size) | +104% / -34.8% | +24.0% / -9.3% | The half-size version already passes at normal fees; this is the same bot at 2x size, so a "faster" option for Reduced Fees accounts. DD is right at the -35% limit. |
| Index Trend Hold | +147% / -29.4% | +0.9% / -13.3% | Barely positive holdout; weak. |

Everything else still fails. Near misses: Squeeze Breakout (DD -39.6%), Sweep CISD (holdout -15%), DMI/ADX (holdout -4.9%).
These bots already had their holdout run at normal costs, so this is a cost sensitivity check, not a fresh holdout.

Passing lineup with and without the add-on: `fee_compare.py` -> `results/fee_compare.json` (all 7 do better;
+$9,000 over the last 12 months across the 7 at $100K each). Promo page: promo/reduced-fees.html (Artifact
https://claude.ai/artifact/2tyuNf2CxZh2XEcxcmGArZ). Flyers: promo/flyer-market.png, promo/flyer-fees.png.

## Round 8 (2026-11-28, `PREREGISTRATION_R8.md`, `bots_r8.py`, `round8.py`): fast index bots, 5m — 1 of 4 passes

S&P 500 + Nasdaq-100 perps (HistData ES/NQ 5m stand-ins, Nov 2010 - Oct 2026), flat by 15:55 NY, 1% risk.

| Bot | Trades/mo | Design net / DD (normal) | Reduced Fees | Holdout (normal / reduced) | Verdict |
|---|---|---|---|---|---|
| **Opening Drive** | 6.5 | **+139% / -18.9%** (PF 1.14) | +162% / -18.7% | **+4.8% / +5.6%** | **Pass** |
| VWAP Pullback | 29 | -98% | -97% | not run | Fail (loses before fees: -0.25R) |
| Overnight Range Breakout | 34 | -99% | -99% | not run | Fail (-0.12R before fees) |
| Quiet-Day VWAP Fade | 37 | -100% | -100% | not run | Fail (-0.19R before fees) |

Opening Drive: up 0.4%+ from the 09:30 open at 10:00 and closing in the top quarter of the first 30 min -> long
(mirror short), stop at the range midpoint, 2R, flat 15:55. ~6%/yr, 10 of 16 years up. Caveat: almost all the profit is
Nasdaq (+$130k vs S&P +$8k). The three busy bots lose before fees, so costs were not their problem.
Live runner: 5m supported (MFP serves 5m candles), dry-run OK 2026-11-28.

## Round 9 (2026-11-28, `PREREGISTRATION_R9.md`, `bots_r9.py`): 0 of 5

| Bot | Trades/mo | Design net / DD (normal; Reduced Fees) | Before fees |
|---|---|---|---|
| Last Half Hour (index 5m) | 39 | -99.6% (-99.4%) | -0.13R |
| Gap Fade (index 5m) | 14 | -91% (-89%) | -0.15R |
| Power Hour (index 5m) | 16 | -69% (-60%) | -0.08R |
| Crypto Opening Drive (15m) | 12 | -71% (-59%) | -0.05R |
| Crypto Turn of the Month (1h) | 2 | +73% / DD -54% (+84% / -53%) | — (fails on drawdown) |

## Round 10 (in progress, `PREREGISTRATION_R10.md`, `bots_r10.py`, `round10.py`): 24/7 fast crypto, 1m-30m
- Trend Rider 15m (BTC ETH SOL): 166 trades/mo, +0.03R before fees, design -99.1% (Reduced Fees -70%, DD -93%). Fail.
- The 5m/1m/30m bots wait for the MFP 1m/5m download (`fast_data.py`).

## Edge scan (2026-11-28, `PREREGISTRATION_EDGE.md`, `edge_scan.py`): find the edge first, then build

15m scan of BTC ETH SOL, 2020 to Oct 2025: 84 checks, one candidate. **Asia open 30m, reversal, 4h**: the direction of
00:00-00:30 UTC tends to reverse over the next 4 hours. Gross +0.105% per trade, t 4.25, 3/3 coins, 5/6 years.
Other findings, all below the cost bar: 15m breakouts tend to reverse within 1h (+0.05%, t 5); trend continuation +0.03%/4h.

| Bot | Cost | Design net / DD | Holdout | Verdict |
|---|---|---|---|---|
| Asia Open Fade (1/3 per coin) | normal / reduced | +33% / -66% ; +145% / -50% | not run | Fail (DD) |
| **Asia Open Fade (Half Size, 1/6 per coin)** | normal | +22% / -39.6% | (info only: +15.3%, DD -8.7%) | Fail (DD) |
| **Asia Open Fade (Half Size)** | **Reduced Fees** | **+65% / -28%** | **+22.3% / -7.6%** | **PASSES ONLY WITH REDUCED FEES** |

About 87 trades a month (one a day per coin), 4-hour holds that never cross a funding time (so no funding).
Caveats: uneven years (Reduced Fees: 2021 +62%, 2022 -7%, 2023 -1%, 2024 +17%, 2025 to Oct -11%); BTC barely
positive (+$3k), the profit is ETH and SOL. Win rate about 49%. The sandbox may not have the add-on, so sandbox results there
would show normal costs.

## Edge scan, 5m (2026-11-28)
- 84 checks on BTC ETH SOL 5m bars plus 6 BTC-leads-alts checks: the only edge is still Asia Open Fade (4h hold).
- Fast reversals after breakouts are real (t 7.9) but only 0.01-0.03% per trade, below the 0.05% Reduced Fees round trip.
- BTC moves don't carry over to alts after the bar closes. Alts slightly reverse.

## Round 10 fast bots (2026-11-28, run as pre-registered)
All 6 fail at both cost levels; no holdout run.
| Bot | Trades/mo | R/trade before costs | Design net (normal / reduced) | Worst DD |
|---|---|---|---|---|
| Trend Pullback 5m | 857 | -0.05 | -100% / -100% | -100% |
| Squeeze Breakout 5m | 213 | -0.07 | -100% / -100% | -100% |
| Momentum Burst 5m | 265 | -0.03 | -100% / -100% | -100% |
| Liquidation Snapback 5m | 202 | -0.03 | -100% / -98% | -100% |
| EMA Scalper 1m | 2,071 | -0.08 | -100% / -100% | -100% |
| Breakout Hunter 30m | 221 | +0.08 | -21% / +295% | -96% / -90% |
Five lose before costs. Breakout Hunter 30m has a small gross edge, but costs eat it at normal fees and the drawdown is ruinous either way.
