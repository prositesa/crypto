import importlib.util, itertools, sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/src")
spec = importlib.util.spec_from_file_location("head_checks", "C:/Users/NSDAA/CRYPTO/.cache/review-kv/head_checks.py")
head = importlib.util.module_from_spec(spec); spec.loader.exec_module(head)
from trader.sys.preflight import checks as new
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.exchange_models import ApiRestrictions
from tests.unit.ctl.support import clean_facts, read_failure
from tests.unit.exchange_core.support import restrictions_fields

names = ["enable_withdrawals","enable_internal_transfer","permits_universal_transfer","enable_spot_and_margin_trading","enable_margin","enable_portfolio_margin_trading","enable_futures"]
n = 0; bad = 0
for vals in itertools.product((False, True, None), repeat=7):
    f = dict(zip(names, vals))
    facts = clean_facts(restrictions=ApiRestrictions(**restrictions_fields(**f)))
    for h, nw in ((head.check_key_transfer_flags, new.check_key_transfer_flags),(head.check_key_trading_scope, new.check_key_trading_scope),(head.check_key_futures_permission, new.check_key_futures_permission)):
        a = h(facts); b = nw(facts, ExchangeKeyModel.SEPARATE_READ_TRADE)
        n += 1
        if a != b:
            bad += 1
            if bad < 5: print("DIFF", f, a, b)
# unread
facts = clean_facts(restrictions=None, failures={"api_permissions": read_failure("api_permissions", "X")})
for h, nw in ((head.check_key_transfer_flags, new.check_key_transfer_flags),(head.check_key_trading_scope, new.check_key_trading_scope),(head.check_key_futures_permission, new.check_key_futures_permission)):
    n += 1
    if h(facts) != nw(facts, ExchangeKeyModel.SEPARATE_READ_TRADE): bad += 1; print("DIFF unread")
# unread without failure
facts = clean_facts(restrictions=None)
for h, nw in ((head.check_key_transfer_flags, new.check_key_transfer_flags),(head.check_key_trading_scope, new.check_key_trading_scope),(head.check_key_futures_permission, new.check_key_futures_permission)):
    n += 1
    if h(facts) != nw(facts, ExchangeKeyModel.SEPARATE_READ_TRADE): bad += 1; print("DIFF unread2")
print("compared", n, "diffs", bad)
