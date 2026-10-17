import sys
sys.path.insert(0, ".")
from tests.integration.marketdata.test_replay_faults import busy_stop
from tests.integration.marketdata.matrix import verdict_input
from trader_domain.market_quality import InputKind
fault, result = busy_stop()
onset = fault.facts["onset_ms"]
prev = None
for when, v in result.trace.of("NVDAUSDT", onset - 2000):
    item = verdict_input(v, InputKind.BOOK_TOP)
    key = (v.state.value, item.state.value, tuple(r.value for r in item.reasons))
    if key != prev:
        print(when, key, [(k, val) for k, val in item.evidence if k in ("silence_ms", "limit_ms", "proof_age_ms")])
        prev = key
print(result.diagnostics.reconcile)
