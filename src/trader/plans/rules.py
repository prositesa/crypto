"""OP12 rule-candidate materialization and lifecycle in the existing Core plans package.

No market delivery, clocks, I/O, worker, RiskGate, journal or intake lives here.
The caller supplies original setup identity/time and the current adaptation set.
PAPER rechecks the injected ArmingBook on every access; virtual books never call it.
PlanBook still owns feasibility/capacity, durable admission, pins and dispatch.
"""

from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Protocol, cast

from trader_domain.arming import Authority, NotCovered
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import AdaptationSet, CellBinding, ParamSpec, RuleState
from trader_domain.learn_view import AdaptView, ManifestView
from trader_domain.plan_records import (
    RuleReason,
    RuleRecord,
    RuleRefusal,
    RuleRequest,
    RuleStatus,
    evidence_for,
)
from trader_domain.plan_vocab import PlanAction, PlanOrigin, PlanRefusal, admit_plan, is_lineage_id
from trader_domain.risk_intent import RiskBook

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


def _moment(value: int, name: str) -> None:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a non-negative int")


def _same_origin(left: RuleRequest, right: RuleRequest) -> bool:
    """Idempotency concerns functional inputs, not later version-results annotations."""
    return (
        left.origin_id == right.origin_id
        and left.book is right.book
        and left.plan == right.plan
        and left.cell == right.cell
        and left.family == right.family
        and left.cluster == right.cluster
        and left.registrations == right.registrations
        and (
            left.version.rule_version_id,
            left.version.lineage_id,
            left.version.release_id,
            left.version.spec_hash,
            left.version.params,
        )
        == (
            right.version.rule_version_id,
            right.version.lineage_id,
            right.version.release_id,
            right.version.spec_hash,
            right.version.params,
        )
    )


def _terminal(record: RuleRecord, status: RuleStatus, reason: RuleReason) -> RuleRecord:
    return RuleRecord(
        request=record.request,
        effective_until_ms=record.effective_until_ms,
        prepared_at_ms=record.prepared_at_ms,
        adapt_set_id=record.adapt_set_id,
        cell=record.cell,
        authority=record.authority,
        status=status,
        reason=reason,
        evidence=record.evidence,
    )


def _request_refusal(request: RuleRequest) -> RuleRefusal | None:
    if (
        request.plan.origin not in (PlanOrigin.RULE, PlanOrigin.FAST)
        or request.plan.action is not PlanAction.ENTRY
    ):
        return RuleRefusal(reason=RuleReason.PLAN_KIND)
    if (
        request.plan.rv != request.version.rule_version_id
        or request.plan.lineage_id != request.version.lineage_id
    ):
        return RuleRefusal(reason=RuleReason.VERSION_MISMATCH)
    if request.cell.lineage_id != request.plan.lineage_id:
        return RuleRefusal(reason=RuleReason.CELL_MISMATCH)
    admitted = admit_plan(request.plan)
    if isinstance(admitted, PlanRefusal):
        return RuleRefusal(reason=RuleReason.PLAN_INVALID, plan_faults=admitted.faults)
    return _parameter_refusal(request)


def _parameter_refusal(request: RuleRequest) -> RuleRefusal | None:
    values = {item.name: item.value for item in request.version.params}
    for registration in request.registrations:
        if registration.name not in values:
            return RuleRefusal(reason=RuleReason.PARAMETER_MISSING)
        if not registration.contains(values[registration.name]):
            return RuleRefusal(reason=RuleReason.PARAMETER_VALUE)
    return None


