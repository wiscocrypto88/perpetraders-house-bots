"""Round 5 engine bots (rules fixed in PREREGISTRATION_R5.md before any run)."""
from dataclasses import replace

import numpy as np
import pandas as pd

import bots as B
import data_extra as DX
from bots import Bot, BTC, ETH, SOL, RISK, arr, ok
from engine import Order, ema, sma, atr, rsi

NY = "America/New_York"
COINS = [BTC, ETH, SOL]
TICK = 0.25 / 20_000          # one NQ tick as a fraction of price


def rma(x, n):
    return pd.Series(x).ewm(alpha=1 / n, adjust=False).mean()


def ny_minutes(idx):
    t = idx.tz_convert(NY)
    return np.asarray(t.hour * 60 + t.minute), t


# ---- A. half size ------------------------------------------------------------------------------
class HalfSize(Bot):
    def __init__(self, inner):
        self.inner = inner
        self.name = inner.name + " (Half Size)"
        self.blurb = inner.blurb + " Half the usual position size."
        self.rules = list(inner.rules) + ["Every position is half the size of the original bot's."]
        self.markets, self.tf, self.cap = inner.markets, inner.tf, inner.cap

    def prepare(self, frames):
        return self.inner.prepare(frames)

    def decide(self, i, t, prep, book):
        out = []
        for o in self.inner.decide(i, t, prep, book) or []:
            if o.action == "open":
                o = replace(o, notional=o.notional * 0.5 if o.notional is not None else None,
                            risk=o.risk * 0.5 if o.risk is not None else None)
            out.append(o)
        return out


# ---- B. Nasdaq Lead -----------------------------------------------------------------------------
class NasdaqLead(Bot):
    name = "Nasdaq Lead"
    blurb = "After a big Nasdaq day, holds crypto overnight in the same direction."
    rules = ["15m bars, BTC ETH SOL. At the 16:00 New York close, if the Nasdaq 100 rose more than 1% that day go long; "
             "if it fell more than 1% go short.",
             "Exit at 09:30 New York on the next stock trading day (weekends are held). A third of the account per coin."]
    markets = COINS
    tf = "15m"
    cap = 1.0

    def prep1(self, df):
        ndx = DX.yahoo_bars("composite|XYZ100").close
        ret = ndx.pct_change()
        close_at = df.index + pd.Timedelta("15min")
        mins, t = ny_minutes(close_at)
        day = pd.DatetimeIndex(t.date).tz_localize("UTC")
        r = ret.reindex(day).to_numpy()
        trading = np.isfinite(r)
        sig = np.where((mins == 960) & trading, np.where(r > 0.01, 1, np.where(r < -0.01, -1, 0)), 0)
        is_open = (mins == 570) & pd.Index(day).isin(ndx.index)
        return dict(sig=sig, exit=np.asarray(is_open))

    def decide1(self, m, i, t, x, p, book):
        if p:
            return [Order(m, "close", tag="09:30 NY")] if x["exit"][i] else []
        s = int(x["sig"][i])
        return [Order(m, "open", s, notional=1 / 3, tag="Nasdaq day")] if s else []


