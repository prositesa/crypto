import sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO"); sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/src")
from tests.unit.ctl.support import clean_wiring, run_ctl
from tests.unit.exchange_core.support import restrictions_fields
from trader_domain.exchange_models import ApiRestrictions
from trader_domain.key_model import ExchangeKeyModel as M
w = clean_wiring("K"*64); w.model = M[sys.argv[1]]
flags = {k: False for k in ["enable_futures","enable_spot_and_margin_trading","enable_margin","permits_universal_transfer","enable_withdrawals","enable_internal_transfer","enable_portfolio_margin_trading"]}
w.adapter.restrictions = ApiRestrictions(**restrictions_fields(**flags))
r = run_ctl(["exchange","status","--symbols","BTCUSDT"], w)
out = r.stdout
i = out.index("BX-DC-14.no_withdrawal_or_transfer")
print(out[i-12:i+2600])
