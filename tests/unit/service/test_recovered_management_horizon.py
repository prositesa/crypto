"""The original Core bracket shortens a horizon; result/restart cannot renew it."""

from dataclasses import dataclass

import pytest

from trader.sys.service.brain_account_context import ContextIdentity
from trader.sys.service.recovered_management_execution import issue_management_horizon
from trader_domain.clock import ClockBracketRead, ManualClock

BOOT = "123e4567-e89b-12d3-a456-426614174000"
DOMAIN = "time:[4026531834]"


@dataclass(frozen=True, slots=True)
class Identity:
    def measure(self) -> ContextIdentity:
        return ContextIdentity(BOOT, DOMAIN)


class BracketClock(ManualClock):
    def __init__(self, before: int = 100, after: int = 104) -> None:
        super().__init__(1000, before)
        self.before, self.after = before, after

    def read_bracket(self) -> ClockBracketRead:
        return ClockBracketRead(
            monotonic_before_ns=self.before,
            host_utc_ns=self.now_utc_ns(),
            monotonic_after_ns=self.after,
        )


def test_original_budget_uses_the_earlier_native_endpoint_and_survives_utc_motion() -> None:
    clock = BracketClock()
    original = issue_management_horizon(
        clock, Identity(), original_request_ref="recovery:one", deadline_utc_ns=1200
    )
    assert original.issued_utc_ns == 1000
    assert original.issued_mono_ns == 100
    assert original.deadline_mono_ns == 300
    clock.step_utc_ns(-900)
    clock.advance_ns(50)
    assert (
        original.remaining_ns(
            monotonic_ns=clock.monotonic_ns(), boot_id=BOOT, time_namespace=DOMAIN
        )
        == 150
    )
    assert original.deadline_utc_ns == 1200
    assert (
        original.remaining_ns(monotonic_ns=150, boot_id="another-boot", time_namespace=DOMAIN)
        is None
    )


@pytest.mark.parametrize(("before", "after"), [(100, 99), (-1, 0), (100, 300), (100, 301)])
def test_reversed_or_already_consumed_bracket_has_no_send_budget(before: int, after: int) -> None:
    with pytest.raises(ValueError, match="original management clock bracket"):
        issue_management_horizon(
            BracketClock(before, after),
            Identity(),
            original_request_ref="recovery:one",
            deadline_utc_ns=1200,
        )
