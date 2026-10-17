# Scratch: how often the multi-tier property reaches each status and how many iterations it takes.
import collections
from hypothesis import given, settings, strategies as st
import tests.unit.risk.test_risk_math_properties as m
from trader_domain import risk_money
seen = collections.Counter()
orig = risk_money.liquidation_price
def spy(*a, **k):
    r = orig(*a, **k); seen[(r.status.value, r.iterations)] += 1; return r
m.liquidation_price = spy
inner = m.test_p6_the_estimate_is_the_one_consistent_root_of_a_multi_tier_table.hypothesis.inner_test
t = settings(max_examples=500, database=None)(given(data=st.data(), inverse=st.booleans(), side=m.SIDES, entry_ticks=st.integers(1_000, 10**6), share=st.integers(1, 999), leverage=st.integers(1, 20))(inner))
t()
print(sorted(seen.items()))
