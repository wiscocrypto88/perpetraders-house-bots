"""Bar-by-bar engine shared by the backtester and the live runner.

A bot sees closed bars only. At each bar close it returns orders; the backtester fills them at the
next bar's open (the live runner sends them as market orders right after the close, which is the same thing).
Stops and targets are resting orders: they fill inside a bar, at the stop/target or at the open if the bar
gaps through it. When a bar touches both, the stop is assumed to fill first (the pessimistic choice).

Costs, from live MFP quotes on 2026-11-27: taker fee 3 bps a side on crypto, 0.5 on metals, 0.25 on
forex and indices, plus SLIP_BPS of slippage a side. Crypto perps also pay funding: longs pay
FUNDING_8H (Binance's 0.01% base rate) every 8 hours and shorts receive it.
"""
from dataclasses import dataclass, field
import math
import numpy as np
import pandas as pd

FEE_BPS = {"binance": 3.0}
FEE_BPS_METAL = 0.5
FEE_BPS_OTHER = 0.25
SLIP_BPS = 1.0
FUNDING_8H = 0.0001
F8 = 8 * 3600 * 10**9      # 8 hours in ns
METALS = {"XAUUSDT", "XAGUSDT", "XPTUSDT", "XPDUSDT", "COPPERUSDT"}


FEE_MULT = 1.0             # 0.5 = MFP's half-price-fees add-on (fee_compare.py)


def fee_bps(market):
    provider, coin = market.split("|", 1)
    if coin in METALS:
        return FEE_BPS_METAL * FEE_MULT
    return FEE_BPS.get(provider, FEE_BPS_OTHER) * FEE_MULT


def pays_funding(market):
    """Crypto perps and the index perps (hyperliquid / composite / ostium) charge funding; metals and forex don't here."""
    provider, coin = market.split("|", 1)
    if provider == "binance":
        return coin not in METALS
    return provider in ("hyperliquid", "composite", "ostium")


@dataclass
class Order:
    market: str
    action: str                 # "open", "close", "stop" (move stop), "target" (move target)
    side: int = 0               # +1 long, -1 short (open only)
    stop: float = None          # protective stop price
    target: float = None        # take-profit price
    risk: float = None          # share of equity lost if the stop is hit (sizes the trade)
    notional: float = None      # or: position value as a share of equity (no-stop bots)
    tag: str = ""


@dataclass
class Position:
    market: str
    side: int
    qty: float
    entry: float
    entry_time: object
    stop: float = None
    target: float = None
    init_stop: float = None
    fees: float = 0.0
    funding: float = 0.0
    tag: str = ""
    bars: int = 0
    state: dict = field(default_factory=dict)


class Book:
    """What a bot can see about its own account: equity and open positions."""

    def __init__(self, equity):
        self.cash = equity
        self.positions = {}
        self.equity = equity

    def pos(self, market):
        return self.positions.get(market)


def size_for(order, price, equity, max_lev):
    if order.notional is not None:
        qty = equity * order.notional / price
    else:
        dist = abs(price - order.stop)
        if dist <= 0:
            return 0.0
        qty = equity * order.risk / dist
    return min(qty, equity * max_lev / price)


