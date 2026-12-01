"""Download 1m and 5m crypto history from MFP's own feed for the fast bots (round 10). Resumable: rerun to top up.

python fast_data.py
"""
import data as D

JOBS = ([("binance", c, "5m") for c in ["BTCUSDT", "ETHUSDT", "SOLUSDT"]]
        + [("binance", c, "1m") for c in ["BTCUSDT", "ETHUSDT", "SOLUSDT"]]
        + [("binance", c, "5m") for c in ["BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "AVAXUSDT", "LINKUSDT", "LTCUSDT"]])

if __name__ == "__main__":
    f = D._feed()
    for j in JOBS:
        try:
            D.fetch(f, *j)
        except Exception as ex:
            print("FAILED", j, ex, flush=True)
