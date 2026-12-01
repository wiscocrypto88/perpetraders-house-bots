"""Round 10: 24/7 fast crypto bots on 1m and 5m bars (rules fixed in PREREGISTRATION_R10.md before any run)."""
import numpy as np
import pandas as pd

from bots import Bot, BTC, ETH, SOL, ROTATION, RISK, ok
from engine import Order, atr, ema, rsi, sma, resample, htf

COINS3 = [BTC, ETH, SOL]
COINS10 = ROTATION


class TimedBot(Bot):
    """Entry from per-bar arrays (side, stop, target); exit by stop/target or after `hold` bars."""
    risk = RISK
    hold = 12

    def decide1(self, m, i, t, x, p, book):
        if p:
            return [Order(m, "close", tag="time")] if p.bars >= self.hold else []
        side = int(x["side"][i])
        if not side:
            return []
        c, st, tg = x["c"][i], x["stop"][i], x["target"][i]
        if not ok(c, st, tg) or (c - st) * side <= 0 or (tg - c) * side <= 0:
            return []
        return [Order(m, "open", side, stop=st, target=tg, risk=self.risk, tag=self.name)]


def trend_htf(df, rule, n_ema, slope=0):
    """Direction of the last *finished* higher-timeframe bar: +1 close above a rising EMA, -1 below a falling one."""
    h = resample(df, rule)
    e = ema(h.close, n_ema)
    up = (h.close > e) & ((e > e.shift(slope)) if slope else True)
    dn = (h.close < e) & ((e < e.shift(slope)) if slope else True)
    d = pd.Series(np.where(up, 1, np.where(dn, -1, 0)), index=h.index, dtype=float)
    return htf(d, df.index).fillna(0).to_numpy()


class TrendPullback5m(TimedBot):
    name = "Trend Pullback 5m"
    blurb = "Buys short dips inside the hourly trend on 10 coins, 5-minute bars, around the clock."
    rules = ["5m bars, 10 coins, 24/7. Trend = last 1h bar above a rising 50 EMA (down: mirror).",
             "Long when RSI(14) crosses back above 40 after dipping under 35 in the last hour (short: mirror at 60/65). "
             "Stop below the last hour's low (0.5 ATR), target 2R, out after 4 hours. Risk 0.5% per trade."]
    markets = COINS10
    tf = "5m"
    risk = 0.005
    hold = 48

    def prep1(self, df):
        c, l, h = df.close, df.low, df.high
        a = atr(df)
        r = rsi(c, 14)
        tr = trend_htf(df, "1h", 50, slope=3)
        was_lo = (r < 35).astype(float).rolling(12).max().shift(1) == 1
        was_hi = (r > 65).astype(float).rolling(12).max().shift(1) == 1
        L = (tr == 1) & was_lo.to_numpy() & ((r > 40) & (r.shift() <= 40)).to_numpy()
        S = (tr == -1) & was_hi.to_numpy() & ((r < 60) & (r.shift() >= 60)).to_numpy()
        lo12, hi12 = l.rolling(12).min().to_numpy(), h.rolling(12).max().to_numpy()
        cc, aa = c.to_numpy(), a.to_numpy()
        stop = np.where(L, lo12 - 0.5 * aa, np.where(S, hi12 + 0.5 * aa, np.nan))
        side = np.where(L, 1, np.where(S, -1, 0))
        target = cc + side * 2 * np.abs(cc - stop)
        return dict(c=cc, side=side, stop=stop, target=target)