def _binding(request: RuleRequest, manifest: AdaptationSet) -> CellBinding | RuleRefusal:
    view: AdaptView = ManifestView(manifest=manifest, book=request.book)
    selected = view.version(request.plan.lineage_id, request.book)
    if selected is None:
        return RuleRefusal(reason=RuleReason.VERSION_UNAVAILABLE)
    if selected != request.version.rule_version_id:
        return RuleRefusal(reason=RuleReason.VERSION_MISMATCH)
    found = view.state(request.cell)
    if found is None:
        return RuleRefusal(reason=RuleReason.CELL_UNAVAILABLE)
    if (
        found.state in (RuleState.OFF, RuleState.RETIRED)
        or found.m_state == 0
        or found.m_regime == 0
    ):
        return RuleRefusal(reason=RuleReason.CELL_INACTIVE)
    return found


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

    def _reject(self, existing: RuleRecord | None, refusal: RuleRefusal) -> RuleRefusal:
        if existing is not None:
            self._records[existing.request.book, existing.request.origin_id] = _terminal(
                existing,
                RuleStatus.INVALIDATED,
                RuleReason.AUTHORITY_CHANGED
                if refusal.reason is RuleReason.NO_AUTHORITY
                else refusal.reason,
            )
        return refusal

    def _expired(self, request: RuleRequest, now: int) -> RuleRecord:
        """Latch even a first observed expiry without inventing adaptation/authority."""
        return RuleRecord(
            request=request,
            effective_until_ms=request.plan.valid_until_ms,
            prepared_at_ms=now,
            adapt_set_id=None,
            cell=None,
            authority=None,
            status=RuleStatus.EXPIRED,
            reason=RuleReason.EXPIRED,
            evidence=evidence_for(request.book),
        )

    def _registration_refusal(self, request: RuleRequest) -> RuleRefusal | None:
        fixed = self._registrations.get(request.plan.lineage_id)
        if fixed is None:
            return RuleRefusal(reason=RuleReason.UNREGISTERED_LINEAGE)
        if request.registrations != fixed:
            return RuleRefusal(reason=RuleReason.REGISTRATION_MISMATCH)
        return None

    def _prior_refusal(
        self, request: RuleRequest, existing: RuleRecord | None, now: int
    ) -> RuleRefusal | None:
        if existing is not None and not _same_origin(existing.request, request):
            return RuleRefusal(reason=RuleReason.ORIGIN_CONFLICT)
        if existing is not None and existing.status is not RuleStatus.CANDIDATE:
            return RuleRefusal(reason=cast("RuleReason", existing.reason))
        refused = self._registration_refusal(request) or _request_refusal(request)
        if refused is not None:
            return self._reject(existing, refused)
        if existing is None and len(self._records) >= self._max_records:
            return RuleRefusal(reason=RuleReason.CAPACITY)
        until = request.plan.valid_until_ms if existing is None else existing.effective_until_ms
        if now >= until:
            self._records[request.book, request.origin_id] = (
                self._expired(request, now)
                if existing is None
                else _terminal(existing, RuleStatus.EXPIRED, RuleReason.EXPIRED)
            )
            return RuleRefusal(reason=RuleReason.EXPIRED)
        return None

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
        """Materialize once or freshly recheck the SAME immutable original request."""
        _moment(now_exch_ms, "now_exch_ms")
        key = request.book, request.origin_id
        existing = self._records.get(key)
        refused = self._prior_refusal(request, existing, now_exch_ms)
        if refused is not None:
            return refused
        bound = _binding(request, manifest)
        if isinstance(bound, RuleRefusal):
            return self._reject(existing, bound)
        if existing is not None and existing.cell != bound:
            return self._reject(existing, RuleRefusal(reason=RuleReason.ADAPTATION_CHANGED))
        authority = self._authority(request, existing, now_exch_ms)
        if isinstance(authority, RuleRefusal):
            return self._reject(existing, authority)
        if existing is not None:
            return existing
        return self._materialize(
            request, manifest=manifest, bound=bound, authority=authority, now=now_exch_ms
        )

    def _materialize(
        self,
        request: RuleRequest,
        *,
        manifest: AdaptationSet,
        bound: CellBinding,
        authority: Authority | None,
        now: int,
    ) -> RuleRecord | RuleRefusal:
        until = request.plan.valid_until_ms
        effective = until if authority is None else min(until, authority.valid_until_ms)
        record = RuleRecord(
            request=request,
            effective_until_ms=effective,
            prepared_at_ms=now,
            adapt_set_id=manifest.adapt_set_id,
            cell=bound,
            authority=authority,
            status=RuleStatus.CANDIDATE,
            reason=None,
            evidence=evidence_for(request.book),
        )
        if any(
            other.request.book is request.book and other.admitted.plan_id == record.admitted.plan_id
            for other in self._records.values()
        ):
            return RuleRefusal(reason=RuleReason.ORIGIN_CONFLICT)
        self._records[request.book, request.origin_id] = record
        return record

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
