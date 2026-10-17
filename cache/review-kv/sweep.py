import itertools, sys, re
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO"); sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/src")
from trader.sys.preflight import checks as c
from trader_domain.key_model import ExchangeKeyModel as M
from trader_domain.exchange_models import ApiRestrictions
from tests.unit.ctl.support import clean_facts
from tests.unit.exchange_core.support import restrictions_fields
names = ["enable_withdrawals","enable_internal_transfer","permits_universal_transfer","enable_spot_and_margin_trading","enable_margin","enable_portfolio_margin_trading","enable_futures"]
mx = 0; errs = 0
words = re.compile(r"read key|READ key|read-only|reads only|read only|may not trade|cannot trade", re.I)
hits = {}
for m in M:
    for vals in itertools.product((False, True, None), repeat=7):
        facts = clean_facts(restrictions=ApiRestrictions(**restrictions_fields(**dict(zip(names, vals)))))
        for fn in (c.check_key_transfer_flags, c.check_key_trading_scope, c.check_key_futures_permission):
            try:
                r = fn(facts, m)
            except Exception as e:
                errs += 1; print("ERR", m, vals, fn.__name__, e); continue
            for t in (r.title, r.observed, r.required, r.detail):
                mx = max(mx, len(t))
                if m.is_single_key and words.search(t):
                    hits.setdefault((m.value, fn.__name__, t[:140]), 0)
        km = c.check_key_model(m)
        if km:
            for t in (km.title, km.observed, km.required, km.detail):
                if m.is_single_key and words.search(t): hits.setdefault((m.value,"key_model",t[:140]),0)
print("max text", mx, "errors", errs)
for k in hits: print(k)
