"""Owned hot-interest leases and the original OP4 priority/capacity policy.

This is desired membership, not stream attachment, listing eligibility or trading authority.
The original hub remains the only universe/subscription owner. Its attachment must still check
whole StreamCatalog plans, publish continuity and allocate LocalBooks separately. No clock, queue,
expiry, retry or production setting is created here. Single synchronous event-loop owner only.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import Final

from trader_domain.market_quality import MAX_NAME_CHARS

MAX_HOT_SYMBOLS: Final = 100
"""PLAN OP4 hot.max_symbols upper bound; required caller value, original setting default 40."""


class WatchPriority(IntEnum):
    """Original OP4 order, strongest first; no rank score is inferred from a reason."""

    PIN_HELD = 0
    PIN_PLAN = 1
    PIN_USER = 2
    REFERENCE = 3
    HOT_ALARM = 4
    HOT_RANK = 5

    @property
    def pinned(self) -> bool:
        return self <= WatchPriority.PIN_USER


class WatchRefusalReason(StrEnum):
    CAPACITY = "CAPACITY"
    RATE_LIMIT = "RATE_LIMIT"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    BOOK_CAPACITY = "BOOK_CAPACITY"
    PLAN_REFUSED = "PLAN_REFUSED"


@dataclass(frozen=True, slots=True)
class WatchRefused:
    """No lease/eviction was committed; caller can retry from current real facts."""

    symbol: str
    reason: WatchRefusalReason


@dataclass(frozen=True, slots=True)
class HotMember:
    """Current desired membership, never a claim of attached or fresh market data."""

    symbol: str
    priority: WatchPriority
    leases: int


@dataclass(slots=True)
class _Membership:
    symbol: str
    references: dict[WatchPriority, int] = field(
        default_factory=lambda: dict.fromkeys(WatchPriority, 0)
    )
    active: bool = True

    @property
    def priority(self) -> WatchPriority:
        return min(priority for priority, count in self.references.items() if count)


class WatchLease:
    """One caller-owned lifecycle reference, not a copied request or financial grant.

    Each acquisition is a separate reference. Pin/unpin/release on that actual handle is
    idempotent. Retired memberships are retained only by their caller handles, not the control.
    """

    def __init__(
        self,
        control: "WatchControl",
        member: _Membership,
        priority: WatchPriority,
        *,
        owner: str,
        reason: str,
        evicted: tuple[str, ...],
    ) -> None:
        self._control = control
        self._member = member
        self._priority = priority
        self._base_priority = priority
        self._released = False
        self._owner = owner
        self._reason = reason
        self._evicted = evicted

    @property
    def owner(self) -> str:
        return self._owner

    @property
    def reason(self) -> str:
        return self._reason

    @property
    def evicted(self) -> tuple[str, ...]:
        return self._evicted

    @property
    def control(self) -> "WatchControl":
        return self._control

    @property
    def symbol(self) -> str:
        return self._member.symbol

    @property
    def priority(self) -> WatchPriority:
        return self._priority

    @property
    def active(self) -> bool:
        return not self._released and self._member.active

    def pin(self, priority: WatchPriority) -> bool:
        """Strengthen this reference; repeated same pin does nothing, never downgrades a pin."""
        if not isinstance(priority, WatchPriority):
            raise TypeError("pin priority must be WatchPriority")
        if not priority.pinned:
            raise ValueError("pin needs PIN_HELD, PIN_PLAN or PIN_USER")
        with self._control.mutation():
            if not self.active or self._priority == priority:
                return False
            if priority > self._priority:
                raise ValueError("pin cannot demote an existing stronger pin")
            self._member.references[self._priority] -= 1
            self._member.references[priority] += 1
            self._priority = priority
            return True

    def unpin(self) -> bool:
        """Release this caller's pin only; restore its actual ordinary base if it had one."""
        with self._control.mutation():
            if not self.active or not self._priority.pinned:
                return False
            if self._base_priority.pinned:
                self._release()
            else:
                self._member.references[self._priority] -= 1
                self._member.references[self._base_priority] += 1
                self._priority = self._base_priority
            return True

    def unwatch(self) -> bool:
        """Release only this ordinary reference; held/pinned leases require explicit unpin."""
        with self._control.mutation():
            if not self.active:
                return False
            if self._priority.pinned:
                raise ValueError("a pin requires explicit unpin")
            self._release()
            return True

    def _release(self) -> None:
        self._member.references[self._priority] -= 1
        self._released = True
        self._control.release_empty(self._member)


