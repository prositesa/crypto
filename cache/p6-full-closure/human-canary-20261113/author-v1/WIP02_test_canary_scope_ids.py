"""Canary identity is deterministic HUMAN audit identity, not a market boundary or nonce."""

import pytest

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import CYCLE_PREFIX, canary_scope_id_of, request_id_of
from trader_domain.canonical_json import content_id


def test_same_durable_human_trigger_replays_the_same_nonmarket_scope_and_request() -> None:
    trigger = "a" * 64
    expected = content_id(CYCLE_PREFIX, {"v": 1, "purpose": "PROBE", "admin_record_hash": trigger})
    assert canary_scope_id_of(trigger) == expected
    assert canary_scope_id_of(trigger) == canary_scope_id_of(trigger)
    assert request_id_of(expected, Role.FORECASTER, ProviderId.CODEX_CLI, 0) == request_id_of(
        canary_scope_id_of(trigger), Role.FORECASTER, ProviderId.CODEX_CLI, 0
    )
    assert canary_scope_id_of("b" * 64) != expected


@pytest.mark.parametrize("bad", [None, True, 1, "", "a" * 63, "g" * 64, "A" * 64])
def test_canary_scope_requires_an_actual_lowercase_record_digest(bad: object) -> None:
    with pytest.raises((ValueError, TypeError)):
        canary_scope_id_of(bad)  # type: ignore[arg-type]  # Native wrong-type boundary, not a production caller.
