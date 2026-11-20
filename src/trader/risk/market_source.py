"""Private market child of the existing financial/clock publication root.

Only actual bound native producer completions may install positive source rows.
Inspection keeps historical originals; private closure lineage determines their
association. This component does not implement the complete source ENTRY fence.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING

from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.market_quality import BookPolicy, GlobalVerdict, QualityPolicy, SymbolVerdict
from trader_domain.market_source import (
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
    _copy_quality_update,
    _copy_row_pass,
    _copy_series_pass,
    _InstrumentPassUpdate,
    _InstrumentUpdate,
    _InvalidationUpdate,
    _ListingUpdate,
    _MarketDelta,
    _MarketUpdate,
    _NativeQualityUpdate,
    _ProducerCompletion,
    _ProducerInvocation,
    _QualityPassUpdate,
    _QualityUpdate,
    _RiskListingUpdate,
    _SchedulePassUpdate,
    _ScheduleUpdate,
    _series_with_contract_price,
    _SeriesBindingUpdate,
    _SeriesContractPriceUpdate,
    _SeriesPassUpdate,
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
    from trader.risk.memory_store import NativeRiskRepository, _Root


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
class _NativeQualityState:
    last_winner: _AcceptedNativeQuality | None
    continuation: _NativeQualityHistory | None


@dataclass(frozen=True, slots=True)
class _OwnedMarket:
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
    # Every row map here is this module's own read-only proxy of a plain dict. Its copy() is
    # the plain dict copy at C level, which keeps every stored key hash; dict(proxy) hashed
    # each existing key twice again (a Python dataclass __hash__ call) on every changed row.
    result = original.copy() if type(original) is MappingProxyType else dict(original)
    if value is None:
        result.pop(key, None)
    else:
        result[key] = value
    return MappingProxyType(result)


def _changed(rows: _MarketRows, update: _MarketUpdate) -> _MarketRows:  # noqa: C901, PLR0911, PLR0912 - closed typed patch dispatch
    """Copy only changed rows/maps off-lock, sharing all already-owned leaves."""
    if type(update) is _SeriesContractPriceUpdate:
        original = rows.series.get((update.key, Timeframe.M1))
        if original is None:
            raise ValueError("a scalar cannot fabricate a native series owner")
        point = _series_with_contract_price(original, update.value)
        return replace(rows, series=_row_change(rows.series, (update.key, Timeframe.M1), point))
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
    if type(update) is _SeriesUpdate and update.timeframe is Timeframe.M1:  # DIAG (temporary, to be reverted)
        _diag_old = rows.series.get((update.key, Timeframe.M1))
        _diag_new = update.value
        if (None if _diag_old is None else _diag_old.contract_price) is not (None if _diag_new is None else _diag_new.contract_price):
            __import__('sys').stderr.write('DIAG-SERIES-M1 replaces contract_price old=' + repr(None if _diag_old is None or _diag_old.contract_price is None else (_diag_old.contract_price.open_time_ms, _diag_old.contract_price.event_ms)) + ' new=' + repr(None if _diag_new is None or _diag_new.contract_price is None else (_diag_new.contract_price.open_time_ms, _diag_new.contract_price.event_ms)) + ' mono=' + str(__import__('time').monotonic_ns()) + chr(10))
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


class OwnedMarketController:
    """One fixed native source controller constructed by the existing repository."""

    def __init__(self, repository: "NativeRiskRepository") -> None:
        from trader.risk.memory_store import is_native_repository  # noqa: PLC0415 - same-root type cycle

        if not is_native_repository(repository) or hasattr(repository, "_market_controller"):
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
            _OwnedMarket(rows, None, _NativeQualityState(None, _NativeQualityHistory())),
        )
        repository = self._repository
        with repository._publication:  # noqa: SLF001
            if repository._root is not expected_root or any(  # noqa: SLF001
                ops._revision != revision or ops._active  # noqa: SLF001
                for ops, revision in revisions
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
            # still gets a new Root, including ABA.
            native = market.native_quality
            if native_history_block and native is not None:
                native = _NativeQualityState(native.last_winner, None)
            closed = _OwnedMarket(rows, fences, native)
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

    def _publish(  # noqa: C901, PLR0912 - closed typed patch dispatch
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
            return self._publish_native(owner, expected_root, delta)
        completed = delta.completion
        invocation = completed.invocation
        operations = invocation.operations
        if (
            operations not in self._operations
            or not operations._valid(completed)  # noqa: SLF001
            or invocation.expected_root is not expected_root
            or type(delta.updates) is not tuple
        ):
            return MarketSourcePublishStatus.STALE
        market = expected_root.market
        if market is None:
            return MarketSourcePublishStatus.STALE
        rows = market.observations
        for patch in delta.updates:
            owned: _MarketUpdate
            if type(patch) is _SeriesPassUpdate:
                # The terminal's one typed series pass; it checks each field's declared
                # type once and reuses exactly equal bars of this owned row.
                owned = _copy_series_pass(rows.series, patch)
            elif type(patch) is _QualityPassUpdate:
                owned = _copy_quality_update(patch)
            elif type(patch) is _InstrumentPassUpdate or type(patch) is _SchedulePassUpdate:
                owned = _copy_row_pass(patch)
            else:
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
        candidate = _Root(
            expected_root.head,
            expected_root.books,
            expected_root.receipts,
            expected_root.contexts,
            expected_root.records,
            expected_root.clock,
            _OwnedMarket(rows, fences, market.native_quality),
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
        operations = invocation.operations
        if (
            type(updates) is not tuple
            or len(updates) != 1
            or type(updates[0]) is not _NativeQualityUpdate
        ):
            return MarketSourcePublishStatus.STALE
        native_update = updates[0]
        native_validate = _READ_NATIVE_QUALITY_OPERATIONS()[2]
        if (
            operations not in self._operations
            or not operations._valid(completed)  # noqa: SLF001 - the claimed pass is still current
            or invocation.expected_root is not expected_root
        ):
            return MarketSourcePublishStatus.STALE
        market = expected_root.market
        if market is None:
            return MarketSourcePublishStatus.STALE
        native = market.native_quality
        if (
            _market_blocked(market, _SourceFamily.QUALITY, ("*",))
            or not native_validate(owner, invocation, native_update)
            or native is None
            or native.continuation is None
            or native_update.predecessor_history is not native.continuation
        ):
            return MarketSourcePublishStatus.STALE
        publication = copy_native_quality_pass(native_update.publication)
        history = _copy_native_history(native_update.post_history)
        accepted = _NativeQualityState(_AcceptedNativeQuality(publication, history), history)
        candidate = _native_candidate(expected_root, invocation, accepted)
        result = _store_native_candidate(
            self._repository,
            expected_root,
            candidate,
            completed,
            (accepted, native_update.predecessor_history),
        )
        operations._discard(completed)  # noqa: SLF001 - one consumed attempt, no retry
        return result


def _native_candidate(
    root: "_Root", invocation: _ProducerInvocation, accepted: _NativeQualityState
) -> "_Root":
    """``root`` with the accepted native pass; only its own closed scope is repaired."""
    from trader.risk.memory_store import _Root  # noqa: PLC0415 - same-root type cycle

    market = root.market
    if market is None:
        raise RuntimeError("bound native source child disappeared")
    # An ordinary row tick needs no new fence-history node. Only genuine
    # repair resolves its own matching previously closed association.
    fences = _compact_fences(market.fences)
    if _index_blocked(fences, invocation.family, invocation.key):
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
    return _Root(
        root.head,
        root.books,
        root.receipts,
        root.contexts,
        root.records,
        root.clock,
        _OwnedMarket(market.observations, fences, accepted),
    )


def _store_native_candidate(
    repository: "NativeRiskRepository",
    expected_root: "_Root",
    candidate: "_Root",
    completed: _ProducerCompletion,
    native: tuple[_NativeQualityState, _NativeQualityHistory],
) -> MarketSourcePublishStatus:
    """Install the accepted native pass on the latest Root, under the publication lock.

    The claimed invocation must still be current. When another publication replaced the Root
    since staging (a clock sample, a price, a financial FULL), the candidate is rebuilt from that
    latest Root under the same lock, so none of its children is lost; a newer restriction (the
    QUALITY wildcard closed, or the native continuation blocked or replaced) refuses instead.
    """
    accepted, predecessor = native
    with repository._publication:  # noqa: SLF001 - actual same-root controller
        if not completed.invocation.operations._valid(completed):  # noqa: SLF001
            return MarketSourcePublishStatus.STALE
        latest = repository._root  # noqa: SLF001
        if latest is not expected_root:
            market = latest.market
            if (
                market is None
                or market.native_quality is None
                or market.native_quality.continuation is not predecessor
                or _market_blocked(market, _SourceFamily.QUALITY, ("*",))
            ):
                return MarketSourcePublishStatus.STALE
            candidate = _native_candidate(latest, completed.invocation, accepted)
        repository._root = candidate  # noqa: SLF001
        return MarketSourcePublishStatus.PUBLISHED
