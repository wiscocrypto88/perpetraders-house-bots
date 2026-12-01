"""Live/backtest parity: the live runner only sees the last WARMUP bars, the backtest sees everything.
For random past bars, both must reach the same decision (flat account), or the live record would
not be the strategy we backtested.

python test_parity.py
"""
import random
import numpy as np
import pandas as pd

import bots as B
import live
from engine import Book
from run_backtests import frames_for


def decisions(bot, frames, i_list, window=None):
    out = {}
    for i in i_list:
        if window:
            fr = {}
            for m, f in frames.items():
                t = f.index[i] if i < len(f) else None
                fr[m] = f
            idx_full = pd.DatetimeIndex(sorted(set().union(*[f.index for f in frames.values()])))
            t = idx_full[i]
            src_bars = window * live.TF_S[live.SRC[bot.tf]] // live.TF_S[bot.tf]
            lo = t - pd.Timedelta(seconds=live.TF_S[bot.tf] * src_bars)
            fr = {m: f[(f.index > lo) & (f.index <= t)] for m, f in frames.items()}
            idx = pd.DatetimeIndex(sorted(set().union(*[f.index for f in fr.values()])))
            prep = bot.prepare({m: f.reindex(idx) for m, f in fr.items()})
            j = len(idx) - 1
        else:
            j, t = i, None
            prep = full_prep[bot.name]
            idx = full_idx[bot.name]
        if hasattr(bot, "_done"):
            bot._done = {}
        o = bot.decide(j, idx[j], prep, Book(100_000))
        out[i] = [(x.market, x.action, x.side, None if x.stop is None else round(x.stop, 6),
                   None if x.target is None else round(x.target, 6), x.notional) for x in o]
    return out


full_prep, full_idx = {}, {}

if __name__ == "__main__":
    random.seed(7)
    bad_total = 0
    for bot in B.ALL:
        frames = frames_for(bot)
        idx = pd.DatetimeIndex(sorted(set().union(*[f.index for f in frames.values()])))
        full_idx[bot.name] = idx
        full_prep[bot.name] = bot.prepare({m: f.reindex(idx) for m, f in frames.items()})
        warm = live.WARMUP * live.TF_S[live.SRC[bot.tf]] // live.TF_S[bot.tf]
        cand = list(range(warm + 10, len(idx)))
        full = decisions(bot, frames, cand)                 # every bar, full history
        hits = [i for i in cand if full[i]]
        pick = random.sample(hits, min(40, len(hits))) + random.sample(cand, 20)
        win = decisions(bot, {m: f.reindex(idx) for m, f in frames.items()}, pick, window=live.WARMUP)
        bad = []
        for i in pick:
            a, b = full[i], win[i]
            same = len(a) == len(b) and all(x[:3] == y[:3] and all(
                (u is None and v is None) or (u is not None and v is not None and abs(u - v) <= 1e-6 * max(1, abs(u)))
                for u, v in zip(x[3:], y[3:])) for x, y in zip(a, b))
            if not same:
                bad.append((idx[i], a, b))
        bad_total += len(bad)
        print(f"{bot.name:18} {len(pick)} bars checked ({len(hits)} signal bars in history): "
              f"{'OK' if not bad else f'{len(bad)} MISMATCH'}")
        for t, a, b in bad[:3]:
            print("    ", t, "\n      full  ", a, "\n      window", b)
    raise SystemExit(1 if bad_total else 0)
