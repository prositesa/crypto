"""Pure after-signin trigger scopes are deterministic and distinct from HUMAN TEST."""

import re

import pytest

from trader_domain.brain_ids import (
    CYCLE_ID_PATTERN,
    canary_scope_id_of,
    cycle_id_of,
    signin_canary_scope_id_of,
)


def test_signin_trigger_scope_is_deterministic_and_domain_separated() -> None:
    trigger = "a" * 64
    scope = signin_canary_scope_id_of(trigger)
    assert scope == signin_canary_scope_id_of(trigger)
    assert re.fullmatch(CYCLE_ID_PATTERN, scope) is not None
    assert scope != signin_canary_scope_id_of("b" * 64)
    assert scope != canary_scope_id_of(trigger)
    assert scope != cycle_id_of(0)


@pytest.mark.parametrize("trigger", ["", "a" * 63, "a" * 65, "A" * 64, "g" * 64, None, 1])
def test_signin_trigger_scope_refuses_non_sha256(trigger: object) -> None:
    with pytest.raises(ValueError, match="admin_record_hash"):
        signin_canary_scope_id_of(trigger)  # type: ignore[arg-type]  # Rejection DATA, no source or authority supplied.