# ---- C1. DMI / ADX --------------------------------------------------------------------------------
class DmiAdx(Bot):
    name = "DMI/ADX Trend"
    blurb = "Wisco's DMI/ADX Trend Dashboard strategy: trades DI crossovers inside strong, scored trends."
    rules = ["15m bars, BTC ETH SOL. Long when +DI crosses above -DI with ADX >= 20, DI spread > 10 and the close above "
             "the 50 EMA (short: mirror).",
             "Stop 2 ATR(14). Exit when ADX falls 30% from its peak since entry. 5-bar wait after an exit.",
             "Risk 1% x trend score (0.5x weak, 1x medium, 1.5x strong)."]
    markets = COINS
    tf = "15m"

    def prepare(self, frames):
        self._had, self._exit = {}, {}
        return super().prepare(frames)

    def prep1(self, df):
        h, l, c = df.high, df.low, df.close
        up, dn = h.diff(), -l.diff()
        pdm = np.where((up > dn) & (up > 0), up, 0.0)
        mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
        tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
        trur = rma(tr.to_numpy(), 14).to_numpy()
        dip = 100 * rma(pdm, 14).to_numpy() / trur
        dim = 100 * rma(mdm, 14).to_numpy() / trur
        s = dip + dim
        adx = 100 * rma(np.abs(dip - dim) / np.where(s == 0, 1, s), 14).to_numpy()
        e = ema(c, 50).to_numpy()
        a = atr(df).to_numpy()
        cc = c.to_numpy()
        state = np.sign(cc - e)
        state = pd.Series(np.where(state == 0, np.nan, state)).ffill().fillna(0).to_numpy()
        spread = np.abs(dip - dim)
        adxs = adx - np.r_[np.full(3, np.nan), adx[:-3]]
        es = (e - np.r_[np.full(5, np.nan), e[:-5]]) / np.r_[np.full(5, np.nan), e[:-5]] * 100
        score = (np.minimum(adx / 40, 1) * 30 + np.minimum(spread / 30, 1) * 20
                 + np.where(adxs > 0, np.minimum(adxs / 5, 1), 0) * 25
                 + np.clip(np.where(state == 1, es, np.where(state == -1, -es, 0)) / 2, 0, 1) * 25)
        mult = np.where(score >= 70, 1.5, np.where(score >= 45, 1.0, 0.5))
        okr = (adx >= 20) & (spread > 10)
        xup = (dip > dim) & (np.r_[np.nan, dip[:-1]] <= np.r_[np.nan, dim[:-1]])
        xdn = (dip < dim) & (np.r_[np.nan, dip[:-1]] >= np.r_[np.nan, dim[:-1]])
        return dict(c=cc, a=a, adx=adx, mult=mult, L=xup & okr & (cc > e), S=xdn & okr & (cc < e))

    def decide1(self, m, i, t, x, p, book):
        if p is None and self._had.get(m):
            self._exit[m] = i
        self._had[m] = p is not None
        c, a, adx = x["c"][i], x["a"][i], x["adx"][i]
        if not ok(c, a, adx):
            return []
        out = []
        if p:
            pk = p.state["peak"] = max(p.state.get("peak", adx), adx)
            if pk > 0 and (pk - adx) / pk >= 0.30:
                self._had[m] = False
                self._exit[m] = i
                return [Order(m, "close", tag="ADX decay")]
        cool = i - self._exit.get(m, -10 ** 9) >= 5
        side = 1 if x["L"][i] else -1 if x["S"][i] else 0
        if side and cool and (not p or p.side != side):
            if p:
                out.append(Order(m, "close", tag="reverse"))
            out.append(Order(m, "open", side, stop=c - side * 2 * a, risk=RISK * x["mult"][i], tag="DI cross"))
        return out


# ---- C2. The Lion ---------------------------------------------------------------------------------
def halftrend(h, l, c, amp=2):
    n = len(c)
    out = np.full(n, np.nan)
    trend = nxt = 0
    maxlow, minhigh = l[0], h[0]
    up = down = np.nan
    hs = pd.Series(h).rolling(amp, min_periods=1)
    hi_p, lo_p = hs.max().to_numpy(), pd.Series(l).rolling(amp, min_periods=1).min().to_numpy()
    hma_, lma_ = pd.Series(h).rolling(amp).mean().to_numpy(), pd.Series(l).rolling(amp).mean().to_numpy()
    prev_trend = None
    for i in range(n):
        pl = l[i - 1] if i else l[i]
        ph = h[i - 1] if i else h[i]
        if nxt == 1:
            maxlow = max(lo_p[i], maxlow)
            if hma_[i] < maxlow and c[i] < pl:
                trend, nxt, minhigh = 1, 0, hi_p[i]
        else:
            minhigh = min(hi_p[i], minhigh)
            if lma_[i] > minhigh and c[i] > ph:
                trend, nxt, maxlow = 0, 1, lo_p[i]
        if trend == 0:
            if prev_trend is not None and prev_trend != 0:
                up = down
            else:
                up = maxlow if np.isnan(up) else max(maxlow, up)
        else:
            if prev_trend is not None and prev_trend != 1:
                down = up
            else:
                down = minhigh if np.isnan(down) else min(minhigh, down)
        out[i] = up if trend == 0 else down
        prev_trend = trend
    return out


