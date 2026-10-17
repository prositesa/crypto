import sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO"); sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/src")
from tests.unit.ctl.support import clean_wiring, run_ctl
from tests.unit.exchange_core.support import restrictions_fields
from trader_domain.exchange_models import ApiRestrictions
from trader_domain.key_model import ExchangeKeyModel as M
model = M[sys.argv[1]]
w = clean_wiring("K"*64)
w.model = model
flags = dict(enable_futures=True, enable_spot_and_margin_trading=True, enable_margin=True, permits_universal_transfer=True,
             enable_withdrawals=False, enable_internal_transfer=False, enable_portfolio_margin_trading=False)
if len(sys.argv) > 2:
    flags.update({k: True for k in sys.argv[2].split(",")})
w.adapter.restrictions = ApiRestrictions(**restrictions_fields(**flags))
r = run_ctl(["exchange", "status", "--symbols", "BTCUSDT"], w)
print("EXIT", r.code)
print(r.everything)
