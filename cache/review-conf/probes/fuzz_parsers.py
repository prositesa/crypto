import copy, random, json
from decimal import Decimal
from tests.unit.binance_read import fixtures as fx
from trader.adapters.binance import parse_account as pa, parse_orders as po, parse_market as pm
from trader.adapters.binance.parsing import ParseContext, ParseFailure, decode_json

ctx = lambda: ParseContext(as_of_utc_ns=1_791_504_000_000_000_000)
cases = {
 "account": (fx.account_body(), lambda r: pa.parse_account(r, ctx())),
 "balance": (fx.balance_rows(), pa.parse_balances),
 "positions": ([fx.position_row("ABCUSDT"), fx.flat_position_row("XYZUSDT")], lambda r: pa.parse_positions(r, ctx())),
 "accountConfig": (fx.account_config_body(), pa.parse_account_config),
 "symbolConfig": ([fx.symbol_config_row()], lambda r: pa.parse_symbol_configs(r, ctx())),
 "restrictions": (fx.restrictions_body(), pa.parse_api_restrictions),
 "orders": ([fx.order_row()], lambda r: po.parse_orders(r, ctx())),
 "algo": ([fx.algo_row()], lambda r: po.parse_algo_orders(r, ctx())),
 "info": (fx.exchange_info_body(), lambda r: pm.parse_exchange_info(r, ctx())),
 "time": (fx.time_body(1791504000000), pm.parse_server_time),
 "commission": (fx.commission_body(), pa.parse_commission_rate),
}
JUNK = [None, True, False, 0, -1, 1, 2**70, 1.5, "", " ", "x", "NaN", "Infinity", "-0", "1e999", "١٢٣", [], {}, [1], {"a": 1}, "9"*60, "\x00", "é", Decimal("1E+500")]
def paths(o, p=()):
    yield p
    if isinstance(o, dict):
        for k, v in o.items(): yield from paths(v, p+(k,))
    elif isinstance(o, list):
        for i, v in enumerate(o): yield from paths(v, p+(i,))
def setp(o, p, v):
    if not p: return v
    c = o
    for k in p[:-1]: c = c[k]
    c[p[-1]] = v
    return o
def delp(o, p):
    c = o
    for k in p[:-1]: c = c[k]
    if isinstance(c, dict): c.pop(p[-1], None)
random.seed(7)
bad = {}
total = 0
for name, (body, fn) in cases.items():
    ps = list(paths(body))
    for p in ps:
        for junk in JUNK + ["__DELETE__"]:
            doc = copy.deepcopy(body)
            if not p:
                doc = junk if junk != "__DELETE__" else None
            elif junk == "__DELETE__":
                delp(doc, p)
            else:
                setp(doc, p, junk)
            total += 1
            try:
                fn(decode_json(json.dumps(doc, default=str).encode()) if not isinstance(doc, Decimal) else doc)
            except ParseFailure:
                pass
            except Exception as e:  # anything else escapes the adapter's ParseFailure net
                bad.setdefault((name, type(e).__name__, str(e)[:80]), (p, junk))
print("cases", total, "escapes", len(bad))
for k, v in list(bad.items())[:15]:
    print(k, "at", v)
