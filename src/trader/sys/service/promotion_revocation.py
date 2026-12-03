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
        self,
        owner: PromotionRevocationFence,
        device: str,
        task: asyncio.Task[object],
        custody_revision: int | None,
    ) -> None:
        self.owner, self.device, self.task = owner, device, task
        self.custody_revision = custody_revision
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

    def admit(self, device: str, *, custody_revision: int | None = None) -> None:
        if self.lease is not None:
            raise PromotionDrainHeldError
        self.lease = self.owner.admit(device, custody_revision=custody_revision)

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
        self._cutoffs: dict[str, int] = {}
        self._effects: dict[str, set[PromotionEffectLease]] = {}
        self._drains: dict[str, asyncio.Task[None]] = {}
        self._rotation_drains: dict[tuple[str, int], asyncio.Task[None]] = {}
        self._closed = False

    def admit(self, device: str, *, custody_revision: int | None = None) -> PromotionEffectLease:
        task = asyncio.current_task()
        if task is None:
            raise PromotionDrainHeldError
        if custody_revision is not None and (
            type(custody_revision) is not int or custody_revision < 1
        ):
            raise PromotionDrainHeldError
        lease = PromotionEffectLease(self, device, task, custody_revision)
        with self._mutex:
            if self._closed or device in self._blocked or self._old(lease):
                raise PromotionRevokedError
            self._effects.setdefault(device, set()).add(lease)
        return lease

    def require_current(self, lease: PromotionEffectLease) -> None:
        with self._mutex:
            if (
                self._closed
                or not lease.active
                or lease.device in self._blocked
                or self._old(lease)
            ):
                raise PromotionRevokedError

    def _old(self, lease: PromotionEffectLease) -> bool:
        cutoff = self._cutoffs.get(lease.device)
        return cutoff is not None and (
            lease.custody_revision is None or lease.custody_revision <= cutoff
        )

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
        await self._wait(pending, deadline_ns=deadline_ns)

    async def drain_before(self, device: str, cutoff_revision: int, *, deadline_ns: int) -> None:
        """Block old confirmations before drain; a later actual revision stays admissible."""
        if type(cutoff_revision) is not int or cutoff_revision < 1:
            raise PromotionDrainHeldError
        with self._mutex:
            self._cutoffs[device] = max(cutoff_revision, self._cutoffs.get(device, 0))
            tasks = tuple(
                {lease.task for lease in self._effects.get(device, ()) if self._old(lease)}
            )
        key = (device, cutoff_revision)
        pending = self._rotation_drains.get(key)
        if pending is None:
            pending = asyncio.create_task(self._quiesce(tasks))
            pending.add_done_callback(lambda task: self._rotation_done(key, task))
            self._rotation_drains[key] = pending
        await self._wait(pending, deadline_ns=deadline_ns)
        self._rotation_done(key, pending)

    def _rotation_done(self, key: tuple[str, int], task: asyncio.Task[None]) -> None:
        self._observe(task)
        if (
            task.done()
            and not task.cancelled()
            and task.exception() is None
            and self._rotation_drains.get(key) is task
        ):
            # The high-water cutoff, rather than a completed Task history,
            # preserves replay refusal. Unknown/cancelled/failed debt stays owned.
            self._rotation_drains.pop(key)

    async def _wait(self, pending: asyncio.Task[None], *, deadline_ns: int) -> None:
        started = self.clock.monotonic_ns()
        expires = min(deadline_ns, started + EFFECT_BUDGET_NS)
        remaining = expires - started
        if remaining <= 0:
            raise PromotionDrainHeldError
        try:
            async with asyncio.timeout(remaining / 1_000_000_000):
                await asyncio.shield(pending)
        except TimeoutError:
            raise PromotionDrainHeldError from None
        if self.clock.monotonic_ns() >= expires:
            raise PromotionDrainHeldError

    @property
    def debt(self) -> bool:
        return any(
            not task.done() or task.cancelled() or task.exception() is not None
            for task in (*self._drains.values(), *self._rotation_drains.values())
        )

    @property
    def physically_retired(self) -> bool:
        """Observe terminal native cleanup, independently of retained error debt.

        The original collectors raise PromotionDrainHeldError only after their
        gather has joined every captured task. Original effect leases must also
        be released: a finished collector alone cannot retire an admitted FULL.
        """
        with self._mutex:
            if not self._closed or any(
                lease.active for leases in self._effects.values() for lease in leases
            ):
                return False
            return all(
                task.done()
                and not task.cancelled()
                and (
                    task.exception() is None
                    or isinstance(task.exception(), PromotionDrainHeldError)
                )
                for task in (*self._drains.values(), *self._rotation_drains.values())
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
        pending = (*self._drains.values(), *self._rotation_drains.values())
        if pending:
            outcomes = await asyncio.gather(
                *(asyncio.shield(task) for task in pending), return_exceptions=True
            )
            for outcome in outcomes:
                if isinstance(outcome, BaseException):
                    raise outcome
