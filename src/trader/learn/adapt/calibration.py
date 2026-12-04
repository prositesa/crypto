"""BT19 custody through the original LE6 Core FULL repository.

The repository owns the physical transaction, immutable deadline, source joins
and idempotent receipt. This adapter implements FillCalibrator's sink without
installing a cost model, approving a lowering or computing an LE1 bound.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Protocol

from trader_domain.clock import NS_PER_S
from trader_domain.learn_realism import decode_calibration_batch

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.repos.learn_realism import LearnRealismRepository, StoredRealismStep
    from trader_domain.learn_realism import CalibrationBatch


class CalibrationRestoration(Protocol):
    """The existing adapter owns its in-memory state and admission checks."""

    def restore_completed(
        self, batches: tuple[CalibrationBatch, ...], *, deadline_check: Callable[[], None]
    ) -> None: ...


def _restore_bounds(max_batches: int, max_total_bytes: int) -> None:
    if type(max_batches) is not int or max_batches <= 0:
        raise ValueError("an explicit positive calibration batch window is required")
    if type(max_total_bytes) is not int or max_total_bytes <= 0:
        raise ValueError("an explicit positive calibration restore byte bound is required")


class OriginalCalibrationSink:
    """Retain the actual native receipt/error while settling cancellation.

    ``receipt`` is the last completed acknowledgement; the original repository
    retains the complete history. ``error`` describes the most recent failed
    call, and ``pending`` counts calls still owned by this adapter. No mutex is
    held over the original repository's I/O.
    """

    def __init__(self, repository: LearnRealismRepository) -> None:
        self._repository = repository
        self._receipt: StoredRealismStep | None = None
        self._error: BaseException | None = None
        self._pending = 0

    @property
    def receipt(self) -> StoredRealismStep | None:
        return self._receipt

    @property
    def error(self) -> BaseException | None:
        return self._error

    @property
    def pending(self) -> int:
        return self._pending

    async def restore(
        self,
        target: CalibrationRestoration,
        *,
        max_batches: int,
        page_limit: int,
        max_total_bytes: int,
        deadline_ns: int,
    ) -> int:
        """Hydrate one complete physical step cut or leave the target unchanged.

        Bounds come from the caller's original resources. A stored history that
        exceeds them is an explicit failure, never a truncated complete window.
        The target consumes original DATA; no model is installed or approved.
        """
        _restore_bounds(max_batches, max_total_bytes)

        def remaining() -> float:
            if type(deadline_ns) is not int or deadline_ns < 0:
                raise ValueError("original absolute calibration restore deadline required")
            available = deadline_ns - self._repository.clock.monotonic_ns()
            if available <= 0:
                raise TimeoutError("original calibration restore deadline expired")
            return available / NS_PER_S

        def check() -> None:
            remaining()

        batches: list[CalibrationBatch] = []
        cut: int | None = None
        cursor, used = 0, 0
        async with asyncio.timeout(remaining()):
            while True:
                remaining()
                if used >= max_total_bytes:
                    raise ValueError("original calibration restore byte window exceeded")
                page = await self._repository.steps_page(
                    through_sequence=cut,
                    after_sequence=cursor,
                    limit=page_limit,
                    max_total_bytes=max_total_bytes - used,
                    deadline_ns=deadline_ns,
                )
                remaining()
                cut = page.cut_sequence
                if page.limitation is not None:
                    raise ValueError("original calibration restore byte window exceeded")
                for row in page.rows:
                    remaining()
                    batches.append(
                        decode_calibration_batch(
                            row.batch_json, max_bytes=self._repository.max_step_bytes
                        )
                    )
                    if len(batches) > max_batches:
                        raise ValueError("original calibration batch window exceeded")
                used += page.byte_count
                cursor = page.next_sequence
                if not page.has_more:
                    remaining()
                    target.restore_completed(tuple(batches), deadline_check=check)
                    return cut

    async def exec_step(self, batch: CalibrationBatch, *, deadline_ns: int) -> None:
        # Forward the original number unchanged. The native repository also
        # returns an already completed replay after its original deadline.
        task = asyncio.create_task(
            self._repository.exec_step(batch, deadline_ns=deadline_ns),
            name="calibration-original-exec-step",
        )
        self._pending += 1
        self._error = None
        cancelled: asyncio.CancelledError | None = None
        try:
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError as error:
                    if task.cancelled():
                        break
                    cancelled = error if cancelled is None else cancelled
                except BaseException:  # noqa: BLE001 -- Retrieve the original task's failure below.
                    break
            try:
                receipt = task.result()
            except BaseException as error:
                self._error = error
                if cancelled is not None:
                    raise BaseExceptionGroup(
                        "calibration cancellation and original LE6 failure", [cancelled, error]
                    ) from None
                raise
            # Preserve the original result before propagating caller cancellation.
            self._receipt = receipt
            if cancelled is not None:
                raise cancelled
        finally:
            self._pending -= 1
