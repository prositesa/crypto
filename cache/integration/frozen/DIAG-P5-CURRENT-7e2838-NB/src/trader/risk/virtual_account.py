"""One owned flat virtual genesis on the existing nondurable financial root.

This is initial configuration, not settlement, a guard producer, the complete
source collector or ENTRY authority. capture() retains the original creation
time; account() is the EPHEMERAL account read (P4 PLAN:1141, DECISION D3): the
genesis scalar plus the optional static book, stamped with the owned
exchange-corrected clock at the read, or unavailable when that clock is unusable.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING

from trader.risk.clock_source import _copy_clock_snapshot
from trader.risk.paper_config import _unregistered_config
from trader_domain.clock import (
    ClockBracketRead,
    ClockOffsetSnapshot,
    OffsetBracketObservation,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import RiskStoreError
from trader_domain.venues import VenueId
from trader_domain.virtual_account import (
    VirtualAccountConfig,
    VirtualGenesis,
    VirtualSeedOrigin,
    VirtualStaticPosition,
    build_flat_virtual_genesis,
    copy_virtual_account_config,
    copy_virtual_genesis,
    virtual_account_state,
)

if TYPE_CHECKING:
    from trader.risk.memory_store import AdmissionStamp, MemoryRiskRepository, _Book, _Root
    from trader.risk.paper_config import _ConfigState
    from trader.risk.paper_guard import _GuardState
    from trader_domain.clock import Clock
    from trader_domain.risk_inputs import AccountState


class VirtualGenesisConflict(RiskStoreError):  # noqa: N818 - adopted public API
    """The configured book is not this owner's pristine pending genesis."""


class VirtualGenesisUnavailable(RiskStoreError):  # noqa: N818 - adopted public API
    """An original corrected observation or complete genesis cannot be obtained."""


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtualGenesisReceipt:
    """Detached historical configuration and its actual original clock reading."""

    book: RiskBook
    seed_origin: VirtualSeedOrigin
    before: AdmissionStamp
    after: AdmissionStamp
    genesis: VirtualGenesis
    clock_snapshot: ClockOffsetSnapshot
    clock_read: ClockBracketRead
    clock_projection: OffsetBracketObservation


@dataclass(frozen=True, slots=True)
class VirtualGenesisCommitted:
    receipt: VirtualGenesisReceipt
    duplicate: bool


@dataclass(frozen=True, slots=True)
class VirtualGenesisStale:
    current: AdmissionStamp


@dataclass(frozen=True, slots=True)
class _PendingVirtual:
    config: VirtualAccountConfig


@dataclass(frozen=True, slots=True)
class _OwnedVirtual:
    receipt: VirtualGenesisReceipt
    config: _ConfigState
    guard: _GuardState


def _copy_read(original: ClockBracketRead) -> ClockBracketRead:
    if type(original) is not ClockBracketRead:
        raise TypeError("an exact original ClockBracketRead is required")
    try:
        first, utc, last = (
            original.monotonic_before_ns,
            original.host_utc_ns,
            original.monotonic_after_ns,
        )
    except AttributeError as exc:
        raise ValueError("original creation clock fields are incomplete") from exc
    if any(type(value) is not int for value in (first, utc, last)):
        raise TypeError("creation clock readings require native integers")
    if last < first:
        raise VirtualGenesisUnavailable("creation clock bracket is reversed")
    return ClockBracketRead(monotonic_before_ns=first, host_utc_ns=utc, monotonic_after_ns=last)


def _project(snapshot: ClockOffsetSnapshot, reading: ClockBracketRead) -> OffsetBracketObservation:
    observed = snapshot.project_bracket(
        host_utc_ns=reading.host_utc_ns,
        monotonic_before_ns=reading.monotonic_before_ns,
        monotonic_after_ns=reading.monotonic_after_ns,
    )
    if (
        observed.selected_sample_index is None
        or not observed.selection_stable
        or not observed.state_reasons_stable
        or not observed.before.estimate.usable_for_signing
        or not observed.after.estimate.usable_for_signing
    ):
        raise VirtualGenesisUnavailable("no stable original corrected observation")
    return observed


