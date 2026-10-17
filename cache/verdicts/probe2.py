import json
from tests.unit.exchange_core.support import AS_OF_NS
from trader.adapters.binance.parsing import ParseContext, ParseFailure, decode_json
from trader.adapters.binance.parse_coin_m import parse_coin_m_holdings
from trader.sys.preflight import checks
from trader.sys.preflight.facts import ExchangeFacts

def mk_facts(**kw):
    base = dict(offset=None, account=None, balances=None, positions=None, working_orders=None,
                account_config=None, symbol_configs=None, restrictions=None, margin_scope=())
    base.update(kw)
    return ExchangeFacts(**base)

def cm(pos, orders):
    try:
        h = parse_coin_m_holdings(decode_json(pos.encode()), decode_json(orders.encode()), ParseContext(as_of_utc_ns=AS_OF_NS))
    except ParseFailure as e:
        return f"PARSEFAIL {e}"
    r = checks.check_coinm_flat(mk_facts(coin_m=h))
    return f"{r.status.value} | {r.observed}"

def P(sym="BTCUSD_PERP", amt='"0"', side="BOTH", extra=""):
    return '{"symbol":"%s","positionAmt":%s,"positionSide":"%s"%s}' % (sym, amt, side, extra)

cases = {
 "empty/empty": ("[]", "[]"),
 "flat both": (f"[{P()}]", "[]"),
 "hedge flat 3 rows": (f"[{P(side='BOTH')},{P(side='LONG')},{P(side='SHORT')}]", "[]"),
 "hedge long held": (f"[{P(side='BOTH')},{P(side='LONG',amt='\"2\"')},{P(side='SHORT')}]", "[]"),
 "short held neg": (f"[{P(amt='\"-3\"')}]", "[]"),
 "amt number 0": (f"[{P(amt='0')}]", "[]"),
 "amt number 0.0": (f"[{P(amt='0.0')}]", "[]"),
 "amt '-0'": (f"[{P(amt='\"-0\"')}]", "[]"),
 "amt '0E-8'": (f"[{P(amt='\"0E-8\"')}]", "[]"),
 "amt '0.00000000'": (f"[{P(amt='\"0.00000000\"')}]", "[]"),
 "amt missing": ('[{"symbol":"BTCUSD_PERP","positionSide":"BOTH"}]', "[]"),
 "amt null": ('[{"symbol":"BTCUSD_PERP","positionAmt":null}]', "[]"),
 "amt ''": (f"[{P(amt='\"\"')}]", "[]"),
 "amt true": (f"[{P(amt='true')}]", "[]"),
 "amt huge '1e40'": (f"[{P(amt='\"1e40\"')}]", "[]"),
 "amt huge 33 digits": (f"[{P(amt='\"100000000000000000000000000000000\"')}]", "[]"),
 "amt tiny 1e-31": (f"[{P(amt='\"0.0000000000000000000000000000001\"')}]", "[]"),
 "amt '  '": (f"[{P(amt='\"  \"')}]", "[]"),
 "amt 'NaN'": (f"[{P(amt='\"NaN\"')}]", "[]"),
 "amt 'Infinity' ": (f"[{P(amt='\"Infinity\"')}]", "[]"),
 "amt '1,5'": (f"[{P(amt='\"1,5\"')}]", "[]"),
 "amt unicode digits": (f"[{P(amt='\"١\"')}]", "[]"),
 "amt '0x10'": (f"[{P(amt='\"0x10\"')}]", "[]"),
 "amt '1_0'": (f"[{P(amt='\"1_0\"')}]", "[]"),
 "amt ' 1 '": (f"[{P(amt='\" 1 \"')}]", "[]"),
 "lower symbol held": (f"[{P(sym='btcusd_perp', amt='\"1\"')}]", "[]"),
 "empty symbol held": (f"[{P(sym='', amt='\"1\"')}]", "[]"),
 "dup row flat+held": (f"[{P()},{P(amt='\"4\"')}]", "[]"),
 "orders 1": ("[]", '[{"symbol":"BTCUSD_PERP","orderId":5}]'),
 "orders w/o orderId": ("[]", '[{"symbol":"BTCUSD_PERP"}]'),
 "orders no symbol": ("[]", '[{"orderId":5}]'),
 "orders orderId 0": ("[]", '[{"symbol":"BTCUSD_PERP","orderId":0}]'),
 "orders orderId str": ("[]", '[{"symbol":"BTCUSD_PERP","orderId":"5"}]'),
 "orders orderId junk": ("[]", '[{"symbol":"BTCUSD_PERP","orderId":"x"}]'),
 "orders status CANCELED": ("[]", '[{"symbol":"BTCUSD_PERP","orderId":5,"status":"CANCELED"}]'),
 "positions is object": ('{"code":-2015,"msg":"x"}', "[]"),
 "orders is object": ("[]", '{"code":-2015,"msg":"x"}'),
 "positions null": ("null", "[]"),
 "row not obj": ("[1]", "[]"),
 "positionSide unknown": (f"[{P(side='WEIRD', amt='\"1\"')}]", "[]"),
 "positionSide missing held": ('[{"symbol":"BTCUSD_PERP","positionAmt":"1"}]', "[]"),
}
for name, (pos, ords) in cases.items():
    print(f"{name:28s} {cm(pos, ords)}")
