"""Price history for the house bots, straight from MyFundedPerps' own market stream (candles.history).

python data.py            download / top up everything in UNIVERSE (resumes, safe to rerun)
bars("binance", "BTCUSDT", "15m")  -> DataFrame indexed by UTC open time: open high low close volume

Uses the API key in ../mfp-guard/.env (read there, never printed).
"""
import os, sys, time
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
GUARD = os.path.join(HERE, "..", "mfp-guard")
sys.path.insert(0, GUARD)
DATA = os.path.join(HERE, "data")
os.makedirs(DATA, exist_ok=True)

STEP = {"1m": 60_000, "3m": 180_000, "5m": 300_000, "15m": 900_000, "1h": 3_600_000}
START = int(pd.Timestamp("2020-01-01", tz="UTC").timestamp() * 1000)

CRYPTO = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT",
          "AVAXUSDT", "LINKUSDT", "LTCUSDT"]
UNIVERSE = ([("binance", s, "15m") for s in ["BTCUSDT", "ETHUSDT", "SOLUSDT"]]
            + [("binance", s, "1h") for s in CRYPTO]
            + [("binance", "XAUUSDT", "15m"), ("binance", "XAGUSDT", "15m"), ("veranta", "EURUSD", "15m"),
               ("hyperliquid", "xyz:SP500", "15m"), ("ostium", "DJI", "15m")])


HARNESS = os.path.join(HERE, "..", "Strategy_Review", "harness", "data")
# Long stand-in history for MFP index perps whose own history is short: HistData cash indices, Nov 2010 - Oct 2026.
PROXY = {"hyperliquid|xyz:SP500": "ES", "composite|XYZ100": "NQ"}


def proxy_bars(market, tf="15m"):
    tag = PROXY.get(market)
    p = os.path.join(DATA, f"proxy_{tag}_{tf}.pkl")
    if not tag or tf not in ("15m", "5m"):
        return None
    if not os.path.exists(p):
        src = os.path.join(HARNESS, f"hd_{tag}_{tf}.pkl")
        if not os.path.exists(src):
            return None
        d = pd.read_pickle(src).rename(columns=str.lower)
        d.index = d.index.tz_convert("UTC")
        d["volume"] = 0.0
        d.to_pickle(p)
    return pd.read_pickle(p)


def path(provider, coin, tf):
    return os.path.join(DATA, f"{provider}_{coin.replace(':', '-')}_{tf}.pkl")


def bars(provider, coin, tf):
    df = pd.read_pickle(path(provider, coin, tf))
    return df[~df.index.duplicated(keep="last")].sort_index()


def _feed():
    import guard, mfpws
    feed = mfpws.MarketFeed(guard.Config(guard.load_env()).key, log=lambda *a: None)
    feed.start([])
    for _ in range(60):
        if feed.connected:
            return feed
        time.sleep(0.5)
    raise SystemExit("could not connect to the MFP market stream")


def fetch(feed, provider, coin, tf, log=print):
    p = path(provider, coin, tf)
    old = pd.read_pickle(p) if os.path.exists(p) else None
    step = STEP[tf]
    cur = int(old.index[-1].timestamp() * 1000) + step if old is not None and len(old) else START
    now = int(time.time() * 1000)
    rows, empty = [], 0
    while cur < now - step:
        end = min(cur + 1000 * step, now)
        for attempt in range(5):
            try:
                r = feed.candles(provider, coin, tf, cur, end)
                break
            except Exception as ex:
                time.sleep(2 + 3 * attempt)
                if attempt == 4:
                    raise
        r = [c for c in r if c.get("isFinal", True)]
        if not r:
            empty += 1
            cur = end          # nothing listed yet in this window: skip ahead
            continue
        rows += [(c["openTime"], float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"]),
                  float(c.get("volume") or 0)) for c in r]
        cur = max(c["openTime"] for c in r) + step
        time.sleep(0.15)
    new = pd.DataFrame(rows, columns=["t", "open", "high", "low", "close", "volume"])
    new.index = pd.to_datetime(new.pop("t"), unit="ms", utc=True)
    df = pd.concat([old, new]) if old is not None else new
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df.to_pickle(p)
    log(f"{provider} {coin} {tf}: {len(df)} bars {df.index[0]:%Y-%m-%d} -> {df.index[-1]:%Y-%m-%d %H:%M} (+{len(new)})")
    return df


if __name__ == "__main__":
    f = _feed()
    for u in UNIVERSE:
        try:
            fetch(f, *u)
        except Exception as ex:
            print("FAILED", u, ex)
