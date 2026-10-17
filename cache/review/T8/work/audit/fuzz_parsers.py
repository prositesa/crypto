"""Mutation fuzz of the REST parsers on LIVE bodies: only ParseFailure may come out (and ValueError,
which the client also maps). Any other exception type would escape the MarketRest port."""
import copy
import json
import random
import sys
import traceback
from collections import Counter
from pathlib import Path

from trader.adapters.binance.parse_market_rest import (
    parse_book_tickers_all, parse_depth_snapshot, parse_klines, parse_listing,
    parse_mark_prices, parse_trading_schedule,
)
from trader.adapters.binance.parsing import ParseFailure, decode_json
from trader.adapters.binance.parse_market import parse_server_time
from trader_domain.contract_family import ContractVenue

LIVE = Path(r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\live")
U, C = ContractVenue.USD_M, ContractVenue.COIN_M
SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 1
rnd = random.Random(SEED)

BAD_VALUES = [None, True, False, 0, -1, 1, 2**63, 2**64, -2**63, 1.5, "", " ", "0", "-0", "1e5", "NaN", "Infinity",
              "١٢٣", "1.", ".5", "+1", "0x10", "1_0", "9" * 70, "0." + "0" * 70, [], {}, [[]], {"a": 1},
              "TRADING", "BTCUSDT", "\u0000", "\ud800" if False else "x", "a" * 500, 10**30, -10**30]


def load(n):
    name = next(p for p in LIVE.iterdir() if p.name.startswith(f"{n:02d}_"))
    return decode_json(name.read_bytes())


def walk(obj, path=()):
    """Yield (container, key) for every leaf and every container slot."""
    if isinstance(obj, dict):
        for k in list(obj):
            yield obj, k
            yield from walk(obj[k], path + (k,))
    elif isinstance(obj, list):
        for i in range(len(obj)):
            yield obj, i
            yield from walk(obj[i], path + (i,))


def mutate(body):
    body = copy.deepcopy(body)
    # restrict the work: take a random sample of slots
    slots = []
    # bound the walk on big bodies by sampling top-level items
    if isinstance(body, list) and len(body) > 40:
        keep = rnd.sample(range(len(body)), 40)
        body = [body[i] for i in sorted(keep)]
    elif isinstance(body, dict):
        for k, v in list(body.items()):
            if isinstance(v, list) and len(v) > 40:
                keep = rnd.sample(range(len(v)), 40)
                body[k] = [v[i] for i in sorted(keep)]
    slots = list(walk(body))
    if not slots:
        return body
    for _ in range(rnd.randint(1, 4)):
        container, key = rnd.choice(slots)
        op = rnd.random()
        try:
            if op < 0.5:
                container[key] = rnd.choice(BAD_VALUES)
            elif op < 0.7:
                if isinstance(container, dict):
                    del container[key]
                else:
                    del container[key]
            elif op < 0.8 and isinstance(container, list):
                container.insert(rnd.randrange(len(container) + 1), copy.deepcopy(rnd.choice(container)))
            elif op < 0.9 and isinstance(container, list):
                rnd.shuffle(container)
            else:
                container[key] = copy.deepcopy(container[key]) if not isinstance(container[key], (dict, list)) else rnd.choice(BAD_VALUES)
        except (IndexError, KeyError):
            pass
    return body


TARGETS = [
    ("listing fapi", 2, lambda b: parse_listing(U, b, 1)),
    ("listing dapi", 3, lambda b: parse_listing(C, b, 1)),
    ("book fapi", 5, lambda b: parse_book_tickers_all(U, b, 1)),
    ("book dapi", 6, lambda b: parse_book_tickers_all(C, b, 1)),
    ("book single fapi", 17, lambda b: parse_book_tickers_all(U, b, 1)),
    ("mark fapi", 8, lambda b: parse_mark_prices(U, b, 1)),
    ("mark dapi", 9, lambda b: parse_mark_prices(C, b, 1)),
    ("mark single dapi", 20, lambda b: parse_mark_prices(C, b, 1)),
    ("klines fapi", 11, parse_klines),
    ("klines dapi", 23, parse_klines),
    ("depth fapi", 13, lambda b: parse_depth_snapshot(b, symbol="BTCUSDT", requested_limit=100)),
    ("depth dapi", 14, lambda b: parse_depth_snapshot(b, symbol="BTCUSD_PERP", requested_limit=100)),
    ("schedule", 15, lambda b: parse_trading_schedule(b, 1)),
    ("time", 1, parse_server_time),
]

ITER = int(sys.argv[2]) if len(sys.argv) > 2 else 3000
bad = {}
stats = Counter()
for label, n, fn in TARGETS:
    base = load(n)
    for i in range(ITER):
        body = mutate(base)
        try:
            fn(body)
            stats[(label, "ok")] += 1
        except (ParseFailure, ValueError):
            stats[(label, "refused")] += 1
        except BaseException as exc:  # noqa: BLE001
            key = (label, type(exc).__name__, str(exc)[:80])
            if key not in bad:
                bad[key] = traceback.format_exc()
            stats[(label, "FOREIGN")] += 1
for label, _, _ in TARGETS:
    print(f"{label:18s} ok={stats[(label,'ok')]:5d} refused={stats[(label,'refused')]:5d} FOREIGN={stats[(label,'FOREIGN')]}")
print("distinct foreign exceptions:", len(bad))
for key, tb in list(bad.items())[:8]:
    print("----", key)
    print(tb[-900:])
