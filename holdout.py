"""Run named bots ONCE on all data and report only Nov 2025 - today (the holdout).

python holdout.py r3 "Index Trend Hold" "Weekly Momentum"   -> results/holdout_r3.json
Only bots that passed the design period may be run here (see PREREGISTRATION_R*.md).
"""
import json, os, sys

import bots as B
import run_backtests as R
from engine import backtest

if __name__ == "__main__":
    label, names = sys.argv[1], sys.argv[2:]
    roster = {b.name: b for b in B.ALL + B.ROUND2 + B.ROUND3 + B.ROUND4}
    out = {}
    for n in names:
        bot = roster[n]
        frames = R.frames_for(bot)
        lev = {m: min(R.MAXLEV.get(m, 2), bot.cap) for m in frames}
        trades, curve = backtest(bot, frames, R.EQUITY, lev)
        out[n] = R.stats(trades, curve, R.DESIGN_END)
        print(n, out[n], flush=True)
    p = os.path.join(R.HERE, "results", f"holdout_{label}.json")
    json.dump(out, open(p, "w"), indent=1)
