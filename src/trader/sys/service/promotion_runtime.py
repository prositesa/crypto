"""Borrow one open Core writer and own one native promotion reducing fence.

Read allocations are explicit caller resources, never Settings defaults, capital
or permission. Construction creates no Store operation or task. The service
lifetime withdraws its current AdminApi before closing this owner, and waits for
close before disposing Safety, Store or keys. This owner never closes its writer.
"""

from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.learn.promote.models import INT64_MAX
from trader.learn.promote.runtime import PromotionRuntime
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader.sys.service.promotion_admin import NativeCurrentPromotionPublisher
from trader.sys.service.promotion_pairing import NativePromotionPairingFactory
from trader.sys.service.promotion_revocation import (
    PromotionDrainHeldError,
    PromotionRevocationFence,
)
from trader.sys.service.promotion_session import NativePromotionApproval

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.admin.api.api import AdminApi
    from trader.learn.promote.catalogue_port import OriginalPromotionCatalogue
    from trader.learn.promote.desk_sources import PromotionOwnerPorts
    from trader.store.repos.promotion_approval import PromotionApprovalRepository
    from trader.sys.service.shared_fence_retirement import SharedFenceJoin
    from trader_domain.clock import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class PromotionReadAllocation:
    """Required physical read bounds supplied by the actual composition owner.

    Definition and origin bounds count original payload bytes; origin records
    count the entire TrialDelivery. Audit rows bound the registration-anchored
    sequence search span. None is a candidate-grid or financial allocation.
    """

    max_definition_bytes: int
    max_audit_rows: int
    max_origin_records: int
    max_origin_bytes: int

    def __post_init__(self) -> None:
        for name, value, minimum in (
            ("max_definition_bytes", self.max_definition_bytes, 1),
            ("max_audit_rows", self.max_audit_rows, 1),
            ("max_origin_records", self.max_origin_records, 0),
            ("max_origin_bytes", self.max_origin_bytes, 1),
        ):
            if type(value) is not int:
                raise TypeError(f"PROMOTION_READ_ALLOCATION_INTEGER_REQUIRED:{name}")
            if not minimum <= value <= INT64_MAX:
                raise ValueError(f"PROMOTION_READ_ALLOCATION_OUT_OF_RANGE:{name}")


class PromotionServiceOwner:
    """One native handler/fence, attached once to the already-open original writer.

    The supplied current_api getter is the lifetime's synchronous, no-I/O
    observation. NativeCurrentPromotionPublisher rechecks that exact API through
    the original FULL publisher and preserves an already committed receipt.
    """

    def __init__(
        self,
        clock: Clock,
        current_api: Callable[[], AdminApi | None],
        *,
        allocation: PromotionReadAllocation,
        remaining_original_current_ports: PromotionOwnerPorts | None = None,
        revocations: PromotionRevocationFence | None = None,
        revocation_retirement: SharedFenceJoin | None = None,
    ) -> None:
        if revocations is not None and revocations.clock is not clock:
            raise ValueError("PROMOTION_SERVICE_ORIGINAL_CLOCK_REQUIRED")
        if revocation_retirement is not None and (
            revocations is None
            or revocation_retirement.revocations is not revocations
            or revocation_retirement.clock is not clock
        ):
            raise ValueError("PROMOTION_SHARED_RETIREMENT_OWNER_REQUIRED")
        if not callable(current_api):
            raise TypeError("PROMOTION_SERVICE_CURRENT_API_GETTER_REQUIRED")
        self._clock, self._allocation = clock, allocation
        self._remaining = remaining_original_current_ports
        self._mutex = threading.Lock()
        self._runtime: PromotionRuntime | None = None
        self._closing = False
        self._close_task: asyncio.Task[None] | None = None
        self.revocations = PromotionRevocationFence(clock) if revocations is None else revocations
        self._owns_revocations = revocations is None
        self._revocation_retirement = revocation_retirement
        self.native_pairing = NativePromotionPairingFactory()
        self.publisher = NativeCurrentPromotionPublisher(clock, current_api)
        self.handler = NativePromotionApproval(
            self.publisher,
            pairing=None,
            native_pairing=self.native_pairing,
            revocations=self.revocations,
        )

    @property
    def clock(self) -> Clock:
        return self._clock

    @property
    def allocation(self) -> PromotionReadAllocation:
        return self._allocation

    def attach(self, owner: WriterThread) -> PromotionRuntime:
        """Memory-only attachment, also usable in the original retained native job."""
        if not isinstance(owner, WriterThread):
            raise TypeError("PROMOTION_SERVICE_ORIGINAL_WRITER_REQUIRED")
        with self._mutex:
            if self._closing:
                raise RuntimeError("PROMOTION_SERVICE_CLOSING")
            if self._runtime is not None:
                raise RuntimeError("PROMOTION_SERVICE_ALREADY_ATTACHED")
            if owner.clock is not self.clock:
                raise ValueError("PROMOTION_SERVICE_ORIGINAL_CLOCK_REQUIRED")
            if owner.closed:
                raise WriterClosedError("PROMOTION_SERVICE_WRITER_CLOSED")
            # These original constructors only retain objects and validate scalar
            # resources. No writer call, I/O or async operation occurs under lock.
            allocation = self.allocation
            runtime = PromotionRuntime(
                owner,
                max_definition_bytes=allocation.max_definition_bytes,
                max_audit_rows=allocation.max_audit_rows,
                max_origin_records=allocation.max_origin_records,
                max_origin_bytes=allocation.max_origin_bytes,
                remaining_original_current_ports=self._remaining,
            )
            self._runtime = runtime
            return runtime

    @property
    def runtime(self) -> PromotionRuntime | None:
        with self._mutex:
            return self._runtime

    @property
    def approvals(self) -> PromotionApprovalRepository | None:
        runtime = self.runtime
        return None if runtime is None else runtime.approvals

    @property
    def catalogue(self) -> OriginalPromotionCatalogue | None:
        runtime = self.runtime
        return None if runtime is None else runtime.catalogue

    @staticmethod
    def _observed(task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()

    def terminal_retirement_error(self, error: BaseException) -> bool:
        """Match only this completed native close's physically retired error.

        The error and debt remain visible. This observation does not retire any
        later service barrier or turn cleanup completion into effect authority.
        """
        with self._mutex:
            task = self._close_task
            closing = self._closing
        return (
            closing
            and isinstance(error, PromotionDrainHeldError)
            and task is not None
            and task.done()
            and not task.cancelled()
            and task.exception() is error
            and (
                self.revocations.physically_retired
                if self._owns_revocations
                else self._revocation_retirement is not None
                and self._revocation_retirement.physically_retired
            )
        )

    async def _join_shared_retirement(self) -> None:
        owner = self._revocation_retirement
        if owner is None:
            raise PromotionDrainHeldError
        await owner.join_retirement()

    async def close(self) -> None:
        """Retain and join the same fence; observer cancellation cannot release owners."""
        with self._mutex:
            self._closing = True
            if self._close_task is None:
                operation = (
                    self.revocations.close()
                    if self._owns_revocations
                    else self._join_shared_retirement()
                )
                self._close_task = asyncio.create_task(operation)
                self._close_task.add_done_callback(self._observed)
            task = self._close_task
        cancelled = False
        while True:
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                if task.cancelled():
                    raise
                cancelled = True
            else:
                if cancelled:
                    raise asyncio.CancelledError
                return
