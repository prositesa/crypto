"""The portal's lease book behind market.watch and market.unwatch (P17 PLAN FN1); pure L0.

Owner document: .cache/p17-design/PLAN.md FN1 "market.watch" (WatchControl.watch(symbol, PIN_USER,
"portal") with a 60 s lease renewed by an open stream; at most 2 portal symbols; held and planned
symbols are never evicted; market.unwatch releases), its tests (lease expiry releases the pin; the
third symbol is refused; held symbols stay) and mutation (the lease never expires), section 4.4
(market.watch and market.unwatch: a lease of at most 2 symbols for 60 s) and the keys
runtime.dash.view_watch.max_symbols (2) and runtime.dash.view_watch.lease_s (60). This module has
no I/O, no host-clock read, no configuration read and no authority: every time is an integer
millisecond INPUT, and ``DEFAULT_POLICY`` holds the plan values because the two keys are not
registered yet (the precedent of ``portal_stream.StreamPolicy``).

The book records ONLY the symbols the portal itself leased. The later FN1 adapter is its only
caller and turns each decision into WatchControl calls (P10 OP4, not on main yet: a grant becomes
``watch(symbol, PIN_USER, "portal")``, a release removes that portal pin); this kernel names no
adapter and imports none. Held (PIN_HELD) and planned (PIN_PLAN) symbols belong to OTHER
WatchControl owners. They never enter this book, so no decision can ever list them in
``released``: a release names a symbol this book granted and still holds, nothing else (the
plan's "held symbols stay"). When the portal leased a symbol that another owner also pins, the
release drops the portal's own pin only; WatchControl keeps the symbol for its other owners.

Rules:

* a lease is live while ``now_ms < expires_ms`` and lapses AT ``expires_ms``: a lease granted at
  ``t`` lasts exactly ``lease_ms``, its last live instant is ``t + lease_ms - 1``;
* every timed operation (``watch``, ``renew``, ``expire``) first releases the leases lapsed at
  ``now_ms``, so a returned book holds live leases only, each expiring within ``lease_ms`` of the
  book's ``as_of_ms``; the adapter applies ``released`` before a grant of the same decision;
* ``watch`` answers GRANTED for a symbol without a live lease, RENEWED for a symbol with one (its
  expiry moves to ``now_ms + lease_ms``) and REFUSED_FULL when ``max_symbols`` portal leases are
  live: a further symbol is refused and NEVER evicts a live portal lease;
* ``renew`` extends the live leases of the symbols that have an open stream; it never grants;
* ``unwatch`` releases the symbol when this book leases it, and otherwise answers NOT_LEASED with
  nothing released: it never touches a pin the portal did not lease;
* time never runs backwards: a ``now_ms`` before the book's ``as_of_ms`` is refused (ValueError).

Symbols are reference symbols, the grammar of the ``symbol`` field of ``MarketWatchRequest`` and
``MarketUnwatchRequest`` (trader_domain.admin_wire).
"""

from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Self

from pydantic import TypeAdapter, ValidationError

from trader_domain.risk_intent import ReferenceSymbol

MAX_MS: Final = 2**63 - 1
MAX_POLICY_SYMBOLS: Final = 100
"""The upper bound of book.max_symbols (trader.config.keys, MI 3.3): the portal never leases more
symbols than a WatchControl book set can hold."""

_SYMBOL: Final = TypeAdapter(ReferenceSymbol)


def _natural(value: object, what: str, *, minimum: int = 0, maximum: int = MAX_MS) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{what} must be a native integer in [{minimum}, {maximum}]")
    return value


def portal_symbol(value: object) -> str:
    """``value`` when it is a reference symbol: the grammar of the ``symbol`` field of
    ``MarketWatchRequest`` and ``MarketUnwatchRequest``."""
    if type(value) is not str:
        raise ValueError("a portal symbol is a native string")
    try:
        symbol = _SYMBOL.validate_python(value, strict=True)
    except ValidationError:
        raise ValueError("not a reference symbol") from None
    return symbol


@dataclass(frozen=True, slots=True)
class LeasePolicy:
    """The portal lease bounds, validated: at most ``max_symbols`` live leases of ``lease_ms``."""

    max_symbols: int = 2
    lease_ms: int = 60_000

    def __post_init__(self) -> None:
        _natural(self.max_symbols, "max_symbols", minimum=1, maximum=MAX_POLICY_SYMBOLS)
        _natural(self.lease_ms, "lease_ms", minimum=1)


DEFAULT_POLICY: Final = LeasePolicy()
"""The plan values of FN1 and of the keys runtime.dash.view_watch.max_symbols (2) and
runtime.dash.view_watch.lease_s (60, here in ms); a registered key replaces its default here."""


@dataclass(frozen=True, slots=True)
class Lease:
    """One portal lease: ``symbol`` stays pinned for the portal until ``expires_ms`` (exclusive)."""

    symbol: str
    expires_ms: int

    def __post_init__(self) -> None:
        portal_symbol(self.symbol)
        _natural(self.expires_ms, "expires_ms", minimum=1)


