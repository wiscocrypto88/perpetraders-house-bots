"""Edge scan (PREREGISTRATION_EDGE.md): what does price do after simple events? Design data only (< 2025-11-01).

python edge_scan.py 15m          BTC ETH SOL on 15m bars -> results/edge_scan_15m.csv
python edge_scan.py 5m           BTC ETH SOL on 5m bars  -> results/edge_scan_5m.csv
python edge_scan.py 5m alts      BTC-leads-alts check on the 7 alts (5m)
"""
import os, sys
import numpy as np
import pandas as pd

import data as D
import data_extra as DX
from engine import atr, rsi, ema, resample, htf

HERE = os.path.dirname(os.path.abspath(__file__))
END = pd.Timestamp("2025-11-01", tz="UTC")
COINS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
ALTS = ["BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "AVAXUSDT", "LINKUSDT", "LTCUSDT"]
MINUTES = {"5m": 5, "15m": 15}
HORIZONS = {"15m": 15, "1h": 60, "4h": 240}
NY = "America/New_York"
COST_RED, COST_NORM = 0.0005, 0.0008


def load(coin, tf):
    df = D.bars("binance", coin, tf)
    return df[(df.index < END) & (df.index >= "2020-01-01")]


def crossing(cond):
    c = pd.Series(cond).fillna(False).astype(bool)
    return (c & ~c.shift(1, fill_value=False)).to_numpy()


def events(df, tf, coin):
    o, h, l, c, v = (df[k] for k in ("open", "high", "low", "close", "volume"))
    step = pd.Timedelta(minutes=MINUTES[tf])
    a = atr(df)
    out = {}
    for n in (20, 55, 100):
        up = c > h.rolling(n).max().shift(1)
        dn = c < l.rolling(n).min().shift(1)
        out[f"breakout {n}"] = np.where(up, 1, np.where(dn, -1, 0))
    spike = v > 3 * v.rolling(50).mean().shift(1)
    out["volume spike"] = np.where(spike, np.sign(c - o), 0)
    mv = c - c.shift(1)
    out["big bar 2ATR"] = np.where(mv.abs() > 2 * a.shift(1), np.sign(mv), 0)
    body = (c - o).abs()
    lw, uw = np.minimum(o, c) - l, h - np.maximum(o, c)
    rng_ok = (h - l) > 1.5 * a.shift(1)
    out["long wick"] = np.where(rng_ok & (lw > 2 * body) & (lw > uw), 1, np.where(rng_ok & (uw > 2 * body) & (uw > lw), -1, 0))
    r = rsi(c, 14)
    out["RSI extreme"] = np.where(crossing(r < 20), 1, np.where(crossing(r > 80), -1, 0))
    k24 = int(24 * 60 / MINUTES[tf])
    out["new 24h high/low"] = np.where(crossing(c > h.rolling(k24).max().shift(1)), 1,
                                       np.where(crossing(c < l.rolling(k24).min().shift(1)), -1, 0))
    # session opens: direction of the first 30 minutes, decided at the bar that closes at +30 min
    close_t = df.index + step
    utc_min = np.asarray(close_t.hour * 60 + close_t.minute)
    ny = close_t.tz_convert(NY)
    ny_min = np.asarray(ny.hour * 60 + ny.minute)
    open_at = pd.Series(c.shift(int(30 / MINUTES[tf])).to_numpy(), index=df.index)    # close 30 min earlier
    d30 = np.sign(c.to_numpy() - open_at.to_numpy())
    out["Asia open 30m"] = np.where(utc_min == 30, d30, 0)
    out["London open 30m"] = np.where(utc_min == 7 * 60 + 30, d30, 0)
    out["US open 30m"] = np.where((ny_min == 600) & (np.asarray(ny.weekday) < 5), d30, 0)
    # hourly trend, checked once an hour
    hb = resample(df, "1h")
    e = ema(hb.close, 50)
    tr = pd.Series(np.where((hb.close > e) & (e > e.shift(1)), 1, np.where((hb.close < e) & (e < e.shift(1)), -1, 0)),
                   index=hb.index, dtype=float)
    trend = htf(tr, df.index).fillna(0).to_numpy()
    out["hourly trend"] = np.where(utc_min % 60 == 0, trend, 0)
    sgn = np.sign(c - o)
    run = pd.Series(sgn).rolling(4).sum().to_numpy()
    out["run of 4 bars"] = np.where(crossing(run == 4), 1, np.where(crossing(run == -4), -1, 0))
    f = DX.funding(coin.replace("USDT", ""))
    if f is not None:
        f24 = f.rolling(24).mean()
        hi, lo = f24.rolling(2160, min_periods=2160).quantile(0.95), f24.rolling(2160, min_periods=2160).quantile(0.05)
        sig = pd.Series(np.where(f24 > hi, -1, np.where(f24 < lo, 1, 0)), index=f.index, dtype=float)
        known = sig.reindex(df.index + step - pd.Timedelta(hours=1), method="ffill").fillna(0).to_numpy()
        out["funding extreme"] = np.where(crossing(known == 1), 1, np.where(crossing(known == -1), -1, 0))
    return {k: np.nan_to_num(np.asarray(v, dtype=float)).astype(int) for k, v in out.items()}


def measure(df, d, hbars):
    """Non-overlapping signed returns: enter next open, exit at the close hbars later."""
    o, c = df.open.to_numpy(), df.close.to_numpy()
    idx = np.flatnonzero(d)
    rows, nxt = [], -1
    n = len(c)
    for i in idx:
        if i < nxt or i + hbars >= n:
            continue
        en, ex = o[i + 1], c[i + hbars]
        if not (np.isfinite(en) and np.isfinite(ex)) or en <= 0:
            continue
        rows.append((df.index[i], d[i] * (ex / en - 1)))
        nxt = i + hbars
    return pd.DataFrame(rows, columns=["t", "r"])


def scan(tf, coins):
    rec = []
    per = {}
    for coin in coins:
        df = load(coin, tf)
        ev = events(df, tf, coin)
        for name, d in ev.items():
            for hname, hm in HORIZONS.items():
                hb = max(1, hm // MINUTES[tf])
                m = measure(df, d, hb)
                m["coin"] = coin
                per.setdefault((name, hname), []).append(m)
    for (name, hname), parts in per.items():
        m = pd.concat(parts, ignore_index=True)
        if len(m) < 10:
            continue
        for direction, sgn in (("continuation", 1), ("reversal", -1)):
            r = sgn * m.r
            mean, sd, n = r.mean(), r.std(ddof=1), len(r)
            t = mean / (sd / np.sqrt(n)) if sd > 0 else np.nan
            coin_pos = int((sgn * m.groupby("coin").r.mean() > 0).sum())
            yrs = (sgn * m.groupby(m.t.dt.year).r.mean())
            yr_pos = int((yrs > 0).sum())
            cand = mean >= 0.0010 and t >= 3 and coin_pos == len(coins) and yr_pos >= 4 and n >= 300
            rec.append(dict(event=name, tf=tf, horizon=hname, direction=direction, n=n,
                            gross_pct=round(100 * mean, 3), net_reduced_pct=round(100 * (mean - COST_RED), 3),
                            net_normal_pct=round(100 * (mean - COST_NORM), 3), t=round(t, 2),
                            coins_pos=f"{coin_pos}/{len(coins)}", years_pos=f"{yr_pos}/{len(yrs)}",
                            CANDIDATE=cand))
    return pd.DataFrame(rec)


def scan_alts(tf="5m"):
    """BTC leads alts: BTC moves > 1.5 ATR in one bar -> trade each alt that way from the next bar."""
    b = load("BTCUSDT", tf)
    mv = b.close - b.close.shift(1)
    sig = pd.Series(np.where(mv.abs() > 1.5 * atr(b).shift(1), np.sign(mv), 0), index=b.index)
    per = {}
    for coin in ALTS:
        df = load(coin, tf)
        d = sig.reindex(df.index).fillna(0).astype(int).to_numpy()
        for hname, hm in HORIZONS.items():
            m = measure(df, d, max(1, hm // MINUTES[tf]))
            m["coin"] = coin
            per.setdefault(("BTC leads alts", hname), []).append(m)
    rec = []
    for (name, hname), parts in per.items():
        m = pd.concat(parts, ignore_index=True)
        for direction, sgn in (("continuation", 1), ("reversal", -1)):
            r = sgn * m.r
            mean, sd, n = r.mean(), r.std(ddof=1), len(r)
            t = mean / (sd / np.sqrt(n))
            coin_pos = int((sgn * m.groupby("coin").r.mean() > 0).sum())
            yrs = sgn * m.groupby(m.t.dt.year).r.mean()
            yr_pos = int((yrs > 0).sum())
            cand = mean >= 0.0010 and t >= 3 and coin_pos == len(ALTS) and yr_pos >= 4 and n >= 300
            rec.append(dict(event=name, tf=tf, horizon=hname, direction=direction, n=n,
                            gross_pct=round(100 * mean, 3), net_reduced_pct=round(100 * (mean - COST_RED), 3),
                            net_normal_pct=round(100 * (mean - COST_NORM), 3), t=round(t, 2),
                            coins_pos=f"{coin_pos}/{len(ALTS)}", years_pos=f"{yr_pos}/{len(yrs)}", CANDIDATE=cand))
    return pd.DataFrame(rec)


if __name__ == "__main__":
    tf = sys.argv[1] if len(sys.argv) > 1 else "15m"
    alts = len(sys.argv) > 2 and sys.argv[2] == "alts"
    res = scan_alts(tf) if alts else scan(tf, COINS)
    tf = tf + ("_alts" if alts else "")
    res = res.sort_values("t", ascending=False)
    res.to_csv(os.path.join(HERE, "results", f"edge_scan_{tf}.csv"), index=False)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_rows", 200)
    print(f"{len(res)} checks on {tf}. Candidates (all rules met):")
    print(res[res.CANDIDATE].to_string(index=False) if res.CANDIDATE.any() else "  none")
    print("\nTop 20 by t-stat:")
    print(res.head(20).to_string(index=False))
