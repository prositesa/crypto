import dataclasses
from tests.unit.ctl.support import clean_facts, sqlite_record
from trader.sys.preflight.facts import StatusOptions
from trader.sys.preflight.report import evaluate_exchange_status
from trader.admin.ctl.exit_codes import exit_code_for
from trader_domain.key_model import ExchangeKeyModel as M

opts = StatusOptions(symbols=("BTCUSDT","ETHUSDT"), max_leverage=20)
NS = 1_791_504_000 * 1_000_000_000
for model in M:
    base = evaluate_exchange_status(clean_facts(), opts, sqlite_record(), None, NS, model)
    print(model.value, "clean ->", exit_code_for(base), len(base.checks), "checks")
    for f in ("offset","account","balances","positions","working_orders","account_config","symbol_configs",
              "restrictions","trading_status","coin_m","server_time_ms","exchange_info","book_tickers"):
        facts = clean_facts(**{f: None})
        rep = evaluate_exchange_status(facts, opts, sqlite_record(), None, NS, model)
        print(f"   {f:16s} None -> exit {exit_code_for(rep)}", [c.check_id for c in rep.checks if c.status.value in ("UNKNOWN","FAIL")][:4])
