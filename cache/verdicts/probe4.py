from tests.unit.exchange_core.support import AS_OF_NS, symbol_config_fields, restrictions_fields
from trader.adapters.binance.parsing import ParseContext, ParseFailure, decode_json
from trader.adapters.binance.parse_account import parse_symbol_configs, parse_api_restrictions
from trader.sys.preflight import checks
from trader.sys.preflight.facts import ExchangeFacts, StatusOptions
from trader.adapters.base.interface import ReadDiagnostics, UnknownValue
from trader_domain.exchange_models import SymbolConfig, ApiRestrictions
from trader_domain.key_model import ExchangeKeyModel as M

def mk_facts(**kw):
    base = dict(offset=None, account=None, balances=None, positions=None, working_orders=None,
                account_config=None, symbol_configs=None, restrictions=None, margin_scope=())
    base.update(kw)
    return ExchangeFacts(**base)

def sc(body, scope):
    ctx = ParseContext(as_of_utc_ns=AS_OF_NS)
    try:
        cfgs = parse_symbol_configs(decode_json(body.encode()), ctx)
    except ParseFailure as e:
        return f"PARSEFAIL {e}"
    diag = ReadDiagnostics(unknown_values=tuple(UnknownValue("symbol_config", i.field, i.value) for i in ctx.unknown))
    f = mk_facts(symbol_configs=cfgs, margin_scope=scope, diagnostics=diag)
    r = checks.check_margin_type(f)
    lev = checks.check_leverage_cap(f, 20)
    return f"margin={r.status.value} [{r.observed}] lev20={lev.status.value} [{lev.observed[:60]}]"

def row(sym="BTCUSDT", mt='"CROSSED"', lev=10, extra=""):
    return '{"symbol":"%s","marginType":%s,"leverage":%s%s}' % (sym, mt, lev, extra)

cases = {
 "crossed": ([row()], ("BTCUSDT",)),
 "isolated": ([row(mt='"ISOLATED"')], ("BTCUSDT",)),
 "lowercase crossed": ([row(mt='"crossed"')], ("BTCUSDT",)),
 "'cross' (old fapi v1 spelling)": ([row(mt='"cross"')], ("BTCUSDT",)),
 "marginType null": ([row(mt='null')], ("BTCUSDT",)),
 "marginType '' ": ([row(mt='""')], ("BTCUSDT",)),
 "marginType 'UNKNOWN' literal": ([row(mt='"UNKNOWN"')], ("BTCUSDT",)),
 "marginType number": ([row(mt='1')], ("BTCUSDT",)),
 "marginType ' ISOLATED '": ([row(mt='" ISOLATED "')], ("BTCUSDT",)),
 "unlisted symbol in scope": ([row()], ("BTCUSDT","ETHUSDT")),
 "leverage 0": ([row(lev=0)], ("BTCUSDT",)),
 "leverage -1": ([row(lev=-1)], ("BTCUSDT",)),
 "leverage '20' string": ([row(lev='"20"')], ("BTCUSDT",)),
 "leverage 20.0 float": ([row(lev='20.0')], ("BTCUSDT",)),
 "leverage huge": ([row(lev='99999999999999999999')], ("BTCUSDT",)),
 "leverage 21 over cap 20": ([row(lev=21)], ("BTCUSDT",)),
 "leverage 20 == cap": ([row(lev=20)], ("BTCUSDT",)),
 "dup symbol": ([row(), row(mt='"ISOLATED"')], ("BTCUSDT",)),
 "empty list": ([], ("BTCUSDT",)),
 "empty scope": ([row()], ()),
}
for name, (rows, scope) in cases.items():
    print(f"{name:34s} {sc('['+','.join(rows)+']', scope)}")

# Margin check when diagnostics lacks the note
f = mk_facts(symbol_configs=(SymbolConfig(**symbol_config_fields(symbol="BTCUSDT", margin_type="WEIRD")),), margin_scope=("BTCUSDT",))
r = checks.check_margin_type(f)
print("model-built WEIRD:", r.status.value, "|", r.observed, "|", r.detail[:140])
