"""OP12 rule-candidate materialization and lifecycle in the existing Core plans package.

No market delivery, clocks, I/O, worker, RiskGate, journal or intake lives here.
The caller supplies original setup identity/time and the current adaptation set.
PAPER rechecks the injected ArmingBook on every access; virtual books never call it.
PlanBook still owns feasibility/capacity, durable admission, pins and dispatch.
"""

from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Protocol

from trader_domain.arming import Authority, NotCovered
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import AdaptationSet, ParamSpec
from trader_domain.plan_records import (
    RuleReason,
    RuleRecord,
    RuleRefusal,
    RuleRequest,
    RuleStatus,
)
from trader_domain.plan_vocab import is_lineage_id
from trader_domain.risk_intent import RiskBook
from trader_domain.rule_materialize import check_rule_moment as _moment
from trader_domain.rule_materialize import prepare_rule
from trader_domain.rule_materialize import terminal_rule as _terminal

RESTART_GAP_MS = 120_000
"""Closing OP11-RESTART / P19 FN25-S13b: a gap over120s invalidates pre-gap plans."""


class CoverageReader(Protocol):
    """The original synchronous ArmingBook read, including AI/FAST restrictions."""

    def coverage(
        self,
        *,
        lineage_id: str,
        symbol: str,
        side: PositionDirection,
        now_exch_ms: int,
        family: str,
        cluster: str,
    ) -> Authority | NotCovered: ...


def _covers_original(current: Authority, original: Authority) -> bool:
    """A wider same binding may preserve the old narrower record, never renew it."""
    return (
        current.arm_id == original.arm_id
        and current.scope_kind is original.scope_kind
        and current.scope_value == original.scope_value
        and current.size_factor >= original.size_factor
        and current.valid_until_ms >= original.valid_until_ms
    )