def psar(h, l, start=0.02, inc=0.02, mx=0.2):
    n = len(h)
    out = np.full(n, np.nan)
    if n < 2:
        return out
    up = h[1] >= h[0]
    sar = l[0] if up else h[0]
    ep = h[1] if up else l[1]
    af = start
    out[1] = sar
    for i in range(2, n):
        sar = sar + af * (ep - sar)
        if up:
            sar = min(sar, l[i - 1], l[i - 2])
            if l[i] < sar:
                up, sar, ep, af = False, ep, l[i], start
            elif h[i] > ep:
                ep, af = h[i], min(af + inc, mx)
        else:
            sar = max(sar, h[i - 1], h[i - 2])
            if h[i] > sar:
                up, sar, ep, af = True, ep, h[i], start
            elif l[i] < ep:
                ep, af = l[i], min(af + inc, mx)
        out[i] = sar
    return out


class Lion(Bot):
    name = "The Lion"
    blurb = "Wisco's Lion strategy: HalfTrend, PSAR and StochRSI all agree, in the New York session."
    rules = ["15m bars, BTC ETH SOL. BUY when the close is above the HalfTrend line and the PSAR dot, StochRSI K > D and "
             "the candle is green, with no such bar in the 9 before it (SELL: mirror).",
             "Entries 09:30-15:30 New York. Stop at the PSAR dot, target 2R, everything closed at 16:00. Risk 1%."]
    markets = COINS
    tf = "15m"

    def prep1(self, df):
        o, h, l, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
        ht = halftrend(h, l, c)
        ps = psar(h, l)
        r = rsi(df.close, 14)
        lo, hi = r.rolling(14).min(), r.rolling(14).max()
        st = 100 * (r - lo) / (hi - lo)
        k = st.rolling(3).mean()
        d = k.rolling(3).mean()
        k, d = k.to_numpy(), d.to_numpy()
        upw = (c > ht) & (ps < c) & (o < c) & (k > d)
        dnw = (c < ht) & (ps > c) & (o > c) & (k < d)

        def quiet(w):
            prev = pd.Series(w.astype(float)).shift(1).rolling(9, min_periods=1).max().fillna(0).to_numpy()
            return w & (prev == 0)
        buy = quiet(upw)
        sell = quiet(dnw) & ~buy
        mins, _ = ny_minutes(df.index)
        win = (mins >= 570) & (mins < 930)
        flat = (mins < 955) & (mins + 15 >= 955)
        return dict(c=c, ps=ps, buy=buy & win & ~flat, sell=sell & win & ~flat, flat=flat)

    def decide1(self, m, i, t, x, p, book):
        if p:
            return [Order(m, "close", tag="16:00")] if x["flat"][i] else []
        side = 1 if x["buy"][i] else -1 if x["sell"][i] else 0
        c, ps = x["c"][i], x["ps"][i]
        if not side or not ok(c, ps):
            return []
        stop = ps - side * TICK * c
        rk = (c - stop) * side
        if rk < 4 * TICK * c:
            return []
        return [Order(m, "open", side, stop=stop, target=c + side * 2 * rk, risk=RISK, tag="Lion signal")]


