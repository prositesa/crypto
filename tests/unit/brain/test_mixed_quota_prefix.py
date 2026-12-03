"""Mixed C13 reset scopes on original HUMAN/prefix constructors.

Provider-state inputs are declared UNIT DATA. This control grants no native,
canary, status, account readiness or financial authority.
"""

from pathlib import Path

import pytest

from tests.unit.brain.test_admin import owners
from tests.unit.brain.test_admin_account_rules import state
from tests.unit.brain.test_admin_accounts import activate, add, applied
from tests.unit.brain.test_budget import DAY, P
from trader.agent.brain.accounts import AccountBook
from trader_domain.brain_records import ProviderBookState
from trader_domain.clock import NS_PER_S


@pytest.mark.parametrize(
    "finite_scope", ["provider", "account"], ids=["provider-finite", "account-finite"]
)
def test_published_reset_in_either_quota_scope_holds_after_both_early_clears(
    tmp_path: Path, finite_scope: str
) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
        first, second = add(controller), add(controller)
        applied(activate(controller, first))
        original = AccountBook.of(journal).live_current(P)
        assert original is not None
        clock.advance_ns(DAY)  # Preserve the original HUMAN 24-hour switch policy.
        state(journal, clock, second, ProviderBookState.OK)
        # The same declared finite duration as the original C13 public control.
        until = clock.now_utc_ns() + 100 * NS_PER_S
        state(
            journal,
            clock,
            None,
            ProviderBookState.QUOTA,
            until=until if finite_scope == "provider" else None,
        )
        state(
            journal,
            clock,
            first,
            ProviderBookState.QUOTA,
            until=until if finite_scope == "account" else None,
        )
        assert applied(activate(controller, second)).state == "DEFERRED"
        pending = AccountBook.of(journal).live_current(P)
        assert pending is not None
        assert pending.record_hash == original.record_hash
        original_mono = clock.monotonic_ns()
        state(journal, clock, None, ProviderBookState.OK)
        still_parked = AccountBook.of(journal).live_current(P)
        assert still_parked is not None
        assert still_parked.record_hash == original.record_hash
        state(journal, clock, first, ProviderBookState.OK)
        assert clock.now_utc_ns() < until
        assert clock.monotonic_ns() == original_mono
        prefix = journal.replay()
        current = AccountBook.of(journal).live_current(P)
        assert current is not None
        assert (current.account_id, current.record_hash, current.generation) == (
            first,
            original.record_hash,
            original.generation,
        ), "an unproved finite reset cannot release the original deferred HUMAN switch"
        assert journal.replay() == prefix
