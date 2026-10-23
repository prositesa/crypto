"""The release states (si-design SI11 "release_model.py additions"; P17 FN31; 4.12 retention)."""

from trader_domain.release_model import KEPT_STATES, SI_STATES, WINDOW_STATES, ReleaseState


def test_the_states_are_the_plans_and_pinned() -> None:
    assert [state.value for state in ReleaseState] == [
        "CANDIDATE", "JUDGED", "SHADOW", "WAITING_LIVE", "STAGED", "CANARY", "WATCH",
        "PROBATION", "LKG", "ROLLED_BACK", "SUPERSEDED", "STUCK_SAFE",
    ]  # fmt: skip


def test_si11_adds_nine_states_and_keeps_three() -> None:
    assert len(SI_STATES) == 9
    assert {state.value for state in KEPT_STATES} == {"ROLLED_BACK", "SUPERSEDED", "STUCK_SAFE"}
    assert set(ReleaseState) == SI_STATES | KEPT_STATES
    assert not SI_STATES & KEPT_STATES


def test_the_window_states_keep_cij_days() -> None:
    assert {state.value for state in WINDOW_STATES} == {"SHADOW", "CANARY", "WATCH", "PROBATION"}
    assert WINDOW_STATES <= SI_STATES