# ---- C3. Ichimoku "The Strategy": Price X Kumo -------------------------------------------------
class IchimokuKumo(Bot):
    name = "Ichimoku Kumo"
    blurb = "Wisco's Ichimoku strategy on its default signal: long above the cloud, short below it."
    rules = ["15m bars, BTC ETH SOL. Ichimoku 9/26/52. Long while the close is above the cloud, short while below; "
             "inside the cloud the position is kept. Always in once started; reverses on the other side.",
             "No stop. A third of the account per coin."]
    markets = COINS
    tf = "15m"
    cap = 1.0

    def prep1(self, df):
        h, l, c = df.high, df.low, df.close
        tk = (l.rolling(9).min() + h.rolling(9).max()) / 2
        kj = (l.rolling(26).min() + h.rolling(26).max()) / 2
        sb = (l.rolling(52).min() + h.rolling(52).max()) / 2
        sa = (tk + kj) / 2
        a25, b25 = sa.shift(25), sb.shift(25)
        top, bot = np.fmax(a25, b25), np.fmin(a25, b25)
        top[a25.isna() | b25.isna()] = np.nan
        bot[a25.isna() | b25.isna()] = np.nan
        cc = c.to_numpy()
        want = np.where(cc > top.to_numpy(), 1, np.where(cc < bot.to_numpy(), -1, 0))
        return dict(want=want)

    def decide1(self, m, i, t, x, p, book):
        w = int(x["want"][i])
        if not w or (p and p.side == w):
            return []
        out = [Order(m, "close", tag="cloud flip")] if p else []
        return out + [Order(m, "open", w, notional=1 / 3, tag="price vs cloud")]


# ---- C9. Sweep -> CISD ----------------------------------------------------------------------------
class SweepCisd(Bot):
    name = "Sweep CISD"
    blurb = "Wisco's 9:30-11:00 model: a sweep of a key level, then a change in state of delivery."
    rules = ["15m bars, BTC ETH SOL, 09:30-11:00 New York. A bar that trades through the midnight open, previous day "
             "high/low, Asia high/low or London high/low and closes back through it arms the setup.",
             "Entry: the first close beyond the CISD level (highest open of the bearish run into the low; mirrored for "
             "shorts) before 11:00. Stop 1 tick past the sweep extreme, target 2R, flat at 16:00. Risk 1%."]
    markets = COINS
    tf = "15m"

    def prep1(self, df):
        o, h, l, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
        mins, t = ny_minutes(df.index)
        day = pd.Index(t.date)
        n = len(c)
        L, S = np.zeros(n, bool), np.zeros(n, bool)
        stopL, stopS = np.full(n, np.nan), np.full(n, np.nan)
        flat = mins == 945
        g = pd.DataFrame({"h": h, "l": l, "o": o, "m": mins, "d": day})
        dh = g.groupby("d").h.max()
        dl = g.groupby("d").l.min()
        pdh, pdl = dh.shift(1).reindex(day).to_numpy(), dl.shift(1).reindex(day).to_numpy()
        mo = g[g.m == 0].groupby("d").o.first().reindex(day).to_numpy()
        lon = g[(g.m >= 120) & (g.m < 300)].groupby("d")
        lonH, lonL = lon.h.max().reindex(day).to_numpy(), lon.l.min().reindex(day).to_numpy()
        asia = g[g.m >= 1200].groupby("d")
        asH, asL = asia.h.max().shift(1).reindex(day).to_numpy(), asia.l.min().shift(1).reindex(day).to_numpy()
        cur = None
        used = set()
        armL = armS = None            # (cisd level, sweep extreme)
        for i in range(n):
            if day[i] != cur:
                cur, used, armL, armS = day[i], set(), None, None
            if not (570 <= mins[i] < 660):
                continue
            for nm, lv in (("mo", mo[i]), ("pdl", pdl[i]), ("asl", asL[i]), ("lonl", lonL[i])):
                if np.isfinite(lv) and ("L", nm) not in used and l[i] < lv < c[i]:
                    used.add(("L", nm))
                    j = i if c[i] < o[i] else i - 1
                    top = -np.inf
                    while j >= 0 and c[j] < o[j]:
                        top = max(top, o[j]); j -= 1
                    if np.isfinite(top):
                        ext = l[i] if armL is None else min(l[i], armL[1])
                        armL = (top, ext)
            for nm, lv in (("mo", mo[i]), ("pdh", pdh[i]), ("ash", asH[i]), ("lonh", lonH[i])):
                if np.isfinite(lv) and ("S", nm) not in used and h[i] > lv > c[i]:
                    used.add(("S", nm))
                    j = i if c[i] > o[i] else i - 1
                    bot = np.inf
                    while j >= 0 and c[j] > o[j]:
                        bot = min(bot, o[j]); j -= 1
                    if np.isfinite(bot):
                        ext = h[i] if armS is None else max(h[i], armS[1])
                        armS = (bot, ext)
            if armL is not None:
                armL = (armL[0], min(armL[1], l[i]))
                if c[i] > armL[0]:
                    L[i], stopL[i], armL = True, armL[1] * (1 - TICK), None
            if armS is not None:
                armS = (armS[0], max(armS[1], h[i]))
                if c[i] < armS[0]:
                    S[i], stopS[i], armS = True, armS[1] * (1 + TICK), None
        return dict(c=c, L=L, S=S, stopL=stopL, stopS=stopS, flat=flat)

    def decide1(self, m, i, t, x, p, book):
        if p:
            return [Order(m, "close", tag="16:00")] if x["flat"][i] else []
        c = x["c"][i]
        for side, key, sk in ((1, "L", "stopL"), (-1, "S", "stopS")):
            if x[key][i]:
                st = x[sk][i]
                rk = (c - st) * side
                if ok(st) and rk > 0:
                    return [Order(m, "open", side, stop=st, target=c + side * 2 * rk, risk=RISK, tag="CISD")]
        return []


