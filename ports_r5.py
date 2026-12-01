"""Round 5: reused research ports (SPADES, GPS, Fib-RC, Seasons) plus an IB + Cam port, run on crypto 15m bars.
Each returns a raw trade list (market, side, et, xt, ep, xp, stop) for ledger.cost(). Rules: PREREGISTRATION_R5.md.
"""
import inspect, os, sys, textwrap
import numpy as np
import pandas as pd

import data as D

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SR = os.path.join(ROOT, "Strategy_Review")
for p in (os.path.join(SR, "harness"), os.path.join(SR, "FibRC"), os.path.join(SR, "SPADES"),
          os.path.join(SR, "research"), os.path.join(ROOT, "GPS", "research")):
    if p not in sys.path:
        sys.path.append(p)

def _harness():
    """Strategy_Review/harness/data.py clashes with mfp-bots/data.py: import the research modules with the harness
    one standing in as `data`, then put ours back."""
    import importlib, importlib.util
    if "harness_data" in sys.modules:
        return sys.modules["harness_data"]
    spec = importlib.util.spec_from_file_location("harness_data", os.path.join(SR, "harness", "data.py"))
    hd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hd)
    sys.modules["harness_data"] = hd
    mine = sys.modules.get("data")
    sys.modules["data"] = hd
    try:
        for m in ("evalkit", "tvsim", "fibrc", "stress"):
            importlib.import_module(m)
    finally:
        sys.modules["data"] = mine
    return hd


COINS = ["binance|BTCUSDT", "binance|ETHUSDT", "binance|SOLUSDT"]
TICK = 0.25 / 20_000
CT, NY = "America/Chicago", "America/New_York"
STEP = pd.Timedelta("15min")


def bars15(market, until=None):
    prov, coin = market.split("|", 1)
    df = D.bars(prov, coin, "15m")
    if until is not None:
        df = df[df.index < until]
    return df


def caps(df, tz):
    d = df.rename(columns=str.capitalize)[["Open", "High", "Low", "Close", "Volume"]].copy()
    d.index = d.index.tz_convert(tz)
    return d


def out(market, side, et, xt, ep, xp, stop, tag=""):
    return pd.DataFrame(dict(market=market, side=np.asarray(side, int), et=pd.to_datetime(et, utc=True),
                             xt=pd.to_datetime(xt, utc=True), ep=np.asarray(ep, float), xp=np.asarray(xp, float),
                             stop=np.asarray(stop, float), tag=tag))


# ---- SPADES ---------------------------------------------------------------------------------------
def spades(market, until=None):
    _harness()
    import stress
    b = caps(bars15(market, until), CT)
    stress.data.bars = lambda tag, tf: b
    stress.CACHE.clear()
    if not hasattr(stress, "run_x"):
        src = textwrap.dedent(inspect.getsource(stress.run))
        src = src.replace("def run(", "def run_x(")
        # record the exit time and the stop AT ENTRY (sl trails later; sizing must use the initial stop)
        src = src.replace('pos, sl, tp, ref = pend; ep = O; et = i; risk = abs(ref - sl)',
                          'pos, sl, tp, ref = pend; ep = O; et = i; risk = abs(ref - sl); sl0 = sl')
        src = src.replace('trades.append((D["idx"][et], pos, ep, px, risk))',
                          'trades.append((D["idx"][et], pos, ep, px, risk, D["idx"][i], sl0))')
        assert "sl0 = sl" in src and "sl0))" in src
        src = src.replace('columns=["et", "dir", "ep", "xp", "risk_pts"]',
                          'columns=["et", "dir", "ep", "xp", "risk_pts", "xt", "sl"]')
        exec(compile(src, "spades_x", "exec"), stress.__dict__)
    t = stress.run_x("X", {})
    return out(market, t.dir, t.et, t.xt, t.ep, t.xp, t.sl, "SPADES")


