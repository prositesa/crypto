"""Pieces both implementations share: fault construction through the scrubber, request logging.

Every fault leaves the transport through ``FaultFactory.build``, so every exception text has been
through the scrubber hook, and the cause is reduced to its type name and error number (a
library message can hold a URL).
"""

import logging

from trader.adapters.base.transport.faults import (
    FaultClass,
    FaultPhase,
    FaultReason,
    TransportFault,
)
from trader.adapters.base.transport.scrub import Scrubber

_LOG = logging.getLogger("trader.adapters.base.transport")


class FaultFactory:
    """Builds faults whose text went through a scrubber."""

    def __init__(self, scrubber: Scrubber) -> None:
        """Create the factory around ``scrubber``."""
        self._scrubber = scrubber

    def build(
        self,
        phase: FaultPhase,
        fault_class: FaultClass,
        reason: FaultReason,
        description: str,
        cause: BaseException | None = None,
    ) -> TransportFault:
        """A fault for ``description`` (path and parameter names only) and an optional cause."""
        fault = TransportFault(
            phase,
            fault_class,
            reason,
            self._scrubber.scrub(description),
            self._scrubber.scrub(describe_cause(cause)) if cause is not None else "",
        )
        _LOG.debug("transport fault: %s", fault)
        return fault

    def rescrub(self, fault: TransportFault) -> TransportFault:
        """The same fault with its description passed through the scrubber."""
        return TransportFault(
            fault.phase,
            fault.fault_class,
            fault.reason,
            self._scrubber.scrub(fault.description),
            self._scrubber.scrub(fault.cause_type),
        )


def describe_cause(cause: BaseException) -> str:
    """``TypeName`` or ``TypeName[errno]``: no message text."""
    number = getattr(cause, "errno", None)
    name = type(cause).__name__
    return f"{name}[{number}]" if isinstance(number, int) else name


def log_outcome(
    scrubber: Scrubber, description: str, status: int, size: int, elapsed_ms: int
) -> None:
    """One debug line per completed request: description, status, body size, duration."""
    if _LOG.isEnabledFor(logging.DEBUG):
        _LOG.debug(
            "transport response: %s status=%d body_bytes=%d elapsed_ms=%d",
            scrubber.scrub(description),
            status,
            size,
            elapsed_ms,
        )
