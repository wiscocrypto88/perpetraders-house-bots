"""Runs one house bot against one MyFundedPerps account, with the exact code the backtests use.

python live.py --bot "Trend Rider" --account <account id>            dry run (default): logs what it WOULD do
python live.py --bot "Trend Rider" --account <account id> --once     decide on the latest closed bar, then exit
python live.py --bot "Trend Rider" --account <account id> --trade    sends real orders

Safety:
- Dry run unless --trade. With --trade the key must be a sandbox key (fp_test_...), unless MFP_BOTS_ALLOW_REAL=yes.
- Give each bot its own account: the bot treats every open position in its markets as its own.
- Key: MFP_BOT_KEY in mfp-bots/.env (paste it yourself; it is never printed). A dry run without one
  falls back to the Perpetraders Guard key in ../mfp-guard/.env, read-only use.
- Every decision and API result is appended to logs/<bot>.jsonl.
"""
import argparse, json, math, os, sys, time, uuid
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mfp-guard"))
import guard, mfpws                                  # noqa: E402
import bots as B                                     # noqa: E402
import data_extra as DX                              # noqa: E402
from engine import Book, Position, size_for         # noqa: E402

TF_S = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
SRC = {"5m": "5m", "15m": "15m", "1h": "1h", "4h": "1h", "1d": "1h"}
RULE = {"5m": "5min", "15m": "15min", "1h": "1h", "4h": "4h", "1d": "1D"}
WARMUP = 3000                                        # source bars fetched per market (covers every indicator)
LOGS = os.path.join(HERE, "logs")
STATE = os.path.join(HERE, "state")


def load_key(trade):
    env = guard.load_env(os.path.join(HERE, ".env")) if os.path.exists(os.path.join(HERE, ".env")) else {}
    key = (env.get("MFP_BOT_KEY") or "").strip()
    if not key and not trade:
        key = guard.Config(guard.load_env()).key
    if not key:
        raise SystemExit("No key. Put MFP_BOT_KEY=... in mfp-bots/.env (a Read And Trade key).")
    if trade and not key.startswith("fp_test_") and os.environ.get("MFP_BOTS_ALLOW_REAL", "").lower() != "yes":
        raise SystemExit("--trade only runs on a sandbox key (fp_test_...). Set MFP_BOTS_ALLOW_REAL=yes to override.")
    return key, env