@dataclass(frozen=True, slots=True)
class LeaseBook:
    """The live portal leases at ``as_of_ms``, one per symbol in symbol order; validated."""

    policy: LeasePolicy
    as_of_ms: int
    leases: tuple[Lease, ...]

    def __post_init__(self) -> None:
        if type(self.policy) is not LeasePolicy:
            raise ValueError("policy must be a LeasePolicy")
        as_of = _natural(self.as_of_ms, "as_of_ms", maximum=MAX_MS - self.policy.lease_ms)
        if type(self.leases) is not tuple or any(type(lease) is not Lease for lease in self.leases):
            raise ValueError("leases must be a tuple of Lease")
        symbols = [lease.symbol for lease in self.leases]
        if symbols != sorted(set(symbols)):
            raise ValueError("leases name distinct symbols in symbol order")
        if len(self.leases) > self.policy.max_symbols:
            raise ValueError("more portal leases than max_symbols")
        for lease in self.leases:
            if not as_of < lease.expires_ms <= as_of + self.policy.lease_ms:
                raise ValueError("a lease outside the live window of the book")

    @classmethod
    def empty(cls, policy: LeasePolicy = DEFAULT_POLICY, as_of_ms: int = 0) -> Self:
        """A book without leases at ``as_of_ms``."""
        return cls(policy, as_of_ms, ())

    @property
    def symbols(self) -> tuple[str, ...]:
        """The leased symbols in symbol order."""
        return tuple(lease.symbol for lease in self.leases)


class WatchOutcome(StrEnum):
    GRANTED = "GRANTED"
    RENEWED = "RENEWED"
    REFUSED_FULL = "REFUSED_FULL"


class UnwatchOutcome(StrEnum):
    RELEASED = "RELEASED"
    NOT_LEASED = "NOT_LEASED"


@dataclass(frozen=True, slots=True)
class WatchDecision:
    """The answer to market.watch. ``released`` names the portal leases lapsed at ``now_ms``."""

    outcome: WatchOutcome
    symbol: str
    book: LeaseBook
    released: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class UnwatchDecision:
    """The answer to market.unwatch: ``released`` is the symbol (RELEASED) or empty."""

    outcome: UnwatchOutcome
    symbol: str
    book: LeaseBook
    released: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class LeaseUpdate:
    """The book after ``expire`` or ``renew``, the lapsed symbols it released and the symbols an
    open stream renewed (always empty for ``expire``)."""

    book: LeaseBook
    released: tuple[str, ...]
    renewed: tuple[str, ...]


def _book(value: object) -> LeaseBook:
    if type(value) is not LeaseBook:
        raise ValueError("book must be a LeaseBook")
    return value


def _live(lease: Lease, now_ms: int) -> bool:
    return now_ms < lease.expires_ms


def _advance(book: object, now_ms: object) -> tuple[LeaseBook, tuple[str, ...]]:
    """The book at ``now_ms`` without the leases lapsed then, and those lapsed symbols."""
    checked = _book(book)
    now = _natural(now_ms, "now_ms", maximum=MAX_MS - checked.policy.lease_ms)
    if now < checked.as_of_ms:
        raise ValueError("now_ms precedes the book's as_of_ms: the clock ran backwards")
    live = tuple(lease for lease in checked.leases if _live(lease, now))
    released = tuple(lease.symbol for lease in checked.leases if lease not in live)
    return LeaseBook(checked.policy, now, live), released


def _extended(book: LeaseBook, names: frozenset[str]) -> LeaseBook:
    """``book`` with every symbol of ``names`` leased until ``as_of_ms + lease_ms``."""
    expiry = book.as_of_ms + book.policy.lease_ms
    held = {lease.symbol: lease.expires_ms for lease in book.leases}
    held.update(dict.fromkeys(names, expiry))
    leases = tuple(Lease(symbol, held[symbol]) for symbol in sorted(held))
    return LeaseBook(book.policy, book.as_of_ms, leases)


def _stream_symbols(value: object) -> frozenset[str]:
    """The symbols of the open streams: a tuple, list, set or frozenset (never a bare string)."""
    match value:
        case tuple() | list() | set() | frozenset():
            return frozenset(portal_symbol(symbol) for symbol in value)
        case _:
            raise ValueError("symbols_of_open_streams is a collection of reference symbols")


def watch(book: LeaseBook, symbol: str, now_ms: int) -> WatchDecision:
    """market.watch at ``now_ms``: GRANTED, RENEWED or REFUSED_FULL (no live lease is evicted)."""
    name = portal_symbol(symbol)
    current, released = _advance(book, now_ms)
    leased = name in current.symbols
    if not leased and len(current.leases) >= current.policy.max_symbols:
        return WatchDecision(WatchOutcome.REFUSED_FULL, name, current, released)
    outcome = WatchOutcome.RENEWED if leased else WatchOutcome.GRANTED
    return WatchDecision(outcome, name, _extended(current, frozenset({name})), released)


def renew(book: LeaseBook, symbols_of_open_streams: Collection[str], now_ms: int) -> LeaseUpdate:
    """An open stream renews the live lease of its symbol at ``now_ms``; it never grants one."""
    streams = _stream_symbols(symbols_of_open_streams)
    current, released = _advance(book, now_ms)
    leased = streams & frozenset(current.symbols)
    return LeaseUpdate(_extended(current, leased), released, tuple(sorted(leased)))


def expire(book: LeaseBook, now_ms: int) -> LeaseUpdate:
    """Release the portal leases lapsed at ``now_ms`` (``expires_ms <= now_ms``)."""
    current, released = _advance(book, now_ms)
    return LeaseUpdate(current, released, ())


def unwatch(book: LeaseBook, symbol: str) -> UnwatchDecision:
    """market.unwatch: release ``symbol`` only when the portal leases it; otherwise a no-op."""
    checked = _book(book)
    name = portal_symbol(symbol)
    if name not in checked.symbols:
        return UnwatchDecision(UnwatchOutcome.NOT_LEASED, name, checked, ())
    kept = tuple(lease for lease in checked.leases if lease.symbol != name)
    updated = LeaseBook(checked.policy, checked.as_of_ms, kept)
    return UnwatchDecision(UnwatchOutcome.RELEASED, name, updated, (name,))
