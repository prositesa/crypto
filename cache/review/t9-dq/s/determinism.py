import hashlib, random, sys
sys.path.insert(0, ".")
from tests.unit.domain.market_support import make_record
from tests.unit.domain.quality_support import NOW, verdict
from trader_domain.market_quality import (Admission, DataState, GLOBAL_KINDS, SYMBOL_KINDS, SymbolRequirements,
    aggregate_global, aggregate_symbol, VerdictHysteresis)
from tests.unit.domain.quality_support import POLICY
rng = random.Random(99)
h = hashlib.sha256()
rec = make_record()
hy = VerdictHysteresis(POLICY)
for i in range(3000):
    inputs = [verdict(k, rng.choice(list(DataState))) for k in SYMBOL_KINDS if rng.random() < 0.9]
    g = [verdict(k, rng.choice(list(DataState))) for k in GLOBAL_KINDS if rng.random() < 0.9]
    gv = aggregate_global(g, [], None, NOW + i)
    sv = aggregate_symbol(rec, Admission.SCORED, inputs, SymbolRequirements(book=rng.random() < .5, candles=rng.random() < .5), gv, NOW + i)
    shown = hy.apply_all("x", inputs, NOW + i * 10**9)
    h.update(repr((gv, sv, shown)).encode())
print(h.hexdigest()[:16])
