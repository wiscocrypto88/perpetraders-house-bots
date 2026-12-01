"""Round 5 runner (PREREGISTRATION_R5.md).

python round5.py design            every round 5 bot, data cut at 2025-11-01 -> results/design/summary_r5.csv
python round5.py holdout "A" "B"   named design passers, full data, report Nov 2025 -> today (run once)
python round5.py smoke             quick check on 2024-01..03 (no results kept)
"""
import json, os, sys
import pandas as pd

import bots_r5 as B5
import ledger
import ports_r5 as P5
import run_backtests as R
from engine import backtest

HERE = os.path.dirname(os.path.abspath(__file__))


def run_engine(bot, until=None, since=None):
    R.UNTIL = until
    frames = R.frames_for(bot)
    if since is not None:
        frames = {m: f[f.index >= since] for m, f in frames.items()}
    lev = {m: min(R.MAXLEV.get(m, 2), bot.cap) for m in frames}
    return backtest(bot, frames, R.EQUITY, lev)


def run_ledger(name, until=None, since=None):
    fn = P5.LEDGER_R5[name]
    raw = []
    for m in P5.COINS:
        t = fn(m, until)
        if since is not None:
            t = t[t.et >= since]
        raw.append(t)
    raw = pd.concat(raw, ignore_index=True)
    return ledger.cost(raw, R.EQUITY)


def run(name, until=None, since=None):
    eng = {b.name: b for b in B5.ENGINE_R5 + B5.ENGINE_R6}
    if name in eng:
        return run_engine(eng[name], until, since)
    return run_ledger(name, until, since)


def names():
    return [b.name for b in B5.ENGINE_R5] + list(P5.LEDGER_R5)


def row(name, trades, curve, l12_from=None):
    a = R.stats(trades, curve)
    l = R.stats(trades, curve, l12_from) if l12_from is not None else {}
    return dict(bot=name, trades=a.get("trades"), per_mo=a.get("trades_per_month"), win=a.get("win_rate"),
                PF=a.get("profit_factor"), avgR=a.get("avg_R"), net=a.get("net_pct"), cagr=a.get("cagr_pct"),
                dd=a.get("max_dd_pct"), sharpe=a.get("sharpe"), l12_net=l.get("net_pct"), l12_dd=l.get("max_dd_pct"),
                since=a.get("start"), until=a.get("end"))


if __name__ == "__main__":
    mode = sys.argv[1]
    pick = sys.argv[2:]
    if mode == "smoke":
        for n in (pick or names()):
            tr, cv = run(n, until=pd.Timestamp("2024-04-01", tz="UTC"), since=pd.Timestamp("2023-10-01", tz="UTC"))
            print(row(n, tr, cv), flush=True)
    elif mode == "design":
        out = os.path.join(HERE, "results", "design")
        os.makedirs(out, exist_ok=True)
        rows = []
        for n in (pick or names()):
            tr, cv = run(n, until=R.DESIGN_END)
            r = row(n, tr, cv, R.DESIGN_END - pd.Timedelta(days=365))
            print(r, flush=True)
            rows.append(r)
            slug = n.lower().replace(" ", "-").replace("/", "-").replace("(", "").replace(")", "").replace("+", "plus")
            tr.to_csv(os.path.join(out, f"r5_{slug}_trades.csv"), index=False)
            cv.resample("1D").last().to_csv(os.path.join(out, f"r5_{slug}_equity.csv"), header=["equity"])
        path = os.path.join(out, "summary_r5.csv" if not pick else "summary_r5_partial.csv")
        pd.DataFrame(rows).to_csv(path, index=False)
    elif mode == "holdout":
        res = {}
        for n in pick:
            tr, cv = run(n)
            res[n] = R.stats(tr, cv, R.DESIGN_END)
            print(n, res[n], flush=True)
        json.dump(res, open(os.path.join(HERE, "results", "holdout_r5.json"), "w"), indent=1)
