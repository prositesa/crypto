"""The registered BT15 quota counts jobs and grants no AI or paid authority."""

import pytest

from trader.config import ConfigError, default_registry
from trader.config.deferred import DEFERRED_KEYS
from trader.config.keys import LAB_AI_MAX_JOBS_PER_DAY
from trader.config.vocab import AiReach, KeyClass

# Independent product-contract pins for the original fixture operands.
assert LAB_AI_MAX_JOBS_PER_DAY.name == "lab.ai.max_jobs_per_day"
assert LAB_AI_MAX_JOBS_PER_DAY.default.value == 10


def test_ai_job_quota_is_registered_human_only() -> None:
    registry = default_registry()
    key = registry.resolve("lab.ai.max_jobs_per_day")
    assert key.name == "lab.ai.max_jobs_per_day"
    assert key.default.value == 10
    assert key.cls is KeyClass.H
    assert "BT15" in key.source
    assert key.name not in {row.name for row in DEFERRED_KEYS}
    rule = registry.rule_for(key.name)
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    with pytest.raises(ConfigError):
        registry.check_ai_read(key.name)
    with pytest.raises(ConfigError):
        registry.check_ai_write(key.name, tool="set_config", role="RISK_GOVERNOR")


@pytest.mark.parametrize("wire", ["true", "1.0", '"10"', "-1", "null"])
def test_quota_requires_a_nonnegative_whole_job_count(wire: str) -> None:
    with pytest.raises(ConfigError):
        default_registry().parse_value(LAB_AI_MAX_JOBS_PER_DAY, wire)


@pytest.mark.parametrize("value", [0, 1, 10, 20])
def test_human_job_limit_is_not_replaced_by_the_default(value: int) -> None:
    assert default_registry().parse_value(LAB_AI_MAX_JOBS_PER_DAY, str(value)) == value
