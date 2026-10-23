"""Private market child of the existing financial/clock publication root.

Only actual bound native producer completions may install positive source rows.
Inspection keeps historical originals; private closure lineage determines their
association. This component does not implement the complete source ENTRY fence.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING

from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.market_quality import BookPolicy, GlobalVerdict, QualityPolicy, SymbolVerdict
from trader_domain.market_source import (
    _NATIVE_QUALITY_LEASE_DISCARD,
    _READ_NATIVE_QUALITY_OPERATIONS,
    MarketControlKind,
    MarketSeriesSource,
    MarketSourceFrame,
    MarketSourcePublishStatus,
    OwnedBook,
    OwnedConnection,
    OwnedInstrument,
    OwnedInvalidation,
    OwnedListing,
    OwnedRiskListing,
    OwnedSchedule,
    OwnedSeries,
    _BookUpdate,
    _ConnectionUpdate,
    _copy_market_value,
    _InstrumentUpdate,
    _InvalidationUpdate,
    _ListingUpdate,
    _MarketDelta,
    _MarketUpdate,
    _NativeOperationLease,
    _NativeQualityOperations,
    _NativeQualityUpdate,
    _ProducerCompletion,
    _ProducerInvocation,
    _QualityUpdate,
    _RiskListingUpdate,
    _ScheduleUpdate,
    _SeriesBindingUpdate,
    _SeriesUpdate,
    _SourceFamily,
    _SourceOperations,
    _WatchUpdate,
)
from trader_domain.quality_publication import (
    NativeQualityPassPublication,
    QualityPassPublication,
    _copy_native_history,
    _NativeQualityHistory,
    copy_native_quality_pass,
)
from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment

if TYPE_CHECKING:
    from trader.risk.memory_store import MemoryRiskRepository, _Root


@dataclass(frozen=True, slots=True)
class _MarketRows:
    source: VenueId
    quality_policy: QualityPolicy
    book_policy: BookPolicy
    listings: Mapping[ContractVenue, OwnedListing]
    schedule: OwnedSchedule | None
    instruments: Mapping[InstrumentKey, OwnedInstrument]
    connections: Mapping[str, OwnedConnection]
    books: Mapping[InstrumentKey, OwnedBook]
    series: Mapping[tuple[InstrumentKey, Timeframe], OwnedSeries]
    watched: tuple[str, ...]
    quality: QualityPassPublication | None
    legacy_verdicts: tuple[tuple[str, SymbolVerdict], ...]
    legacy_global: GlobalVerdict | None
    last_invalidation: OwnedInvalidation | None
    store_epoch: int
    series_source: MarketSeriesSource
    risk_listings: Mapping[ContractVenue, OwnedRiskListing]


@dataclass(frozen=True, slots=True)
class _MarketFence:
    family: _SourceFamily
    key: tuple[str, ...]
    kind: MarketControlKind | None
    closed: bool
    sequence: int
    predecessor: "_MarketFence | _FenceIndex | None"


@dataclass(frozen=True, slots=True)
class _FencePoint:
    closed: bool
    cause: MarketControlKind | None
    sequence: int


@dataclass(frozen=True, slots=True)
class _FenceIndex:
    states: Mapping[tuple[_SourceFamily, tuple[str, ...]], _FencePoint]
    sequence: int


@dataclass(frozen=True, slots=True)
class _AcceptedNativeQuality:
    publication: NativeQualityPassPublication
    history: _NativeQualityHistory


@dataclass(frozen=True, slots=True)
class _PendingNativeForget:
    """One original forget invocation and the continuation it closed; never public state."""

    invocation: _ProducerInvocation
    predecessor: _NativeQualityHistory


@dataclass(frozen=True, slots=True)
class _NativeQualityState:
    last_winner: _AcceptedNativeQuality | None
    continuation: _NativeQualityHistory | None
    pending_forget: _PendingNativeForget | None = None


@dataclass(frozen=True, slots=True)
class _OwnedMarket:
    governing: object
    observations: _MarketRows
    fences: _MarketFence | _FenceIndex | None
    native_quality: _NativeQualityState | None


def _key(row: OwnedInstrument) -> InstrumentKey:
    record = row.snapshot.record
    return InstrumentKey(record.venue, record.symbol)


def _unique[K, V](pairs: tuple[tuple[K, V], ...]) -> Mapping[K, V]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("a native source key repeats")
    return MappingProxyType(result)


def _initial(frame: MarketSourceFrame) -> _MarketRows:
    owned = _copy_market_value(frame, MarketSourceFrame)
    return _MarketRows(
        owned.source,
        owned.quality_policy,
        owned.book_policy,
        _unique(tuple((row.listing.venue, row) for row in owned.listings)),
        owned.schedule,
        _unique(tuple((_key(row), row) for row in owned.instruments)),
        _unique(tuple((row.name, row) for row in owned.connections)),
        _unique(tuple((row.key, row) for row in owned.books)),
        _unique(tuple(((row.key, row.timeframe), row) for row in owned.series)),
        owned.watched,
        owned.quality,
        owned.legacy_verdicts,
        owned.legacy_global,
        owned.last_invalidation,
        owned.store_epoch,
        owned.series_source,
        MappingProxyType({}),
    )


def _public(rows: _MarketRows) -> MarketSourceFrame:
    return MarketSourceFrame(
        rows.source,
        rows.quality_policy,
        rows.book_policy,
        tuple(rows.listings.values()),
        rows.schedule,
        tuple(rows.instruments.values()),
        tuple(rows.connections.values()),
        tuple(rows.books.values()),
        tuple(rows.series.values()),
        rows.watched,
        rows.quality,
        rows.legacy_verdicts,
        rows.legacy_global,
        rows.last_invalidation,
        rows.store_epoch,
        rows.series_source,
    )


def _row_change[K, V](original: Mapping[K, V], key: K, value: V | None) -> Mapping[K, V]:
    result = dict(original)
    if value is None:
        result.pop(key, None)
    else:
        result[key] = value
    return MappingProxyType(result)


def _changed(rows: _MarketRows, update: _MarketUpdate) -> _MarketRows:  # noqa: C901, PLR0911, PLR0912 - closed typed patch dispatch
    """Copy only changed rows/maps off-lock, sharing all already-owned leaves."""
    if type(update) is _ListingUpdate:
        return replace(
            rows, listings=_row_change(rows.listings, update.value.listing.venue, update.value)
        )
    if type(update) is _RiskListingUpdate:
        return replace(
            rows,
            risk_listings=_row_change(rows.risk_listings, update.value.listing.venue, update.value),
        )
    if type(update) is _ScheduleUpdate:
        return replace(rows, schedule=update.value)
    if type(update) is _InstrumentUpdate:
        if update.value is not None and _key(update.value) != update.key:
            raise ValueError("instrument original belongs to another native key")
        return replace(rows, instruments=_row_change(rows.instruments, update.key, update.value))
    if type(update) is _ConnectionUpdate:
        if update.value is not None and update.value.name != update.name:
            raise ValueError("connection original belongs to another native name")
        return replace(rows, connections=_row_change(rows.connections, update.name, update.value))
    if type(update) is _BookUpdate:
        if update.value is not None and update.value.key != update.key:
            raise ValueError("book original belongs to another native key")
        return replace(rows, books=_row_change(rows.books, update.key, update.value))
    if type(update) is _SeriesUpdate:
        if update.value is not None and (update.value.key, update.value.timeframe) != (
            update.key,
            update.timeframe,
        ):
            raise ValueError("series original belongs to another native key/timeframe")
        return replace(
            rows, series=_row_change(rows.series, (update.key, update.timeframe), update.value)
        )
    if type(update) is _WatchUpdate:
        return replace(rows, watched=update.value)
    if type(update) is _SeriesBindingUpdate:
        return replace(rows, series_source=update.value)
    if type(update) is _QualityUpdate:
        return replace(
            rows,
            quality=update.publication,
            legacy_verdicts=update.verdicts,
            legacy_global=update.global_verdict,
        )
    if type(update) is _InvalidationUpdate:
        return replace(rows, last_invalidation=update.value, store_epoch=update.store_epoch)
    raise TypeError("a fixed native market update is required")


def _fence_sequence(fences: _MarketFence | _FenceIndex | None) -> int:
    return 0 if fences is None else fences.sequence


def _fence_step(index: _FenceIndex, node: _MarketFence) -> _FenceIndex:
    if node.closed and node.kind is None:
        raise ValueError("a private closed source fence requires its actual cause")
    states = dict(index.states)
    states[node.family, node.key] = _FencePoint(node.closed, node.kind, node.sequence)
    return _FenceIndex(MappingProxyType(states), node.sequence)


def _compact_fences(fences: _MarketFence | _FenceIndex | None) -> _FenceIndex:
    """Collapse actual control history off-lock, preserving every unresolved key/cause."""
    pending: list[_MarketFence] = []
    node = fences
    while type(node) is _MarketFence:
        pending.append(node)
        node = node.predecessor
    index = node if type(node) is _FenceIndex else _FenceIndex(MappingProxyType({}), 0)
    if not pending:
        return index
    states = dict(index.states)
    for point in reversed(pending):
        if point.closed and point.kind is None:
            raise ValueError("a private source closure cause is missing")
        states[point.family, point.key] = _FencePoint(point.closed, point.kind, point.sequence)
    return _FenceIndex(MappingProxyType(states), pending[0].sequence)


def _covers(scope: tuple[str, ...], key: tuple[str, ...]) -> bool:
    return scope in (key, ("*",)) or (
        scope[-1] == "*" and len(scope) <= len(key) and scope[:-1] == key[: len(scope) - 1]
    )


def _index_blocked(index: _FenceIndex, family: _SourceFamily, key: tuple[str, ...]) -> bool:
    scopes = (("*",), *((*key[:length], "*") for length in range(1, len(key))), key)
    points = tuple(
        (scope, point)
        for scope in scopes
        if (point := index.states.get((family, scope))) is not None
    )
    for scope, closed in points:
        if closed.closed and not any(
            not repair.closed and repair.sequence > closed.sequence and _covers(scope, repair_scope)
            for repair_scope, repair in points
        ):
            return True
    return False


def _market_blocked(owned: _OwnedMarket, family: _SourceFamily, key: tuple[str, ...]) -> bool:
    """Consult actual private closure lineage, never the historical public frame."""
    return _index_blocked(_compact_fences(owned.fences), family, key)


def _closed_native(
    native: _NativeQualityState,
    forget: _ProducerInvocation | None,
    abort: _ProducerInvocation | None,
) -> _NativeQualityState:
    """Close the continuation; only the same original forget may later restore its predecessor."""
    if abort is not None:
        pending = native.pending_forget
        # An obsolete control can neither erase a newer accepted history nor revive an old one.
        if type(pending) is _PendingNativeForget and pending.invocation is abort:
            return _NativeQualityState(native.last_winner, None)
        return native
    if forget is not None and native.continuation is not None:
        return _NativeQualityState(
            native.last_winner, None, _PendingNativeForget(forget, native.continuation)
        )
    return _NativeQualityState(native.last_winner, None)


def _forgotten_history(
    before: _NativeQualityHistory, gone: tuple[str, ...], present: tuple[str, ...]
) -> _NativeQualityHistory | None:
    """Only requested predecessor symbols absent from genuine raw snapshots leave the history.

    Global, link, resume and backward-step history is preserved. A requested predecessor symbol
    that is still present refuses the whole request instead of promoting any history.
    """
    if (
        type(gone) is not tuple
        or type(present) is not tuple
        or any(type(value) is not str for value in (*gone, *present))
    ):
        return None
    removed = frozenset(symbol for symbol in gone if symbol in before.symbols)
    if removed.intersection(present):
        return None
    if not removed:
        # Unknown or no-op requests restore the exact predecessor identity.
        return before
    copied = _copy_native_history(before)
    return _NativeQualityHistory(
        tuple(row for row in copied.tracks if row[0] not in removed),
        tuple(row for row in copied.seen if row[0] not in removed),
        copied.backward_steps,
        copied.resume_epoch,
        copied.resume_since_ns,
        tuple(symbol for symbol in copied.symbols if symbol not in removed),
    )


class OwnedMarketController:
    """One fixed native source controller constructed by the existing repository."""

    def __init__(self, repository: "MemoryRiskRepository") -> None:
        from trader.risk.memory_store import MemoryRiskRepository  # noqa: PLC0415 - same-root type cycle

        if type(repository) is not MemoryRiskRepository or hasattr(
            repository, "_market_controller"
        ):
            raise TypeError("the repository constructs its one fixed market controller")
        self._repository = repository
        self._owner: object | None = None
        self._operations: frozenset[_SourceOperations] = frozenset()

    def _capture(self) -> "_Root":
        return self._repository._capture_root()  # noqa: SLF001 - actual same-root controller

    def capture(self) -> MarketSourceFrame | None:
        root = self._capture()
        return None if root.market is None else _public(root.market.observations)

    def capture_risk_listing(self, venue: ContractVenue) -> OwnedRiskListing | None:
        """Historical detached filters, even when their private fence is closed."""
        require_binance_segment(venue)
        root = self._capture()
        value = None if root.market is None else root.market.observations.risk_listings.get(venue)
        return None if value is None else _copy_market_value(value, OwnedRiskListing)

    def _bind(
        self,
        owner: object,
        expected_root: object,
        frame: MarketSourceFrame,
        operations: tuple[_SourceOperations, ...],
    ) -> None:
        from trader.risk.memory_store import _Root  # noqa: PLC0415 - same-root type cycle

        if self._owner is not None or type(expected_root) is not _Root:
            raise RuntimeError("native market controller binding is unavailable")
        if type(operations) is not tuple or not operations:
            raise TypeError("the complete actual native producer registry is required")
        if any(type(ops) is not _SourceOperations or ops._sink is not owner for ops in operations):  # noqa: SLF001
            raise TypeError("all native operations must belong to this exact bound bridge")
        registered = frozenset(operations)
        if len(registered) != len(operations):
            raise ValueError("a native producer operation registry repeats")
        revisions = tuple((ops, ops._revision) for ops in operations)  # noqa: SLF001
        if any(ops._active for ops in operations):  # noqa: SLF001
            raise RuntimeError("a native producer is active during initial binding")
        rows = _initial(frame)
        if rows.source is not expected_root.clock.source or expected_root.market is not None:
            raise ValueError("native market source does not belong to this actual root")
        candidate = _Root(
            expected_root.head,
            expected_root.books,
            expected_root.receipts,
            expected_root.contexts,
            expected_root.records,
            expected_root.clock,
            _OwnedMarket(object(), rows, None, _NativeQualityState(None, _NativeQualityHistory())),
        )
        repository = self._repository
        with repository._publication:  # noqa: SLF001
            if (
                repository._root is not expected_root  # noqa: SLF001
                or any(ops._revision != revision or ops._active for ops, revision in revisions)  # noqa: SLF001
            ):
                raise RuntimeError("native market binding predecessor changed")
            self._owner = owner
            self._operations = registered
            repository._root = candidate  # noqa: SLF001

    def _close(
        self,
        owner: object,
        family: _SourceFamily,
        key: tuple[str, ...],
        kind: MarketControlKind,
        *,
        native_history_block: bool = False,
        native_forget: _ProducerInvocation | None = None,
        native_forget_abort: _ProducerInvocation | None = None,
    ) -> "_Root":
        from trader.risk.memory_store import _Root  # noqa: PLC0415 - same-root type cycle

        if self._owner is None:
            return self._capture()
        if (
            owner is not self._owner
            or type(family) is not _SourceFamily
            or type(kind) is not MarketControlKind
        ):
            raise TypeError("only the fixed native owner can close a source scope")
        if type(key) is not tuple or not key or any(type(item) is not str for item in key):
            raise TypeError("an exact native closure key is required")
        repository = self._repository
        with repository._publication:  # noqa: SLF001
            latest = repository._root  # noqa: SLF001
            market = latest.market
            if market is None:
                raise RuntimeError("bound native source child disappeared")
            old = market.observations
            native_scope = family is _SourceFamily.QUALITY and key == ("NATIVE_PASS",)
            # Only fixed field shells and one lineage node are allocated here.
            # No getters, graph work, codecs, projectors or provider callbacks.
            rows = _MarketRows(
                old.source,
                old.quality_policy,
                old.book_policy,
                old.listings,
                old.schedule,
                old.instruments,
                old.connections,
                old.books,
                old.series,
                old.watched,
                old.quality if native_scope else None,
                old.legacy_verdicts,
                old.legacy_global,
                old.last_invalidation,
                old.store_epoch,
                old.series_source,
                old.risk_listings,
            )
            fences = market.fences
            if not (
                type(fences) is _MarketFence
                and fences.closed
                and fences.family is family
                and fences.key == key
                and fences.kind is kind
            ):
                fences = _MarketFence(
                    family,
                    key,
                    kind,
                    closed=True,
                    sequence=_fence_sequence(fences) + 1,
                    predecessor=fences,
                )
            # Repeated identical head closure shares its unresolved cause, but
            # still gets a new governing identity and Root, including ABA.
            native = market.native_quality
            if native_history_block and native is not None:
                native = _closed_native(native, native_forget, native_forget_abort)
            closed = _OwnedMarket(object(), rows, fences, native)
            result = _Root(
                latest.head,
                latest.books,
                latest.receipts,
                latest.contexts,
                latest.records,
                latest.clock,
                closed,
            )
            repository._root = result  # noqa: SLF001
        return result

    def _publish(
        self,
        owner: object,
        expected_root: object,
        delta: _MarketDelta,
    ) -> MarketSourcePublishStatus:
        from trader.risk.memory_store import _Root  # noqa: PLC0415 - same-root type cycle

        if owner is not self._owner or self._owner is None or type(expected_root) is not _Root:
            raise TypeError("the fixed native owner and original root are required")
        if type(delta) is not _MarketDelta or type(delta.completion) is not _ProducerCompletion:
            raise TypeError("an exact private native completion is required")
        if type(delta.updates) is tuple and any(
            type(item) is _NativeQualityUpdate for item in delta.updates
        ):
            return _NQ_NATIVE_PUBLISH(self, owner, expected_root, delta)
        completed = delta.completion
        invocation = completed.invocation
        operations = invocation.operations
        if (
            operations not in self._operations
            or not operations._valid(completed)  # noqa: SLF001
            or invocation.expected_root is not expected_root
            or delta.updates is not completed.updates
            or type(delta.updates) is not tuple
        ):
            return MarketSourcePublishStatus.STALE
        market = expected_root.market
        if market is None:
            return MarketSourcePublishStatus.STALE
        rows = market.observations
        for patch in delta.updates:
            owned = _copy_market_value(patch, type(patch))
            rows = _changed(rows, owned)
        # An ordinary row tick needs no new fence-history node. Only genuine
        # repair resolves its own matching previously closed association.
        fences = _compact_fences(market.fences)
        blocked = _index_blocked(fences, invocation.family, invocation.key)
        if blocked:
            fences = _fence_step(
                fences,
                _MarketFence(
                    invocation.family,
                    invocation.key,
                    None,
                    closed=False,
                    sequence=fences.sequence + 1,
                    predecessor=None,
                ),
            )
        governing = market.governing
        if blocked or invocation.family is _SourceFamily.QUALITY:
            governing = object()
        candidate = _Root(
            expected_root.head,
            expected_root.books,
            expected_root.receipts,
            expected_root.contexts,
            expected_root.records,
            expected_root.clock,
            _OwnedMarket(governing, rows, fences, market.native_quality),
        )
        repository = self._repository
        if invocation.family is _SourceFamily.RISK_LISTING:
            operations._validate_risk_listing(invocation)  # noqa: SLF001 - final fixed native check outside lock
        with repository._publication:  # noqa: SLF001
            if (
                repository._root is expected_root  # noqa: SLF001
                and self._owner is owner
                and operations in self._operations
                and operations._valid(completed)  # noqa: SLF001 - fixed pure private identity checks
            ):
                repository._root = candidate  # noqa: SLF001
                result = MarketSourcePublishStatus.PUBLISHED
            else:
                result = MarketSourcePublishStatus.STALE
        operations._discard(completed)  # noqa: SLF001 - one consumed attempt, no retry
        return result

    def _publish_native_forget(
        self,
        owner: object,
        expected_root: object,
        completed: _ProducerCompletion,
        gone: tuple[str, ...],
        present: tuple[str, ...],
    ) -> MarketSourcePublishStatus:
        """Consume one original successful forget; the historical winner is never changed."""
        from trader.risk.memory_store import _Root  # noqa: PLC0415 - same-root type cycle

        if (
            owner is not self._owner
            or self._owner is None
            or type(expected_root) is not _Root
            or type(completed) is not _ProducerCompletion
        ):
            return MarketSourcePublishStatus.STALE
        invocation = completed.invocation
        native_metadata = _READ_NATIVE_QUALITY_OPERATIONS()
        lease = _native_completion_lease(
            owner, invocation, completed, (gone, present), native_metadata
        )
        if lease is None or not lease[1]() or invocation.expected_root is not expected_root:
            return MarketSourcePublishStatus.STALE
        market = expected_root.market
        native = None if market is None else market.native_quality
        pending = None if native is None else native.pending_forget
        if (
            market is None
            or native is None
            or native.continuation is not None
            or type(pending) is not _PendingNativeForget
            or pending.invocation is not invocation
            or _market_blocked(market, _SourceFamily.QUALITY, ("*",))
        ):
            return MarketSourcePublishStatus.STALE
        history = _forgotten_history(pending.predecessor, gone, present)
        if history is None:
            return MarketSourcePublishStatus.STALE
        candidate = _Root(
            expected_root.head,
            expected_root.books,
            expected_root.receipts,
            expected_root.contexts,
            expected_root.records,
            expected_root.clock,
            _OwnedMarket(
                object(),
                market.observations,
                market.fences,
                _NativeQualityState(native.last_winner, history),
            ),
        )
        # The same original lease rechecks candidate, slot and header under the Root CAS.
        result = _store_native_candidate(lease, expected_root, candidate, (True, lease[1]))
        _discard_native_attempt(lease)
        return result

    def _publish_native(
        self,
        owner: object,
        expected_root: object,
        delta: _MarketDelta,
    ) -> MarketSourcePublishStatus:
        from trader.risk.memory_store import _Root  # noqa: PLC0415 - same-root type cycle

        if owner is not self._owner or self._owner is None or type(expected_root) is not _Root:
            raise TypeError("the fixed native owner and original root are required")
        if type(delta) is not _MarketDelta or type(delta.completion) is not _ProducerCompletion:
            raise TypeError("an exact private native completion is required")
        completed = delta.completion
        updates = delta.updates
        invocation = completed.invocation
        if (
            type(updates) is not tuple
            or len(updates) != 1
            or type(updates[0]) is not _NativeQualityUpdate
        ):
            return MarketSourcePublishStatus.STALE
        native_update = updates[0]
        native_metadata = _READ_NATIVE_QUALITY_OPERATIONS()
        native_lease = _native_completion_lease(
            owner, invocation, completed, updates, native_metadata
        )
        if (
            native_lease is None
            or not native_lease[1]()
            or invocation.expected_root is not expected_root
        ):
            return MarketSourcePublishStatus.STALE
        family, key = invocation.family, invocation.key
        market = expected_root.market
        if market is None:
            return MarketSourcePublishStatus.STALE
        native = market.native_quality
        rows = market.observations
        native_kind, _native_run, native_validate, _native_lease = native_metadata

        if (
            _market_blocked(market, _SourceFamily.QUALITY, ("*",))
            or type(owner) is not native_kind
            or vars(native_kind).get("_validate_native_quality_update") is not native_validate
            or not native_validate(owner, invocation, native_update)
            or native is None
            or native.continuation is None
            or native_update.predecessor_history is not native.continuation
        ):
            return MarketSourcePublishStatus.STALE
        publication = copy_native_quality_pass(native_update.publication)
        history = _copy_native_history(native_update.post_history)
        native = _NativeQualityState(_AcceptedNativeQuality(publication, history), history)
        native_ready = native_validate(owner, invocation, native_update)
        native_final = _native_completion_lease(
            owner, invocation, completed, updates, native_metadata
        )
        native_ready = native_ready and native_final is not None
        native_check = native_lease[1]
        # An ordinary row tick needs no new fence-history node. Only genuine
        # repair resolves its own matching previously closed association.
        fences = _compact_fences(market.fences)
        blocked = _index_blocked(fences, family, key)
        if blocked:
            fences = _fence_step(
                fences,
                _MarketFence(
                    family,
                    key,
                    None,
                    closed=False,
                    sequence=fences.sequence + 1,
                    predecessor=None,
                ),
            )
        governing = market.governing
        if blocked or family is _SourceFamily.QUALITY:
            governing = object()
        candidate = _Root(
            expected_root.head,
            expected_root.books,
            expected_root.receipts,
            expected_root.contexts,
            expected_root.records,
            expected_root.clock,
            _OwnedMarket(governing, rows, fences, native),
        )
        result = _store_native_candidate(
            native_lease, expected_root, candidate, (native_ready, native_check)
        )
        _discard_native_attempt(native_lease)
        return result


def _store_native_candidate(
    lease: "_NativeOperationLease",
    expected_root: "_Root",
    candidate: "_Root",
    final: tuple[bool, Callable[[], bool]],
) -> MarketSourcePublishStatus:
    native_ready, native_check = final
    store, publication = lease[6], lease[7]
    with publication:
        # First establish original storage and native string keys. The lookup
        # and store below do not call a live descriptor/hash/equality protocol.
        if native_ready and native_check() and store.get("_root") is expected_root:
            store["_root"] = candidate
            return MarketSourcePublishStatus.PUBLISHED
        return MarketSourcePublishStatus.STALE


def _native_completion_lease(
    owner: object,
    invocation: _ProducerInvocation,
    completed: _ProducerCompletion,
    updates: object,
    metadata: _NativeQualityOperations,
) -> "_NativeOperationLease | None":
    kind, run, validate, lease = metadata
    if (
        type(owner) is not kind
        or vars(kind).get("_run_native_quality") is not run
        or vars(kind).get("_validate_native_quality_update") is not validate
    ):
        return None
    return lease(owner, invocation, completed, updates)


def _discard_native_attempt(lease: "_NativeOperationLease") -> None:
    lease[_NATIVE_QUALITY_LEASE_DISCARD]()


_NQ_NATIVE_PUBLISH: Callable[
    [OwnedMarketController, object, object, _MarketDelta], MarketSourcePublishStatus
] = vars(OwnedMarketController)["_publish_native"]
