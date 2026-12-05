"""The original monitor import ABI and canonical DATA survive the neutral move."""

from pydantic import TypeAdapter

from tests.unit.learn.runtime import test_monitor_actions as original
from trader.learn.gate import actions, models
from trader_domain import learn_monitor as neutral
from trader_domain.canonical_json import canonical_bytes


def test_existing_imports_reexport_the_same_monitor_data_objects() -> None:
    assert models.PendingGateAction is neutral.PendingGateAction
    assert actions.PendingGateAction is neutral.PendingGateAction
    assert actions.MonitorObservation is neutral.MonitorObservation
    assert actions.MonitorUnavailable is neutral.MonitorUnavailable
    assert actions.MonitorObservationResult is neutral.MonitorObservationResult


def test_original_monitor_data_retains_canonical_roundtrip() -> None:
    observation = original.observation(original.rollback())
    pending = original.required_action(observation)
    pending_wire = canonical_bytes(pending.model_dump(mode="json"))
    restored_pending = neutral.PendingGateAction.model_validate_json(pending_wire)
    assert restored_pending == pending
    assert canonical_bytes(restored_pending.model_dump(mode="json")) == pending_wire

    adapter: TypeAdapter[neutral.MonitorObservationResult] = TypeAdapter(
        neutral.MonitorObservationResult
    )
    unavailable = actions.MonitorUnavailable(missing_sources=("native-monitor-input",))
    for value in (observation, unavailable):
        wire = canonical_bytes(value.model_dump(mode="json"))
        restored = adapter.validate_json(wire)
        assert type(restored) is type(value)
        assert restored == value
        assert canonical_bytes(restored.model_dump(mode="json")) == wire
