"""Read-only probe: does intake refuse a MANUAL risk-reducing intent on an AI-owned symbol?"""

import asyncio
import sys

sys.path.insert(0, ".")

from tests.unit.execution.test_intake import SpyRiskGate, manual  # noqa: E402
from tests.unit.risk.support import intent_document  # noqa: E402
from trader.execution.intake import IntentIntake, OccupiedInstruments  # noqa: E402
from trader_domain.risk_intent import IntentOrigin, TradeIntent  # noqa: E402

base = intent_document()
tried = []
for action in ("CLOSE", "REDUCE"):
    doc = dict(base)
    doc["action"] = action
    doc["trade_ref"] = "trd_" + "0" * 26
    for name in ("sizing", "protection", "timeframe", "invalidation_price"):
        doc[name] = None
    if action == "REDUCE":
        doc["reduce_fraction"] = "0.5"
    try:
        intent = manual(TradeIntent.model_validate(doc))
    except Exception as exc:  # noqa: BLE001
        tried.append((action, type(exc).__name__, str(exc)[:400]))
        continue
    occupancy = OccupiedInstruments({intent.instrument_key: IntentOrigin.AI})
    gate = SpyRiskGate()
    result = asyncio.run(IntentIntake(gate).evaluate(intent, occupancy))
    print(action, intent.origin.value, "on AI-owned instrument ->", result.refusal, "risk calls:", len(gate.evaluated))
for row in tried:
    print("could not build", row)
