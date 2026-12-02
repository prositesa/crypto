"""Actual per-device Core task quiescence, never an original pairing source.

The fence is marked before cancellation. Each registered task owns the original
publisher await; that publisher drains its admitted Writer FULL on cancellation.
A timeout/cancellation leaves its collector retained, blocked and visible as debt.
No lock is held while cancellation, a writer or a transport is awaited.
"""

from __future__ import annotations

import asyncio
import threading
from typing import TYPE_CHECKING

from trader.admin.api.api import EFFECT_BUDGET_NS

if TYPE_CHECKING:
    from trader_domain.clock import Clock


class PromotionRevokedError(ValueError):
    def __init__(self) -> None:
        super().__init__("PROMOTION_DEVICE_REVOKED")


class PromotionDrainHeldError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("PROMOTION_REVOCATION_DRAIN_HELD")


class PromotionEffectLease:
    def __init__(
        self, owner: PromotionRevocationFence, device: str, task: asyncio.Task[object]
    ) -> None:
        self.owner, self.device, self.task = owner, device, task
        self.active = True

    def require_current(self) -> None:
        self.owner.require_current(self)

    def close(self) -> None:
        self.owner.release(self)


class PromotionEffectScope:
    """One confirmation's optional reducing lease; it grants no admission itself."""

    def __init__(self, owner: PromotionRevocationFence) -> None:
        self.owner = owner
        self.lease: PromotionEffectLease | None = None

    def admit(self, device: str) -> None:
        if self.lease is not None:
            raise PromotionDrainHeldError
        self.lease = self.owner.admit(device)

    def require_current(self) -> None:
        if self.lease is not None:
            self.lease.require_current()

    def close(self) -> None:
        if self.lease is not None:
            self.lease.close()


class PromotionRevocationFence:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self._mutex = threading.Lock()
        self._blocked: set[str] = set()
        self._effects: dict[str, set[PromotionEffectLease]] = {}
        self._drains: dict[str, asyncio.Task[None]] = {}
        self._closed = False

    def admit(self, device: str) -> PromotionEffectLease:
        task = asyncio.current_task()
        if task is None:
            raise PromotionDrainHeldError
        lease = PromotionEffectLease(self, device, task)
        with self._mutex:
            if self._closed or device in self._blocked:
                raise PromotionRevokedError
            self._effects.setdefault(device, set()).add(lease)
        return lease

    def require_current(self, lease: PromotionEffectLease) -> None:
        with self._mutex:
            if self._closed or not lease.active or lease.device in self._blocked:
                raise PromotionRevokedError

    def release(self, lease: PromotionEffectLease) -> None:
        with self._mutex:
            lease.active = False
            values = self._effects.get(lease.device)
            if values is not None:
                values.discard(lease)
                if not values:
                    self._effects.pop(lease.device, None)

    @staticmethod
    def _observe(task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()

    @staticmethod
    async def _quiesce(tasks: tuple[asyncio.Task[object], ...]) -> None:
        for task in tasks:
            task.cancel()
        outcomes = await asyncio.gather(*tasks, return_exceptions=True)
        for result in outcomes:
            if isinstance(result, BaseException) and not isinstance(
                result, (asyncio.CancelledError, PromotionRevokedError)
            ):
                raise PromotionDrainHeldError from result

    async def drain(self, device: str, *, deadline_ns: int) -> None:
        with self._mutex:
            self._blocked.add(device)
            tasks = tuple({lease.task for lease in self._effects.get(device, ())})
        pending = self._drains.get(device)
        if pending is None:
            pending = asyncio.create_task(self._quiesce(tasks))
            pending.add_done_callback(self._observe)
            self._drains[device] = pending
        remaining = min(deadline_ns - self.clock.monotonic_ns(), EFFECT_BUDGET_NS)
        if remaining <= 0:
            raise PromotionDrainHeldError
        try:
            async with asyncio.timeout(remaining / 1_000_000_000):
                await asyncio.shield(pending)
        except TimeoutError:
            raise PromotionDrainHeldError from None

    @property
    def debt(self) -> bool:
        return any(
            not task.done() or task.cancelled() or task.exception() is not None
            for task in self._drains.values()
        )

    async def close(self) -> None:
        with self._mutex:
            self._closed = True
            devices = tuple(self._effects)
        for device in devices:
            with self._mutex:
                tasks = tuple({lease.task for lease in self._effects.get(device, ())})
                self._blocked.add(device)
            if device not in self._drains:
                task = asyncio.create_task(self._quiesce(tasks))
                task.add_done_callback(self._observe)
                self._drains[device] = task
        if self._drains:
            await asyncio.gather(*(asyncio.shield(task) for task in self._drains.values()))
