"""Round 9 bots (rules fixed in PREREGISTRATION_R9.md before any run)."""
import numpy as np
import pandas as pd

from bots import Bot, BTC, ETH, SOL
from bots_r8 import FastBot, INDEX, session
from engine import Order

NONE = np.nan


def prev_close(s):
    """Previous session's 16:00 close (close of the bar opening 15:55) for every bar, by NY date."""
    c, mins, day = s["c"], s["mins"], s["day"]
    last = pd.Series(c[mins == 955], index=pd.Index(day[mins == 955]))
    last = last[~last.index.duplicated(keep="last")]
    days = pd.Index(sorted(set(day)))
    pc = last.reindex(days).ffill().shift(1)
    return pd.Series(day).map(pc).to_numpy(float)


class LastHalfHour(FastBot):
    name = "Last Half Hour"
    blurb = "Index intraday momentum: the morning's direction tends to repeat in the last half hour."
    rules = ["5m bars, S&P 500 and Nasdaq-100 perps. At 15:30 New York, long if the market is up from yesterday's close "
             "to 10:00 today, short if down.", "Safety stop 2 ATR, closed at 15:55. Every trading day."]

    def prep1(self, df):
        s = session(df)
        c, mins, a = s["c"], s["mins"], s["atr"]
        pc = prev_close(s)
        at10 = pd.Series(np.where(mins == 595, c, np.nan)).groupby(s["day"]).transform("max").to_numpy()
        r1 = at10 / pc - 1
        go = s["rth"] & (mins == 925) & np.isfinite(r1) & (r1 != 0)
        side = np.where(go, np.sign(r1), 0).astype(int)
        stop = np.where(side != 0, c - side * 2 * a, NONE)
        target = np.where(side != 0, c + side * 100 * a, NONE)        # no target
        return dict(c=c, side=side, stop=stop, target=target, flat=s["flat"], day=s["day"])


class GapFade(FastBot):
    name = "Gap Fade"
    blurb = "Fades big opening gaps on the index perps back toward the previous close."
    rules = ["5m bars, S&P 500 and Nasdaq-100 perps. If the 09:30 open is more than 0.5% above yesterday's close, short "
             "after the first bar (long if more than 0.5% below).",
             "Target yesterday's close, stop 1 ATR beyond the first bar's high/low, closed by 15:55."]

    def prep1(self, df):
        s = session(df)
        c, o, h, l, mins, a = s["c"], s["o"], s["h"], s["l"], s["mins"], s["atr"]
        pc = prev_close(s)
        first = s["rth"] & (mins == 570)
        gap = o / pc - 1
        side = np.where(first & (gap > 0.005), -1, np.where(first & (gap < -0.005), 1, 0))
        stop = np.where(side < 0, h + a, np.where(side > 0, l - a, NONE))
        target = np.where(side != 0, pc, NONE)
        return dict(c=c, side=side, stop=stop, target=target, flat=s["flat"], day=s["day"])


class PowerHour(FastBot):
    name = "Power Hour"
    blurb = "Rides a strong index day into the close."
    rules = ["5m bars, S&P 500 and Nasdaq-100 perps. At 15:00 New York, long if the day is up 0.5%+ from the open and "
             "above VWAP (short: mirror).", "Stop 1.5 ATR, closed at 15:55."]

    def prep1(self, df):
        s = session(df)
        c, o, mins, v, a, day = s["c"], s["o"], s["mins"], s["vwap"], s["atr"], s["day"]
        op = pd.Series(np.where(mins == 570, o, np.nan)).groupby(day).transform("max").to_numpy()
        mv = c / op - 1
        at = s["rth"] & (mins == 895)
        side = np.where(at & (mv > 0.005) & (c > v), 1, np.where(at & (mv < -0.005) & (c < v), -1, 0))
        stop = np.where(side != 0, c - side * 1.5 * a, NONE)
        target = np.where(side != 0, c + side * 100 * a, NONE)
        return dict(c=c, side=side, stop=stop, target=target, flat=s["flat"], day=day)


class CryptoOpeningDrive(FastBot):
    name = "Crypto Opening Drive"
    blurb = "Follows a strong move in BTC, ETH or SOL during the first half hour of the US stock market."
    rules = ["15m bars, BTC ETH SOL, weekdays. At 10:00 New York: moved more than 0.8% since 09:30 and closing in the "
             "top quarter of the 09:30-10:00 range: long (short: mirror).",
             "Stop at the middle of that range, target 2R, closed at 15:55."]
    markets = [BTC, ETH, SOL]
    tf = "15m"

    def prep1(self, df):
        s = session(df)
        c, o, h, l, mins, day = s["c"], s["o"], s["h"], s["l"], s["mins"], s["day"]
        first = s["rth"] & (mins < 600)
        g = pd.DataFrame({"d": day, "o": o, "h": h, "l": l})[first]
        op = g[mins[first] == 570].groupby("d").o.first()
        hi, lo = g.groupby("d").h.max(), g.groupby("d").l.min()
        D = pd.Series(day)
        O, H, Lo = D.map(op).to_numpy(float), D.map(hi).to_numpy(float), D.map(lo).to_numpy(float)
        at = s["rth"] & (mins == 585)
        mv = c / O - 1
        L = at & (mv > 0.008) & (c >= Lo + 0.75 * (H - Lo))
        S = at & (mv < -0.008) & (c <= H - 0.75 * (H - Lo))
        side = np.where(L, 1, np.where(S, -1, 0))
        stop = np.where(side != 0, (H + Lo) / 2, NONE)
        flat = s["rth"] & (mins == 945)                  # 15m bar ending 16:00: last bar of the session
        return dict(c=c, side=side, stop=stop, target=np.full(len(c), NONE), flat=flat, day=day)


class CryptoTurnOfMonth(Bot):
    name = "Crypto Turn of the Month"
    blurb = "Holds BTC and ETH over the turn of each month."
    rules = ["1h bars. Buy BTC and ETH at 00:00 UTC on the last calendar day of the month, sell at 00:00 UTC on the 4th.",
             "No stop. Half the account per coin."]
    markets = [BTC, ETH]
    tf = "1h"
    cap = 1.0

    def prep1(self, df):
        t = df.index
        nxt = t + pd.Timedelta(hours=1)                   # decide at the close of the 23:00 bar -> fill at 00:00
        last_day = (nxt + pd.Timedelta(days=1)).month != nxt.month
        enter = (nxt.hour == 0) & np.asarray(last_day)
        exit_ = (nxt.hour == 0) & (nxt.day == 4)
        return dict(enter=np.asarray(enter), exit=np.asarray(exit_))

    def decide1(self, m, i, t, x, p, book):
        if p and x["exit"][i]:
            return [Order(m, "close", tag="4th")]
        if not p and x["enter"][i]:
            return [Order(m, "open", 1, notional=0.5, tag="month end")]
        return []


ROUND9 = [LastHalfHour(), GapFade(), PowerHour(), CryptoOpeningDrive(), CryptoTurnOfMonth()]
