"""Original OP12 rule preparation, extracted from Core RuleBook without another engine.

The caller owns its bounded registry and original code registrations. This pure
function returns the exact result and optional registry write; it performs no I/O,
clock read or registry mutation. PAPER keeps its actual covering-authority port;
SIMULATION/BACKTEST never call that port or synthesize a live grant. Candidate
materialization remains syntax/adaptation DATA, never financial admission.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, cast

from trader_domain.arming import Authority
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
from trader_domain.plan_vocab import PlanAction, PlanOrigin, PlanRefusal, admit_plan
from trader_domain.risk_intent import RiskBook


class RuleAuthorityReader(Protocol):
    """The original Core authority resolution, including current PAPER rechecks."""

    def __call__(
        self, request: RuleRequest, existing: RuleRecord | None, now: int
    ) -> Authority | RuleRefusal | None: ...


@dataclass(frozen=True, slots=True)
class RulePreparation:
    result: RuleRecord | RuleRefusal
    stored: RuleRecord | None


def check_rule_moment(value: int, name: str) -> None:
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


def terminal_rule(record: RuleRecord, status: RuleStatus, reason: RuleReason) -> RuleRecord:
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


def _reject(existing: RuleRecord | None, refusal: RuleRefusal) -> RulePreparation:
    stored = (
        None
        if existing is None
        else terminal_rule(
            existing,
            RuleStatus.INVALIDATED,
            RuleReason.AUTHORITY_CHANGED
            if refusal.reason is RuleReason.NO_AUTHORITY
            else refusal.reason,
        )
    )
    return RulePreparation(refusal, stored)


def _expired(request: RuleRequest, now: int) -> RuleRecord:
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


def _registration_refusal(
    request: RuleRequest, registrations: tuple[ParamSpec, ...] | None
) -> RuleRefusal | None:
    if registrations is None:
        return RuleRefusal(reason=RuleReason.UNREGISTERED_LINEAGE)
    if request.registrations != registrations:
        return RuleRefusal(reason=RuleReason.REGISTRATION_MISMATCH)
    return None


def _prior_refusal(
    request: RuleRequest,
    existing: RuleRecord | None,
    now: int,
    registrations: tuple[ParamSpec, ...] | None,
    records: Sequence[RuleRecord],
    max_records: int,
) -> RulePreparation | None:
    if existing is not None and not _same_origin(existing.request, request):
        return RulePreparation(RuleRefusal(reason=RuleReason.ORIGIN_CONFLICT), None)
    if existing is not None and existing.status is not RuleStatus.CANDIDATE:
        return RulePreparation(RuleRefusal(reason=cast("RuleReason", existing.reason)), None)
    refused = _registration_refusal(request, registrations) or _request_refusal(request)
    if refused is not None:
        return _reject(existing, refused)
    if existing is None and len(records) >= max_records:
        return RulePreparation(RuleRefusal(reason=RuleReason.CAPACITY), None)
    until = request.plan.valid_until_ms if existing is None else existing.effective_until_ms
    if now >= until:
        stored = (
            _expired(request, now)
            if existing is None
            else terminal_rule(existing, RuleStatus.EXPIRED, RuleReason.EXPIRED)
        )
        return RulePreparation(RuleRefusal(reason=RuleReason.EXPIRED), stored)
    return None


def _materialize(
    request: RuleRequest,
    *,
    manifest: AdaptationSet,
    bound: CellBinding,
    authority: Authority | None,
    now: int,
    records: Sequence[RuleRecord],
) -> RulePreparation:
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
        for other in records
    ):
        return RulePreparation(RuleRefusal(reason=RuleReason.ORIGIN_CONFLICT), None)
    return RulePreparation(record, record)


def prepare_rule(  # noqa: PLR0913 -- Exact original fixed registry, state, clock and authority ports.
    request: RuleRequest,
    *,
    manifest: AdaptationSet,
    now_exch_ms: int,
    registrations: tuple[ParamSpec, ...] | None,
    existing: RuleRecord | None,
    records: Sequence[RuleRecord],
    max_records: int,
    authority: RuleAuthorityReader | None = None,
) -> RulePreparation:
    """Run original preparation once; caller applies only the returned registry write.

    The authority callback is the original Core PAPER port, not an admission flag.
    BACKTEST/SIMULATION have no covering Authority and never invoke that port.
    """
    check_rule_moment(now_exch_ms, "now_exch_ms")
    refused = _prior_refusal(request, existing, now_exch_ms, registrations, records, max_records)
    if refused is not None:
        return refused
    bound = _binding(request, manifest)
    if isinstance(bound, RuleRefusal):
        return _reject(existing, bound)
    if existing is not None and existing.cell != bound:
        return _reject(existing, RuleRefusal(reason=RuleReason.ADAPTATION_CHANGED))
    covering: Authority | RuleRefusal | None = None
    if request.book is RiskBook.PAPER:
        if authority is None:
            raise TypeError("PAPER preparation requires its original authority port")
        covering = authority(request, existing, now_exch_ms)
        if not isinstance(covering, Authority | RuleRefusal):
            raise TypeError("PAPER authority port returns its current Authority or RuleRefusal")
    if isinstance(covering, RuleRefusal):
        return _reject(existing, covering)
    if existing is not None:
        return RulePreparation(existing, None)
    return _materialize(
        request,
        manifest=manifest,
        bound=bound,
        authority=covering,
        now=now_exch_ms,
        records=records,
    )
