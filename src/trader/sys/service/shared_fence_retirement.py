"""The full Root's one retained shared-fence retirement; borrowers only join.

The constructor receives the actual Root's no-I/O withdrawal check. A missing
retirement is visible HOLD, never an invitation to close the shared fence or
wait for Root from a per-feature integrity retirement (which would form a cycle).
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Protocol

from trader.sys.service.promotion_revocation import PromotionDrainHeldError

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.sys.service.promotion_revocation import PromotionRevocationFence
    from trader_domain.clock import Clock


class SharedFenceJoin(Protocol):
    @property
    def clock(self) -> Clock: ...
    @property
    def revocations(self) -> PromotionRevocationFence: ...
    @property
    def physically_retired(self) -> bool: ...
    async def join_retirement(self) -> None: ...


class RootSharedFenceRetirement:
    def __init__(
        self, revocations: PromotionRevocationFence, require_withdrawn: Callable[[], None]
    ) -> None:
        self.revocations, self.clock = revocations, revocations.clock
        self._require_withdrawn = require_withdrawn
        self._task: asyncio.Task[None] | None = None

    @staticmethod
    def _observe(task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()

    def begin_full_root_retirement(self) -> None:
        self._require_withdrawn()
        if self._task is None:
            self._task = asyncio.create_task(self.revocations.close())
            self._task.add_done_callback(self._observe)

    async def join_retirement(self) -> None:
        task = self._task
        if task is None:
            raise PromotionDrainHeldError
        await asyncio.shield(task)

    @property
    def physically_retired(self) -> bool:
        task = self._task
        if task is None or not task.done() or task.cancelled():
            return False
        self._require_withdrawn()
        return self.revocations.physically_retired

    def terminal_retirement_error(self, error: BaseException) -> bool:
        task = self._task
        return (
            task is not None
            and task.done()
            and not task.cancelled()
            and task.exception() is error
            and self.physically_retired
        )