# ---- GPS ------------------------------------------------------------------------------------------
def gps(market, until=None):
    import core, signals, sim
    d = bars15(market, until)[["open", "high", "low", "close", "volume"]]
    h1 = d.resample("1h", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
    d1 = d.resample("1D", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
    tables = {p: core.period_table(h1, p) for p in ("D", "W", "M", "Q")}
    tables["Y"] = core.period_table(d1, "Y")
    s = signals.compute(d, tables)
    tag = "X"
    sim.TICK[tag] = float(np.nanmedian(d.close)) * TICK
    sim.COST[tag] = 0.0
    t = sim.run(s, tag)
    if not len(t):
        return out(market, [], [], [], [], [], [])
    xp = [sum(q * px for q, px, _ in ex) / sum(q for q, _, _ in ex) for ex in t.exits]
    idx = s["idx"]
    return out(market, t.side, idx[t.bar.values], idx[t.exit_bar.values], t.entry, xp,
               t.entry - t.side * t.risk, "GPS")


# ---- Fib-RC ---------------------------------------------------------------------------------------
def fibrc(market, until=None):
    HD = _harness()
    import fibrc as F, tvsim
    raw = bars15(market, until)
    b = caps(raw, CT)
    b.index = b.index.tz_localize(None)        # wall-clock CT: crypto trades through the DST hour, futures don't
    P = F.SCRIPT_DEFAULTS
    tick = float(np.nanmedian(b.Close)) * TICK
    hdir = F.htf_dir(b, "X", "15m", "15m", P["htfLen"], htf_bars=b)
    sig = F.signals(b, P, hdir, tick=tick)
    day = HD.trade_day(b.index)
    sess = F.session_ok(b.index, P)
    t = tvsim.simulate(b, day, sess, sig, tick=tick, pv=1.0, cost=dict(comm_side=0.0, slip_ticks=0, slip_on_limit=False),
                       sizing="fixed", fixed_qty=1, close_eos=P["closeEos"], halt=False,
                       max_trades_day=P["maxTradesDay"], capital=1e12)
    if not len(t):
        return out(market, [], [], [], [], [], [])
    # process_orders_on_close: the fill is at the signal bar's close, i.e. the end of bar `et`
    u = raw.index
    return out(market, t.dir, u[t.ei.values] + STEP, u[t.xi.values], t.ep, t.xp, t.ep - t.dir * t.risk_pts, "FibRC")


# ---- Seasons --------------------------------------------------------------------------------------
def _yahoo_close(sym, name):
    """Daily closes from Yahoo, cached in data/close_<name>_1d.pkl, indexed by naive trading date."""
    import json, time, urllib.request
    p = os.path.join(D.DATA, f"close_{name}_1d.pkl")
    if os.path.exists(p) and time.time() - os.path.getmtime(p) < 6 * 3600:
        return pd.read_pickle(p)
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}"
           f"?period1={int(pd.Timestamp('2010-01-01', tz='UTC').timestamp())}&period2={int(time.time())}&interval=1d")
    r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))
    r = r["chart"]["result"][0]
    tz = r["meta"]["exchangeTimezoneName"]
    idx = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(tz).normalize().tz_localize(None)
    s = pd.Series(r["indicators"]["quote"][0]["close"], index=idx, dtype=float).dropna()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    s.to_pickle(p)
    return s


def seasons(market, until=None):
    import season, seasons_port
    season._d = lambda t: _yahoo_close({"NDX": "^NDX", "SPX": "^GSPC", "VIX": "^VIX"}[t], t)
    b = caps(bars15(market, until), NY)
    t = seasons_port.run(b, "NQ")
    if not len(t):
        return out(market, [], [], [], [], [], [])
    xp = t.ep + t.gross_pts * t.dir
    # positions are taken and closed at bar closes
    return out(market, t.dir, pd.to_datetime(t.et) + STEP, pd.to_datetime(t.xt) + STEP, t.ep, xp, np.nan, "Seasons")


