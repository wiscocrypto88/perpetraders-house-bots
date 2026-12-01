"""Extra history for round 4: Yahoo daily prices (stand-ins for MFP markets with short history) and
Hyperliquid hourly funding rates (crowding signal). Both are free, public, no key.

python data_extra.py        download / refresh everything (safe to rerun)
"""
import json, os, time, urllib.request
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

# MFP market -> Yahoo symbol
YAHOO = {
    "binance|XAUUSDT": "GC=F", "binance|XAGUSDT": "SI=F", "binance|COPPERUSDT": "HG=F",
    "hyperliquid|xyz:BRENTOIL": "BZ=F", "hyperliquid|xyz:JP225": "^N225",
    "veranta|EURUSD": "EURUSD=X", "veranta|USDJPY": "JPY=X", "veranta|GBPUSD": "GBPUSD=X",
    "veranta|AUDUSD": "AUDUSD=X", "veranta|USDCAD": "CAD=X", "veranta|USDCHF": "CHF=X",
    "hyperliquid|xyz:AAPL": "AAPL", "hyperliquid|xyz:AMZN": "AMZN", "hyperliquid|xyz:MSFT": "MSFT",
    "hyperliquid|xyz:SP500": "^GSPC", "composite|XYZ100": "^NDX",
}
FUND_COINS = ["BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "ADA", "AVAX", "LINK", "LTC"]
UA = {"User-Agent": "Mozilla/5.0"}


def _slug(sym):
    return sym.replace("^", "").replace("=", "_")


def yahoo_path(market):
    return os.path.join(DATA, f"yahoo_{_slug(YAHOO[market])}_1d.pkl")


def yahoo_bars(market):
    """Daily bars indexed at 00:00 UTC of the trading date, or None."""
    if market not in YAHOO or not os.path.exists(yahoo_path(market)):
        return None
    return pd.read_pickle(yahoo_path(market))


def fetch_yahoo(market, start="2010-01-01", save=True):
    sym = YAHOO[market]
    p1 = int(pd.Timestamp(start, tz="UTC").timestamp())
    p2 = int(time.time())
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}"
           f"?period1={p1}&period2={p2}&interval=1d")
    r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    tz = r["meta"]["exchangeTimezoneName"]
    idx = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(tz).normalize().tz_localize(None)
    df = pd.DataFrame({k: q[k] for k in ("open", "high", "low", "close")}, index=idx.tz_localize("UTC"))
    df["volume"] = 0.0
    df = df.dropna()
    df = df[(df.high >= df.low) & (df.close > 0)]
    df = df[~df.index.duplicated(keep="last")].sort_index()
    if save:
        df.to_pickle(yahoo_path(market))
    if save:
        print(f"{market} ({sym}): {len(df)} days {df.index[0]:%Y-%m-%d} -> {df.index[-1]:%Y-%m-%d}")
    return df


def fund_path(coin):
    return os.path.join(DATA, f"hlfund_{coin}.pkl")


def funding(coin):
    """Hourly Hyperliquid funding rate (fraction per hour), UTC index, or None."""
    p = fund_path(coin)
    return pd.read_pickle(p) if os.path.exists(p) else None


def fetch_funding(coin, start="2023-05-01"):
    old = funding(coin)
    cur = int((old.index[-1].timestamp() + 1) * 1000) if old is not None and len(old) else \
        int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    rows = []
    while True:
        body = json.dumps({"type": "fundingHistory", "coin": coin, "startTime": cur}).encode()
        req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=body,
                                     headers={"Content-Type": "application/json"})
        for attempt in range(5):
            try:
                r = json.load(urllib.request.urlopen(req, timeout=30))
                break
            except Exception:
                time.sleep(2 + 3 * attempt)
                if attempt == 4:
                    raise
        if not r:
            break
        rows += [(x["time"], float(x["fundingRate"])) for x in r]
        nxt = max(x["time"] for x in r) + 1
        if nxt <= cur or len(r) < 2:
            break
        cur = nxt
        time.sleep(0.3)
    new = pd.Series({pd.Timestamp(t, unit="ms", tz="UTC").floor("1h"): v for t, v in rows}, dtype=float)
    s = pd.concat([old, new]) if old is not None else new
    s = s[~s.index.duplicated(keep="last")].sort_index()
    s.to_pickle(fund_path(coin))
    print(f"funding {coin}: {len(s)} hours {s.index[0]:%Y-%m-%d} -> {s.index[-1]:%Y-%m-%d}")
    return s


if __name__ == "__main__":
    for m in YAHOO:
        try:
            fetch_yahoo(m)
        except Exception as ex:
            print("FAILED", m, ex)
    for c in FUND_COINS:
        try:
            fetch_funding(c)
        except Exception as ex:
            print("FAILED funding", c, ex)
