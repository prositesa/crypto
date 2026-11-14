"""P5 write-window registration must exist before an actual native engine is composed."""

import json

import pytest

from tests.unit.config.support import row, valid_bootstrap
from trader.config import ConfigError, IssueKind, build_settings, default_registry, keys
from trader.config.consistency import check_consistency
from trader.config.vocab import AiReach, KeyClass


@pytest.mark.parametrize(
    ("name", "default"),
    [("exec.recv_window_write_ms", 3000), ("exec.acceptance_margin_ms", 1000)],
)
def test_actual_timing_keys_are_unique_human_only_registered_values(
    name: str, default: int
) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    assert sum(item.name == name for item in registry.keys) == 1
    assert key.cls is KeyClass.H
    rule = registry.rule_for(name)
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    settings = build_settings(valid_bootstrap())
    assert settings.get(key) == default
    assert type(settings.get(key)) is int
    assert settings.version_of(key) == 0
    with pytest.raises(ConfigError) as caught:
        registry.check_ai_write(name, tool="config.set", role="CONFIG")
    assert caught.value.kinds == {IssueKind.CLASS_VIOLATION}


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("exec.recv_window_write_ms", 0),
        ("exec.recv_window_write_ms", -1),
        ("exec.recv_window_write_ms", True),
        ("exec.recv_window_write_ms", "3000"),
        ("exec.recv_window_write_ms", 3000.0),
        ("exec.acceptance_margin_ms", -1),
        ("exec.acceptance_margin_ms", True),
        ("exec.acceptance_margin_ms", "1000"),
        ("exec.acceptance_margin_ms", 1000.0),
    ],
)
def test_timing_registry_refuses_coercion_and_invalid_bounds(name: str, value: object) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), json.dumps(value))


@pytest.mark.parametrize(("write_ms", "accepted"), [(2999, True), (3000, True), (3001, False)])
def test_actual_loader_enforces_write_window_against_the_supplied_read_window(
    write_ms: int, accepted: bool
) -> None:
    supplied = (
        row(keys.EXEC_RECV_WINDOW_MS, "3000"),
        row(keys.EXEC_RECV_WINDOW_WRITE_MS, str(write_ms)),
        row(keys.EXEC_ACCEPTANCE_MARGIN_MS, "1234"),
    )
    if not accepted:
        with pytest.raises(ConfigError) as caught:
            build_settings(valid_bootstrap(), supplied)
        assert caught.value.kinds == {IssueKind.CONTRADICTION}
        return
    settings = build_settings(valid_bootstrap(), supplied)
    assert settings.get(keys.EXEC_RECV_WINDOW_WRITE_MS) == write_ms
    assert settings.get(keys.EXEC_ACCEPTANCE_MARGIN_MS) == 1234
    assert settings.version_of(keys.EXEC_RECV_WINDOW_WRITE_MS) == 1


def test_existing_settlement_failure_and_new_write_failure_are_both_reported() -> None:
    problems = check_consistency(
        {
            "exec.settle_window_ms": 6000,
            "protect.verify_deadline_ms": 5000,
            "exec.recv_window_write_ms": 4000,
            "exec.recv_window_ms": 3000,
        }
    )
    assert len(problems) == 2
    assert {issue.key for issue in problems} == {
        "exec.settle_window_ms",
        "exec.recv_window_write_ms",
    }


def test_zero_margin_is_explicit_and_an_unavailable_read_window_does_not_invent_one() -> None:
    registry = default_registry()
    assert registry.parse_value(keys.EXEC_ACCEPTANCE_MARGIN_MS, "0") == 0
    assert check_consistency({"exec.recv_window_write_ms": 3000}) == []
    with pytest.raises(ConfigError) as caught:
        registry.resolve("time.max_uncertainty_ms")
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}