def _corrected_point(
    base: _Root, original: ClockBracketRead
) -> tuple[ClockOffsetSnapshot, ClockBracketRead, OffsetBracketObservation, int]:
    """Project one bracket read through the root's own Binance offsets.

    Raises VirtualGenesisUnavailable without any host-time fallback.
    """
    if base.clock.source is not VenueId.BINANCE:
        raise VirtualGenesisUnavailable("virtual time needs its actual Binance clock")
    snapshot = _copy_clock_snapshot(base.clock.snapshot)
    reading = _copy_read(original)
    observed = _project(snapshot, reading)
    selected = observed.selected_sample_index
    if selected is None:
        raise VirtualGenesisUnavailable("no selected original offset")
    return snapshot, reading, observed, reading.host_utc_ns + snapshot.samples[selected].offset_ns


def _owned_reading(
    base: _Root, clock: Clock
) -> tuple[ClockOffsetSnapshot, ClockBracketRead, OffsetBracketObservation, int]:
    """One owned exchange-corrected point: one bracket read of the repository clock."""
    if base.clock.source is not VenueId.BINANCE:
        raise VirtualGenesisUnavailable("virtual time needs its actual Binance clock")
    native_read = getattr(clock, "read_bracket", None)
    return _corrected_point(
        base,
        native_read()
        if callable(native_read)
        else ClockBracketRead(
            monotonic_before_ns=clock.monotonic_ns(),
            host_utc_ns=clock.now_utc_ns(),
            monotonic_after_ns=clock.monotonic_ns(),
        ),
    )


def _copy_receipt(original: VirtualGenesisReceipt) -> VirtualGenesisReceipt:
    """Copy all outward graphs off-lock without re-reading or refreshing time."""
    from trader.risk.memory_store import (  # noqa: PLC0415 - circular owner types
        AdmissionStamp,
        _same_shape,
    )

    genesis = copy_virtual_genesis(original.genesis)
    config = copy_virtual_account_config(
        VirtualAccountConfig(
            book=original.book,
            starting_equity_usd=genesis.starting_equity_usd,
            origin=original.seed_origin,
        )
    )
    snapshot = _copy_clock_snapshot(original.clock_snapshot)
    reading = _copy_read(original.clock_read)
    projection = _project(snapshot, reading)
    try:
        matches = _same_shape(original.clock_projection, projection)
    except AttributeError as exc:
        raise ValueError("retained creation clock projection fields are incomplete") from exc
    if not matches:
        raise ValueError("retained creation clock projection does not match its originals")
    return VirtualGenesisReceipt(
        book=original.book,
        seed_origin=config.origin,
        before=AdmissionStamp(
            original.before.book, original.before.revision, original.before.audit_head
        ),
        after=AdmissionStamp(
            original.after.book, original.after.revision, original.after.audit_head
        ),
        genesis=genesis,
        clock_snapshot=snapshot,
        clock_read=reading,
        clock_projection=projection,
    )