def backtest(bot, frames, equity=100_000.0, max_lev=None, start=None):
    """frames: {market: DataFrame(open, high, low, close, ...)} on one timeframe.
    Returns (trades DataFrame, equity Series)."""
    max_lev = max_lev or {}
    idx = sorted(set().union(*[f.index for f in frames.values()]))
    idx = pd.DatetimeIndex(idx)
    cols = {m: {c: f[c].reindex(idx).to_numpy() for c in ("open", "high", "low", "close")} for m, f in frames.items()}
    prep = bot.prepare({m: f.reindex(idx) for m, f in frames.items()})
    book = Book(equity)
    pending, trades, curve = [], [], np.empty(len(idx))
    step_h = (idx[1] - idx[0]).total_seconds() / 3600 if len(idx) > 1 else 1
    start_i = idx.searchsorted(pd.Timestamp(start, tz="UTC")) if start else 0

    def close_pos(p, price, t, why):
        fb = fee_bps(p.market) + SLIP_BPS
        px = price * (1 - p.side * SLIP_BPS / 1e4)
        fee = abs(p.qty) * price * fee_bps(p.market) / 1e4
        pnl = p.side * p.qty * (px - p.entry)
        book.cash += pnl - fee
        p.fees += fee
        risk_usd = p.qty * abs(p.entry - p.init_stop) if p.init_stop else None
        net = pnl - p.fees - p.funding
        trades.append(dict(market=p.market, side=p.side, entry_time=p.entry_time, exit_time=t, entry=p.entry,
                           exit=px, qty=p.qty, gross=pnl, fees=p.fees, funding=p.funding, net=net,
                           R=net / risk_usd if risk_usd else np.nan, bars=p.bars, tag=p.tag, why=why))
        del book.positions[p.market]

    for i, t in enumerate(idx):
        # 0) funding every 8 hours (00, 08, 16 UTC), on positions held since the previous bar: every funding
        #    time passed since then is charged, so daily bars pay 3 a day and weekend gaps are not free
        n_fund = int(t.value // F8) - int(idx[i - 1].value // F8) if i else 0
        if n_fund > 0:
            for m, p in book.positions.items():
                if pays_funding(m):
                    px = cols[m]["open"][i]
                    if not np.isfinite(px):           # no bar for this market right now: use its last price
                        px = p.state.get("last", p.entry)
                    f = n_fund * p.side * p.qty * px * FUNDING_8H
                    p.funding += f
                    book.cash -= f
        # 1) fill orders decided at the previous close, at this bar's open
        for o in pending:
            c = cols[o.market]
            op = c["open"][i]
            if not np.isfinite(op):
                continue
            p = book.pos(o.market)
            if o.action == "close" and p:
                close_pos(p, op, t, o.tag or "signal")
            elif o.action == "open" and not p:
                px = op * (1 + o.side * SLIP_BPS / 1e4)
                if o.stop is not None and (o.stop - px) * o.side >= 0:
                    continue          # gapped through the stop: skip the trade
                qty = size_for(o, px, book.equity, max_lev.get(o.market, 2))
                if qty <= 0:
                    continue
                fee = qty * op * fee_bps(o.market) / 1e4
                book.cash -= fee
                book.positions[o.market] = Position(o.market, o.side, qty, px, t, o.stop, o.target, o.stop,
                                                    fees=fee, tag=o.tag)
            elif o.action == "stop" and p:
                p.stop = o.stop
            elif o.action == "target" and p:
                p.target = o.target
        pending = []
        # 2) resting stops / targets inside this bar
        for m, p in list(book.positions.items()):
            c = cols[m]
            op, hi, lo = c["open"][i], c["high"][i], c["low"][i]
            if not np.isfinite(op):
                continue
            p.bars += 1
            if p.stop is not None and ((p.side > 0 and lo <= p.stop) or (p.side < 0 and hi >= p.stop)):
                fill = min(op, p.stop) if p.side > 0 else max(op, p.stop)
                close_pos(p, fill, t, "stop")
            elif p.target is not None and ((p.side > 0 and hi >= p.target) or (p.side < 0 and lo <= p.target)):
                fill = max(op, p.target) if p.side > 0 else min(op, p.target)
                close_pos(p, fill, t, "target")
        # 4) mark to market
        eq = book.cash
        for m, p in book.positions.items():
            cl = cols[m]["close"][i]
            if np.isfinite(cl):
                p.state["last"] = cl
            eq += p.side * p.qty * (p.state.get("last", p.entry) - p.entry)
        book.equity = eq
        curve[i] = eq
        # 5) the bot decides at the close
        if i >= start_i:
            pending = bot.decide(i, t, prep, book) or []
    for m, p in list(book.positions.items()):
        close_pos(p, p.state.get("last", p.entry), idx[-1], "end of test")
    return pd.DataFrame(trades), pd.Series(curve, index=idx)


# ---- indicators (all causal: value at bar i uses bars <= i) ---------------------------------
def ema(s, n):
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def sma(s, n):
    return s.rolling(n, min_periods=n).mean()


def atr(df, n=14):
    pc = df.close.shift()
    tr = pd.concat([df.high - df.low, (df.high - pc).abs(), (df.low - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def rsi(s, n):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def adx(df, n=14):
    up, dn = df.high.diff(), -df.low.diff()
    pdm = up.where((up > dn) & (up > 0), 0.0)
    ndm = dn.where((dn > up) & (dn > 0), 0.0)
    a = atr(df, n)
    pdi = 100 * pdm.ewm(alpha=1 / n, adjust=False, min_periods=n).mean() / a
    ndi = 100 * ndm.ewm(alpha=1 / n, adjust=False, min_periods=n).mean() / a
    dx = 100 * (pdi - ndi).abs() / (pdi + ndi).replace(0, np.nan)
    return dx.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def resample(df, rule):
    """Higher-timeframe bars, stamped at their CLOSE so a 4h bar is only visible once it has finished."""
    r = df.resample(rule, label="right", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
    return r


def htf(series_on_htf, index):
    """Align a higher-timeframe series (stamped at bar close) onto a lower timeframe index.
    A lower bar that closes at time T sees the HTF value whose close time <= T."""
    step = index[1] - index[0]
    s = series_on_htf.copy()
    s.index = s.index - step          # value becomes usable on the LTF bar that closes at the HTF close
    return s.reindex(index, method="ffill")
