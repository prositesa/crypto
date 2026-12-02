"""Bounded Core arming state over the original L0 records and coverage algorithm.

OP11/LR7: the live index keeps the newest entry per lineage/scope. Current reads gather
at most four matching entries, one exclusion and one revocation. A backstep behind
an indexed decision uses the bounded original history and existing L0 coverage;
it must not erase an older causal restriction. Future sheets activate causally; retries
never renew their original times. Caller allocations are explicit, not runtime
defaults. The owner must measure and bind them before service installation.

This book has no journal, transport, clock, brain call, reservation or dispatch.
Its change records are drained by the composition owner. Native recovery,
durable publication and service wiring still need their actual integration.
"""

from collections.abc import Collection
from dataclasses import dataclass, replace
from enum import StrEnum
from heapq import heappop, heappush
from threading import RLock
from typing import Final

from trader_domain.ai_health import AiHealthPort
from trader_domain.arming import (
    ArmingEntry,
    ArmingFault,
    ArmingParams,
    ArmingRefusal,
    ArmingSheet,
    Authority,
    CoverageMiss,
    ExcludedSymbol,
    NotCovered,
    ScopeKind,
    arming_record,
    arming_sheet_of,
    coverage,
)
from trader_domain.canonical_json import content_id
from trader_domain.exchange_models import PositionDirection
from trader_domain.market_models import MAX_INT64
from trader_domain.plan_vocab import is_lineage_id, is_reference_symbol, is_state_token

_UTC_DAY_MS: Final = 86_400_000
_ScopeKey = tuple[str, ScopeKind, str]


def _time(value: int) -> None:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ValueError("exchange time must be a non-negative int64 millisecond value")


@dataclass(frozen=True, slots=True, kw_only=True)
class ArmingBookLimits:
    """Explicit owner allocations; there are no guessed production defaults."""

    max_scope_entries: int
    max_exclusions: int
    max_pending_sheets: int
    max_sheet_ids: int

    def __post_init__(self) -> None:
        values = (
            self.max_scope_entries,
            self.max_exclusions,
            self.max_pending_sheets,
            self.max_sheet_ids,
        )
        if any(type(value) is not int or not 0 < value <= MAX_INT64 for value in values):
            raise ValueError("arming book allocations must be positive int64 counts")


class ArmingUpdateCode(StrEnum):
    APPLIED = "APPLIED"
    DEFERRED = "DEFERRED"
    RECORDED = "RECORDED"
    REPLAY = "REPLAY"
    INVALID_RECORD = "INVALID_RECORD"
    CONFLICT = "CONFLICT"
    CAPACITY = "CAPACITY"


@dataclass(frozen=True, slots=True)
class ArmingUpdate:
    code: ArmingUpdateCode
    arm_id: str | None
    faults: tuple[ArmingFault, ...] = ()

    @property
    def accepted(self) -> bool:
        return self.code in {
            ArmingUpdateCode.APPLIED,
            ArmingUpdateCode.DEFERRED,
            ArmingUpdateCode.RECORDED,
            ArmingUpdateCode.REPLAY,
        }


@dataclass(frozen=True, slots=True)
class ArmingChange:
    """A state-change notification, not proof of durable journal publication."""

    at_ms: int
    arm_id: str | None
    reason: str

    @property
    def kind(self) -> str:
        return "ARMING_CHANGED"


@dataclass(frozen=True, slots=True)
class ArmingBookSnapshot:
    """Original sheets and restrictive checkpoint state.

    forced_disarm_ms preserves the maximum observed system or applied-sheet
    revocation. Merely queued future DISARM_ALL sheets do not contribute.
    """

    sheets: tuple[ArmingSheet, ...]
    forced_disarm_ms: int | None
    fast_block_until_ms: int | None


@dataclass(frozen=True, slots=True)
class _Entry:
    sheet: ArmingSheet
    entry: ArmingEntry


@dataclass(frozen=True, slots=True)
class _Exclusion:
    sheet: ArmingSheet
    row: ExcludedSymbol


