"""Offline check of venues.py's Kraken universe and plans against the REAL captured instrument lists and tickers
of 2026-10-16 (no network: a stand-in transport serves the captured bodies). Run inside Linux (venues.py needs
fcntl):

    python -I real_universe.py <venues dir> <live instruments.json> <expired.json> <tickers.json>
"""

import calendar
import json
import sys
import tempfile
import urllib.parse
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import venues  # noqa: E402

LIVE, EXPIRED, TICKERS = (json.loads(Path(p).read_bytes()) for p in sys.argv[2:5])
NOW = calendar.timegm((2026, 10, 16, 17, 0, 0))


class Clock:
    t = float(NOW)

    def now(self):
        return self.t

    def mono(self):
        return self.t

    def sleep(self, s):
        self.t += max(s, 0)


calls = []


def transport(method, url, headers, timeout, sink=None):
    parts = urllib.parse.urlsplit(url)
    q = dict(urllib.parse.parse_qsl(parts.query))
    calls.append(parts.path)
    if parts.path.endswith("/instruments"):
        return 200, {}, json.dumps(EXPIRED if q.get("expired") == "true" else LIVE).encode()
    if parts.path.endswith("/tickers"):
        return 200, {}, json.dumps(TICKERS).encode()
    if parts.path.endswith("/historical-funding-rates"):
        return 200, {}, b'{"result":"success","rates":[{"timestamp":"2026-01-01T00:00:00Z","fundingRate":0,"relativeFundingRate":0E-18}]}'
    return 200, {}, b'{"candles":[],"more_candles":false}'


with tempfile.TemporaryDirectory() as tmp:
    venues.ROOT = Path(tmp)
    venues.CLOCK = Clock()
    venues.transport = transport
    ctx = venues.Ctx()
    uni = venues.kraken_universe(ctx)
    live = [s for s, e in uni.items() if e["status"] == "live"]
    gone = [s for s, e in uni.items() if e["status"] != "live"]
    crypto = [s for s, e in uni.items() if e["category"] in venues.KRAKEN_CRYPTO]
    top = sorted(s for s, e in uni.items() if e.get("top"))
    print("universe", len(uni), "live", len(live), "delisted", len(gone), "crypto", len(crypto), "live crypto",
          sum(1 for s in live if s in crypto), "top", len(top))
    print("top contains non-crypto:", [s for s in top if uni[s]["category"] not in venues.KRAKEN_CRYPTO])
    print("calls", len(calls), {p: calls.count(p) for p in sorted(set(calls)) if calls.count(p) > 3})
    now = venues.now_ms()
    plans = venues.kraken_plans(uni, now, venues.kraken_since(venues.day_start(now)))
    total = 0
    for ds in venues.KRAKEN_DATASETS:
        rows = plans[ds.name]
        est = venues.kraken_estimate(ds, rows, venues.Ledger("kraken", ds.name))
        total += est["requests_to_do"]
        print(ds.name, "symbols", len({r["symbol"] for r in rows}), est)
    print("total requests", total, "hours at 2/s", round(total / 2 / 3600, 1))
    for r in [r for rows in plans.values() for r in rows]:
        assert venues.safe_path(r["key"], quiet=True) is not None, r["key"]
    print("every planned key passes safe_path")
