"""Round 10 runner (PREREGISTRATION_R10.md): design at normal and Reduced Fees costs, holdout once on design passers.

python round10.py ["name" ...]   -> results/round10.json (merged)
"""
import json, os
import pandas as pd

import bots_r10 as B8, sys
import engine as E
import run_backtests as R
from engine import backtest

FUND0 = E.FUNDING_8H


def go(bot, until):
    R.UNTIL = until
    frames = R.frames_for(bot)
    lev = {m: min(R.MAXLEV.get(m, 2), bot.cap) for m in frames}
    return backtest(bot, frames, R.EQUITY, lev)


def passes(st):
    return bool(st) and st["net_pct"] > 0 and st["max_dd_pct"] > -35


if __name__ == "__main__":

    pick = [a.lower() for a in sys.argv[1:]]
    prev = os.path.join(R.HERE, "results", "round10.json")
    out = json.load(open(prev)) if os.path.exists(prev) else {}
    for bot in B8.ROUND10:
        if pick and not any(p in bot.name.lower() for p in pick):
            continue
        row = {}
        for mult, key in ((1.0, "normal"), (0.5, "reduced")):
            E.FEE_MULT, E.FUNDING_8H = mult, FUND0 * mult
            tr, cv = go(bot, R.DESIGN_END)
            d = R.stats(tr, cv)
            risk = tr.net / tr.R
            d["R_before_costs"] = round(float((tr.gross / risk).mean()), 3) if len(tr) else None
            d["by_market"] = tr.groupby("market").net.sum().round(0).to_dict() if len(tr) else {}
            d["by_year"] = R.yearly(cv)
            res = {"design": d, "design_pass": passes(d)}
            if res["design_pass"]:
                tr, cv = go(bot, None)
                res["holdout"] = R.stats(tr, cv, R.DESIGN_END)
                res["pass"] = res["holdout"].get("net_pct", -1) > 0
            else:
                res["pass"] = False
            row[key] = res
            h = res.get("holdout", {})
            print(f"{bot.name:26s} {key:8s} design {d['trades']} tr, {d['trades_per_month']}/mo, PF {d['profit_factor']}, "
                  f"net {d['net_pct']}%, dd {d['max_dd_pct']}%, R pre-cost {d['R_before_costs']}  | holdout {h.get('net_pct')}% "
                  f"dd {h.get('max_dd_pct')}%  -> {'PASS' if res['pass'] else 'fail'}", flush=True)
        E.FEE_MULT, E.FUNDING_8H = 1.0, FUND0
        out[bot.name] = row
    json.dump(out, open(os.path.join(R.HERE, "results", "round10.json"), "w"), indent=1, default=str)
