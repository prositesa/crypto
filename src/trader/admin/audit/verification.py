"""FN21 bounded verification of the original Store audit chain.

The service calls ``run_due`` from its existing scheduler; this module starts no
thread or polling loop. The daily 00:30 UTC job uses the Store's genuine native
verified prefix through ``verify_new``. An explicit request or restore uses
``verify(full=True)``. No checkpoint supplied by a caller can skip chain rows.

Successful results contain the exact verified head for the existing stdout and
daily-mail sinks. They do not install an external anchor: ``Anchor.save`` owns
that operation and presently does a full verification of its own. Connecting
the scheduler, ctl command and those sinks is a composition-root responsibility.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from threading import Lock
from typing import TYPE_CHECKING, Final

from trader.admin.audit.audit import Audit, AuditHead, now
from trader_domain.clock import NS_PER_S, SECONDS_PER_DAY

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import ReaderConnection
    from trader.store.writer_thread import WriterThread

DAY_NS: Final = SECONDS_PER_DAY * NS_PER_S
DAILY_OFFSET_NS: Final = 30 * 60 * NS_PER_S
_SHA256: Final = re.compile(r"[0-9a-f]{64}")
_DATABASES: Final = frozenset({"core.db", "paper.db"})


class VerificationBusyError(RuntimeError):
    """This verifier owns an active read or a retained failure awaiting retirement."""


def _monotonic(owner: WriterThread) -> int:
    observed = owner.clock.monotonic_ns()
    if type(observed) is not int or observed < 0:
        raise ValueError("AUDIT_VERIFICATION_CLOCK_REFUSED")
    return observed


@dataclass(frozen=True, slots=True)
class VerificationReceipt:
    """Completed snapshot verification, without a write or anchor-install claim."""

    head: AuditHead
    verified_utc_ns: int
    elapsed_ns: int
    full: bool

    def __post_init__(self) -> None:
        if (
            type(self.head) is not AuditHead
            or type(self.head.database_name) is not str
            or self.head.database_name not in _DATABASES
            or type(self.head.sequence) is not int
            or self.head.sequence < 0
            or type(self.head.row_hash) is not str
            or _SHA256.fullmatch(self.head.row_hash) is None
            or type(self.verified_utc_ns) is not int
            or self.verified_utc_ns < 0
            or type(self.elapsed_ns) is not int
            or self.elapsed_ns < 0
            or type(self.full) is not bool
        ):
            raise ValueError("AUDIT_VERIFICATION_RECEIPT_REFUSED")

    def anchor_line(self) -> str:
        """Closed text for stdout/mail; contains no arbitrary audit payload."""
        return (
            f"CHAIN_ANCHOR database={self.head.database_name} sequence={self.head.sequence} "
            f"row_hash={self.head.row_hash} verified_utc_ns={self.verified_utc_ns}"
        )


async def _finish(task: asyncio.Task[AuditHead]) -> AuditHead:
    """Join the original bounded read despite repeated caller cancellation."""
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            continue
    return task.result()


class AuditVerification:
    """One actual snapshot at a time; metadata locks never span Store I/O."""

    def __init__(self, owner: WriterThread, *, timeout_ms: int) -> None:
        if type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("AUDIT_VERIFICATION_BUDGET_REFUSED")
        self._owner, self._timeout_ms = owner, timeout_ms
        self._state = Lock()
        self._active = False
        self._last_completed: VerificationReceipt | None = None
        self._retained_failure: BaseExceptionGroup[BaseException] | None = None
        self._last_daily_day: int | None = None

    @property
    def core_owner(self) -> WriterThread:
        """Original retained Store owner; identity only, no I/O or new custody."""
        return self._owner

    @property
    def retained_failure(self) -> BaseExceptionGroup[BaseException] | None:
        """Actual read failure plus cancellation retained across the original client barrier."""
        with self._state:
            return self._retained_failure

    @property
    def last_completed(self) -> VerificationReceipt | None:
        """Last completed result remains available after a later refusal or cancellation."""
        with self._state:
            return self._last_completed

    async def run_due(self) -> VerificationReceipt | None:
        """Run once per observed UTC day after 00:30; failed days remain due.

        A new process verifies on its first due call. Its Store owner already
        performed startup verification; the native prefix remains Store-owned.
        A wall-clock correction neither retries a completed day nor refuses it.
        """
        observed = now(self._owner.clock)
        day, offset = divmod(observed, DAY_NS)
        if offset < DAILY_OFFSET_NS:
            return None
        with self._state:
            if self._last_daily_day is not None and day <= self._last_daily_day:
                return None
            self._admit()
        return await self._run(full=False, daily_day=day)

    async def verify(self, *, full: bool = False) -> VerificationReceipt:
        """Explicit verification; ``full=True`` is for a user request or restore."""
        if type(full) is not bool:
            raise ValueError("AUDIT_VERIFICATION_MODE_REFUSED")
        with self._state:
            self._admit()
        return await self._run(full=full, daily_day=None)

    def _admit(self) -> None:
        if self._retained_failure is not None:
            raise VerificationBusyError("AUDIT_VERIFICATION_RETIREMENT_REQUIRED")
        if self._active:
            raise VerificationBusyError("AUDIT_VERIFICATION_BUSY")
        self._active = True

    async def _run(self, *, full: bool, daily_day: int | None) -> VerificationReceipt:
        try:
            started = _monotonic(self._owner)

            def read(reader: ReaderConnection, check: Callable[[], None]) -> AuditHead:
                audit = Audit(reader, self._owner.clock, abort_check=check)
                return audit.verify() if full else audit.verify_new()

            task = asyncio.create_task(self._owner.read_snapshot(read, timeout_ms=self._timeout_ms))
            cancelled = None
            try:
                head = await asyncio.shield(task)
            except asyncio.CancelledError as error:
                cancelled = error
                try:
                    head = await _finish(task)
                except BaseException as failure:  # noqa: BLE001 -- Retain, never suppress, both failures.
                    # Both the cancellation and actual failed verification stay visible.
                    combined = BaseExceptionGroup(
                        "audit verification failed while cancellation was pending", [error, failure]
                    )
                    with self._state:
                        # The first unobserved failure holds admission until owner retirement.
                        if self._retained_failure is None:
                            self._retained_failure = combined
                    raise combined from None
            finished = _monotonic(self._owner)
            receipt = VerificationReceipt(head, now(self._owner.clock), finished - started, full)
            with self._state:
                self._last_completed = receipt
                if daily_day is not None:
                    self._last_daily_day = daily_day
            if cancelled is not None:
                raise cancelled
            return receipt
        finally:
            with self._state:
                self._active = False
