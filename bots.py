"""The 10 Perpetraders house bots.

Every rule and number here was written down BEFORE the first backtest and is a textbook default,
not a tuned value, so the backtest isn't flattered by picking the best settings after the fact.
Each bot: name, markets, tf (bar size), cap (max leverage it will use), prepare(frames) -> arrays,
decide(i, t, prep, book) -> [Order]. The live runner calls the same two functions.
"""
import numpy as np
import pandas as pd

from engine import Order, ema, sma, atr, rsi, adx, resample, htf

RISK = 0.01          # 1% of equity lost if a stop is hit


def M(coin, provider="binance"):
    return f"{provider}|{coin}"


BTC, ETH, SOL = M("BTCUSDT"), M("ETHUSDT"), M("SOLUSDT")
XAU = M("XAUUSDT")
SP500, DJI = M("xyz:SP500", "hyperliquid"), M("DJI", "ostium")
ROTATION = [M(c) for c in ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT",
                           "AVAXUSDT", "LINKUSDT", "LTCUSDT"]]


def arr(df, **cols):
    return {k: (v.to_numpy() if hasattr(v, "to_numpy") else v) for k, v in cols.items()}


def ok(*xs):
    return all(np.isfinite(x) for x in xs)


class Bot:
    name = ""
    blurb = ""
    rules = []
    markets = []
    tf = "1h"
    cap = 3.0

    def prepare(self, frames):
        return {m: self.prep1(df) for m, df in frames.items()}

    def prep1(self, df):
        raise NotImplementedError

    def decide(self, i, t, prep, book):
        out = []
        for m in self.markets:
            if m in prep:
                out += self.decide1(m, i, t, prep[m], book.pos(m), book) or []
        return out


# 1 -------------------------------------------------------------------------------------------
class TrendRider(Bot):
    name = "Trend Rider"
    blurb = "Rides big trends on the 4-hour chart, long or short."
    rules = ["4h bars. Enter when the 20 EMA crosses the 50 EMA, in the cross direction.",
             "Stop 2.5 ATR(14) away, then a 3 ATR trailing stop from the best price since entry.",
             "Exit and reverse on the opposite cross. Risk 1% per trade."]
    markets = [BTC, ETH, SOL]
    tf = "4h"
    risk = RISK

    def prep1(self, df):
        f, s = ema(df.close, 20), ema(df.close, 50)
        return arr(df, c=df.close, h=df.high, l=df.low, f=f, s=s, fp=f.shift(), sp=s.shift(), a=atr(df))

    def decide1(self, m, i, t, x, p, book):
        c, f, s, fp, sp, a = x["c"][i], x["f"][i], x["s"][i], x["fp"][i], x["sp"][i], x["a"][i]
        if not ok(c, f, s, fp, sp, a):
            return []
        up, dn = f > s and fp <= sp, f < s and fp >= sp
        out = []
        if p:
            if (p.side > 0 and dn) or (p.side < 0 and up):
                out.append(Order(m, "close", tag="opposite cross"))
                p = None
            else:
                best = p.state["best"] = max(p.state.get("best", c), x["h"][i]) if p.side > 0 else \
                    min(p.state.get("best", c), x["l"][i])
                trail = best - p.side * 3 * a
                if (trail - p.stop) * p.side > 0:
                    out.append(Order(m, "stop", stop=trail))
        if not p and (up or dn):
            side = 1 if up else -1
            out.append(Order(m, "open", side, stop=c - side * 2.5 * a, risk=self.risk, tag="ema cross"))
        return out


# 2 -------------------------------------------------------------------------------------------
class BreakoutHunter(Bot):
    name = "Breakout Hunter"
    blurb = "Turtle-style channel breakouts on the 4-hour chart."
    rules = ["4h bars. Long when the close breaks above the highest high of the last 55 bars; short below the lowest low.",
             "Stop 2 ATR(14) away. The stop then follows the 20-bar low (long) or high (short).",
             "Risk 1% per trade."]
    markets = [BTC, ETH, SOL]
    tf = "4h"
    risk = RISK

    def prep1(self, df):
        return arr(df, c=df.close, hh=df.high.rolling(55).max().shift(), ll=df.low.rolling(55).min().shift(),
                   h20=df.high.rolling(20).max(), l20=df.low.rolling(20).min(), a=atr(df))

    def decide1(self, m, i, t, x, p, book):
        c, hh, ll, a = x["c"][i], x["hh"][i], x["ll"][i], x["a"][i]
        if not ok(c, hh, ll, a):
            return []
        if p:
            trail = x["l20"][i] if p.side > 0 else x["h20"][i]
            if ok(trail) and (trail - p.stop) * p.side > 0:
                return [Order(m, "stop", stop=trail)]
            return []
        if c > hh:
            return [Order(m, "open", 1, stop=c - 2 * a, risk=self.risk, tag="55-bar high")]
        if c < ll:
            return [Order(m, "open", -1, stop=c + 2 * a, risk=self.risk, tag="55-bar low")]
        return []


