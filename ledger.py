"""Costs a trade list from a reused research port the same way engine.py costs a bot (round 5).

trades: DataFrame with market, side (+1/-1), et, xt (fill times, UTC), ep, xp (raw fill prices), stop (initial
stop price, NaN = no stop). Returns (trades with qty/fees/funding/net/R, equity curve on closed trades).
"""
import numpy as np
import pandas as pd

import engine as E

F8 = 8 * 3600 * 10 ** 9


def cost(trades, equity=100_000.0, risk=0.01, notional=1 / 3, cap=3.0):
    t = trades.sort_values("et").reset_index(drop=True).copy()
    t["et"] = pd.to_datetime(t.et, utc=True)
    t["xt"] = pd.to_datetime(t.xt, utc=True)
    closed = []                       # (exit time, net) of trades already booked
    rows = []
    for r in t.itertuples():
        eq = equity + sum(n for x, n in closed if x <= r.et)
        if eq <= 0:
            break
        has_stop = np.isfinite(r.stop) and abs(r.ep - r.stop) > 0
        qty = eq * risk / abs(r.ep - r.stop) if has_stop else eq * notional / r.ep
        qty = min(qty, eq * cap / r.ep)
        en = r.ep * (1 + r.side * E.SLIP_BPS / 1e4)
        ex = r.xp * (1 - r.side * E.SLIP_BPS / 1e4)
        fees = qty * (r.ep + r.xp) * E.fee_bps(r.market) / 1e4
        nf = int(r.xt.value // F8) - int(r.et.value // F8)
        fund = nf * r.side * qty * r.ep * E.FUNDING_8H if E.pays_funding(r.market) else 0.0
        gross = r.side * qty * (ex - en)
        net = gross - fees - fund
        rows.append(dict(market=r.market, side=r.side, entry_time=r.et, exit_time=r.xt, entry=en, exit=ex, qty=qty,
                         gross=gross, fees=fees, funding=fund, net=net,
                         R=net / (qty * abs(r.ep - r.stop)) if has_stop else np.nan,
                         tag=getattr(r, "tag", ""), why=getattr(r, "why", "")))
        closed.append((r.xt, net))
    out = pd.DataFrame(rows)
    if not len(out):
        idx = pd.date_range(t.et.min() if len(t) else "2020-01-01", periods=2, freq="1D", tz="UTC")
        return out, pd.Series(equity, index=idx)
    pnl = out.groupby(out.exit_time.dt.floor("1D")).net.sum()
    days = pd.date_range(out.entry_time.min().floor("1D"), out.exit_time.max().floor("1D"), freq="1D")
    curve = equity + pnl.reindex(days, fill_value=0.0).cumsum()
    return out, curve
