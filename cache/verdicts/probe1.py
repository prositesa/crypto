"""Scratch probes: edge cases of the verdict logic (no network, no key)."""
import json
from decimal import Decimal

from tests.unit.exchange_core.support import (
    AS_OF_NS, SYNTHETIC_TIME_MS, make_book, make_instrument, make_indicator, make_trading_status,
    make_coin_m_holdings, make_coin_m_position, make_coin_m_order,
)
from trader.adapters.binance.parsing import ParseContext, ParseFailure, decode_json
from trader.adapters.binance.parse_account import parse_api_trading_status, parse_symbol_configs
from trader.adapters.binance.parse_coin_m import parse_coin_m_holdings
from trader.adapters.binance.parse_market import parse_book_tickers
from trader.sys.preflight import checks
from trader.sys.preflight.facts import ExchangeFacts, PublicFacts, StatusOptions
from trader_domain.exchange_models import ExchangeInfo, BookTickers, BookTicker

CTX = ParseContext(as_of_utc_ns=AS_OF_NS)

def ts(body):
    try:
        st = parse_api_trading_status(decode_json(body.encode()), ParseContext(as_of_utc_ns=AS_OF_NS))
    except ParseFailure as e:
        return f"PARSEFAIL {e}"
    facts = mk_facts(trading_status=st)
    r = checks.check_api_trading_status(facts)
    return f"{r.status.value} | {r.observed}"

def mk_facts(**kw):
    base = dict(offset=None, account=None, balances=None, positions=None, working_orders=None,
                account_config=None, symbol_configs=None, restrictions=None, margin_scope=())
    base.update(kw)
    return ExchangeFacts(**base)

now = SYNTHETIC_TIME_MS
print("--- apiTradingStatus ---")
cases = {
 "empty indicators": '{"indicators":{}}',
 "empty list indicators": '{"indicators":[]}',
 "acct empty array": '{"indicators":{"ACCOUNT":[]}}',
 "unlocked, 0": '{"indicators":{"BTCUSDT":[{"isLocked":false,"plannedRecoverTime":0,"indicator":"UFR","value":0.05,"triggerValue":0.995}]}}',
 "unlocked, null recover": '{"indicators":{"BTCUSDT":[{"isLocked":false,"plannedRecoverTime":null,"indicator":"UFR"}]}}',
 "unlocked, missing recover": '{"indicators":{"BTCUSDT":[{"isLocked":false,"indicator":"UFR"}]}}',
 "locked": '{"indicators":{"BTCUSDT":[{"isLocked":true,"plannedRecoverTime":0,"indicator":"UFR"}]}}',
 "locked bad value (huge)": '{"indicators":{"BTCUSDT":[{"isLocked":true,"plannedRecoverTime":0,"indicator":"UFR","value":1e40}]}}',
 "locked, value string junk": '{"indicators":{"BTCUSDT":[{"isLocked":true,"plannedRecoverTime":0,"indicator":"UFR","value":"abc"}]}}',
 "locked text 'true'": '{"indicators":{"BTCUSDT":[{"isLocked":"true","plannedRecoverTime":0,"indicator":"UFR"}]}}',
 "locked as 1": '{"indicators":{"BTCUSDT":[{"isLocked":1,"plannedRecoverTime":0,"indicator":"UFR"}]}}',
 "recover future (ms)": f'{{"indicators":{{"BTCUSDT":[{{"isLocked":false,"plannedRecoverTime":{now+1000},"indicator":"UFR"}}]}}}}',
 "recover == now": f'{{"indicators":{{"BTCUSDT":[{{"isLocked":false,"plannedRecoverTime":{now},"indicator":"UFR"}}]}}}}',
 "recover past": f'{{"indicators":{{"BTCUSDT":[{{"isLocked":false,"plannedRecoverTime":{now-1},"indicator":"UFR"}}]}}}}',
 "recover negative": '{"indicators":{"BTCUSDT":[{"isLocked":false,"plannedRecoverTime":-5,"indicator":"UFR"}]}}',
 "recover as string": f'{{"indicators":{{"BTCUSDT":[{{"isLocked":false,"plannedRecoverTime":"{now+1000}","indicator":"UFR"}}]}}}}',
 "recover as float": f'{{"indicators":{{"BTCUSDT":[{{"isLocked":false,"plannedRecoverTime":{now+1000}.0,"indicator":"UFR"}}]}}}}',
 "recover seconds not ms (future in s)": f'{{"indicators":{{"BTCUSDT":[{{"isLocked":false,"plannedRecoverTime":{now//1000+100},"indicator":"UFR"}}]}}}}',
 "recover year 9999+ ms": '{"indicators":{"BTCUSDT":[{"isLocked":true,"plannedRecoverTime":99999999999999999,"indicator":"UFR"}]}}',
 "lowercase scope": '{"indicators":{"btcusdt":[{"isLocked":true,"plannedRecoverTime":0,"indicator":"UFR"}]}}',
 "dup scope keys (last wins)": '{"indicators":{"BTCUSDT":[{"isLocked":true,"plannedRecoverTime":0,"indicator":"UFR"}],"BTCUSDT":[]}}',
 "top-level array": '[]',
 "no indicators key": '{"updateTime":1}',
 "indicators null": '{"indicators":null}',
 "entry is not object": '{"indicators":{"BTCUSDT":[1]}}',
 "scope value is object not array": '{"indicators":{"BTCUSDT":{"isLocked":true}}}',
 "scope value null": '{"indicators":{"BTCUSDT":null}}',
 "indicator empty string": '{"indicators":{"BTCUSDT":[{"isLocked":true,"plannedRecoverTime":0,"indicator":""}]}}',
}
for name, body in cases.items():
    print(f"{name:42s} {ts(body)}")
