import itertools
from tests.unit.exchange_core.support import AS_OF_NS
from trader.sys.preflight import checks
from trader.sys.preflight.facts import ExchangeFacts
from trader.sys.preflight.model import CheckStatus as S
from trader_domain.exchange_models import ApiRestrictions
from trader_domain.key_model import ExchangeKeyModel as M

def mk_facts(**kw):
    base = dict(offset=None, account=None, balances=None, positions=None, working_orders=None,
                account_config=None, symbol_configs=None, restrictions=None, margin_scope=())
    base.update(kw)
    return ExchangeFacts(**base)

FLAGS = ["enable_withdrawals","enable_internal_transfer","permits_universal_transfer","enable_futures",
         "enable_margin","enable_spot_and_margin_trading","enable_vanilla_options","enable_fix_api_trade",
         "enable_portfolio_margin_trading"]
VALS = [True, False, None]
bad = []
count = 0
for model in M:
    for combo in itertools.product(VALS, repeat=len(FLAGS)):
        kw = dict(zip(FLAGS, combo))
        r = ApiRestrictions(**kw)
        f = mk_facts(restrictions=r)
        try:
            res = [checks.check_key_transfer_flags(f, model), checks.check_key_trading_scope(f, model),
                   checks.check_key_futures_permission(f, model), checks.check_key_other_trading_permissions(f, model)]
        except Exception as e:
            bad.append(("EXC", model.value, combo, repr(e)))
            continue
        count += 1
        st = {c.check_id.split(".")[1]: c.status for c in res}
        allst = list(st.values())
        d = dict(zip(FLAGS, combo))
        # I1 never-allowed
        if any(d[k] is True for k in ("enable_withdrawals","enable_internal_transfer","enable_portfolio_margin_trading")):
            if S.FAIL not in allst: bad.append(("I1 never-allowed not FAIL", model.value, combo, st))
        # I2: core flag unsaid => its check not PASS/WARN-only... check unsaid in transfer/scope/futures never PASS
        core = {"no_withdrawal_or_transfer": ("enable_withdrawals","enable_internal_transfer","permits_universal_transfer"),
                "trading_scope": ("enable_spot_and_margin_trading","enable_margin","enable_portfolio_margin_trading"),
                "futures_permission": ("enable_futures",)}
        for cid, fl in core.items():
            if any(d[x] is None for x in fl) and st[cid] in (S.PASS, S.WARN):
                bad.append(("I2 unsaid core passes", model.value, combo, cid, st[cid]))
        # I3 SEPARATE: any trading flag True => FAIL in its check
        if model is M.SEPARATE_READ_TRADE:
            if d["enable_futures"] is True and st["futures_permission"] is not S.FAIL: bad.append(("I3 futures", combo))
            if (d["enable_margin"] is True or d["enable_spot_and_margin_trading"] is True) and st["trading_scope"] is not S.FAIL: bad.append(("I3 scope", combo))
            if d["permits_universal_transfer"] is True and st["no_withdrawal_or_transfer"] is not S.FAIL: bad.append(("I3 univ", combo))
        if model is M.SINGLE_KEY_FUTURES:
            if (d["enable_margin"] is True or d["enable_spot_and_margin_trading"] is True) and st["trading_scope"] is not S.FAIL: bad.append(("I4 scope", combo))
            if d["permits_universal_transfer"] is True and st["no_withdrawal_or_transfer"] is not S.FAIL: bad.append(("I4 univ", combo))
            if (d["enable_vanilla_options"] is True or d["enable_fix_api_trade"] is True) and st["other_trading_permissions"] is not S.FAIL: bad.append(("I4 other", combo))
        if model is M.SINGLE_KEY_FULL_TRADING:
            # held perms on => WARN at least (never silent PASS)
            if (d["enable_margin"] is True or d["enable_spot_and_margin_trading"] is True) and st["trading_scope"] is S.PASS: bad.append(("I5 held pass", combo))
            if d["permits_universal_transfer"] is True and st["no_withdrawal_or_transfer"] is S.PASS: bad.append(("I5 univ pass", combo))
            if (d["enable_vanilla_options"] is True or d["enable_fix_api_trade"] is True) and st["other_trading_permissions"] is S.PASS: bad.append(("I5 other pass", combo))
            if d["enable_futures"] is not None and st["futures_permission"] is S.PASS: bad.append(("I5 futures pass", combo))
print("combos", count, "violations", len(bad))
for b in bad[:20]: print(b)

# restrictions None => all four UNKNOWN for each model
for model in M:
    f = mk_facts(restrictions=None)
    res = [checks.check_key_transfer_flags(f, model), checks.check_key_trading_scope(f, model),
           checks.check_key_futures_permission(f, model), checks.check_key_other_trading_permissions(f, model)]
    print(model.value, [c.status.value for c in res], "model check:", checks.check_key_model(model, ip_restrict=None) is not None)