class ArmingBook:
    """Validated arming ingestion and indexed current authority, without execution."""

    def __init__(
        self,
        *,
        catalogue: Collection[str],
        fast_lineages: Collection[str],
        params: ArmingParams,
        limits: ArmingBookLimits,
        health: AiHealthPort,
    ) -> None:
        self._catalogue = frozenset(catalogue)
        self._fast = frozenset(fast_lineages)
        if any(not is_lineage_id(item) for item in self._catalogue):
            raise ValueError("catalogue entries must be lineage identifiers")
        if not self._fast <= self._catalogue:
            raise ValueError("FAST lineages must be explicitly present in the catalogue")
        if not isinstance(params, ArmingParams):
            raise TypeError("native arming parameters are required")
        if not isinstance(limits, ArmingBookLimits):
            raise TypeError("native arming parameters and explicit allocations are required")
        if not callable(getattr(health, "facts", None)):
            raise TypeError("an AI-health producer is required")
        self._params, self._limits, self._health = params, limits, health
        self._lock = RLock()
        self._seen: dict[str, ArmingSheet] = {}
        self._entries: dict[_ScopeKey, _Entry] = {}
        self._exclusions: dict[str, _Exclusion] = {}
        self._pending: list[tuple[int, str]] = []
        self._indexed_at_ms: int | None = None
        self._sheet_disarm_ms: int | None = None
        self._forced_disarm_ms: int | None = None
        self._fast_until_ms: int | None = None
        self._last_ai_none = False
        # Each source id contributes once; two system slots coalesce restrictive notices.
        # The original health/budget producers own their complete durable histories.
        self._changes: dict[str, ArmingChange] = {}

    def _apply(self, sheet: ArmingSheet) -> bool:
        changed = False
        order = (sheet.decided_at_exch_ms, sheet.arm_id)
        for row in sheet.entries:
            key = (row.lineage_id, row.scope_kind, row.scope_value)
            old = self._entries.get(key)
            if old is None or order > (old.sheet.decided_at_exch_ms, old.sheet.arm_id):
                self._entries[key] = _Entry(sheet, row)
                changed = True
        for exclusion in sheet.excluded:
            old_row = self._exclusions.get(exclusion.symbol)
            if old_row is None or order > (
                old_row.sheet.decided_at_exch_ms,
                old_row.sheet.arm_id,
            ):
                self._exclusions[exclusion.symbol] = _Exclusion(sheet, exclusion)
                changed = True
        if sheet.disarm_all and (
            self._sheet_disarm_ms is None or sheet.decided_at_exch_ms > self._sheet_disarm_ms
        ):
            self._sheet_disarm_ms = sheet.decided_at_exch_ms
            changed = True
        if changed:
            self._indexed_at_ms = (
                sheet.decided_at_exch_ms
                if self._indexed_at_ms is None
                else max(self._indexed_at_ms, sheet.decided_at_exch_ms)
            )
            self._changes[sheet.arm_id] = ArmingChange(
                sheet.decided_at_exch_ms, sheet.arm_id, "SHEET"
            )
        return changed

    def _advance(self, now_exch_ms: int) -> None:
        while self._pending and self._pending[0][0] <= now_exch_ms:
            _, arm_id = heappop(self._pending)
            self._apply(self._seen[arm_id])

    def _fits(self, sheet: ArmingSheet, *, future: bool) -> bool:
        keys = set(self._entries)
        excluded = set(self._exclusions)
        for _, arm_id in self._pending:
            pending = self._seen[arm_id]
            keys.update((x.lineage_id, x.scope_kind, x.scope_value) for x in pending.entries)
            excluded.update(x.symbol for x in pending.excluded)
        keys.update((x.lineage_id, x.scope_kind, x.scope_value) for x in sheet.entries)
        excluded.update(x.symbol for x in sheet.excluded)
        return (
            len(self._seen) < self._limits.max_sheet_ids
            and len(keys) <= self._limits.max_scope_entries
            and len(excluded) <= self._limits.max_exclusions
            and (not future or len(self._pending) < self._limits.max_pending_sheets)
        )

    def ingest(self, record: object, *, now_exch_ms: int) -> ArmingUpdate:
        """Validate before storing; capacity/conflict refusals never partially apply a sheet."""
        _time(now_exch_ms)
        parsed = arming_sheet_of(record)
        if isinstance(parsed, ArmingRefusal):
            return ArmingUpdate(ArmingUpdateCode.INVALID_RECORD, None, parsed.faults)
        with self._lock:
            self._advance(now_exch_ms)
            old = self._seen.get(parsed.arm_id)
            if old is not None:
                code = ArmingUpdateCode.REPLAY if old == parsed else ArmingUpdateCode.CONFLICT
                return ArmingUpdate(code, parsed.arm_id)
            future = parsed.decided_at_exch_ms > now_exch_ms
            if not self._fits(parsed, future=future):
                return ArmingUpdate(ArmingUpdateCode.CAPACITY, parsed.arm_id)
            self._seen[parsed.arm_id] = parsed
            if future:
                heappush(self._pending, (parsed.decided_at_exch_ms, parsed.arm_id))
                return ArmingUpdate(ArmingUpdateCode.DEFERRED, parsed.arm_id)
            code = ArmingUpdateCode.APPLIED if self._apply(parsed) else ArmingUpdateCode.RECORDED
            return ArmingUpdate(code, parsed.arm_id)

    def advance(self, *, now_exch_ms: int) -> None:
        """Activate due original sheets; the owner drains resulting change notifications."""
        _time(now_exch_ms)
        with self._lock:
            self._advance(now_exch_ms)

    def drain_changes(self) -> tuple[ArmingChange, ...]:
        with self._lock:
            result = tuple(
                sorted(
                    self._changes.values(),
                    key=lambda item: (item.at_ms, item.reason, item.arm_id or ""),
                )
            )
            self._changes.clear()
            return result

    def mark_fast_budget_exhausted(self, *, now_exch_ms: int) -> None:
        """The approved next-UTC-day restriction, never a new arming or permission."""
        _time(now_exch_ms)
        until = (now_exch_ms // _UTC_DAY_MS + 1) * _UTC_DAY_MS
        with self._lock:
            if self._fast_until_ms is None or until > self._fast_until_ms:
                self._fast_until_ms = until
                self._changes["FAST_BUDGET"] = ArmingChange(
                    now_exch_ms, None, "FAST_BUDGET_EXHAUSTED"
                )

    def _indexed_fragments(
        self, lineage_id: str, symbol: str, family: str, cluster: str
    ) -> tuple[ArmingSheet, ...]:
        selected: dict[str, tuple[ArmingSheet, list[ArmingEntry], list[ExcludedSymbol]]] = {}
        for kind, value in (
            (ScopeKind.GLOBAL, "ALL"),
            (ScopeKind.FAMILY, family),
            (ScopeKind.CLUSTER, cluster),
            (ScopeKind.SYMBOL, symbol),
        ):
            found = self._entries.get((lineage_id, kind, value))
            if found is not None:
                group = selected.setdefault(found.sheet.arm_id, (found.sheet, [], []))
                group[1].append(found.entry)
        excluded = self._exclusions.get(symbol)
        if excluded is not None:
            group = selected.setdefault(excluded.sheet.arm_id, (excluded.sheet, [], []))
            group[2].append(excluded.row)
        return tuple(
            replace(sheet, entries=tuple(entries), excluded=tuple(rows), disarm_all=False)
            for sheet, entries, rows in selected.values()
        )

    def _fragments(
        self, lineage_id: str, symbol: str, family: str, cluster: str, now_exch_ms: int
    ) -> tuple[ArmingSheet, ...]:
        # The compact index can contain decisions later than a corrected read clock.
        # L0 selects the original applicable entries/exclusions from the bounded history.
        # Normal reads retain the constant-size index; this does not reject a backstep.
        if self._indexed_at_ms is not None and now_exch_ms < self._indexed_at_ms:
            fragments = list(self._seen.values())
        else:
            fragments = list(self._indexed_fragments(lineage_id, symbol, family, cluster))
        barriers = [x for x in (self._sheet_disarm_ms, self._forced_disarm_ms) if x is not None]
        if barriers:
            at_ms = max(barriers)
            fragments.append(
                ArmingSheet(
                    arm_id=content_id("arm_", {"system": "disarm", "at_ms": at_ms}),
                    decided_at_exch_ms=at_ms,
                    discussion_ref="sys_arming_disarm",
                    entries=(),
                    excluded=(),
                    disarm_all=True,
                )
            )
        return tuple(fragments)

    def coverage(
        self,
        *,
        lineage_id: str,
        symbol: str,
        side: PositionDirection,
        now_exch_ms: int,
        family: str,
        cluster: str,
    ) -> Authority | NotCovered:
        _time(now_exch_ms)
        if (
            not is_reference_symbol(symbol)
            or not is_state_token(family)
            or not is_state_token(cluster)
        ):
            raise ValueError("coverage needs explicit symbol/family/cluster tokens")
        if not isinstance(side, PositionDirection):
            raise TypeError("coverage side must be a PositionDirection")
        if lineage_id not in self._catalogue:
            return NotCovered(CoverageMiss.UNKNOWN_LINEAGE)
        # The producer can perform work: no book lock is held across its call.
        health = self._health.facts()
        healthy = health.ai_available is True and health.malformed_ai_response is False
        with self._lock:
            self._advance(now_exch_ms)
            if health.ai_available is False:
                if not self._last_ai_none:
                    old = self._forced_disarm_ms
                    self._forced_disarm_ms = now_exch_ms if old is None else max(old, now_exch_ms)
                    self._changes["AI_NONE"] = ArmingChange(now_exch_ms, None, "AI_NONE")
                self._last_ai_none = True
            elif healthy:
                self._last_ai_none = False
            if not healthy:
                return NotCovered(CoverageMiss.DISARM_ALL)
            if (
                lineage_id in self._fast
                and self._fast_until_ms is not None
                and now_exch_ms < self._fast_until_ms
            ):
                return NotCovered(CoverageMiss.DISARMED)
            barriers = (
                barrier
                for barrier in (self._sheet_disarm_ms, self._forced_disarm_ms)
                if barrier is not None
            )
            if any(now_exch_ms < barrier for barrier in barriers):
                return NotCovered(CoverageMiss.DISARM_ALL)
            return coverage(
                self._fragments(lineage_id, symbol, family, cluster, now_exch_ms),
                catalogue=self._catalogue,
                lineage_id=lineage_id,
                symbol=symbol,
                side=side,
                now_exch_ms=now_exch_ms,
                family=family,
                cluster=cluster,
                params=self._params,
            )

    def snapshot(self) -> ArmingBookSnapshot:
        with self._lock:
            sheets = tuple(
                sorted(self._seen.values(), key=lambda x: (x.decided_at_exch_ms, x.arm_id))
            )
            observed = (
                barrier
                for barrier in (self._sheet_disarm_ms, self._forced_disarm_ms)
                if barrier is not None
            )
            return ArmingBookSnapshot(sheets, max(observed, default=None), self._fast_until_ms)

    @classmethod
    def restore(
        cls,
        snapshot: ArmingBookSnapshot,
        *,
        catalogue: Collection[str],
        fast_lineages: Collection[str],
        params: ArmingParams,
        limits: ArmingBookLimits,
        health: AiHealthPort,
        now_exch_ms: int,
    ) -> "ArmingBook":
        """Rebuild bounded original state; fresh health is still read at each query.

        This does not install a service or certify S11/hub readiness. The real PlanBook
        recovery gate and durable checkpoint source remain composition obligations.
        """
        _time(now_exch_ms)
        if not isinstance(snapshot, ArmingBookSnapshot):
            raise TypeError("an immutable arming snapshot is required")
        if type(snapshot.sheets) is not tuple:
            raise TypeError("an immutable arming snapshot is required")
        if snapshot.forced_disarm_ms is not None:
            _time(snapshot.forced_disarm_ms)
        until = snapshot.fast_block_until_ms
        if until is not None and (
            type(until) is not int or not 0 < until <= MAX_INT64 + _UTC_DAY_MS
        ):
            raise ValueError("invalid saved FAST restriction")
        result = cls(
            catalogue=catalogue,
            fast_lineages=fast_lineages,
            params=params,
            limits=limits,
            health=health,
        )
        for sheet in snapshot.sheets:
            if not isinstance(sheet, ArmingSheet):
                raise TypeError("snapshot sheets must use the native record")
            outcome = result.ingest(arming_record(sheet), now_exch_ms=now_exch_ms)
            if not outcome.accepted:
                raise ValueError(f"snapshot arming refused: {outcome.code.value}")
        result._forced_disarm_ms = snapshot.forced_disarm_ms
        result._fast_until_ms = until
        result._changes.clear()
        return result