class SqueezeBreakout5m(TimedBot):
    name = "Squeeze Breakout 5m"
    blurb = "Trades the breakout after volatility contracts on BTC, ETH and SOL, 5-minute bars, around the clock."
    rules = ["5m bars, BTC ETH SOL, 24/7. Squeeze = Bollinger(20,2) width at its lowest of the last 100 bars.",
             "Within 6 bars of a squeeze, a close outside the band enters that way. Stop at the 20 SMA, target 2R, "
             "out after 2 hours. Risk 1%."]
    markets = COINS3
    tf = "5m"
    hold = 24

    def prep1(self, df):
        c = df.close
        m, sd = sma(c, 20), c.rolling(20).std()
        up, lo = m + 2 * sd, m - 2 * sd
        w = (up - lo) / m
        sq = (w <= w.rolling(100).min()).astype(float).rolling(6).max() == 1
        L = (sq & (c > up)).to_numpy()
        S = (sq & (c < lo)).to_numpy()
        cc, mm = c.to_numpy(), m.to_numpy()
        side = np.where(L, 1, np.where(S, -1, 0))
        stop = np.where(side != 0, mm, np.nan)
        target = cc + side * 2 * np.abs(cc - stop)
        return dict(c=cc, side=side, stop=stop, target=target)


class MomentumBurst5m(TimedBot):
    name = "Momentum Burst 5m"
    blurb = "Jumps on sudden, high-volume 5-minute moves in 10 coins and rides them for up to an hour."
    rules = ["5m bars, 10 coins, 24/7. A bar that closes more than 3 ATR from the previous close on 3x average volume "
             "enters in that direction.", "Stop 1.5 ATR, target 3R, out after 1 hour. Risk 0.5% per trade."]
    markets = COINS10
    tf = "5m"
    risk = 0.005
    hold = 12

    def prep1(self, df):
        c, v = df.close, df.volume
        a = atr(df).shift(1)                       # ATR before the burst bar
        mv = c - c.shift(1)
        vol_ok = v > 3 * v.rolling(50).mean().shift(1)
        L = ((mv > 3 * a) & vol_ok).to_numpy()
        S = ((mv < -3 * a) & vol_ok).to_numpy()
        cc, aa = c.to_numpy(), a.to_numpy()
        side = np.where(L, 1, np.where(S, -1, 0))
        stop = cc - side * 1.5 * aa
        target = cc + side * 4.5 * aa
        return dict(c=cc, side=side, stop=np.where(side != 0, stop, np.nan), target=np.where(side != 0, target, np.nan))


class LiquidationSnapback5m(TimedBot):
    name = "Liquidation Snapback 5m"
    blurb = "Fades sudden 5-minute flushes that snap back, on 10 coins, around the clock."
    rules = ["5m bars, 10 coins, 24/7. A bar with a range over 4 ATR that closes in the top 30% of its range goes long "
             "(bottom 30%: short).", "Stop just past the bar's extreme, target the far end of the bar, out after 1 hour. "
             "Risk 0.5% per trade."]
    markets = COINS10
    tf = "5m"
    risk = 0.005
    hold = 12

    def prep1(self, df):
        o, h, l, c = df.open, df.high, df.low, df.close
        a = atr(df).shift(1)
        rng = h - l
        pos = (c - l) / rng.replace(0, np.nan)
        big = rng > 4 * a
        L = (big & (pos >= 0.7)).to_numpy()
        S = (big & (pos <= 0.3)).to_numpy()
        hh, ll, cc, aa = h.to_numpy(), l.to_numpy(), c.to_numpy(), a.to_numpy()
        side = np.where(L, 1, np.where(S, -1, 0))
        stop = np.where(L, ll - 0.25 * aa, np.where(S, hh + 0.25 * aa, np.nan))
        target = np.where(L, hh, np.where(S, ll, np.nan))
        return dict(c=cc, side=side, stop=stop, target=target)


