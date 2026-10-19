import sys
from collections import Counter
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain/src"); sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain")
from tests.unit.brain import ensemble_sets as es
from tests.unit.brain.discussion_builders import CLIM, SUBJECT, NO_COUNTERS, PACK_REF, SYMBOL
from trader_domain.brain_ensemble import pool, candidate_gate, discussion_outcome, Candidate
from trader_domain.brain_pack import PackSession
c = Counter()
for n in range(es.SETS):
    r = pool(es.forecasts_of(n), es.weights_of(n), CLIM, es.W_CLIMS[n % 4], subject=SUBJECT)
    s = PackSession.NO_TRADING if n % 9 == 0 else PackSession.CONTINUOUS
    v = candidate_gate(r, es.VERDICTS[n % 3], s, NO_COUNTERS)
    c["gate:" + (v.side.value if isinstance(v, Candidate) else v.reason.value)] += 1
    c["div:" + r.diversity.value] += 1
    o = discussion_outcome(es.answers_of(n), pack_ref=PACK_REF, symbol=SYMBOL)
    c[f"out:{o.kind.value}:{o.action}:{o.source}"] += 1
print(sorted(c.items()))
