"""Review probe (read-only): IntentKey fields, reference symbol vs instrument, id collision."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from tests.unit.risk.support import make_intent  # noqa: E402
from trader_domain.contract_family import ContractFamily  # noqa: E402
from trader_domain.exchange_models import PositionDirection  # noqa: E402
from trader_domain.risk_intent import IntentKey  # noqa: E402

print("IntentKey fields:", list(IntentKey.model_fields))
a = make_intent()
b = make_intent(reference_symbol="ETHUSDT")
print("ids equal with different reference symbols:", a.intent_id == b.intent_id, a.intent_id)
# a USD-M BTCUSDT intent whose reference symbol names another coin, under an ETH-only authority
c = make_intent(
    reference_symbol="ETHUSDT",
    authority_scope={"symbols": ["ETHUSDT"], "clusters": [], "families": [], "excluded_symbols": [], "sides": ["LONG"]},
)
print("BTCUSDT intent accepted with reference ETHUSDT:", c.symbol, c.reference_symbol)
print("ETH-only authority covers the BTCUSDT trade:", c.authority_covers(ContractFamily.CRYPTO_PERPETUAL, PositionDirection.LONG))
# reference symbol grammar of plan 4.1 (^[A-Z0-9]{2,32}$) vs implementation
for ref in ["X", "BTC_USDT", "BTC/USDT", "BTC.USDT", "A" * 40, "BTCUSDT_251226"]:
    try:
        make_intent(reference_symbol=ref, authority_scope={"symbols": [ref], "clusters": [], "families": [], "excluded_symbols": [], "sides": ["LONG"]})
        print("accepted reference symbol", repr(ref))
    except Exception as e:  # noqa: BLE001
        print("refused", repr(ref), type(e).__name__)
