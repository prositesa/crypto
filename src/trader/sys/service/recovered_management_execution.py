"""Native recovered-management composition and its original Core operation horizon.

The original horizon is issued before management work starts. Results and recovery
consume the saved object; they never invoke this producer to replace an old horizon.
Exchange-corrected pack timestamps are not inputs to this Core call-clock bracket.
"""

from typing import Protocol

from trader.sys.service.brain_account_context import ContextIdentityReader
from trader_domain.clock import Clock, ClockBracketRead
from trader_domain.recovered_management import ManagementOperationHorizonV1


class ManagementCoreClock(Clock, Protocol):
    """The same native Core clock that supplies the original UTC/mono bracket."""

    def read_bracket(self) -> ClockBracketRead: ...


def issue_management_horizon(
    clock: ManagementCoreClock,
    identity: ContextIdentityReader,
    *,
    original_request_ref: str,
    deadline_utc_ns: int,
) -> ManagementOperationHorizonV1:
    """Capture one conservative original cap before the operation's first I/O.

    The earlier monotonic endpoint makes the cap no longer than the original
    Core UTC budget. A bracket that has consumed that budget grants no horizon.
    The caller must persist this object with the original request, once.
    """
    domain = identity.measure()
    bracket = clock.read_bracket()
    if (
        type(bracket) is not ClockBracketRead
        or bracket.monotonic_before_ns < 0
        or bracket.monotonic_after_ns < bracket.monotonic_before_ns
        or type(deadline_utc_ns) is not int
        or deadline_utc_ns <= bracket.host_utc_ns
    ):
        raise ValueError("original management clock bracket unavailable")
    cap = bracket.monotonic_before_ns + deadline_utc_ns - bracket.host_utc_ns
    if bracket.monotonic_after_ns >= cap:
        raise ValueError("original management clock bracket expired")
    return ManagementOperationHorizonV1(
        original_request_ref=original_request_ref,
        issued_utc_ns=bracket.host_utc_ns,
        deadline_utc_ns=deadline_utc_ns,
        issued_mono_ns=bracket.monotonic_before_ns,
        deadline_mono_ns=cap,
        boot_id=domain.boot_id,
        time_namespace=domain.time_namespace,
    )
