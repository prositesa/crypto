import sys
sys.path.insert(0, ".")
from tests.integration.marketdata.matrix import run_case, verdict_input
from trader_domain.market_quality import InputKind
run = run_case(sys.argv[1])
onset = run.fault.facts["onset_ms"]
print("onset", onset, run.fault.facts)
prev = None
for when, v in run.result.trace.of(sys.argv[2], onset - 2000):
    item = verdict_input(v, InputKind.BOOK_TOP)
    key = (v.state.value, item.state.value, tuple(r.value for r in item.reasons))
    if key != prev:
        print(when, key, [(k, val) for k, val in item.evidence if k in ("silence_ms", "limit_ms", "proof_age_ms")])
        prev = key