class Runner:
    def __init__(self, bot, account, key, trade, log=print):
        self.bot, self.account, self.trade, self.say = bot, account, trade, log
        self.api = guard.Api(key, guard.SANDBOX_API if key.startswith("fp_test_") else guard.LIVE_API)
        self.feed = mfpws.MarketFeed(key, log=lambda *a: None)
        self.feed.start([])
        self.meta = {m["market_id"]: m for m in self.api.markets()}
        missing = [m for m in bot.markets if m not in self.meta]
        if missing:
            raise SystemExit(f"Markets not on MFP: {missing}")
        os.makedirs(LOGS, exist_ok=True)
        os.makedirs(STATE, exist_ok=True)
        self.slug = bot.name.lower().replace(" ", "-")
        self.state_path = os.path.join(STATE, f"{self.slug}_{account}.json")
        self.state = json.load(open(self.state_path)) if os.path.exists(self.state_path) else {"pos": {}, "bot": {}}

    # ---- data -------------------------------------------------------------------------
    def frames(self, now_ms):
        for _ in range(60):
            if self.feed.connected:
                break
            time.sleep(0.5)
        src = SRC[self.bot.tf]
        step = TF_S[src] * 1000
        out = {}
        now = pd.Timestamp(now_ms, unit="ms", tz="UTC")
        for m in self.bot.markets:
            if self.bot.tf == "1d" and m in DX.YAHOO:
                # daily bots on stocks / metals / forex were tested on Yahoo daily sessions: use the same bars,
                # finished sessions only (dated before today, UTC)
                y = DX.fetch_yahoo(m, start=str((now - pd.Timedelta(days=500)).date()), save=False)
                out[m] = y[y.index < now.floor("1D")]
                continue
            provider, coin = self.meta[m]["provider"], self.meta[m]["coin"]
            rows, end = [], now_ms
            while len(rows) < WARMUP:
                r = self.feed.candles(provider, coin, src, end - 1000 * step, end)
                r = [c for c in r if c.get("isFinal", True) and c["openTime"] + step <= now_ms]
                if not r:
                    break
                rows = r + rows
                end = min(c["openTime"] for c in r)
            df = pd.DataFrame([(c["openTime"], float(c["open"]), float(c["high"]), float(c["low"]),
                                float(c["close"]), float(c.get("volume") or 0)) for c in rows],
                              columns=["t", "open", "high", "low", "close", "volume"])
            df.index = pd.to_datetime(df.pop("t"), unit="ms", utc=True)
            df = df[~df.index.duplicated()].sort_index()
            if src != self.bot.tf:
                df = df.resample(RULE[self.bot.tf], label="left", closed="left").agg(
                    {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
                # drop a higher-timeframe bar that hasn't finished yet
                df = df[df.index + pd.Timedelta(seconds=TF_S[self.bot.tf]) <= pd.Timestamp(now_ms, unit="ms", tz="UTC")]
            if self.bot.tf == "15m" and m in DX.YAHOO:
                df = self.backfill(m, df, now)
            out[m] = df
        return out

    def backfill(self, m, df, now):
        """MFP's own index history is ~2 months; a 200-day average needs more. Add one bar per older New York
        session from Yahoo's official daily closes, stamped 15:45 New York (the bar the daily bots read), carrying
        that day's open/high/low/close."""
        y = DX.fetch_yahoo(m, start=str((now - pd.Timedelta(days=500)).date()), save=False)
        first_day = df.index[0].tz_convert("America/New_York").normalize() + pd.Timedelta(days=1) if len(df) else now
        y = y[y.index.tz_localize(None) < first_day.tz_localize(None)]
        stamp = (pd.DatetimeIndex(y.index.tz_localize(None)) + pd.Timedelta(hours=15, minutes=45))             .tz_localize("America/New_York").tz_convert("UTC")
        old = pd.DataFrame(y.to_numpy(), columns=y.columns, index=stamp)
        return pd.concat([old, df[df.index >= first_day.tz_convert("UTC")]]).sort_index()

    # ---- account ----------------------------------------------------------------------
    def book(self, now_ms):
        acc = self.api.account(self.account)
        risk = acc.get("risk") or {}
        equity = risk.get("equity") or acc.get("balance")
        b = Book(float(equity))
        b.cash = float(acc.get("balance"))
        working = self.api.get("/v1/orders", account_id=self.account, status="working").get("data", [])
        self.exits = {}
        for p in self.api.open_positions(self.account):
            if p["market_id"] not in self.bot.markets:
                continue
            side = 1 if p["side"] == "long" else -1
            ex = [o for o in working if o["market_id"] == p["market_id"] and o.get("reduce_only")]
            self.exits[p["market_id"]] = (p, ex)
            stop = next((o.get("trigger_price") for o in ex if o["type"] in ("stop_market", "stop_limit")), None)
            tgt = next((o.get("trigger_price") or o.get("limit_price") for o in ex
                        if o["type"] in ("take_market", "take_limit", "take_profit")), None)
            saved = self.state["pos"].get(p["id"], {})
            pos = Position(p["market_id"], side, float(p["size"]), float(p["entry_price"]),
                           pd.Timestamp(p["opened_at"], unit="ms", tz="UTC"), stop, tgt,
                           saved.get("init_stop", stop), tag=saved.get("tag", ""))
            pos.bars = int((now_ms - p["opened_at"]) // (TF_S[self.bot.tf] * 1000))
            pos.state = saved.get("state", {})
            pos.state["id"] = p["id"]
            b.positions[p["market_id"]] = pos
        return b

    # ---- one decision -----------------------------------------------------------------
    def tick(self, now_ms=None):
        now_ms = now_ms or int(time.time() * 1000)
        frames = self.frames(now_ms)
        idx = pd.DatetimeIndex(sorted(set().union(*[f.index for f in frames.values()])))
        prep = self.bot.prepare({m: f.reindex(idx) for m, f in frames.items()})
        for k, v in self.state["bot"].items():           # bot-level memory, e.g. "already traded today"
            getattr(self.bot, k).update({m: pd.Timestamp(d).date() for m, d in v.items()})
        book = self.book(now_ms)
        i, t = len(idx) - 1, idx[-1]
        orders = self.bot.decide(i, t, prep, book)
        last = {m: float(f.close.iloc[-1]) for m, f in frames.items()}
        self.say(f"[{pd.Timestamp(now_ms, unit='ms', tz='UTC'):%Y-%m-%d %H:%M} UTC] {self.bot.name}: bar {t:%m-%d %H:%M}, "
                 f"equity ${book.equity:,.0f}, open {list(book.positions) or 'none'}, orders {len(orders)}")
        for o in orders:
            self.execute(o, book, last, t)
        for m, p in book.positions.items():           # remember trailing-stop memory etc.
            self.state["pos"].setdefault(p.state["id"], {}).update(state={k: v for k, v in p.state.items() if k != "id"})
        live_ids = {p.state["id"] for p in book.positions.values()}
        self.state["pos"] = {k: v for k, v in self.state["pos"].items() if k in live_ids or v.get("pending")}
        if hasattr(self.bot, "_done"):
            self.state["bot"]["_done"] = {m: str(d) for m, d in self.bot._done.items()}
        if self.trade:
            json.dump(self.state, open(self.state_path, "w"), indent=1, default=str)
        return orders

    def log(self, **rec):
        rec["at"] = pd.Timestamp.now(tz="UTC").isoformat()
        rec["mode"] = "trade" if self.trade else "dry-run"
        with open(os.path.join(LOGS, f"{self.slug}.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, default=str) + "\n")

    def execute(self, o, book, last, t):
        meta = self.meta[o.market]
        cid = f"{self.slug}:{o.market}:{t:%Y%m%dT%H%M}:{o.action}"[:128]
        p = book.pos(o.market)
        body, path = None, None
        if o.action == "open":
            px = last[o.market]
            qty = size_for(o, px, book.equity, min(meta["max_leverage"], self.bot.cap))
            step = meta.get("size_step") or 10 ** -meta.get("size_decimals", 3)
            qty = math.floor(qty / step) * step
            if qty * px < (meta.get("min_notional") or 0) or qty <= 0:
                self.say(f"  skip {o.market} {o.tag}: size {qty} below the market minimum")
                return
            body = {"client_order_id": cid, "type": "market", "account_id": self.account, "market_id": o.market,
                    "side": "buy" if o.side > 0 else "sell", "size": round(qty, 10), "expected_price": px,
                    "leverage": min(meta["max_leverage"], math.ceil(self.bot.cap)), "margin_mode": "cross",
                    "slippage_tolerance_bps": 50}
            if o.stop:
                body["stop_loss_price"] = o.stop
            if o.target:
                body["take_profit_price"] = o.target
            path = "/v1/orders"
        elif o.action == "close" and p:
            body = {"client_order_id": cid, "type": "market", "expected_price": last[o.market],
                    "slippage_tolerance_bps": 50}                # MFP requires expected_price on market closes
            path = f"/v1/positions/{p.state['id']}/close"
        elif o.action in ("stop", "target") and p:
            pos, ex = self.exits[o.market]
            group = "sl" if o.action == "stop" else "tp"
            kinds = ("stop_market", "stop_limit") if group == "sl" else ("take_market", "take_limit", "take_profit")
            mine = next((x for x in ex if x["type"] in kinds), None)
            price = o.stop if group == "sl" else o.target
            if mine and abs(float(mine.get("trigger_price") or mine.get("limit_price") or 0) - price) < 1e-12:
                return
            op = ({"kind": "modify", "order_id": mine["id"], "price": price} if mine else
                  {"kind": "place", "group": group, "execution_type": "market", "price": price, "size": float(pos["size"])})
            body = {"expected_position_size": float(pos["size"]),
                    "expected_orders": [{"order_id": x["id"], "price": float(x.get("trigger_price") or x.get("limit_price")),
                                         "size": float(x["size"])} for x in ex],
                    "operations": [op]}
            path = f"/v1/positions/{pos['id']}/exit-orders"
        else:
            return
        self.say(f"  {o.action:6} {o.market} {o.tag} {json.dumps({k: v for k, v in body.items() if k not in ('account_id',)})}")
        if not self.trade:
            self.log(bot=self.bot.name, action=o.action, market=o.market, tag=o.tag, body=body, sent=False)
            return
        method = "PUT" if path.endswith("exit-orders") else "POST"
        try:
            status, res, _ = self.api.request(method, path, body=body, idem=None if method == "PUT" else cid)
            self.log(bot=self.bot.name, action=o.action, market=o.market, tag=o.tag, body=body, status=status,
                     result=res.get("data"))
            if o.action == "open":
                self.state["pos"][f"pending:{o.market}"] = {"pending": True}
                self.adopt_new(o)
        except guard.ApiError as e:
            det = ((getattr(e, "body", None) or {}).get("error") or {}).get("details") if isinstance(getattr(e, "body", None), dict) else None
            self.say(f"  ! {o.action} {o.market} failed: {e.status} {e.code} {e}" + (f" {det}" if det else ""))
            self.log(bot=self.bot.name, action=o.action, market=o.market, body=body, error=[e.status, e.code, str(e)])

    def adopt_new(self, o):
        """After an entry fills, store its initial stop and tag under the new position id."""
        for _ in range(5):
            for p in self.api.open_positions(self.account):
                if p["market_id"] == o.market:
                    self.state["pos"][p["id"]] = {"init_stop": o.stop, "tag": o.tag, "state": {}}
                    self.state["pos"].pop(f"pending:{o.market}", None)
                    return
            time.sleep(1)

    def run(self):
        step = TF_S[self.bot.tf]
        self.say(f"{self.bot.name} on account {self.account} ({'TRADING' if self.trade else 'dry run'}), {self.bot.tf} bars. Ctrl+C to stop.")
        while True:
            now = time.time()
            nxt = (math.floor(now / step) + 1) * step + 20      # 20 s after each bar closes
            time.sleep(max(1, nxt - now))
            try:
                self.tick()
            except Exception as ex:                               # keep running; the next bar retries
                self.say(f"  ! tick failed: {ex}")
                self.log(bot=self.bot.name, error=str(ex))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bot", required=True)
    ap.add_argument("--account", required=True)
    ap.add_argument("--trade", action="store_true")
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    import bots_r5
    import bots_r8
    import bots_r10
    every = B.ALL + B.ROUND2 + B.ROUND3 + B.ROUND4 + bots_r5.ENGINE_R5 + bots_r5.ENGINE_R6 + bots_r8.ROUND8 + bots_r10.ROUND10
    bot = next((b for b in every if a.bot.lower() == b.name.lower()), None) or \
        next((b for b in every if a.bot.lower() in b.name.lower()), None)
    if not bot:
        raise SystemExit("Bots: " + ", ".join(b.name for b in every))
    key, _ = load_key(a.trade)
    r = Runner(bot, a.account, key, a.trade)
    if a.once:
        r.tick()
    else:
        r.run()


if __name__ == "__main__":
    main()
