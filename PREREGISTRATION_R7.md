# Round 7: every failed bot, retested with MFP's Reduced Fees add-on (written 2026-11-28, before any run)

The add-on (shown at MFP checkout) costs 10% of the challenge price, minimum $10. It cuts commissions **and** swap
(funding) fees on that account by 50%.

## What changes
- **Costs:** fees and funding are both halved:
  - crypto fees 1.5 bps a side instead of 3;
  - metals 0.25 instead of 0.5;
  - forex, indices and stocks 0.125 instead of 0.25;
  - funding 0.5 bp per 8 hours instead of 1.
- **Unchanged:** slippage (1 bp a side) and every bot's rules, markets, timeframe and sizing.

## Who is retested
Every bot from rounds 1-6 that is not in the passing lineup:
- the engine bots in `bots.ALL + ROUND2 + ROUND3 + ROUND4`, `bots_r5.ENGINE_R5` and `ENGINE_R6`;
- the ledger ports in `ports_r5.LEDGER_R5`.

The 7 passing bots are compared separately in `fee_compare.py`.

## Pass rule (same as before)
- **Design period:** Jan 2020 (Nov 2010 for index bots) to 2025-10-31. Pass = net > 0 **and** worst drawdown better than −35%.
- **Holdout:** Nov 2025 to today, run only for design passers. Pass = net > 0.

## How results are reported
A bot that passes here is reported as **"passes only with Reduced Fees"**, never as a plain pass.

## Known weakness
Several of these bots have already been run on the holdout at normal costs. Their rules are not changed here, so this
is a cost sensitivity check, not a fresh holdout. Momentum Rotator stays excluded: its backtest is survivorship-biased.