def _name(value: str, label: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{label} must be text")
    if not value or not value.isprintable() or len(value) > MAX_NAME_CHARS:
        raise ValueError(f"{label} must be nonempty bounded printable text")


class WatchControl:
    """Bounded hot-interest policy; source attachment and original churn coordination are external.

    ``max_symbols`` is the actual caller's original hot.max_symbols (1..100), with no default here.
    ``admit_add`` is the caller's synchronous original addition-budget coordinator. It must not
    perform I/O; it is called once only for a proposed unique-symbol addition after capacity has
    been checked. False refuses without eviction. No budget is invented/reset/refunded here.

    State is at most max_symbols memberships times six priority counts. Handles are owned by
    callers; no pending request queue, tombstone or retired-lease registry is retained. Equal
    priority incumbents win; only a strictly lower-priority unpinned symbol can be evicted.
    """

    def __init__(self, *, max_symbols: int, admit_add: Callable[[str], bool]) -> None:
        if type(max_symbols) is not int or not 1 <= max_symbols <= MAX_HOT_SYMBOLS:
            raise ValueError("max_symbols must be an int in the original range 1..100")
        if not callable(admit_add):
            raise TypeError("admit_add must be the caller's synchronous addition coordinator")
        self._max_symbols = max_symbols
        self._admit_add = admit_add
        self._members: dict[str, _Membership] = {}
        self._mutating = False

    @contextmanager
    def mutation(self) -> Iterator[None]:
        """Shared handle/control mutation scope; no lock or await, reject callback reentry."""
        if self._mutating:
            raise RuntimeError("watch mutation is already in progress")
        self._mutating = True
        try:
            yield
        finally:
            self._mutating = False

    @property
    def members(self) -> tuple[HotMember, ...]:
        return tuple(
            sorted(
                (
                    HotMember(member.symbol, member.priority, sum(member.references.values()))
                    for member in self._members.values()
                ),
                key=lambda member: member.priority,
            )
        )

    @property
    def hot_symbols(self) -> tuple[str, ...]:
        return tuple(member.symbol for member in self.members)

    @property
    def diff_book_symbols(self) -> tuple[str, ...]:
        """Desired PIN_HELD/PIN_PLAN candidates; original book.max_symbols owns allocation."""
        return tuple(
            member.symbol for member in self.members if member.priority <= WatchPriority.PIN_PLAN
        )

    def watch(
        self, symbol: str, priority: WatchPriority, reason: str, *, owner: str
    ) -> WatchLease | WatchRefused:
        _name(symbol, "symbol")
        _name(reason, "reason")
        _name(owner, "owner")
        if not isinstance(priority, WatchPriority):
            raise TypeError("priority must be WatchPriority")
        with self.mutation():
            member = self._members.get(symbol)
            evicted: tuple[str, ...] = ()
            if member is None:
                victim = self._victim(priority)
                if len(self._members) >= self._max_symbols and victim is None:
                    return WatchRefused(symbol, WatchRefusalReason.CAPACITY)
                admitted = self._admit_add(symbol)
                if type(admitted) is not bool:
                    raise TypeError("admit_add must return bool")
                if not admitted:
                    return WatchRefused(symbol, WatchRefusalReason.RATE_LIMIT)
                if victim is not None:
                    victim.active = False
                    del self._members[victim.symbol]
                    evicted = (victim.symbol,)
                member = _Membership(symbol)
                self._members[symbol] = member
            member.references[priority] += 1
            return WatchLease(self, member, priority, owner=owner, reason=reason, evicted=evicted)

    def prospective(
        self, symbol: str, priority: WatchPriority
    ) -> tuple[HotMember, ...] | WatchRefused:
        """Project the same capacity/victim policy for the original hub's whole-plan preflight.

        No token, lease, eviction or membership is committed by this read. The event-loop owner
        must not await between its preflight and actual acquisition.
        """
        _name(symbol, "symbol")
        if not isinstance(priority, WatchPriority):
            raise TypeError("priority must be WatchPriority")
        member = self._members.get(symbol)
        victim = None if member is not None else self._victim(priority)
        if member is None and len(self._members) >= self._max_symbols and victim is None:
            return WatchRefused(symbol, WatchRefusalReason.CAPACITY)
        result = [
            item
            for item in self.members
            if item.symbol != symbol and (victim is None or item.symbol != victim.symbol)
        ]
        result.append(
            HotMember(
                symbol,
                priority if member is None else min(member.priority, priority),
                1 if member is None else sum(member.references.values()) + 1,
            )
        )
        return tuple(sorted(result, key=lambda item: item.priority))

    def prospective_pin(self, lease: WatchLease, priority: WatchPriority) -> tuple[HotMember, ...]:
        """Project a real owned handle's pin for the same original book/stream admission."""
        self._owned(lease)
        if not isinstance(priority, WatchPriority):
            raise TypeError("priority must be WatchPriority")
        if not priority.pinned:
            raise ValueError("pin needs PIN_HELD, PIN_PLAN or PIN_USER")
        if not lease.active:
            return self.members
        if priority > lease.priority:
            raise ValueError("pin cannot demote an existing stronger pin")
        return tuple(
            HotMember(item.symbol, min(item.priority, priority), item.leases)
            if item.symbol == lease.symbol
            else item
            for item in self.members
        )

    def _victim(self, priority: WatchPriority) -> _Membership | None:
        if len(self._members) < self._max_symbols:
            return None
        candidates = [
            member
            for member in self._members.values()
            if not member.priority.pinned and member.priority > priority
        ]
        return max(candidates, key=lambda member: member.priority, default=None)

    def pin(self, lease: WatchLease, priority: WatchPriority) -> bool:
        self._owned(lease)
        return lease.pin(priority)

    def unpin(self, lease: WatchLease) -> bool:
        self._owned(lease)
        return lease.unpin()

    def unwatch(self, lease: WatchLease) -> bool:
        self._owned(lease)
        return lease.unwatch()

    def _owned(self, lease: WatchLease) -> None:
        if not isinstance(lease, WatchLease):
            raise TypeError("lease must be WatchLease")
        if lease.control is not self:
            raise ValueError("lease belongs to another watch control")

    def release_empty(self, member: _Membership) -> None:
        """Complete this actual resource's last release, never a later same-symbol membership."""
        if self._members.get(member.symbol) is member and not any(member.references.values()):
            member.active = False
            del self._members[member.symbol]
