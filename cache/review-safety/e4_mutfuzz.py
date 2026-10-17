"""Reviewer scratch: single-field hostile mutations of VALID bodies; only ParseFailure may come out.
Also: round-trip the mutated body through decode_json (as the wire does) to exercise Decimal paths."""
import copy, json, random, collections, sys
from decimal import Decimal
sys.path.insert(0, ".")
from tests.unit.binance_read import fixtures as fx
from trader.adapters.binance import parse_account as pa, parse_market as pm, parse_orders as po
from trader.adapters.binance.parsing import ParseFailure, ParseContext, decode_json, JsonError

rng = random.Random(99)
ctx = lambda: ParseContext(as_of_utc_ns=1_700_000_000_000_000_000)
BASES = {
 "balances": (fx.balance_rows(), lambda v: pa.parse_balances(v)),
 "account": (fx.account_body(), lambda v: pa.parse_account(v, ctx())),
 "positions": ([fx.position_row(), fx.flat_position_row()], lambda v: pa.parse_positions(v, ctx())),
 "account_config": (fx.account_config_body(), lambda v: pa.parse_account_config(v)),
 "symbol_configs": ([fx.symbol_config_row()], lambda v: pa.parse_symbol_configs(v, ctx())),
 "commission": (fx.commission_body(), lambda v: pa.parse_commission_rate(v)),
 "restrictions": (fx.restrictions_body(), lambda v: pa.parse_api_restrictions(v)),
 "orders": ([fx.order_row()], lambda v: po.parse_orders(v, ctx())),
 "algo": ([fx.algo_row()], lambda v: po.parse_algo_orders(v, ctx())),
 "exchange_info": (fx.exchange_info_body(fx.symbol_entry()), lambda v: pm.parse_exchange_info(v, ctx())),
 "time": (fx.time_body(), lambda v: pm.parse_server_time(v)),
}
HOSTILE_TEXT = ["", " ", "NaN", "-NaN", "sNaN", "Infinity", "-Infinity", "1e999999999999999999", "1E-999999999999999999", "1e9999999999999999999999",
  "0e0", "-0", "0x1f", "1_000", "+1", "1.", ".5", "١٢٣", "9"*5000, "1"+"0"*400, "0."+"0"*400+"1", "true", "false", "null", "\x00", "BTC‮USDT", "a"*70, "\ud800" ]
HOSTILE_JSON = ["null","true","false","0","-1","1e400","1e-400","1E9999999999999999999999","123456789012345678901234567890","[]","{}","[[]]","\"\"","\"x\"","-0.0","1.5","18446744073709551616", "-9"+"9"*30, "0.1e-99999999999999999"]

def walk(obj, path=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield path + (k,), v
            yield from walk(v, path + (k,))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield path + (i,), v
            yield from walk(v, path + (i,))

def setpath(obj, path, val):
    cur = obj
    for p in path[:-1]: cur = cur[p]
    cur[path[-1]] = val

bad = collections.Counter(); ex = {}
n = 0
for name, (base, fn) in BASES.items():
    paths = [p for p, _ in walk(base)]
    for p in paths:
        for text in HOSTILE_TEXT:
            m = copy.deepcopy(base); setpath(m, p, text)
            try: fn(decode_json(json.dumps(m).encode()))
            except ParseFailure: pass
            except JsonError: pass
            except Exception as e:
                bad[(name, type(e).__name__)] += 1; ex.setdefault((name, type(e).__name__), (p, text[:30], repr(e)[:120]))
            n += 1
        for raw in HOSTILE_JSON:
            # splice raw JSON text for the value
            m = copy.deepcopy(base); setpath(m, p, "@@HOSTILE@@")
            body = json.dumps(m).replace('"@@HOSTILE@@"', raw).encode()
            try: fn(decode_json(body))
            except ParseFailure: pass
            except JsonError: pass
            except Exception as e:
                bad[(name, type(e).__name__)] += 1; ex.setdefault((name, type(e).__name__), (p, raw[:40], repr(e)[:120]))
            n += 1
print("mutations run:", n)
print("non-ParseFailure/JsonError exceptions:", dict(bad))
for k, v in ex.items(): print(k, v)
