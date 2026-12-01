"""Round 8: fast intraday bots on the index perps, 5m bars (rules fixed in PREREGISTRATION_R8.md before any run)."""
import numpy as np
import pandas as pd

from bots import Bot, RISK, ok
from engine import Order, atr

NY = "America/New_York"
SP500, XYZ100 = "hyperliquid|xyz:SP500", "composite|XYZ100"
INDEX = [SP500, XYZ100]


def session(df):
    """NY-time pieces every round 8 bot uses."""
    ny = df.index.tz_convert(NY)
    mins = np.asarray(ny.hour * 60 + ny.minute)
    day = np.asarray(ny.date)
    rth = (mins >= 570) & (mins < 960) & (np.asarray(ny.weekday) < 5)
    h, l, c = df.high.to_numpy(), df.low.to_numpy(), df.close.to_numpy()
    tp = pd.Series(np.where(rth, (h + l + c) / 3, np.nan), index=df.index)
    g = pd.Series(day, index=df.index)
    vwap = (tp.fillna(0).groupby(g).cumsum() / tp.notna().astype(float).groupby(g).cumsum().replace(0, np.nan))
    vwap = vwap.where(rth).to_numpy()
    return dict(mins=mins, day=day, rth=rth, h=h, l=l, c=c, o=df.open.to_numpy(), vwap=vwap,
                atr=atr(df).to_numpy(), flat=rth & (mins == 950), ny=ny)


class FastBot(Bot):
    """Shared decide: flat at 15:55, one position per market, at most `per_day` entries a day per market."""
    markets = INDEX
    tf = "5m"
    per_day = 1

    def prepare(self, frames):
        self._n = {}
        return super().prepare(frames)

    def decide1(self, m, i, t, x, p, book):
        if p:
            return [Order(m, "close", tag="15:55")] if x["flat"][i] else []
        side = int(x["side"][i])
        if not side:
            return []
        key = (m, x["day"][i])
        if self._n.get(key, 0) >= self.per_day:
            return []
        c, st = x["c"][i], x["stop"][i]
        rk = (c - st) * side
        if not ok(c, st) or rk <= 0:
            return []
        tg = x["target"][i] if np.isfinite(x["target"][i]) else c + side * 2 * rk
        if (tg - c) * side <= 0:
            return []
        self._n[key] = self._n.get(key, 0) + 1
        return [Order(m, "open", side, stop=st, target=tg, risk=RISK, tag=self.name)]


class VwapPullback(FastBot):
    name = "VWAP Pullback"
    blurb = "Buys dips to VWAP on trending index days (and sells rips on down days), 5-minute bars."
    rules = ["5m bars, S&P 500 and Nasdaq-100 perps, 10:00-15:00 New York. Trend up: the previous 6 closes all above "
             "VWAP and VWAP higher than 6 bars ago.",
             "Long when a bar dips to VWAP and closes back above it. Stop below that bar's low (0.25 ATR), target 2R. "
             "Short: mirror. One trade a day per market, flat by 15:55."]

    def prep1(self, df):
        s = session(df)
        c, v, l, h, a, mins = s["c"], s["vwap"], s["l"], s["h"], s["atr"], s["mins"]
        above = pd.Series((c > v).astype(float)).shift(1).rolling(6).min().to_numpy() == 1
        below = pd.Series((c < v).astype(float)).shift(1).rolling(6).min().to_numpy() == 1
        v6 = np.r_[np.full(6, np.nan), v[:-6]]
        win = s["rth"] & (mins >= 600) & (mins < 900)
        L = win & above & (v > v6) & (l <= v) & (c > v)
        S = win & below & (v < v6) & (h >= v) & (c < v)
        side = np.where(L, 1, np.where(S, -1, 0))
        stop = np.where(L, l - 0.25 * a, np.where(S, h + 0.25 * a, np.nan))
        return dict(c=c, side=side, stop=stop, target=np.full(len(c), np.nan), flat=s["flat"], day=s["day"])