class VirtualAccount:
    """The repository's fixed account reader and one-time genesis owner."""

    def __init__(self, repository: MemoryRiskRepository, book: RiskBook) -> None:
        from trader.risk.memory_store import MemoryRiskRepository  # noqa: PLC0415
        from trader.risk.paper_guard import _unregistered_guard  # noqa: PLC0415 - circular owner types

        if type(repository) is not MemoryRiskRepository or hasattr(repository, "_virtual_accounts"):
            raise TypeError("the repository constructs its fixed virtual account owners")
        if type(book) is not RiskBook or book is RiskBook.LIVE:
            raise TypeError("an exact configured non-live book is required")
        base = repository._capture_root()  # noqa: SLF001 - same-root owner
        current = base.books.get(book)
        if current is None or type(current.virtual) is not _PendingVirtual:
            raise VirtualGenesisConflict("book has no actual pending virtual configuration")
        self._repository = repository
        self._book = book
        self._pending = current.virtual
        self._initial_guard = _unregistered_guard()
        self._config = copy_virtual_account_config(current.virtual.config)
        self._clock = repository._clock_controller._clock  # noqa: SLF001 - fixed native owner

    def capture(self) -> VirtualGenesisReceipt | None:
        """Copy the historical owned genesis after a same-lock root capture."""
        base = self._repository._capture_root()  # noqa: SLF001 - same-root owner
        current = base.books[self._book]
        return (
            _copy_receipt(current.virtual.receipt)
            if type(current.virtual) is _OwnedVirtual
            else None
        )

    def static_positions(self) -> tuple[VirtualStaticPosition, ...]:
        """A detached copy of this owner's fixed static book (empty when none)."""
        return copy_virtual_account_config(self._config).static_positions

    def account(self, book: RiskBook, venue: VenueId) -> AccountState | None:
        """This actual book's Binance account now, or unavailable (None).

        The ephemeral account is its own truth, so the read is current and
        reconciled at the owned clock's exchange-corrected time (DECISION D3).
        A pending genesis or an unusable clock gives None, never a past or host time.
        """
        if type(book) is not RiskBook or type(venue) is not VenueId:
            raise TypeError("account identities require native book and venue values")
        if book is not self._book or venue is not VenueId.BINANCE:
            return None
        base = self._repository._capture_root()  # noqa: SLF001 - same-root owner
        virtual = base.books[self._book].virtual
        if type(virtual) is not _OwnedVirtual:
            return None
        genesis = virtual.receipt.genesis
        try:
            now = _owned_reading(base, self._clock)[3]
        except VirtualGenesisUnavailable:
            return None
        if now < genesis.as_of_utc_ns:
            return None
        return virtual_account_state(genesis, self._config.static_positions, now)

    def _pristine(self, base: _Root, current: _Book) -> None:
        """Inspect the full immutable graph/index outside the publication lock."""
        if (
            current.virtual is not self._pending
            or current.revision != 0
            or current.states
            or current.ledger.book is not self._book
            or current.ledger.revision != 0
            or current.ledger.items
            or current.cash_holds
            or any(receipt.request.intent.book is self._book for receipt in base.receipts.values())
        ):
            raise VirtualGenesisConflict("virtual genesis requires its pristine pending book")
        if copy_virtual_account_config(self._pending.config) != self._config:
            raise VirtualGenesisConflict("original virtual configuration changed")

    def _prepare(self, base: _Root, current: _Book) -> tuple[_Root, VirtualGenesisReceipt]:
        from trader.risk.memory_store import _Book, _Root  # noqa: PLC0415 - same-root shells

        initial_guard = self._initial_guard
        snapshot, reading, observed, now_ns = _owned_reading(base, self._clock)
        genesis = build_flat_virtual_genesis(
            book=self._book,
            starting_equity_usd=self._config.starting_equity_usd,
            as_of_utc_ns=now_ns,
        )
        before = self._repository._current(base, self._book)  # noqa: SLF001 - same-root owner
        after = replace(before, revision=before.revision + 1)
        receipt = VirtualGenesisReceipt(
            book=self._book,
            seed_origin=copy_virtual_account_config(self._config).origin,
            before=before,
            after=after,
            genesis=copy_virtual_genesis(genesis),
            clock_snapshot=snapshot,
            clock_read=reading,
            clock_projection=observed,
        )
        owned = _OwnedVirtual(receipt, _unregistered_config(), initial_guard)
        book = _Book(after.revision, genesis.states, current.ledger, current.cash_holds, owned)
        books = dict(base.books)
        books[self._book] = book
        candidate = _Root(
            base.head,
            MappingProxyType(books),
            base.receipts,
            base.contexts,
            base.records,
            base.clock,
            base.market,
        )
        return candidate, _copy_receipt(receipt)

    def initialize(self) -> VirtualGenesisCommitted | VirtualGenesisStale:
        """Publish once, or recover the original configuration without a time read."""
        repository = self._repository
        base = repository._capture_root()  # noqa: SLF001 - same-root owner
        current = base.books[self._book]
        if type(current.virtual) is _OwnedVirtual:
            receipt = current.virtual.receipt
            # The receipt retains no static book; this owner's fixed copy is its only original.
            original = copy_virtual_account_config(
                VirtualAccountConfig(
                    book=receipt.book,
                    starting_equity_usd=receipt.genesis.starting_equity_usd,
                    origin=receipt.seed_origin,
                    static_positions=self._config.static_positions,
                )
            )
            if original != self._config:
                raise VirtualGenesisConflict("book already has another original genesis")
            return VirtualGenesisCommitted(_copy_receipt(receipt), duplicate=True)
        self._pristine(base, current)
        candidate, returned = self._prepare(base, current)
        committed_result = VirtualGenesisCommitted(returned, duplicate=False)
        with repository._publication:  # noqa: SLF001 - same-root owner
            latest = repository._root  # noqa: SLF001 - same-root owner
            winner = latest.books[self._book]
            if (
                latest is base
                and winner is current
                and winner.virtual is self._pending
                and winner.revision == 0
            ):
                repository._root = candidate  # noqa: SLF001 - single atomic publication
                committed = True
            else:
                committed = False
        if committed:
            return committed_result
        # Every intervening publication is stale; an explicit later call can
        # recover its original owned receipt before any new clock observation.
        return VirtualGenesisStale(repository._current(latest, self._book))  # noqa: SLF001