# ---- IB + Cam Pivots (= MamaWick Strat) -----------------------------------------------------------
def ibcam(market, until=None):
    """IBCam_VPlus1 / IB_Cam_Pivots_Strategy defaults, following Hyperprop/test/ibcam_ref.py: grade >= 2 setups
    (Camarilla H3/L3 fade and IB fade, before 13:00 NY), half at T1, half at T3, BE after T1, lock T1 after T2,
    flat on the bar that crosses 15:55 NY. Entries fill at the signal bar's close."""
    d = bars15(market, until)
    o, h, l, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    ny = d.index.tz_convert(NY)
    tod = np.asarray(ny.hour * 60 + ny.minute)
    tcl = tod + 15
    td = pd.Index((ny + pd.Timedelta(hours=6)).date)      # trade day: session opening 18:00 NY
    g = pd.DataFrame({"h": h, "l": l, "c": c, "td": td}).groupby("td").agg(h=("h", "max"), l=("l", "min"), c=("c", "last"))
    prev = g.shift(1).reindex(td)
    pH, pL, pC = prev.h.to_numpy(), prev.l.to_numpy(), prev.c.to_numpy()
    IB, SIG, FLAT, CUT = (570, 630), (570, 900), 955, 780
    rows = []
    ibH = ibL = np.nan
    ibDone = wasIB = wasSig = False
    tDir = 0
    camInside = False; camArmS = camArmL = True; camNS = camNL = 0
    exHi = exLo = np.nan
    for i in range(len(c)):
        if i == 0 or td[i] != td[i - 1]:
            ibDone = False; camInside = False; camArmS = camArmL = True; camNS = camNL = 0
            exHi = exLo = np.nan
        r = pH[i] - pL[i]
        H3, H4, L3, L4 = pC[i] + r * 1.1 / 4, pC[i] + r * 1.1 / 2, pC[i] - r * 1.1 / 4, pC[i] - r * 1.1 / 2
        ibIn = IB[0] <= tod[i] < IB[1]
        ibStart, ibEnd = ibIn and not wasIB, (not ibIn) and wasIB
        wasIB = ibIn
        if ibStart:
            ibH, ibL, ibDone = h[i], l[i], False
        elif ibIn:
            ibH, ibL = max(ibH, h[i]), min(ibL, l[i])
        ibM, ibR = (ibH + ibL) / 2, ibH - ibL
        if ibEnd and not np.isnan(ibH):
            ibDone = True
        sigWin = SIG[0] <= tod[i] < SIG[1]
        winStart = sigWin and not wasSig
        wasSig = sigWin
        if winStart:
            camInside = np.isfinite(pC[i]) and L3 < o[i] < H3
        early = tod[i] < CUT
        cl = c[i]; buf = cl * 0.00007; minr = 12 * TICK * cl
        can = sigWin and not winStart and np.isfinite(pC[i])
        best = None

        def offer(dr, kind, st, t1, t2, t3):
            nonlocal best
            if abs(cl - st) >= minr and (st - cl) * dr < 0 and (t1 - cl) * dr > 0 and early and best is None:
                best = (dr, kind, st, t1, t2, t3)
        if can:
            if camInside:
                if h[i] >= H3 and cl < H3 and camArmS:
                    camArmS = False; camNS += 1; offer(-1, 1, H4, pC[i], L3, L4)
                elif cl >= H3 + 0.25 * (H4 - H3) and camNS > 0 and not camArmS:
                    camArmS = True
                if l[i] <= L3 and cl > L3 and camArmL:
                    camArmL = False; camNL += 1; offer(1, 1, L4, pC[i], H3, H4)
                elif cl <= L3 - 0.25 * (H4 - H3) and camNL > 0 and not camArmL:
                    camArmL = True
            if ibDone and not np.isnan(ibH):
                if h[i] > ibH: exHi = h[i] if np.isnan(exHi) else max(exHi, h[i])
                if l[i] < ibL: exLo = l[i] if np.isnan(exLo) else min(exLo, l[i])
                if not np.isnan(exHi) and cl < ibH:
                    if cl > ibM: offer(-1, 2, exHi + buf, ibM, ibL, ibL - 0.5 * ibR)
                    exHi = np.nan
                if not np.isnan(exLo) and cl > ibL:
                    if cl < ibM: offer(1, 2, exLo - buf, ibM, ibH, ibH + 0.5 * ibR)
                    exLo = np.nan
        flatNow = tod[i] < FLAT <= tcl[i]
        if tDir != 0 and i > tBar:
            dr = tDir; ext = h[i] if dr > 0 else l[i]
            sHit = l[i] <= tStp if dr > 0 else h[i] >= tStp
            sFst = (o[i] - l[i] <= h[i] - o[i]) if dr > 0 else (h[i] - o[i] <= o[i] - l[i])
            sPx = min(o[i], tStp) if dr > 0 else max(o[i], tStp)
            done = False
            if not (sHit and sFst):
                if q1 > 0 and (ext - tT1) * dr >= 0: tReal += q1 * (tT1 - tEnt) * dr; q1 = 0; tHit1 = True
                if q3 > 0 and (ext - tG3) * dr >= 0: tReal += q3 * (tG3 - tEnt) * dr; q3 = 0
                if tHit1 and not tHit2 and (ext - tT2) * dr >= 0: tHit2 = True
            if q1 + q3 > 0 and sHit:
                tReal += (q1 + q3) * (sPx - tEnt) * dr; q1 = q3 = 0; done = True
            elif q1 + q3 <= 0:
                done = True
            elif flatNow:
                tReal += (q1 + q3) * (cl - tEnt) * dr; q1 = q3 = 0; done = True
            else:
                if tHit1 and (tEnt - tStp) * dr > 0: tStp = tEnt
                if tHit2 and q3 > 0 and (tT1 - tStp) * dr > 0: tStp = tT1
            if done:
                rows.append((dr, d.index[tBar] + STEP, d.index[i] + STEP, tEnt, tEnt + dr * tReal, tStp0))
                tDir = 0
        if best is not None and tDir == 0 and not flatNow:
            dr, kind, st, t1, t2, t3 = best
            tDir, tEnt, tStp, tStp0, tT1, tT2, tG3 = dr, cl, st, st, t1, t2, t3
            tBar, tHit1, tHit2, q1, q3, tReal = i, False, False, 0.5, 0.5, 0.0
    if not rows:
        return out(market, [], [], [], [], [], [])
    a = list(zip(*rows))
    return out(market, a[0], a[1], a[2], a[3], a[4], a[5], "IBCam")


LEDGER_R5 = {"SPADES": spades, "GPS": gps, "Fib-RC": fibrc, "Seasons": seasons, "IB + Cam Pivots": ibcam}
