"""Backtests every house bot on MFP's own price history and writes results/.

python run_backtests.py            all bots
python run_backtests.py "Dip"      bots whose name contains "Dip"

Account: $100,000, MFP fees + 1 bp slippage a side + funding (see engine.py).
"""
import json, os, sys
import numpy as np
import pandas as pd

import bots as B
import data as D
import data_extra as DX
from engine import backtest

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results")
os.makedirs(OUT, exist_ok=True)
EQUITY = 100_000.0
MAXLEV = {m["market_id"]: m["max_leverage"] for m in json.load(open(os.path.join(HERE, "markets.json")))}
DESIGN_END = pd.Timestamp("2025-11-01", tz="UTC")
UNTIL = None      # --design: cut every frame here, so the last 12 months are never run
RULE = {"1m": "1min", "5m": "5min", "15m": "15min", "30m": "30min", "1h": "1h", "4h": "4h", "1d": "1D"}


def source(market, tf):
    if tf == "1d":
        y = DX.yahoo_bars(market)              # daily stand-ins for MFP markets with short history (round 4)
        if y is not None:
            return y, "1d"
    if tf == "5m":                             # round 8: 5m index stand-ins
        px = D.proxy_bars(market, "5m")
        if px is not None:
            return px, "5m"
    px = D.proxy_bars(market)
    if px is not None:
        return px, "15m"
    provider, coin = market.split("|", 1)
    srcs = {"1m": ["1m"], "5m": ["5m", "1m"], "15m": ["15m"], "30m": ["15m", "5m"]}.get(tf, ["1h", "15m"])
    if tf == "15m" and not os.path.exists(D.path(*market.split("|", 1), "15m")):
        srcs = ["5m"]                          # round 10: alts have no 15m download, only 5m
    for src in srcs:
        p = D.path(provider, coin, src)
        if os.path.exists(p):
            return D.bars(provider, coin, src), src
    return None, None


def frames_for(bot):
    out = {}
    for m in bot.markets:
        df, src = source(m, bot.tf)
        if df is None:
            print(f"  (no data for {m}, skipped)")
            continue
        if src != bot.tf:
            df = df.resample(RULE[bot.tf], label="left", closed="left").agg(
                {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
        if UNTIL is not None:
            df = df[df.index < UNTIL]
        out[m] = df
    return out


def max_dd(curve):
    return float((curve / curve.cummax() - 1).min())


def stats(trades, curve, since=None):
    if since is not None:
        trades = trades[pd.to_datetime(trades.exit_time) >= since] if len(trades) else trades
        c0 = curve[curve.index < since]
        base = c0.iloc[-1] if len(c0) else curve.iloc[0]
        curve = curve[curve.index >= since]
    else:
        base = curve.iloc[0]
    if len(curve) < 2:
        return {}
    daily = curve.resample("1D").last().dropna()
    rets = daily.pct_change().dropna()
    yrs = (curve.index[-1] - curve.index[0]).days / 365.25
    n = len(trades)
    net = trades.net.to_numpy() if n else np.array([])
    gw, gl = net[net > 0].sum(), -net[net < 0].sum()
    return dict(
        trades=n,
        trades_per_month=round(n / max(yrs * 12, 1e-9), 1),
        win_rate=round(100 * (net > 0).mean(), 1) if n else None,
        profit_factor=round(gw / gl, 2) if gl > 0 else None,
        avg_R=round(float(np.nanmean(trades.R)), 3) if n and trades.R.notna().any() else None,
        net_pct=round(100 * (curve.iloc[-1] / base - 1), 1),
        cagr_pct=round(100 * ((curve.iloc[-1] / base) ** (1 / yrs) - 1), 1) if yrs > 0.5 and curve.iloc[-1] > 0 else None,
        max_dd_pct=round(100 * max_dd(pd.concat([pd.Series([base]), curve])), 1),
        sharpe=round(float(rets.mean() / rets.std() * np.sqrt(365)), 2) if rets.std() > 0 else None,
        fees_usd=round(float(trades.fees.sum()), 0) if n else 0,
        funding_usd=round(float(trades.funding.sum()), 0) if n else 0,
        start=str(curve.index[0].date()), end=str(curve.index[-1].date()),
    )


def yearly(curve):
    y = curve.resample("YE").last()
    prev = pd.concat([pd.Series([curve.iloc[0]], index=[curve.index[0]]), y.iloc[:-1]])
    return {str(d.year): round(100 * (v / p - 1), 1) for d, v, p in zip(y.index, y.values, prev.values)}


def run(bot):
    frames = frames_for(bot)
    if not frames:
        return None
    lev = {m: min(MAXLEV.get(m, 2), bot.cap) for m in frames}
    trades, curve = backtest(bot, frames, EQUITY, lev)
    last12 = curve.index[-1] - pd.Timedelta(days=365)
    res = dict(name=bot.name, blurb=bot.blurb, rules=bot.rules, tf=bot.tf, markets=list(frames),
               all=stats(trades, curve), last_12_months=stats(trades, curve, last12), by_year=yearly(curve),
               by_market={m: stats(trades[trades.market == m], curve) | {"net_usd": round(float(trades[trades.market == m].net.sum()), 0)}
                          for m in frames} if len(trades) else {})
    slug = bot.name.lower().replace(" ", "-").replace("/", "-")
    trades.to_csv(os.path.join(OUT, f"{slug}_trades.csv"), index=False)
    curve.resample("1D").last().to_csv(os.path.join(OUT, f"{slug}_equity.csv"), header=["equity"])
    json.dump(res, open(os.path.join(OUT, f"{slug}.json"), "w"), indent=1, default=str)
    return res


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--design" in sys.argv:
        UNTIL = DESIGN_END
        OUT = os.path.join(HERE, "results", "design")
        os.makedirs(OUT, exist_ok=True)
    roster = B.ROUND4 if "--r4" in sys.argv else B.ROUND3 if "--r3" in sys.argv else B.ROUND2 if "--r2" in sys.argv else B.ALL
    tag = "_r4" if "--r4" in sys.argv else "_r3" if "--r3" in sys.argv else "_r2" if "--r2" in sys.argv else ""
    pick = args[0].lower() if args else ""
    rows = []
    for bot in roster:
        if pick and pick not in bot.name.lower():
            continue
        print(bot.name, "...", flush=True)
        r = run(bot)
        if not r:
            continue
        a, l = r["all"], r["last_12_months"]
        rows.append(dict(bot=r["name"], trades=a["trades"], per_mo=a["trades_per_month"], win=a["win_rate"],
                         PF=a["profit_factor"], avgR=a["avg_R"], net=a["net_pct"], cagr=a["cagr_pct"],
                         dd=a["max_dd_pct"], sharpe=a["sharpe"], l12_net=l.get("net_pct"), l12_dd=l.get("max_dd_pct"),
                         since=a["start"]))
        print("  ", rows[-1], flush=True)
    t = pd.DataFrame(rows)
    print(t.to_string(index=False))
    if not pick:
        t.to_csv(os.path.join(OUT, f"summary{tag}.csv"), index=False)
