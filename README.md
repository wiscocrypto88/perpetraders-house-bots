# Perpetraders House Bots

The 10 house bots for the MFP bot marketplace, with one engine shared by the backtester and the live runner.

| File | What it is |
|---|---|
| `bots.py` | The 10 bots. Each has its rules written out in plain English (`rules`), shown on its marketplace card. |
| `engine.py` | Fills (next bar open, stops/targets inside the bar, stop first if both are touched), MFP fees, slippage, funding, indicators. |
| `data.py` | Downloads MFP's own candle history (Binance perps, gold, forex, indices) into `data/`. Rerun to top up. |
| `run_backtests.py` | Backtests every bot on a $100K account and writes `results/` (summary.csv, per-bot JSON, trades, daily equity). |
| `live.py` | Runs one bot on one MFP account. Dry run by default; `--trade` only on a sandbox key. |
| `test_engine.py` | Engine tests: fills, slippage, fees, stops, gaps, leverage cap, funding, no look-ahead. |
| `test_parity.py` | Checks the live runner (last 3000 bars only) reaches the same decisions as the backtest. |
| `RESULTS.md` | What the backtests found. |

## Costs used

From live MFP quotes on 2026-11-27: taker fee 3 bps a side on crypto, 0.5 on metals, 0.25 on forex and
indices, plus 1 bp slippage a side. Crypto longs pay 0.01% funding every 8 hours and shorts receive it.

## Running a bot

1. In the MFP **sandbox**, create one account per bot and a **Read And Trade** key (`fp_test_...`).
2. Put it in `mfp-bots/.env` as `MFP_BOT_KEY=...` (paste it yourself; never share it).
3. `python live.py --bot "Trend Rider" --account <account id>` to watch it in dry run, then add `--trade`.

For the marketplace's live track record this has to run 24/7 on a server, not a home PC.

## Setup from GitHub

- `live.py` and `data.py` use the Perpetraders Guard's MFP API client, so clone both side by side:
  ```
  git clone https://github.com/wiscocrypto88/PerpeTraders-Guard mfp-guard
  git clone https://github.com/wiscocrypto88/perpetraders-house-bots mfp-bots
  ```
- Python 3.11+, with `pandas` and `numpy`.
- `python data.py` downloads MFP's candle history into `data/`. It is not in the repo (about 1 GB).
- Running the sandbox lineup: copy `sandbox_accounts.example.json` to `sandbox_accounts.json`, fill in your account ids
  (`python list_accounts.py` prints them), then run `start_sandbox.ps1`. `stop_sandbox.ps1` stops them.
- `ports_r5.py` (round 5 research ports only) also needs the separate Strategy_Review research harness. It isn't needed to
  run or backtest the marketplace bots.
- Never commit `.env`. The `.gitignore` keeps it, `data/`, `logs/`, `state/` and `sandbox_accounts.json` out.