class OvernightBreakout(FastBot):
    name = "Overnight Range Breakout"
    blurb = "Trades the first break of the overnight range on the index perps, 5-minute bars."
    rules = ["5m bars, S&P 500 and Nasdaq-100 perps. Overnight range = high and low from 18:00 to 09:30 New York.",
             "09:35-12:00: long on the first close above the overnight high, short on the first close below the low. "
             "Stop 1.5 ATR, target 2R, one trade a day per market, flat by 15:55."]

    def prep1(self, df):
        s = session(df)
        c, a, mins, ny = s["c"], s["atr"], s["mins"], s["ny"]
        key = np.asarray((ny + pd.Timedelta(hours=6)).date)          # 18:00 belongs to the next session
        on = (mins >= 1080) | (mins < 570)
        g = pd.DataFrame({"k": key, "h": s["h"], "l": s["l"]})[on]
        onh, onl = g.groupby("k").h.max(), g.groupby("k").l.min()
        H = pd.Series(key).map(onh).to_numpy(dtype=float)
        Lo = pd.Series(key).map(onl).to_numpy(dtype=float)
        win = s["rth"] & (mins >= 575) & (mins < 720)
        L = win & (c > H)
        S = win & (c < Lo)
        side = np.where(L, 1, np.where(S, -1, 0))
        stop = np.where(L, c - 1.5 * a, np.where(S, c + 1.5 * a, np.nan))
        return dict(c=c, side=side, stop=stop, target=np.full(len(c), np.nan), flat=s["flat"], day=s["day"])


class QuietVwapFade(FastBot):
    name = "Quiet-Day VWAP Fade"
    blurb = "On quiet days, fades stretches away from VWAP back to VWAP, 5-minute bars."
    rules = ["5m bars, S&P 500 and Nasdaq-100 perps, only when the previous session's range was below its 20-session "
             "median. 10:30-15:00 New York, band = 2 x the stdev of (close - VWAP) over the last 24 session bars.",
             "Short above VWAP + band, long below VWAP - band. Target VWAP, stop one band beyond entry. "
             "Up to 2 trades a day per market, flat by 15:55."]
    per_day = 2

    def prep1(self, df):
        s = session(df)
        c, v, mins, rth, day = s["c"], s["vwap"], s["mins"], s["rth"], s["day"]
        dr = pd.DataFrame({"d": day, "h": s["h"], "l": s["l"]})[rth].groupby("d").agg(h=("h", "max"), l=("l", "min"))
        r = dr.h - dr.l
        prev = r.shift(1)
        quiet_day = (prev < prev.rolling(20).median())
        quiet = pd.Series(day).map(quiet_day).fillna(False).to_numpy(dtype=bool)
        dev = pd.Series(c - v)[rth]
        sd = dev.rolling(24).std().reindex(range(len(c))).to_numpy()
        band = 2 * sd
        win = rth & quiet & (mins >= 630) & (mins < 900) & np.isfinite(band)
        S = win & (c > v + band)
        L = win & (c < v - band)
        side = np.where(L, 1, np.where(S, -1, 0))
        stop = np.where(L, c - band, np.where(S, c + band, np.nan))
        return dict(c=c, side=side, stop=stop, target=np.where(side != 0, v, np.nan), flat=s["flat"], day=day)


class OpeningDrive(FastBot):
    name = "Opening Drive"
    blurb = "Follows a strong first 30 minutes on the index perps, 5-minute bars."
    rules = ["5m bars, S&P 500 and Nasdaq-100 perps. At the 10:00 New York close: up more than 0.4% from the 09:30 open "
             "and closing in the top quarter of the first 30 minutes' range: long (short: mirror).",
             "Stop at the middle of that range, target 2R, otherwise closed at 15:55. One trade a day per market."]

    def prep1(self, df):
        s = session(df)
        c, o, h, l, mins, day = s["c"], s["o"], s["h"], s["l"], s["mins"], s["day"]
        first = s["rth"] & (mins < 600)
        g = pd.DataFrame({"d": day, "o": o, "h": h, "l": l})[first]
        op = g[mins[first] == 570].groupby("d").o.first()
        hi, lo = g.groupby("d").h.max(), g.groupby("d").l.min()
        D = pd.Series(day)
        O, H, Lo = D.map(op).to_numpy(float), D.map(hi).to_numpy(float), D.map(lo).to_numpy(float)
        at = s["rth"] & (mins == 595)
        mv = c / O - 1
        L = at & (mv > 0.004) & (c >= Lo + 0.75 * (H - Lo))
        S = at & (mv < -0.004) & (c <= H - 0.75 * (H - Lo))
        side = np.where(L, 1, np.where(S, -1, 0))
        mid = (H + Lo) / 2
        stop = np.where(side != 0, mid, np.nan)
        return dict(c=c, side=side, stop=stop, target=np.full(len(c), np.nan), flat=s["flat"], day=day)


ROUND8 = [VwapPullback(), OvernightBreakout(), QuietVwapFade(), OpeningDrive()]