ENGINE_R5 = [HalfSize(B.IndexCloseNearLow()), HalfSize(B.TrendHold()), HalfSize(B.AltLongShortMomentum()),
             HalfSize(B.WeeklyMomentum()), HalfSize(B.TurnOfMonth()), NasdaqLead(), DmiAdx(), Lion(),
             IchimokuKumo(), SweepCisd()]


# ---- Round 6: EXECUTER v3A (PREREGISTRATION_R6.md) ----------------------------------------------
class Executer(Bot):
    name = "EXECUTER v3A"
    blurb = "Wisco's EXECUTER: trend pullbacks with the 200 EMA as the stop."
    rules = ["15m bars, BTC ETH SOL. Long when the close is above a rising 200 EMA and the 9 EMA is above the 21 EMA "
             "(short: mirror), on bars opening 09:30-16:00 UTC, more than 10 bars after the last entry signal.",
             "Stop at the 200 EMA, target 1.5x the stop distance. Risk 1% per trade, max 3x leverage."]
    markets = COINS
    tf = "15m"

    def prepare(self, frames):
        self._last = {}
        return super().prepare(frames)

    def prep1(self, df):
        c = df.close
        e200, e9, e21 = ema(c, 200), ema(c, 9), ema(c, 21)
        slope = e200 - e200.shift(5)
        t = df.index
        mins = np.asarray(t.hour * 60 + t.minute)            # UTC: the exchange time zone of Binance perps
        ins = (mins >= 570) & (mins < 960)
        up = (c > e200) & (slope > 0) & (e9 > e21)
        dn = (c < e200) & (slope < 0) & (e9 < e21)
        return dict(c=c.to_numpy(), e=e200.to_numpy(), L=(up.to_numpy() & ins), S=(dn.to_numpy() & ins))

    def decide1(self, m, i, t, x, p, book):
        if p:
            return []
        if i - self._last.get(m, -10 ** 9) <= 10:
            return []
        c, e = x["c"][i], x["e"][i]
        side = 1 if x["L"][i] else -1 if x["S"][i] else 0
        if not side or not ok(c, e):
            return []
        self._last[m] = i
        rk = (c - e) * side
        if rk <= 0:
            return []
        return [Order(m, "open", side, stop=e, target=c + side * 1.5 * rk, risk=RISK, tag="EXECUTER")]


ENGINE_R6 = [Executer()]
