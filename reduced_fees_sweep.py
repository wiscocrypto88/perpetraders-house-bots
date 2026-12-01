"""Round 7 (PREREGISTRATION_R7.md): every failed bot at half fees + half funding.

python reduced_fees_sweep.py   -> results/reduced_fees_sweep.csv
"""
import os
import pandas as pd

import bots as B
import bots_r5 as B5
import engine as E
import ports_r5 as P5
import round5 as R5
import run_backtests as R

FUND0 = E.FUNDING_8H
PASSING = {b.name for b in B.LINEUP} | {"Turn of the Month (Half Size)", "Trend Hold (Half Size)"}
SKIP = {"Momentum Rotator"}          # survivorship-biased backtest, never shown


def roster():
    seen, out = set(), []
    for b in B.ALL + B.ROUND2 + B.ROUND3 + B.ROUND4 + B5.ENGINE_R5 + B5.ENGINE_R6:
        if b.name in PASSING or b.name in SKIP or b.name in seen:
            continue
        seen.add(b.name)
        out.append(b)
    return out + list(P5.LEDGER_R5)


def run(item, until=None):
    if isinstance(item, str):
        return R5.run_ledger(item, until)
    return R5.run_engine(item, until)


if __name__ == "__main__":
    E.FEE_MULT, E.FUNDING_8H = 0.5, FUND0 * 0.5
    rows = []
    for item in roster():
        name = item if isinstance(item, str) else item.name
        tr, cv = run(item, R.DESIGN_END)
        d = R.stats(tr, cv)
        ok = bool(d) and d["net_pct"] > 0 and d["max_dd_pct"] > -35
        row = dict(bot=name, design_trades=d.get("trades"), design_net=d.get("net_pct"), design_dd=d.get("max_dd_pct"),
                   design_pass=ok, holdout_net=None, holdout_dd=None, verdict="fail (design)")
        if ok:
            tr, cv = run(item)
            h = R.stats(tr, cv, R.DESIGN_END)
            row.update(holdout_net=h.get("net_pct"), holdout_dd=h.get("max_dd_pct"),
                       verdict="PASSES ONLY WITH REDUCED FEES" if h.get("net_pct", -1) > 0 else "fail (holdout)")
        print(row, flush=True)
        rows.append(row)
    pd.DataFrame(rows).to_csv(os.path.join(R.HERE, "results", "reduced_fees_sweep.csv"), index=False)
