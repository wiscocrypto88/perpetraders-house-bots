"""python -m unittest test_engine"""
import unittest
import numpy as np
import pandas as pd

import engine as E
from engine import Order, backtest


def frame(rows, start="2024-01-01 01:00", freq="1h"):
    idx = pd.date_range(start, periods=len(rows), freq=freq, tz="UTC")
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx).assign(volume=1.0)


class Script:
    """A bot that sends pre-set orders at given bar numbers."""
    tf, cap = "1h", 3.0

    def __init__(self, plan):
        self.plan = plan

    def prepare(self, frames):
        return {}

    def decide(self, i, t, prep, book):
        return self.plan.get(i, [])


M = "binance|BTCUSDT"
FLAT = [(100, 101, 99, 100)] * 3


class EngineTests(unittest.TestCase):
    def test_fills_next_open_and_charges_costs(self):
        rows = FLAT + [(110, 111, 109, 110), (120, 121, 119, 120), (130, 131, 129, 130)]
        bot = Script({2: [Order(M, "open", 1, notional=1.0)], 4: [Order(M, "close")]})
        tr, curve = backtest(bot, {M: frame(rows)}, 100_000, {M: 3})
        t = tr.iloc[0]
        self.assertAlmostEqual(t.entry, 110 * (1 + E.SLIP_BPS / 1e4))       # bar 3 open + slippage
        self.assertAlmostEqual(t.exit, 130 * (1 - E.SLIP_BPS / 1e4))        # bar 5 open - slippage
        qty = 100_000 / t.entry
        self.assertAlmostEqual(t.qty, qty)
        fees = qty * 110 * 3e-4 + qty * 130 * 3e-4
        self.assertAlmostEqual(t.fees, fees, places=6)
        self.assertAlmostEqual(t.net, qty * (t.exit - t.entry) - fees - t.funding, places=6)
        self.assertAlmostEqual(curve.iloc[-1], 100_000 + t.net, places=4)

    def test_stop_fills_at_stop_or_gap_open(self):
        rows = FLAT + [(100, 101, 95, 96), (90, 91, 85, 86)]
        bot = Script({2: [Order(M, "open", 1, stop=97, risk=0.01)]})
        tr, _ = backtest(bot, {M: frame(rows)}, 100_000, {M: 3})
        self.assertEqual(tr.iloc[0].why, "stop")
        self.assertAlmostEqual(tr.iloc[0].exit, 97 * (1 - E.SLIP_BPS / 1e4))
        bot = Script({3: [Order(M, "open", 1, stop=97, risk=0.01)]})   # enters bar 4 open (90) < stop: skipped
        tr, _ = backtest(bot, {M: frame(rows)}, 100_000, {M: 3})
        self.assertEqual(len(tr), 0)
        rows2 = FLAT + [(100, 101, 99, 100), (90, 91, 85, 86)]
        bot = Script({2: [Order(M, "open", 1, stop=97, risk=0.01)]})
        tr, _ = backtest(bot, {M: frame(rows2)}, 100_000, {M: 3})
        self.assertAlmostEqual(tr.iloc[0].exit, 90 * (1 - E.SLIP_BPS / 1e4))   # gapped through: fills at open

    def test_risk_sizing_and_leverage_cap(self):
        rows = FLAT + [(100, 101, 99, 100)] * 2
        tr, _ = backtest(Script({2: [Order(M, "open", 1, stop=98, risk=0.01)]}), {M: frame(rows)}, 100_000, {M: 3})
        self.assertAlmostEqual(tr.iloc[0].qty, 1000 / (tr.iloc[0].entry - 98))
        tr, _ = backtest(Script({2: [Order(M, "open", 1, stop=99.99, risk=0.01)]}), {M: frame(rows)}, 100_000, {M: 3})
        self.assertAlmostEqual(tr.iloc[0].qty * tr.iloc[0].entry, 300_000)      # capped at 3x

    def test_stop_before_target_when_both_touched(self):
        rows = FLAT + [(100, 110, 90, 100)]
        bot = Script({2: [Order(M, "open", 1, stop=95, target=105, risk=0.01)]})
        tr, _ = backtest(bot, {M: frame(rows)}, 100_000, {M: 3})
        self.assertEqual(tr.iloc[0].why, "stop")

    def test_funding_longs_pay_shorts_receive(self):
        rows = [(100, 100, 100, 100)] * 30
        f = frame(rows, start="2024-01-01 00:00")
        tr, _ = backtest(Script({0: [Order(M, "open", 1, notional=1.0)], 25: [Order(M, "close")]}), {M: f}, 100_000, {M: 3})
        self.assertGreater(tr.iloc[0].funding, 0)                 # 08:00, 16:00, 00:00 -> 3 payments
        self.assertAlmostEqual(tr.iloc[0].funding, 3 * tr.iloc[0].qty * 100 * E.FUNDING_8H)
        tr, _ = backtest(Script({0: [Order(M, "open", -1, notional=1.0)], 25: [Order(M, "close")]}), {M: f}, 100_000, {M: 3})
        self.assertLess(tr.iloc[0].funding, 0)
        X = "binance|XAUUSDT"
        tr, _ = backtest(Script({0: [Order(X, "open", 1, notional=1.0)], 25: [Order(X, "close")]}), {X: f}, 100_000, {X: 3})
        self.assertEqual(tr.iloc[0].funding, 0)

    def test_funding_survives_a_missing_bar(self):
        f = frame([(100, 100, 100, 100)] * 30, start="2024-01-01 00:00")
        g = f.drop(f.index[8])                       # no bar at 08:00, a funding time
        S = "hyperliquid|xyz:SP500"
        tr, curve = backtest(Script({0: [Order(S, "open", 1, notional=1.0)], 25: [Order(S, "close")]}),
                             {S: g, M: f}, 100_000, {S: 3, M: 3})
        self.assertTrue(np.isfinite(curve).all())
        self.assertAlmostEqual(tr.iloc[0].funding, 3 * tr.iloc[0].qty * 100 * E.FUNDING_8H)

    def test_funding_on_daily_bars_and_gaps(self):
        idx = pd.DatetimeIndex(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-08"], tz="UTC")   # 5-day gap
        f = pd.DataFrame({c: 100.0 for c in ("open", "high", "low", "close")}, index=idx).assign(volume=1.0)
        tr, _ = backtest(Script({0: [Order(M, "open", 1, notional=1.0)], 2: [Order(M, "close")]}), {M: f}, 100_000, {M: 3})
        # held Jan 2 open -> Jan 8 open: 6 days = 18 funding times, including the 5-day gap
        self.assertAlmostEqual(tr.iloc[0].funding, 18 * tr.iloc[0].qty * 100 * E.FUNDING_8H)
        tr, _ = backtest(Script({1: [Order(M, "open", 1, notional=1.0)]}), {M: f}, 100_000, {M: 3})
        # opened Jan 3, still open at the last bar (Jan 8): only the 15 funding times after it opened
        self.assertAlmostEqual(tr.iloc[0].funding, 15 * tr.iloc[0].qty * 100 * E.FUNDING_8H)

    def test_htf_has_no_lookahead(self):
        idx = pd.date_range("2024-01-01", periods=16, freq="1h", tz="UTC")
        df = pd.DataFrame({"open": range(16), "high": range(16), "low": range(16), "close": range(16),
                           "volume": 1.0}, index=idx, dtype=float)
        h4 = E.resample(df, "4h")
        a = E.htf(h4.close, idx)
        self.assertTrue(np.isnan(a.iloc[2]))       # bar 02:00-03:00: first 4h bar not finished
        self.assertEqual(a.iloc[3], 3.0)           # bar 03:00-04:00 closes with it: sees close of bar 3
        self.assertEqual(a.iloc[6], 3.0)
        self.assertEqual(a.iloc[7], 7.0)


if __name__ == "__main__":
    unittest.main()