class EmaScalper1m(TimedBot):
    name = "EMA Scalper 1m"
    blurb = "The classic 1-minute EMA 9/21 scalp in the direction of the 15-minute trend, BTC ETH SOL."
    rules = ["1m bars, BTC ETH SOL, 24/7. EMA 9 crosses EMA 21 in the direction of the 15m trend "
             "(last 15m close vs its 50 EMA).", "Stop 2 ATR, target 3R, out after 1 hour. Risk 1%."]
    markets = COINS3
    tf = "1m"
    hold = 60

    def prep1(self, df):
        c = df.close
        f, s = ema(c, 9), ema(c, 21)
        tr = trend_htf(df, "15min", 50)
        up = ((f > s) & (f.shift() <= s.shift())).to_numpy() & (tr == 1)
        dn = ((f < s) & (f.shift() >= s.shift())).to_numpy() & (tr == -1)
        cc, aa = c.to_numpy(), atr(df).to_numpy()
        side = np.where(up, 1, np.where(dn, -1, 0))
        stop = cc - side * 2 * aa
        target = cc + side * 6 * aa
        return dict(c=cc, side=side, stop=np.where(side != 0, stop, np.nan), target=np.where(side != 0, target, np.nan))


ROUND10 = [TrendPullback5m(), SqueezeBreakout5m(), MomentumBurst5m(), LiquidationSnapback5m(), EmaScalper1m()]


# ---- 15m / 30m versions of the passing 4h bots (added before any run) -----------------------------
import bots as B


class BreakoutHunter30m(B.BreakoutHunter):
    name = "Breakout Hunter 30m"
    blurb = "Breakout Hunter's channel breakouts on 30-minute bars across 10 coins, around the clock."
    rules = ["30m bars, 10 coins, 24/7. Long on a close above the 55-bar high, short below the 55-bar low.",
             "Stop 2 ATR, then trailed to the 20-bar opposite channel. Risk 0.5% per trade."]
    markets = COINS10
    tf = "30m"
    risk = 0.005


class TrendRider15m(B.TrendRider):
    name = "Trend Rider 15m"
    blurb = "Trend Rider's EMA 20/50 trend trades on 15-minute bars, BTC ETH SOL, around the clock."
    rules = ["15m bars, BTC ETH SOL, 24/7. Enter on the 20/50 EMA cross, stop 2.5 ATR then a 3 ATR trailing stop.",
             "Exit and reverse on the opposite cross. Risk 1% per trade."]
    markets = COINS3
    tf = "15m"


ROUND10 = ROUND10 + [BreakoutHunter30m(), TrendRider15m()]


# ---- Edge scan bot #1 (PREREGISTRATION_EDGE.md) --------------------------------------------------
class AsiaOpenFade(Bot):
    name = "Asia Open Fade"
    blurb = "Fades crypto's first half hour after 00:00 UTC (the Asia open), holding for 4 hours."
    rules = ["15m bars, BTC ETH SOL, every day. At 00:30 UTC: if the coin rose since 00:00 UTC, short; if it fell, long.",
             "Close after 4 hours. No stop. A third of the account per coin."]
    markets = COINS3
    tf = "15m"
    cap = 1.0

    def prep1(self, df):
        c = df.close
        close_t = df.index + pd.Timedelta(minutes=15)
        at = np.asarray((close_t.hour == 0) & (close_t.minute == 30))
        d30 = np.sign(c.to_numpy() - c.shift(2).to_numpy())
        side = np.where(at, -d30, 0)
        return dict(side=np.nan_to_num(side).astype(int))

    def decide1(self, m, i, t, x, p, book):
        if p:
            return [Order(m, "close", tag="4h")] if p.bars >= 16 else []
        s = int(x["side"][i])
        return [Order(m, "open", s, notional=1 / 3, tag="Asia open fade")] if s else []


ROUND10 = ROUND10 + [AsiaOpenFade()]


class AsiaOpenFadeHalf(AsiaOpenFade):
    name = "Asia Open Fade (Half Size)"
    rules = AsiaOpenFade.rules[:1] + ["Close after 4 hours. No stop. A sixth of the account per coin."]

    def decide1(self, m, i, t, x, p, book):
        out = super().decide1(m, i, t, x, p, book)
        return [o if o.action != "open" else Order(o.market, "open", o.side, notional=1 / 6, tag=o.tag) for o in out]


ROUND10 = ROUND10 + [AsiaOpenFadeHalf()]