class RuleBook:
    """One loop-owned bounded candidate registry, not a financial-admission book.

    registrations is the composition-owned code binding table, frozen on construction;
    a request/wire cannot supply different numeric policy or add a catalogue lineage.
    max_records is an explicit caller allocation, including terminal identity
    tombstones. There is no automatic eviction/retention timer or guessed default.
    records() is historical inspection only; prepare()/candidates() recheck current
    adaptation and actual coverage before returning any usable candidate. A full
    OP12 catalogue and OP11 financial/durable admission remain separate consumers.
    """

    def __init__(
        self,
        *,
        coverage: CoverageReader,
        max_records: int,
        registrations: Mapping[str, tuple[ParamSpec, ...]],
    ) -> None:
        if type(max_records) is not int or max_records < 1:
            raise ValueError("max_records must be a positive int")
        fixed: dict[str, tuple[ParamSpec, ...]] = {}
        for lineage, specs in registrations.items():
            if not is_lineage_id(lineage):
                raise ValueError("registered lineage has the original catalogue grammar")
            names = tuple(item.name for item in specs)
            if names != tuple(sorted(set(names))):
                raise ValueError("registered numeric bindings are unique in name order")
            fixed[lineage] = tuple(specs)
        self._registrations = MappingProxyType(fixed)
        self._coverage = coverage
        self._max_records = max_records
        self._records: dict[tuple[RiskBook, str], RuleRecord] = {}

    def records(self) -> tuple[RuleRecord, ...]:
        """Immutable inspection snapshots; not current permissions or ready plans."""
        return tuple(
            self._records[key]
            for key in sorted(self._records, key=lambda key: (key[0].value, key[1]))
        )

    def _authority(
        self, request: RuleRequest, existing: RuleRecord | None, now: int
    ) -> Authority | RuleRefusal | None:
        if request.book in (RiskBook.SIMULATION, RiskBook.BACKTEST):
            return None
        covered = self._coverage.coverage(
            lineage_id=request.plan.lineage_id,
            symbol=request.plan.symbol,
            side=request.plan.side,
            now_exch_ms=now,
            family=request.family,
            cluster=request.cluster,
        )
        if isinstance(covered, NotCovered):
            return RuleRefusal(reason=RuleReason.NO_AUTHORITY, coverage_miss=covered.reason)
        if covered.valid_until_ms <= max(now, request.plan.activated_at_ms):
            return RuleRefusal(reason=RuleReason.AUTHORITY_CHANGED)
        if existing is not None and (
            existing.authority is None or not _covers_original(covered, existing.authority)
        ):
            return RuleRefusal(reason=RuleReason.AUTHORITY_CHANGED)
        return covered

    def prepare(
        self,
        request: RuleRequest,
        *,
        manifest: AdaptationSet,
        now_exch_ms: int,
    ) -> RuleRecord | RuleRefusal:
        """Delegate the original pure preparation; this Core registry applies its write."""
        outcome = prepare_rule(
            request,
            manifest=manifest,
            now_exch_ms=now_exch_ms,
            registrations=self._registrations.get(request.plan.lineage_id),
            existing=self._records.get((request.book, request.origin_id)),
            records=tuple(self._records.values()),
            max_records=self._max_records,
            authority=self._authority,
        )
        if outcome.stored is not None:
            original = outcome.stored.request
            self._records[original.book, original.origin_id] = outcome.stored
        return outcome.result

    def candidates(self, *, manifest: AdaptationSet, now_exch_ms: int) -> tuple[RuleRecord, ...]:
        """Freshly recheck before exposure, including after restore; no cached pass."""
        _moment(now_exch_ms, "now_exch_ms")
        found: list[RuleRecord] = []
        for record in self.records():
            if record.status is not RuleStatus.CANDIDATE:
                continue
            result = self.prepare(record.request, manifest=manifest, now_exch_ms=now_exch_ms)
            if (
                isinstance(result, RuleRecord)
                and now_exch_ms >= result.request.plan.activated_at_ms
            ):
                found.append(result)
        return tuple(found)

    def invalidate(self, *, book: RiskBook, origin_id: str) -> bool:
        """Record the caller's explicit cancellation, without changing the request."""
        if type(book) is not RiskBook:
            raise TypeError("book must be a native RiskBook")
        key = book, origin_id
        record = self._records.get(key)
        if record is None or record.status is not RuleStatus.CANDIDATE:
            return False
        self._records[key] = _terminal(
            record, RuleStatus.INVALIDATED, RuleReason.CALLER_INVALIDATED
        )
        return True

    def _check_restored_ids(self, incoming: Mapping[tuple[RiskBook, str], RuleRecord]) -> None:
        origins: dict[tuple[RiskBook, str], str] = {}
        for record in (*self._records.values(), *incoming.values()):
            identity = record.request.book, record.admitted.plan_id
            previous = origins.setdefault(identity, record.request.origin_id)
            if previous != record.request.origin_id:
                raise ValueError("restore has duplicate canonical plan identities")

    def restore(
        self,
        records: Sequence[RuleRecord],
        *,
        now_exch_ms: int,
        restart_gap_ms: int,
    ) -> None:
        """Restore atomically for inspection; no candidate is returned or financially admitted.

        Expiry is sticky. Closing OP11-RESTART invalidates remaining pre-gap
        candidates over120s. Every later candidates() call reads current adaptation
        and actual ArmingBook coverage; stored Authority is never a restart pass.
        """
        _moment(now_exch_ms, "now_exch_ms")
        _moment(restart_gap_ms, "restart_gap_ms")
        incoming: dict[tuple[RiskBook, str], RuleRecord] = {}
        for record in records:
            key = record.request.book, record.request.origin_id
            previous = incoming.get(key, self._records.get(key))
            if previous is not None and previous != record:
                raise ValueError("restore has conflicting records for one origin")
            incoming[key] = record
        if len(self._records.keys() | incoming.keys()) > self._max_records:
            raise ValueError("restore exceeds the explicit record allocation")
        self._check_restored_ids(incoming)
        staged: dict[tuple[RiskBook, str], RuleRecord] = {}
        for key, record in incoming.items():
            result = record
            if record.status is RuleStatus.CANDIDATE:
                if restart_gap_ms > RESTART_GAP_MS:
                    result = _terminal(record, RuleStatus.INVALIDATED, RuleReason.RESTART_GAP)
                elif now_exch_ms >= record.effective_until_ms:
                    result = _terminal(record, RuleStatus.EXPIRED, RuleReason.EXPIRED)
            staged[key] = result
        self._records.update(staged)
