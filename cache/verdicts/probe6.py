import sys
from tests.unit.ctl.support import clean_wiring, run_ctl, ScenarioAdapter
from trader_domain.key_model import ExchangeKeyModel as M
from trader_domain.exchange_models import ApiRestrictions, SymbolConfig
from tests.unit.exchange_core.support import restrictions_fields, symbol_config_fields

model = M[sys.argv[1]]
w = clean_wiring("API-KEY-ID-SENTINEL")
w.model = model
w.adapter.restrictions = ApiRestrictions(**restrictions_fields(enable_futures=True, enable_margin=True, enable_spot_and_margin_trading=True, permits_universal_transfer=True))
w.adapter.symbol_rows = (SymbolConfig(**symbol_config_fields(symbol="BTCUSDT", margin_type="CROSSED")), SymbolConfig(**symbol_config_fields(symbol="ETHUSDT", margin_type="CROSSED")))
r = run_ctl(["exchange", "status", "--symbols", "BTCUSDT,ETHUSDT", "--max-leverage", "20"], w)
print("EXIT", r.code)
print(r.stdout)
print("STDERR:", r.stderr)
