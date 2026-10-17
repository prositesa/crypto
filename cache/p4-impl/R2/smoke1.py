from trader.config.keys import PHASE_4_KEYS
from trader_domain.risk_limits import RiskLimitSet, RiskMethod, LimitSetStatus, LIMIT_KEYS, METHOD_KEYS, LIMIT_DIRECTIONS, tighter_or_equal
values = {k.name: k.default.value for k in PHASE_4_KEYS if k.default.kind.value == "VALUE"}
reg_limits = {n for n in values if n.startswith("risk.limits.")}
print(len(reg_limits), len(LIMIT_KEYS), reg_limits == set(LIMIT_KEYS), set(LIMIT_DIRECTIONS) == set(LIMIT_KEYS))
s = RiskLimitSet.from_values(values, status=LimitSetStatus.REGISTRY_DEFAULT)
print(s.content_hash)
print(s.live_summary())
r = s.to_record()
print(RiskLimitSet.from_record(r) == s)
m = RiskMethod.from_values(values)
print(m.ewma_lambda, 0.5 ** (1/24))
print(set(METHOD_KEYS) == {n for n in values if n.startswith("risk.inv.")})
print(tighter_or_equal(s, s))