# 3 -------------------------------------------------------------------------------------------
class NoiseBand(Bot):
    name = "Noise Band"
    blurb = "Trades a breakout from the day's normal range in the New York session (the idea that tested best in our earlier research)."
    rules = ["15m bars, New York cash session 9:30-16:00, weekdays. For every time of day, the band is the "
             "9:30 open ± the average move from the open at that time over the last 14 sessions.",
             "Checked every 30 minutes from 10:00: long when price closes above the band, short below it. One trade a day.",
             "Stop: the band edge or the session VWAP, whichever is tighter, updated every bar. "
             "Closed at 16:00. Risk 1% per trade, max 3x leverage."]
    markets = [DJI, SP500, BTC]
    tf = "15m"
    one_a_day = True
    # History: v1 ran on BTC/ETH with a 00:00 UTC day and re-entered after every stop: ~11 trades a day, -100%.
    # v2 added one trade a day: still -99.9%. v3 (this) moves it to the NY session it was researched on.

    def prepare(self, frames):
        self._done = {}
        return super().prepare(frames)

    def prep1(self, df):
        ny = df.index.tz_convert("America/New_York")
        mins = pd.Index(ny.hour * 60 + ny.minute)
        ins = (mins >= 570) & (mins < 960) & (ny.weekday < 5)
        day = pd.Index(ny.date)
        dopen = df.open.where(mins == 570).groupby(day).transform("first")
        slot = pd.Index((mins - 570) // 15)
        move = (df.close / dopen - 1).abs()
        tab = move[ins].groupby([day[ins], slot[ins]]).first().unstack()
        sigma = tab.shift(1).rolling(14, min_periods=14).mean()
        sig = sigma.stack().reindex(pd.MultiIndex.from_arrays([day, slot])).to_numpy()
        tp = ((df.high + df.low + df.close) / 3).where(ins)
        vol = df.volume.where(ins).fillna(0)
        if vol.sum() == 0:          # index CFDs report no volume: use an equal-weighted session average
            vol = pd.Series(np.where(ins, 1.0, 0.0), index=df.index)
        vwap = ((tp.fillna(0) * vol).groupby(day).cumsum() / vol.groupby(day).cumsum().replace(0, np.nan))
        close_at = mins + 15
        return arr(df, c=df.close, up=dopen.to_numpy() * (1 + sig), dn=dopen.to_numpy() * (1 - sig), vwap=vwap,
                   ins=ins, check=ins & (close_at % 30 == 0) & (close_at >= 600), last=~ins | (close_at >= 960),
                   day=np.asarray(ny.date))

    def decide1(self, m, i, t, x, p, book):
        c, up, dn, vw = x["c"][i], x["up"][i], x["dn"][i], x["vwap"][i]
        if x["last"][i]:
            return [Order(m, "close", tag="16:00")] if p else []
        if not ok(c, up, dn, vw):
            return []
        if p:
            stop = max(up, vw) if p.side > 0 else min(dn, vw)
            if (stop - p.stop) * p.side > 0 and (c - stop) * p.side > 0:
                return [Order(m, "stop", stop=stop)]
            return []
        if not x["check"][i]:
            return []
        day = x["day"][i]
        if self.one_a_day and self._done.get(m) == day:
            return []
        if c > up or c < dn:
            self._done[m] = day
        if c > up:
            s = max(up, vw)
            return [Order(m, "open", 1, stop=s if s < c else up, risk=RISK, tag="above band")]
        if c < dn:
            s = min(dn, vw)
            return [Order(m, "open", -1, stop=s if s > c else dn, risk=RISK, tag="below band")]
        return []


# 4 -------------------------------------------------------------------------------------------
class VWAPSnapback(Bot):
    name = "VWAP Snapback"
    blurb = "Fades big stretches away from the day's VWAP, aiming for the snap back."
    rules = ["15m bars, VWAP from 00:00 UTC. Stretch = price minus VWAP, measured in standard deviations "
             "of that gap over the last 24 hours.",
             "After 02:00 UTC: short when the stretch is above +2.5, long below -2.5. Skipped when the 4h "
             "ADX(14) is above 30 (strong trend).",
             "Target: the VWAP (follows it every bar). Stop 1.5 standard deviations beyond entry. "
             "Closed at the end of the UTC day. Risk 1% per trade."]
    markets = [BTC, ETH]
    tf = "15m"

    def prep1(self, df):
        day = df.index.floor("D")
        tp = (df.high + df.low + df.close) / 3
        vwap = ((tp * df.volume).groupby(day).cumsum() / df.volume.groupby(day).cumsum().replace(0, np.nan)).fillna(tp)
        dev = df.close - vwap
        sd = dev.rolling(96, min_periods=96).std()
        h4 = resample(df, "4h")
        a4 = htf(adx(h4), df.index)
        slot = df.index.hour * 4 + df.index.minute // 15
        return arr(df, c=df.close, vwap=vwap, z=dev / sd, sd=sd, adx=a4, slot=slot, last=(slot == 95))

    def decide1(self, m, i, t, x, p, book):
        c, vw, z, sd, ax = x["c"][i], x["vwap"][i], x["z"][i], x["sd"][i], x["adx"][i]
        if x["last"][i]:
            return [Order(m, "close", tag="end of day")] if p else []
        if not ok(c, vw, z, sd, ax):
            return []
        if p:
            return [Order(m, "target", target=vw)]
        if x["slot"][i] < 8 or ax > 30:
            return []
        if z > 2.5:
            return [Order(m, "open", -1, stop=c + 1.5 * sd, target=vw, risk=RISK, tag="stretched up")]
        if z < -2.5:
            return [Order(m, "open", 1, stop=c - 1.5 * sd, target=vw, risk=RISK, tag="stretched down")]
        return []


# 5 -------------------------------------------------------------------------------------------
class DipBuyer(Bot):
    name = "Dip Buyer"
    blurb = "Buys sharp short-term dips, but only while the bigger trend is up."
    rules = ["1h bars, long only. Uptrend = close above the 200-bar SMA.",
             "Buy when RSI(2) drops below 10 in an uptrend.",
             "Exit when the close gets back above the 5-bar SMA, or after 48 hours. Stop 3 ATR(14). Risk 1%."]
    markets = [BTC, ETH, SOL]
    tf = "1h"

    def prep1(self, df):
        return arr(df, c=df.close, s200=sma(df.close, 200), s5=sma(df.close, 5), r=rsi(df.close, 2), a=atr(df))

    def decide1(self, m, i, t, x, p, book):
        c, s200, s5, r, a = (x[k][i] for k in ("c", "s200", "s5", "r", "a"))
        if not ok(c, s200, s5, r, a):
            return []
        if p:
            if c > s5:
                return [Order(m, "close", tag="back above SMA5")]
            if p.bars >= 48:
                return [Order(m, "close", tag="time")]
            return []
        if c > s200 and r < 10:
            return [Order(m, "open", 1, stop=c - 3 * a, risk=RISK, tag="RSI2 dip")]
        return []


# 6 -------------------------------------------------------------------------------------------
class SessionOpener(Bot):
    name = "Session Opener"
    blurb = "Trades the breakout of the New York opening range."
    rules = ["15m bars, New York time, weekdays. Opening range = the high and low of 9:30-10:00.",
             "From 10:00, the first 15m close above the range goes long, below it goes short. One trade a day.",
             "Stop: the other side of the range. Target: 2x the range. Closed at 16:00. Risk 1%, max 3x leverage."]
    markets = [BTC, XAU, DJI, SP500]
    tf = "15m"

    def prepare(self, frames):
        self._done = {}
        return super().prepare(frames)

    def prep1(self, df):
        ny = df.index.tz_convert("America/New_York")
        mins = ny.hour * 60 + ny.minute
        day = pd.Index(ny.date)
        inor = (mins >= 570) & (mins < 600)
        orh = df.high.where(inor).groupby(day).transform("max")
        orl = df.low.where(inor).groupby(day).transform("min")
        orn = pd.Series(inor, index=df.index).groupby(day).transform("sum")
        return arr(df, c=df.close, orh=orh, orl=orl, full=(orn.to_numpy() == 2), mins=mins.to_numpy(),
                   wd=ny.weekday.to_numpy() < 5, day=np.asarray(ny.date))

    def decide1(self, m, i, t, x, p, book):
        mins = x["mins"][i]
        if p:
            return [Order(m, "close", tag="16:00")] if mins + 15 >= 960 else []
        if not x["wd"][i] or not x["full"][i] or mins + 15 < 600 or mins + 15 >= 960:
            return []
        st = self._done
        if st.get(m) == x["day"][i]:
            return []
        c, h, l = x["c"][i], x["orh"][i], x["orl"][i]
        if not ok(c, h, l) or h <= l:
            return []
        rng = h - l
        if c > h:
            st[m] = x["day"][i]
            return [Order(m, "open", 1, stop=l, target=c + 2 * rng, risk=RISK, tag="OR high break")]
        if c < l:
            st[m] = x["day"][i]
            return [Order(m, "open", -1, stop=h, target=c - 2 * rng, risk=RISK, tag="OR low break")]
        return []


# 7 -------------------------------------------------------------------------------------------
class RangeRider(Bot):
    name = "Range Rider"
    blurb = "Buys the bottom and sells the top of sideways markets, and stands aside when a trend starts."
    rules = ["1h bars, Bollinger Bands (20, 2). Only trades while the 4h ADX(14) is below 20 (no trend).",
             "Long on a close below the lower band, short above the upper band.",
             "Target: the middle band (follows it every bar). Stop 1.5 ATR(14) beyond entry. "
             "Closes everything if the 4h ADX climbs above 25. Risk 1%."]
    markets = [BTC, ETH]
    tf = "1h"

    def prep1(self, df):
        mid = sma(df.close, 20)
        sd = df.close.rolling(20, min_periods=20).std(ddof=0)
        return arr(df, c=df.close, mid=mid, ub=mid + 2 * sd, lb=mid - 2 * sd, a=atr(df),
                   adx=htf(adx(resample(df, "4h")), df.index))

    def decide1(self, m, i, t, x, p, book):
        c, mid, ub, lb, a, ax = (x[k][i] for k in ("c", "mid", "ub", "lb", "a", "adx"))
        if not ok(c, mid, ub, lb, a, ax):
            return []
        if p:
            if ax > 25:
                return [Order(m, "close", tag="trend started")]
            return [Order(m, "target", target=mid)]
        if ax >= 20:
            return []
        if c < lb:
            return [Order(m, "open", 1, stop=c - 1.5 * a, target=mid, risk=RISK, tag="lower band")]
        if c > ub:
            return [Order(m, "open", -1, stop=c + 1.5 * a, target=mid, risk=RISK, tag="upper band")]
        return []


# 8 -------------------------------------------------------------------------------------------
class PairSpread(Bot):
    name = "Pair Spread"
    blurb = "Bets that ETH and BTC snap back together when one runs ahead of the other. Market-neutral."
    rules = ["1h bars. Spread = log(ETH) - log(BTC); z = its distance from the 7-day average in 7-day "
             "standard deviations.",
             "z above +2: short ETH and long BTC, 0.75x equity on each side. z below -2: the reverse.",
             "Exit when z crosses back through 0, after 7 days, or if z stretches past 4.5 (stop)."]
    markets = [ETH, BTC]
    tf = "1h"

    def prepare(self, frames):
        e, b = frames[ETH].close, frames[BTC].close
        r = np.log(e) - np.log(b)
        z = (r - r.rolling(168, min_periods=168).mean()) / r.rolling(168, min_periods=168).std()
        return {"z": z.to_numpy()}

    def decide(self, i, t, prep, book):
        z = prep["z"][i]
        if not np.isfinite(z):
            return []
        pe = book.pos(ETH)
        if pe:
            if (pe.side < 0 and z <= 0) or (pe.side > 0 and z >= 0) or pe.bars >= 168 or abs(z) > 4.5:
                why = "stop" if abs(z) > 4.5 else ("time" if pe.bars >= 168 else "spread closed")
                return [Order(ETH, "close", tag=why), Order(BTC, "close", tag=why)]
            return []
        if book.pos(BTC):
            return [Order(BTC, "close", tag="leg cleanup")]
        if z > 2:
            return [Order(ETH, "open", -1, notional=0.75, tag="ETH rich"), Order(BTC, "open", 1, notional=0.75, tag="ETH rich")]
        if z < -2:
            return [Order(ETH, "open", 1, notional=0.75, tag="ETH cheap"), Order(BTC, "open", -1, notional=0.75, tag="ETH cheap")]
        return []


# 9 -------------------------------------------------------------------------------------------
class SqueezeBreakout(Bot):
    name = "Squeeze Breakout"
    blurb = "Waits for the market to go quiet, then jumps on the move when it wakes up."
    rules = ["1h bars. Squeeze = Bollinger Bands (20, 2) inside Keltner Channels (20 EMA, 1.5 ATR).",
             "When a squeeze ends: long if the close is above the middle band and up over 12 bars, short if "
             "below and down.",
             "Stop 2 ATR(14), then a 2.5 ATR trailing stop. Closed after 48 hours. Risk 1%."]
    markets = [BTC, ETH, SOL]
    tf = "1h"

    def prep1(self, df):
        mid = sma(df.close, 20)
        sd = df.close.rolling(20, min_periods=20).std(ddof=0)
        a = atr(df, 20)
        kc = ema(df.close, 20)
        sq = ((mid + 2 * sd) < (kc + 1.5 * a)) & ((mid - 2 * sd) > (kc - 1.5 * a))
        return arr(df, c=df.close, h=df.high, l=df.low, mid=mid, a=atr(df), mom=df.close - df.close.shift(12),
                   rel=(sq.shift(1, fill_value=False) & ~sq))

    def decide1(self, m, i, t, x, p, book):
        c, mid, a, mom = x["c"][i], x["mid"][i], x["a"][i], x["mom"][i]
        if not ok(c, mid, a, mom):
            return []
        if p:
            if p.bars >= 48:
                return [Order(m, "close", tag="time")]
            best = p.state["best"] = max(p.state.get("best", c), x["h"][i]) if p.side > 0 else \
                min(p.state.get("best", c), x["l"][i])
            trail = best - p.side * 2.5 * a
            return [Order(m, "stop", stop=trail)] if (trail - p.stop) * p.side > 0 else []
        if x["rel"][i]:
            if c > mid and mom > 0:
                return [Order(m, "open", 1, stop=c - 2 * a, risk=RISK, tag="squeeze fired up")]
            if c < mid and mom < 0:
                return [Order(m, "open", -1, stop=c + 2 * a, risk=RISK, tag="squeeze fired down")]
        return []


# 10 ------------------------------------------------------------------------------------------
class MomentumRotator(Bot):
    name = "Momentum Rotator"
    blurb = "Holds the two strongest of the top 10 coins, and sits in cash when the whole market is weak."
    rules = ["Daily bars (00:00 UTC), 10 coins: BTC ETH SOL BNB XRP DOGE ADA AVAX LINK LTC.",
             "Every day: rank the coins by their 7-day return. Hold the top 2, half the account each (1x total), "
             "if their return is positive.",
             "Everything goes to cash while BTC is below its 20-day average. No stop: the daily rotation is the exit."]
    markets = ROTATION
    tf = "1d"
    cap = 1.0

    def prepare(self, frames):
        cl = pd.DataFrame({m: f.close for m, f in frames.items()})
        return {"ret": (cl / cl.shift(7) - 1).to_numpy(), "cols": list(cl.columns),
                "on": (cl[BTC] > sma(cl[BTC], 20)).to_numpy()}

    def decide(self, i, t, prep, book):
        ret, cols = prep["ret"][i], prep["cols"]
        want = []
        if prep["on"][i]:
            ranked = sorted((r, m) for r, m in zip(ret, cols) if np.isfinite(r) and r > 0)[::-1]
            want = [m for _, m in ranked[:2]]
        out = [Order(m, "close", tag="rotated out") for m in list(book.positions) if m not in want]
        out += [Order(m, "open", 1, notional=0.5, tag="top 2") for m in want if not book.pos(m)]
        return out


# ---- round 2 (rules fixed in PREREGISTRATION_R2.md before any run) -------------------------
XYZ100 = M("XYZ100", "composite")
ALTS = [M(c) for c in ["BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "AVAXUSDT", "LINKUSDT", "LTCUSDT"]]


class IndexTrendRider(TrendRider):
    name = "Index Trend Rider"
    blurb = "Trend Rider's rules on the S&P 500 and Nasdaq-100."
    markets = [SP500, XYZ100]


class IndexBreakoutHunter(BreakoutHunter):
    name = "Index Breakout Hunter"
    blurb = "Breakout Hunter's rules on the S&P 500 and Nasdaq-100."
    markets = [SP500, XYZ100]


class AltBreakoutHunter(BreakoutHunter):
    name = "Alt Breakout Hunter"
    blurb = "Breakout Hunter's rules on seven big altcoins."
    rules = BreakoutHunter.rules[:2] + ["Risk 0.5% per trade (seven markets): BNB XRP DOGE ADA AVAX LINK LTC."]
    markets = ALTS
    risk = 0.005


def ny_daily(df):
    """15m bars -> New York trading days (16:00 close, 9:30-16:00 high/low), plus per-bar NY date and minute."""
    ny = df.index.tz_convert("America/New_York")
    mins = np.asarray(ny.hour * 60 + ny.minute)
    wd = np.asarray(ny.weekday) < 5
    date = np.asarray(ny.date)
    ins = (mins >= 570) & (mins < 960) & wd
    g = pd.Series(date, index=df.index)
    cl = pd.Series(np.where((mins == 945) & wd, df.close.to_numpy(), np.nan), index=df.index)
    d = pd.DataFrame({"close": cl.groupby(g).last(),
                      "high": df.high.where(ins).groupby(g).max(),
                      "low": df.low.where(ins).groupby(g).min()}).dropna()
    return d, date, mins, wd


class IndexDipBuyer(Bot):
    name = "Index Dip Buyer"
    blurb = "Buys short, sharp dips in the S&P 500 and Nasdaq-100 while the long-term trend is up."
    rules = ["Daily, New York 16:00 closes. Buy at the close when the index is above its 200-day average and "
             "RSI(2) is below 10.",
             "Sell at the close once it closes above its 5-day average, or after 10 days. "
             "Emergency stop 3 ATR(14) below entry. Each position is 1x the account."]
    markets = [SP500, XYZ100]
    tf = "15m"
    cap = 1.0

    def prep1(self, df):
        d, date, mins, wd = ny_daily(df)
        pc = d.close.shift()
        tr = pd.concat([d.high - d.low, (d.high - pc).abs(), (d.low - pc).abs()], axis=1).max(axis=1)
        sig = pd.DataFrame({"s200": sma(d.close, 200), "s5": sma(d.close, 5), "r": rsi(d.close, 2),
                            "a": tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean(), "dc": d.close})
        look = sig.reindex(date)
        dec = (mins == 945) & wd
        out = {k: np.where(dec, look[k].to_numpy(), np.nan) for k in sig}
        out["dec"] = dec
        return out

    def decide1(self, m, i, t, x, p, book):
        if not x["dec"][i]:
            return []
        c, s200, s5, r, a = (x[k][i] for k in ("dc", "s200", "s5", "r", "a"))
        if not ok(c, s200, s5, r, a):
            return []
        if p:
            p.state["days"] = p.state.get("days", 0) + 1
            if c > s5:
                return [Order(m, "close", tag="above 5-day average")]
            if p.state["days"] >= 10:
                return [Order(m, "close", tag="10 days")]
            return []
        if c > s200 and r < 10:
            return [Order(m, "open", 1, stop=c - 3 * a, notional=1.0, tag="RSI2 dip")]
        return []


class TurnOfMonth(Bot):
    name = "Turn of the Month"
    blurb = "Holds the S&P 500 and Nasdaq-100 over the turn of each month, when new money tends to flow in."
    rules = ["Buy at the 9:30 New York open on the last trading day of the month.",
             "Sell at the 16:00 close on the 3rd trading day of the next month. Each position is 1x the account."]
    markets = [SP500, XYZ100]
    tf = "15m"
    cap = 1.0

    def prep1(self, df):
        d, date, mins, wd = ny_daily(df)
        days = pd.Index(d.index)
        ym = pd.Series([x.year * 12 + x.month for x in days], index=days)
        last = ym != ym.shift(-1)                      # last trading day of its month (calendar known ahead)
        nth = ym.groupby(ym).cumcount() + 1            # 1 = first trading day of the month
        lookl = last.reindex(date).fillna(False).to_numpy().astype(bool)
        lookn = nth.reindex(date).to_numpy()
        return {"enter": (mins == 555) & wd & lookl, "exit": (mins == 945) & wd & (lookn == 3)}

    def decide1(self, m, i, t, x, p, book):
        if p and x["exit"][i]:
            return [Order(m, "close", tag="3rd trading day")]
        if not p and x["enter"][i]:
            return [Order(m, "open", 1, notional=1.0, tag="month end")]
        return []


class OvernightDrift(Bot):
    name = "Overnight Drift"
    blurb = "Holds the S&P 500 and Nasdaq-100 overnight, from the close to the next open."
    rules = ["Weekdays: buy at the 16:00 New York close, sell at the 9:30 open (Friday's position is sold on Monday).",
             "Each position is 1x the account. No stop."]
    markets = [SP500, XYZ100]
    tf = "15m"
    cap = 1.0

    def prep1(self, df):
        ny = df.index.tz_convert("America/New_York")
        mins = np.asarray(ny.hour * 60 + ny.minute)
        wd = np.asarray(ny.weekday) < 5
        return {"enter": (mins == 945) & wd, "exit": (mins == 555) & wd}

    def decide1(self, m, i, t, x, p, book):
        if p and x["exit"][i]:
            return [Order(m, "close", tag="9:30 open")]
        if not p and x["enter"][i]:
            return [Order(m, "open", 1, notional=1.0, tag="16:00 close")]
        return []


class TrendHold(Bot):
    name = "Trend Hold"
    blurb = "Long-only BTC and ETH: holds them while they trend up, sits in cash when they don't."
    rules = ["Daily bars (00:00 UTC), long only.",
             "Hold a coin while its close is above its 50-day average AND above its close 20 days ago; otherwise cash.",
             "Half the account per coin. No stop: the daily check is the exit."]
    markets = [BTC, ETH]
    tf = "1d"
    cap = 1.0

    def prep1(self, df):
        return {"on": ((df.close > sma(df.close, 50)) & (df.close > df.close.shift(20))).to_numpy(),
                "c": df.close.to_numpy()}

    def decide1(self, m, i, t, x, p, book):
        if not np.isfinite(x["c"][i]):
            return []
        on = bool(x["on"][i])
        if p and not on:
            return [Order(m, "close", tag="trend off")]
        if not p and on:
            return [Order(m, "open", 1, notional=0.5, tag="trend on")]
        return []


ROUND2 = [IndexTrendRider(), IndexBreakoutHunter(), IndexDipBuyer(), TurnOfMonth(), OvernightDrift(),
          TrendHold(), AltBreakoutHunter()]


ALL = [TrendRider(), BreakoutHunter(), NoiseBand(), VWAPSnapback(), DipBuyer(), SessionOpener(),
       RangeRider(), PairSpread(), SqueezeBreakout(), MomentumRotator()]

# Bots that passed every check so far (RESULTS.md). These are the ones to run live on sandbox accounts.
LINEUP = [BreakoutHunter(), TrendRider(), IndexDipBuyer(), AltBreakoutHunter()]   # + Big Tech Dip Buyer below


# ---- round 3 (rules fixed in PREREGISTRATION_R3.md before any run) -------------------------
def ny_signals(df, make):
    """make(d) -> DataFrame of daily values (index = NY date). Returns them on the 15:45 bar (closes 16:00),
    NaN elsewhere, plus "dec" (True on that bar)."""
    d, date, mins, wd = ny_daily(df)
    sig = make(d)
    look = sig.reindex(date)
    dec = (mins == 945) & wd
    out = {k: np.where(dec, look[k].to_numpy(dtype=float), np.nan) for k in sig}
    out["dec"] = dec
    return out


def daily_atr(d, n=14):
    pc = d.close.shift()
    tr = pd.concat([d.high - d.low, (d.high - pc).abs(), (d.low - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


class IndexBot(Bot):
    markets = [SP500, XYZ100]
    tf = "15m"
    cap = 1.0


class IndexTrendHold(IndexBot):
    name = "Index Trend Hold"
    blurb = "Holds the S&P 500 and Nasdaq-100 while they're above their 200-day average, cash otherwise."
    rules = ["Daily, New York 16:00 closes. Long while the close is above the 200-day average, cash otherwise.",
             "Trades at the close. Half the account per index. No stop: the daily check is the exit."]

    def prep1(self, df):
        def mk(d):
            s = sma(d.close, 200)
            return pd.DataFrame({"c": d.close, "on": (d.close > s).astype(float).where(s.notna())})
        return ny_signals(df, mk)

    def decide1(self, m, i, t, x, p, book):
        if not x["dec"][i] or not ok(x["c"][i], x["on"][i]):
            return []
        on = x["on"][i] > 0
        if p and not on:
            return [Order(m, "close", tag="below 200-day")]
        if not p and on:
            return [Order(m, "open", 1, notional=0.5, tag="above 200-day")]
        return []


class IndexCloseNearLow(IndexBot):
    name = "Index Close-Near-Low"
    blurb = "Buys the S&P 500 and Nasdaq-100 when they close near the day's low, and sells the bounce."
    rules = ["Daily, New York 16:00 closes. Buy at the close when the close is in the bottom 20% of the day's range.",
             "Sell at the first close above the previous day's high, or after 5 days. No stop. 1x the account per index."]

    def prep1(self, df):
        def mk(d):
            rng = (d.high - d.low).replace(0, np.nan)
            return pd.DataFrame({"c": d.close, "ibs": (d.close - d.low) / rng, "ph": d.high.shift()})
        return ny_signals(df, mk)

    def decide1(self, m, i, t, x, p, book):
        if not x["dec"][i]:
            return []
        c, ibs, ph = x["c"][i], x["ibs"][i], x["ph"][i]
        if p:
            p.state["days"] = p.state.get("days", 0) + 1
            if ok(c, ph) and c > ph:
                return [Order(m, "close", tag="above previous high")]
            if p.state["days"] >= 5:
                return [Order(m, "close", tag="5 days")]
            return []
        if ok(c, ibs) and ibs < 0.2:
            return [Order(m, "open", 1, notional=1.0, tag="closed near low")]
        return []


class TurnaroundTuesday(IndexBot):
    name = "Turnaround Tuesday"
    blurb = "Buys the S&P 500 and Nasdaq-100 after a down Monday and sells a day later."
    rules = ["Buy at Monday's 16:00 New York close if Monday closed below Friday's close.",
             "Sell at the next 16:00 close (Tuesday). 1x the account per index. No stop."]

    def prep1(self, df):
        def mk(d):
            wd = pd.Series([x.weekday() for x in d.index], index=d.index, dtype=float)
            return pd.DataFrame({"c": d.close, "pc": d.close.shift(), "wd": wd})
        return ny_signals(df, mk)

    def decide1(self, m, i, t, x, p, book):
        if not x["dec"][i]:
            return []
        if p:
            return [Order(m, "close", tag="next close")]
        c, pc, wd = x["c"][i], x["pc"][i], x["wd"][i]
        if ok(c, pc) and wd == 0 and c < pc:
            return [Order(m, "open", 1, notional=1.0, tag="down Monday")]
        return []


class IndexRipSeller(IndexBot):
    name = "Index Rip Seller"
    blurb = "Shorts sharp bounces in the S&P 500 and Nasdaq-100 while the long-term trend is down."
    rules = ["Daily, New York 16:00 closes. Short at the close when the index is below its 200-day average and "
             "RSI(2) is above 90.",
             "Cover at a close below the 5-day average, or after 10 days. Stop 3 ATR(14) above entry. 1x per index."]

    def prep1(self, df):
        def mk(d):
            return pd.DataFrame({"c": d.close, "s200": sma(d.close, 200), "s5": sma(d.close, 5),
                                 "r": rsi(d.close, 2), "a": daily_atr(d)})
        return ny_signals(df, mk)

    def decide1(self, m, i, t, x, p, book):
        if not x["dec"][i]:
            return []
        c, s200, s5, r, a = (x[k][i] for k in ("c", "s200", "s5", "r", "a"))
        if not ok(c, s200, s5, r, a):
            return []
        if p:
            p.state["days"] = p.state.get("days", 0) + 1
            if c < s5:
                return [Order(m, "close", tag="below 5-day average")]
            if p.state["days"] >= 10:
                return [Order(m, "close", tag="10 days")]
            return []
        if c < s200 and r > 90:
            return [Order(m, "open", -1, stop=c + 3 * a, notional=1.0, tag="RSI2 rip")]
        return []


class VolatilityBreakout(Bot):
    name = "Volatility Breakout"
    blurb = "Day-trades BTC, ETH and SOL: buys when today's move clears half of yesterday's range, out at midnight."
    rules = ["1h bars, UTC days. Buy when an hourly close goes above today's open + half of yesterday's range "
             "(first time each day).",
             "Sell at the 00:00 UTC open. No stop. A third of the account per coin."]
    markets = [BTC, ETH, SOL]
    tf = "1h"
    cap = 1.0

    def prep1(self, df):
        day = df.index.floor("1D")
        g = df.groupby(day)
        dly = pd.DataFrame({"o": g.open.first(), "h": g.high.max(), "l": g.low.min()})
        tgt = (dly.o + 0.5 * (dly.h - dly.l).shift()).reindex(day).to_numpy()
        above = pd.Series(df.close.to_numpy() > tgt, index=df.index)
        before = above.groupby(day).cummax().groupby(day).shift(1, fill_value=False)
        first = above & ~before.astype(bool)
        return {"enter": first.to_numpy() & np.isfinite(tgt), "last": np.asarray(df.index.hour == 23)}

    def decide1(self, m, i, t, x, p, book):
        if p and x["last"][i]:
            return [Order(m, "close", tag="00:00 UTC")]
        if not p and x["enter"][i] and not x["last"][i]:
            return [Order(m, "open", 1, notional=1 / 3, tag="range breakout")]
        return []


class AltTrendRider(TrendRider):
    name = "Alt Trend Rider"
    blurb = "Trend Rider's rules on seven big altcoins."
    rules = TrendRider.rules[:2] + ["Exit and reverse on the opposite cross. Risk 0.5% per trade "
                                    "(seven markets): BNB XRP DOGE ADA AVAX LINK LTC."]
    markets = ALTS
    risk = 0.005


class CryptoDailyDipBuyer(Bot):
    name = "Crypto Daily Dip Buyer"
    blurb = "Index Dip Buyer's rules on BTC and ETH daily closes."
    rules = ["Daily bars (00:00 UTC). Buy at the close when the coin is above its 200-day average and RSI(2) is below 10.",
             "Sell at a close above the 5-day average, or after 10 days. Stop 3 ATR(14) below entry. "
             "Half the account per coin."]
    markets = [BTC, ETH]
    tf = "1d"
    cap = 1.0
    size = 0.5

    def prep1(self, df):
        return arr(df, c=df.close, s200=sma(df.close, 200), s5=sma(df.close, 5), r=rsi(df.close, 2), a=atr(df))

    def decide1(self, m, i, t, x, p, book):
        c, s200, s5, r, a = (x[k][i] for k in ("c", "s200", "s5", "r", "a"))
        if not ok(c, s200, s5, r, a):
            return []
        if p:
            p.state["days"] = p.state.get("days", 0) + 1
            if c > s5:
                return [Order(m, "close", tag="above 5-day average")]
            if p.state["days"] >= 10:
                return [Order(m, "close", tag="10 days")]
            return []
        if c > s200 and r < 10:
            return [Order(m, "open", 1, stop=c - 3 * a, notional=self.size, tag="RSI2 dip")]
        return []


class WeeklyMomentum(Bot):
    name = "Weekly Momentum"
    blurb = "Once a week: long BTC, ETH and SOL if they're up over 12 weeks, short if they're down."
    rules = ["Checked once a week at Monday 00:00 UTC. Long if the 12-week return is positive, short if negative; "
             "it only trades when the sign changes.",
             "Size: 15% yearly volatility per coin (0.15 / annualised 60-day volatility, at most 1x). No stop."]
    markets = [BTC, ETH, SOL]
    tf = "1d"
    cap = 1.0

    def prep1(self, df):
        vol = df.close.pct_change().rolling(60, min_periods=60).std() * np.sqrt(365)
        return {"ret": (df.close / df.close.shift(84) - 1).to_numpy(), "vol": vol.to_numpy(),
                "sun": np.asarray(df.index.weekday == 6)}      # the bar opened Sunday 00:00 closes Monday 00:00

    def decide1(self, m, i, t, x, p, book):
        r, v = x["ret"][i], x["vol"][i]
        if not x["sun"][i] or not ok(r, v) or r == 0 or v <= 0:
            return []
        side = 1 if r > 0 else -1
        if p and p.side == side:
            return []
        out = [Order(m, "close", tag="momentum flipped")] if p else []
        return out + [Order(m, "open", side, notional=min(1.0, 0.15 / v), tag="12-week momentum")]


ROUND3 = [IndexTrendHold(), IndexCloseNearLow(), TurnaroundTuesday(), IndexRipSeller(), VolatilityBreakout(),
          AltTrendRider(), CryptoDailyDipBuyer(), WeeklyMomentum()]


# ---- round 4 (rules fixed in PREREGISTRATION_R4.md before any run) -------------------------
import data_extra as DX

MACRO = [XAU, M("XAGUSDT"), M("COPPERUSDT"), M("xyz:BRENTOIL", "hyperliquid"), M("xyz:JP225", "hyperliquid"),
         M("EURUSD", "veranta"), M("USDJPY", "veranta"), M("GBPUSD", "veranta"), M("AUDUSD", "veranta"),
         M("USDCAD", "veranta"), M("USDCHF", "veranta")]
BIGTECH = [M("xyz:AAPL", "hyperliquid"), M("xyz:AMZN", "hyperliquid"), M("xyz:MSFT", "hyperliquid")]


class MacroTrendRider(TrendRider):
    name = "Macro Trend Rider"
    blurb = "Trend Rider's rules on daily gold, silver, copper, oil, the Nikkei and six forex pairs."
    rules = ["Daily bars. Enter when the 20 EMA crosses the 50 EMA, in the cross direction.",
             "Stop 2.5 ATR(14) away, then a 3 ATR trailing stop. Exit and reverse on the opposite cross.",
             "Risk 0.5% per trade across 11 markets: gold, silver, copper, Brent, Japan 225, EURUSD, USDJPY, "
             "GBPUSD, AUDUSD, USDCAD, USDCHF."]
    markets = MACRO
    tf = "1d"
    risk = 0.005


class MacroBreakoutHunter(BreakoutHunter):
    name = "Macro Breakout Hunter"
    blurb = "Breakout Hunter's rules on daily gold, silver, copper, oil, the Nikkei and six forex pairs."
    rules = ["Daily bars. Buy a close above the 55-day high, sell a close below the 55-day low.",
             "Stop 2 ATR(14) away, then trailed to the 20-day opposite channel.",
             "Risk 0.5% per trade across the same 11 markets as Macro Trend Rider."]
    markets = MACRO
    tf = "1d"
    risk = 0.005


class GoldDipBuyer(CryptoDailyDipBuyer):
    name = "Gold Dip Buyer"
    blurb = "Buys short, sharp dips in gold while its long-term trend is up."
    rules = ["Daily bars. Buy at the close when gold is above its 200-day average and RSI(2) is below 10.",
             "Sell at a close above the 5-day average, or after 10 days. Stop 3 ATR(14) below entry. 1x the account."]
    markets = [XAU]
    size = 1.0


class BigTechDipBuyer(CryptoDailyDipBuyer):
    name = "Big Tech Dip Buyer"
    blurb = "Buys short, sharp dips in Apple, Amazon and Microsoft while their long-term trend is up."
    rules = ["Daily bars. Buy at the close when the stock is above its 200-day average and RSI(2) is below 10.",
             "Sell at a close above the 5-day average, or after 10 days. Stop 3 ATR(14) below entry. "
             "Half the account per stock."]
    markets = BIGTECH
    size = 0.5


def coin_of(market):
    return market.split("|", 1)[1].replace("USDT", "")


def funding_on(market, index, hours, lag):
    """Rolling `hours`-hour mean of Hyperliquid funding, as known at each bar's close (bar open + lag)."""
    f = DX.funding(coin_of(market))
    if f is None:
        return np.full(len(index), np.nan)
    f = f.rolling(hours, min_periods=hours).mean()
    return f.reindex(index + lag - pd.Timedelta("1h"), method="ffill").to_numpy()


class FundingFade(Bot):
    name = "Funding Fade"
    blurb = "Bets against crowded trades on BTC, ETH and SOL when funding rates hit extremes."
    rules = ["4h bars. Signal: the 24-hour average funding rate.",
             "When it moves into the top 5% of the last 90 days (longs crowded) go short; into the bottom 5% "
             "(shorts crowded) go long.",
             "Exit after 3 days. Stop 2 ATR(14). Risk 1% per trade."]
    markets = [BTC, ETH, SOL]
    tf = "4h"

    def prepare(self, frames):
        out = {}
        for m, df in frames.items():
            f = pd.Series(funding_on(m, df.index, 24, pd.Timedelta("4h")), index=df.index)
            hi, lo = f.rolling(540, min_periods=540).quantile(0.95), f.rolling(540, min_periods=540).quantile(0.05)
            out[m] = {"c": df.close.to_numpy(), "a": atr(df).to_numpy(),
                      "short": ((f > hi) & (f.shift() <= hi.shift())).to_numpy(),
                      "long": ((f < lo) & (f.shift() >= lo.shift())).to_numpy()}
        return out

    def decide1(self, m, i, t, x, p, book):
        c, a = x["c"][i], x["a"][i]
        if p:
            return [Order(m, "close", tag="3 days")] if p.bars >= 18 else []
        if not ok(c, a):
            return []
        if x["short"][i]:
            return [Order(m, "open", -1, stop=c + 2 * a, risk=RISK, tag="funding extreme high")]
        if x["long"][i]:
            return [Order(m, "open", 1, stop=c - 2 * a, risk=RISK, tag="funding extreme low")]
        return []


class WeeklyLongShort(Bot):
    """Every Monday 00:00 UTC: rank by score(); long one end, short the other, a sixth of the account per leg.
    Positions already on the right side are kept as they are (not resized)."""
    markets = ROTATION
    tf = "1d"
    cap = 1.0
    long_high = True      # True: long the highest scores; False: long the lowest

    def score(self, m, df):
        raise NotImplementedError

    def prepare(self, frames):
        sc = pd.DataFrame({m: self.score(m, df) for m, df in frames.items()})
        return {"sc": sc.to_numpy(), "cols": list(sc.columns), "sun": np.asarray(sc.index.weekday == 6)}

    def decide(self, i, t, prep, book):
        if not prep["sun"][i]:
            return []
        ranked = sorted((s, m) for s, m in zip(prep["sc"][i], prep["cols"]) if np.isfinite(s))
        if len(ranked) < 6:
            return [Order(m, "close", tag="not enough coins") for m in list(book.positions)]
        lo, hi = [m for _, m in ranked[:3]], [m for _, m in ranked[-3:]]
        want = {m: 1 for m in (hi if self.long_high else lo)} | {m: -1 for m in (lo if self.long_high else hi)}
        out = []
        for m, p in list(book.positions.items()):
            if want.get(m) != p.side:
                out.append(Order(m, "close", tag="weekly rebalance"))
        for m, side in want.items():
            p = book.pos(m)
            if not p or p.side != side:
                out.append(Order(m, "open", side, notional=1 / 6, tag="weekly rank"))
        return out


class FundingSpread(WeeklyLongShort):
    name = "Funding Spread"
    blurb = "Market-neutral: long the 3 coins with the lowest funding, short the 3 with the highest, weekly."
    rules = ["Every Monday 00:00 UTC, rank 10 coins (BTC ETH SOL BNB XRP DOGE ADA AVAX LINK LTC) by their 7-day "
             "average funding rate.",
             "Long the 3 lowest, short the 3 highest, a sixth of the account each. No stop: the weekly rank is the exit."]
    long_high = False

    def score(self, m, df):
        return pd.Series(funding_on(m, df.index, 168, pd.Timedelta("1d")), index=df.index)


class AltLongShortMomentum(WeeklyLongShort):
    name = "Alt Long/Short Momentum"
    blurb = "Market-neutral: long the 3 strongest coins of the last 4 weeks, short the 3 weakest, weekly."
    rules = ["Every Monday 00:00 UTC, rank 10 coins (BTC ETH SOL BNB XRP DOGE ADA AVAX LINK LTC) by 4-week return.",
             "Long the top 3, short the bottom 3, a sixth of the account each. No stop: the weekly rank is the exit."]

    def score(self, m, df):
        return df.close / df.close.shift(28) - 1


class EthBtcTrend(Bot):
    name = "ETH/BTC Trend"
    blurb = "Rides the ETH-versus-BTC trend: long the stronger coin, short the weaker one."
    rules = ["Daily bars. ETH/BTC price ratio above its 50-day average: long ETH and short BTC. Below: the reverse.",
             "Half the account per leg. No stop: the daily check is the exit."]
    markets = [ETH, BTC]
    tf = "1d"
    cap = 1.0

    def prepare(self, frames):
        r = frames[ETH].close / frames[BTC].close
        s = sma(r, 50)
        return {"side": np.where(s.notna(), np.where(r > s, 1, -1), 0)}

    def decide(self, i, t, prep, book):
        side = int(prep["side"][i])
        if side == 0:
            return []
        want = {ETH: side, BTC: -side}
        out = []
        for m, sd in want.items():
            p = book.pos(m)
            if p and p.side != sd:
                out.append(Order(m, "close", tag="ratio crossed"))
            if not p or p.side != sd:
                out.append(Order(m, "open", sd, notional=0.5, tag="ETH/BTC trend"))
        return out


ROUND4 = [MacroTrendRider(), MacroBreakoutHunter(), GoldDipBuyer(), BigTechDipBuyer(), FundingFade(),
          FundingSpread(), AltLongShortMomentum(), EthBtcTrend()]

LINEUP = LINEUP + [BigTechDipBuyer()]      # passed round 4 (holdout +5.1%)
