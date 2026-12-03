"""BT19 custody through the original LE6 Core FULL repository.

The repository owns the physical transaction, immutable deadline, source joins
and idempotent receipt. This adapter implements FillCalibrator's sink without
installing a cost model, approving a lowering or computing an LE1 bound.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from trader.store.repos.learn_realism import LearnRealismRepository, StoredRealismStep
    from trader_domain.learn_realism import CalibrationBatch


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
