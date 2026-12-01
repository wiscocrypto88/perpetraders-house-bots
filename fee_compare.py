"""Every passing bot, full history, at normal costs and with MFP's Reduced Fees add-on: commissions AND swap
(funding) fees at half price. Slippage unchanged.

python fee_compare.py   -> results/fee_compare.json
"""
import json, os
import pandas as pd

import bots as B
import bots_r5 as B5
import engine as E
import run_backtests as R
from engine import backtest

FUND0 = E.FUNDING_8H
BOTS = B.LINEUP + [B5.HalfSize(B.TurnOfMonth()), B5.HalfSize(B.TrendHold())]


def one(bot):
    R.UNTIL = None
    frames = R.frames_for(bot)
    lev = {m: min(R.MAXLEV.get(m, 2), bot.cap) for m in frames}
    tr, cv = backtest(bot, frames, R.EQUITY, lev)
    yrs = (cv.index[-1] - cv.index[0]).days / 365.25
    last12 = cv.index[-1] - pd.Timedelta(days=365)
    a, l = R.stats(tr, cv), R.stats(tr, cv, last12)
    return dict(trades=a["trades"], per_month=a["trades_per_month"], years=round(yrs, 1),
                net_pct=a["net_pct"], cagr_pct=a["cagr_pct"], dd_pct=a["max_dd_pct"], fees_usd=a["fees_usd"],
                funding_usd=a["funding_usd"], l12_net_pct=l.get("net_pct"), l12_dd_pct=l.get("max_dd_pct"),
                l12_trades=l.get("trades"), l12_fees_usd=l.get("fees_usd"), start=a["start"], end=a["end"])


if __name__ == "__main__":
    out = {}
    for bot in BOTS:
        row = {"markets": bot.markets, "tf": bot.tf}
        for mult, key in ((1.0, "full"), (0.5, "half")):
            E.FEE_MULT = mult
            E.FUNDING_8H = FUND0 * mult
            row[key] = one(bot)
        E.FEE_MULT, E.FUNDING_8H = 1.0, FUND0
        out[bot.name] = row
        f, h = row["full"], row["half"]
        print(f"{bot.name:34s} full {f['net_pct']:8.1f}% (12mo {f['l12_net_pct']}%)  half {h['net_pct']:8.1f}% "
              f"(12mo {h['l12_net_pct']}%)  fees ${f['fees_usd']:,.0f} -> ${h['fees_usd']:,.0f}  funding ${f['funding_usd']:,.0f} -> ${h['funding_usd']:,.0f}", flush=True)
    json.dump(out, open(os.path.join(R.HERE, "results", "fee_compare.json"), "w"), indent=1, default=str)
