"""Formal exit follows the dependency map, and the software live lock stays phases 1-19."""

import pytest

from trader.config import keys
from trader.config.errors import ConfigError, IssueKind
from trader.config.phase_gate import (
    PHASE_EXIT_DEPENDENCIES,
    evaluate_phase_exit,
    formal_exit_dependencies,
    live_lock_open,
    unmet_formal_exit_dependencies,
)

_CLOSED_BEFORE_6 = frozenset({1, 2, 3, 4, 5})


def test_the_map_covers_phases_6_to_20() -> None:
    assert tuple(PHASE_EXIT_DEPENDENCIES) == tuple(range(6, 21))
    predecessor_only = {
        phase for phase, required in PHASE_EXIT_DEPENDENCIES.items() if required == (phase - 1,)
    }
    # Phase 6 uses the closed phase 5 safe-box boundary. Phase 16 uses phase 15's lab.
    assert predecessor_only == {6, 16}
    assert formal_exit_dependencies(7) == ()
    assert formal_exit_dependencies(8) == ()
    assert formal_exit_dependencies(9) == ()
    assert 6 not in formal_exit_dependencies(7)
    assert 6 not in formal_exit_dependencies(8)
    assert 6 not in formal_exit_dependencies(9)
    assert formal_exit_dependencies(6) == (5,)
    assert formal_exit_dependencies(15) == (12,)
    assert formal_exit_dependencies(16) == (15,)


def test_phases_7_8_and_9_do_not_wait_for_phase_6() -> None:
    for phase in (7, 8, 9, 10, 18):
        assert unmet_formal_exit_dependencies(phase, _CLOSED_BEFORE_6) == ()
        assert unmet_formal_exit_dependencies(phase, ()) == ()


def test_only_a_named_dependency_blocks_formal_exit() -> None:
    assert unmet_formal_exit_dependencies(15, _CLOSED_BEFORE_6) == (12,)
    assert unmet_formal_exit_dependencies(15, _CLOSED_BEFORE_6 | {12}) == ()
    assert unmet_formal_exit_dependencies(16, {12}) == (15,)
    assert unmet_formal_exit_dependencies(16, {15}) == ()
    assert unmet_formal_exit_dependencies(11, ()) == (5,)
    assert unmet_formal_exit_dependencies(11, {5}) == ()


@pytest.mark.parametrize("phase", [0, 1, 5, 21])
def test_dependencies_are_refused_outside_phases_6_to_20(phase: int) -> None:
    with pytest.raises(ConfigError) as caught:
        formal_exit_dependencies(phase)
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}


def test_missing_phase_7_acceptance_evidence_blocks_the_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing evidence blocks Phase 7 with its names unregistered and with them registered."""
    base = {phase: names for phase, names in keys.PHASE_EXIT_NAMES.items() if phase != 7}
    phase_7_names = ("claude_provider_pass", *keys.COMMON_EXIT_NAMES)
    assert unmet_formal_exit_dependencies(7, ()) == ()

    monkeypatch.setattr(keys, "PHASE_EXIT_NAMES", base)
    with pytest.raises(ConfigError) as caught:
        evaluate_phase_exit(7, {})
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}

    monkeypatch.setattr(keys, "PHASE_EXIT_NAMES", {**base, 7: phase_7_names})
    missing = evaluate_phase_exit(7, {})
    assert not missing.passed
    assert missing.missing == phase_7_names
    refused = evaluate_phase_exit(7, dict.fromkeys(phase_7_names, False))
    assert not refused.passed
    assert refused.failed == phase_7_names


def test_the_live_lock_still_requires_every_phase_from_1_through_19() -> None:
    assert keys.LIVE_LOCK_PHASE == 19
    assert keys.PHASE_COUNT == 20
    passed = set(range(1, 20))
    assert live_lock_open(passed, 19)
    assert not live_lock_open(passed - {6}, 19)
    assert not live_lock_open(passed - {7}, 19)
    assert not live_lock_open(set(range(1, 19)), 19)
    assert not live_lock_open(passed, 18)
    # A phase that may exit before phase 6 is still a hole in the live lock.
    assert unmet_formal_exit_dependencies(7, passed - {6}) == ()
    assert not live_lock_open(passed - {6}, keys.LIVE_LOCK_PHASE)
