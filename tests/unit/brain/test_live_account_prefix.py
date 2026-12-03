"""Original HUMAN/C13 records; no canary, native readiness or financial grant.

The original admin controller owns every ACCOUNT_ADD/ACTIVATE mutation. Provider
state rows here are declared projection DATA, as in its existing C13 controls.
"""

from pathlib import Path

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_admin import owners
from tests.unit.brain.test_admin_account_rules import state
from tests.unit.brain.test_admin_accounts import activate, add, applied, refused
from tests.unit.brain.test_budget import DAY, P
from trader.agent.brain.accounts import AccountBook
from trader_domain.brain_records import ProviderBookState
from trader_domain.clock import NS_PER_S


def test_live_activation_survives_wall_rollback_and_asof_api_stays_historical(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
        account = add(controller)
        applied(activate(controller, account))
        original = AccountBook.of(journal).current(P, clock.now_utc_ns())
        assert original is not None
        before = journal.replay()
        clock.step_utc_ns(-DAY)
        book = AccountBook.of(journal)
        assert book.current(P, clock.now_utc_ns()) is None
        live = book.live_current(P)
        assert live is not None
        assert (live.account_id, live.record_hash, live.generation) == (
            account,
            original.record_hash,
            original.generation,
        )
        assert journal.replay() == before


def test_live_finite_published_reset_does_not_mature_from_early_clear_or_wall(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
        first, second = add(controller), add(controller)
        applied(activate(controller, first))
        clock.advance_ns(DAY)
        state(journal, clock, second, ProviderBookState.OK)
        # Existing C13 duration, not a new operational timeout.
        until = clock.now_utc_ns() + 100 * NS_PER_S
        state(journal, clock, first, ProviderBookState.QUOTA, until=until)
        assert applied(activate(controller, second)).state == "DEFERRED"
        state(journal, clock, first, ProviderBookState.OK)
        clock.step_utc_ns(DAY)
        book = AccountBook.of(journal)
        historical = book.current(P, clock.now_utc_ns())
        assert historical is not None
        assert historical.account_id == second
        live = book.live_current(P)
        assert live is not None
        assert live.account_id == first


def test_live_unknown_reset_changes_only_on_original_nonquota_transition(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
        first, second = add(controller), add(controller)
        applied(activate(controller, first))
        clock.advance_ns(DAY)
        state(journal, clock, second, ProviderBookState.OK)
        state(journal, clock, first, ProviderBookState.QUOTA)
        assert applied(activate(controller, second)).state == "DEFERRED"
        clock.step_utc_ns(-DAY)
        live = AccountBook.of(journal).live_current(P)
        assert live is not None
        assert live.account_id == first
        state(journal, clock, first, ProviderBookState.OK)
        live = AccountBook.of(journal).live_current(P)
        assert live is not None
        assert live.account_id == second


def test_original_human_24h_switch_guard_is_not_waived_by_live_reader(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
        first, second = add(controller), add(controller)
        applied(activate(controller, first))
        state(journal, clock, second, ProviderBookState.OK)
        before = journal.replay()
        refused(activate(controller, second), "SWITCH_TOO_SOON")
        assert journal.replay() == before
        active = AccountBook.of(journal).live_current(P)
        assert active is not None
        assert active.account_id == first
        assert clock.now_utc_ns() == old.AT_NS
