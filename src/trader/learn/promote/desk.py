"""Core PromotionDesk over original owner evidence and the original FULL repository.

The desk never reevaluates LAB/PAPER gates or champion statistics. Missing original
owners are durable HOLD DATA, including the cold case without an invented initial
allocation. The injected ports are mandatory; UnwiredPromotionOwners admits nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

from trader.learn.promote.approval_effect import approved_effect_operation_id
from trader.learn.promote.desk_sources import (
    ComparisonBasis,
    CurrentOwnerReceipt,
    DeskOwnerFacts,
    EffectivePolicy,
    ForwardFamily,
    ForwardStageEvidence,
    MissingOwner,
    OwnerReceipt,
    PromotionOwnerPorts,
    RegisteredStrategy,
    RiskOwnerFacts,
)
from trader.learn.promote.interval_source import (
    PromotionIntervalContext,
    PromotionIntervalSource,
    VerifiedPromotionInterval,
)
from trader.learn.promote.lab_source import LabSourceContext, load_lab_gate
from trader.learn.promote.models import (
    AllocationPolicy,
    CoreAllocationData,
    CoreAuditOwnerSource,
    CoreEvaluationContext,
    CorePromotionEvaluation,
    CorePromotionUnavailable,
    CriterionRecord,
    CurrentOwnerEvidence,
    ObserveStartInput,
    PolicyEntry,
    PolicyPin,
    PromotionBundleDecision,
    PromotionCommand,
    PromotionDecision,
    PromotionInput,
    PromotionNiche,
    PromotionParticipantChange,
    PromotionSnapshot,
    PromotionState,
    PromotionUnavailable,
    SourceDocument,
    SourceKind,
    SourceReference,
)
from trader.learn.promote.paper_source import PaperGateSource, PaperSourceContext, load_paper_gate
from trader.learn.promote.policy_values import criterion_policy_values
from trader_domain.lab_gate_report import LabGateStatus
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.promo_alloc import (
    AllocPolicy,
    Placement,
    ShareView,
    alloc_policy_from_values,
    loss_event_hold,
    share_in_force,
    within_live_share_bound,
)
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import DeskVerdict, EvaluationTrigger
from trader_domain.promo_gate import (
    GateRefusal,
    PromoGateError,
    PromoPolicy,
    RowOutcome,
    e_bh,
    policy_from_values,
)
from trader_domain.promo_pin import (
    EffectiveValues,
    PolicyValue,
    counts_toward_persistence,
    demotion_pin,
    effective_values,
)
from trader_domain.promo_stage import (
    LIVE_TIERS,
    LiveSubState,
    MoveFacts,
    Stage,
    canonical_stage,
    probation_status,
    upward_move,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Literal

    from trader.learn.promote.desk_sources import LiveAllocationPlan
    from trader.learn.promote.models import StoredPromotionResult
    from trader.store.connection import WriterConnection
    from trader.store.repos.promotion import PromotionRepository
    from trader_domain.promo_stage import MoveDecision

_SHA256_HEX_LENGTH = 64


class CoreDeskSourceError(ValueError):
    """An actual owner/source association is inconsistent; no result hides this error."""


@dataclass(frozen=True, slots=True)
class _Policy:
    effective: EffectiveValues
    native: PromoPolicy
    allocation: AllocPolicy | None
    source: EffectivePolicy
    min_n_floor: int


@dataclass(frozen=True, slots=True)
class _Evaluation:
    request: PromotionCommand
    snapshot: PromotionSnapshot
    sources: tuple[SourceDocument, ...]
    owners: DeskOwnerFacts
    now_ns: int
    operation: _Operation
    policy: _Policy | None = None
    interval: VerifiedPromotionInterval | None = None


@dataclass(frozen=True, slots=True)
class _Operation:
    desk: CorePromotionDesk
    operation_id: str
    deadline_ns: int

    def __call__(
        self,
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionCommand,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision | PromotionUnavailable:
        return self.desk.decide(writer, snapshot, request, sources, self)


def _row(name: str, *, met: bool) -> CriterionRecord:
    return CriterionRecord(
        name=name,
        required=True,
        floor_applied=False,
        observed=None,
        bound=None,
        outcome=RowOutcome.PASSED if met else RowOutcome.FAILED,
    )


def _values(entries: tuple[PolicyEntry, ...]) -> dict[str, PolicyValue]:
    result = {entry.key: entry.native() for entry in entries}
    if len(result) != len(entries):
        raise CoreDeskSourceError("PROMOTION_POLICY_PROJECTION_DUPLICATE_KEY")
    return result


def _duration(values: Mapping[str, PolicyValue], key: str) -> Decimal:
    value = values.get(key)
    if (
        type(value) is not Decimal
        or not value.is_finite()
        or value < 0
        or value != value.to_integral_value()
    ):
        raise CoreDeskSourceError("SYS.POLICY_INCOMPLETE")
    return value


def _independent_floor(value: object) -> int:
    if type(value) is not int or value < 1:
        raise CoreDeskSourceError("SYS.POLICY_INCOMPLETE")
    return value


def _sample_passes(count: Decimal | None, policy: _Policy) -> bool:
    return count is not None and count.is_finite() and count >= policy.min_n_floor


def _candidate_sample_passes(paper: PaperGateSource, policy: _Policy) -> bool:
    facts = paper.artifact.facts
    return facts is not None and _sample_passes(facts.n_eff, policy)


def _document(reference: SourceReference, evaluation: _Evaluation) -> SourceDocument:
    for source in evaluation.sources:
        if source.reference == reference:
            return source
    raise CoreDeskSourceError("PROMOTION_OWNER_SOURCE_NOT_REQUESTED")


def _receipt(receipt: OwnerReceipt, kind: SourceKind, evaluation: _Evaluation) -> None:
    if receipt.reference.kind is not kind:
        raise CoreDeskSourceError("PROMOTION_OWNER_SOURCE_KIND_MISMATCH")
    _document(receipt.reference, evaluation)
    if receipt.observed_utc_ns > evaluation.request.recorded_ns:
        raise CoreDeskSourceError("PROMOTION_OWNER_NOT_AVAILABLE_AS_OF")


def _current(receipt: CurrentOwnerReceipt, kind: SourceKind, evaluation: _Evaluation) -> bool:
    # A native kind/namespace belongs to its actual owner's codec, not the Core enum.
    if (
        isinstance(receipt.source, CoreAuditOwnerSource)
        and receipt.source.reference.kind is not kind
    ):
        raise CoreDeskSourceError("PROMOTION_CURRENT_OWNER_SOURCE_KIND_MISMATCH")
    return (
        receipt.deadline_ns == evaluation.operation.deadline_ns
        and evaluation.operation.desk.repository.clock.monotonic_ns() < receipt.deadline_ns
        and receipt.freshness == "CURRENT"
        and bool(receipt.source_clock_ref)
    )


def _target(request: PromotionCommand) -> Stage:
    if isinstance(request, ObserveStartInput):
        return Stage.OBSERVE
    return {
        Gate.LAB_TO_PAPER: Stage.PAPER,
        Gate.OBSERVE_TO_PAPER: Stage.PAPER,
        Gate.PAPER_TO_SHADOW: Stage.SHADOW,
        Gate.SHADOW_TO_CONTROLLED_LIVE: Stage.CONTROLLED_LIVE,
        Gate.CONTROLLED_LIVE_TO_FULL_LIVE: Stage.CONTROLLED_LIVE,
    }[request.gate]


def _basis(source: PaperGateSource) -> ComparisonBasis | None:
    window, bindings = source.artifact.window, source.artifact.bindings
    start, end = window.from_utc_ns, window.through_utc_ns
    fill, calibration = bindings.fill_model_version, bindings.calibration_version
    sampling, calendar, units = (
        bindings.sampling_convention,
        bindings.calendar_convention,
        bindings.unit_convention,
    )
    if (
        start is None
        or end is None
        or fill is None
        or calibration is None
        or sampling is None
        or calendar is None
        or units is None
    ):
        return None
    return ComparisonBasis(
        start,
        end,
        bindings.cost_model_version,
        fill,
        calibration,
        sampling,
        calendar,
        units,
        bindings.champion_ref,
    )


def _conventions(basis: ComparisonBasis) -> tuple[str | None, ...]:
    """Comparable conventions across stages; each stage retains its own actual window."""
    return (
        basis.cost_model_version,
        basis.fill_model_version,
        basis.calibration_version,
        basis.sampling_convention,
        basis.calendar_convention,
        basis.unit_convention,
        basis.champion_ref,
    )


class CorePromotionDesk:
    """A synchronous evidence consumer; repository methods retain the actual transaction."""

    def __init__(
        self,
        repository: PromotionRepository,
        owners: PromotionOwnerPorts,
        *,
        interval_source: PromotionIntervalSource | None = None,
    ) -> None:
        if interval_source is not None and interval_source.promotions is not repository:
            raise CoreDeskSourceError("PROMOTION_INTERVAL_SAME_REPOSITORY_REQUIRED")
        self.repository, self.owners, self.interval_source = repository, owners, interval_source

    async def evaluate(
        self,
        request: PromotionInput,
        *,
        operation_id: str,
        expected_revision: int,
        expected_niche_revision: int,
        deadline_ns: int,
    ) -> StoredPromotionResult:
        return await self.repository.evaluate(
            request,
            operation_id=operation_id,
            expected_revision=expected_revision,
            expected_niche_revision=expected_niche_revision,
            evaluator=_Operation(self, operation_id, deadline_ns),
            deadline_ns=deadline_ns,
            interval_source=self.interval_source.schedules
            if request.trigger is EvaluationTrigger.EVAL_INTERVAL
            and self.interval_source is not None
            else None,
        )

    async def start_observe(
        self,
        request: ObserveStartInput,
        *,
        operation_id: str,
        expected_revision: int,
        expected_niche_revision: int,
        deadline_ns: int,
    ) -> StoredPromotionResult:
        return await self.repository.start_observe(
            request,
            operation_id=operation_id,
            expected_revision=expected_revision,
            expected_niche_revision=expected_niche_revision,
            evaluator=_Operation(self, operation_id, deadline_ns),
            deadline_ns=deadline_ns,
        )

    def decide(
        self,
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionCommand,
        sources: tuple[SourceDocument, ...],
        operation: _Operation,
    ) -> PromotionDecision | PromotionUnavailable:
        owners = self.owners.read(
            writer,
            snapshot,
            request,
            sources,
            operation_id=operation.operation_id,
            deadline_ns=operation.deadline_ns,
        )
        evaluation = _Evaluation(
            request, snapshot, sources, owners, self.repository.clock.now_utc_ns(), operation
        )
        if request.trigger is EvaluationTrigger.EVAL_INTERVAL:
            source = self.interval_source
            if source is None or not isinstance(request, PromotionInput):
                return self._hold(
                    evaluation,
                    "EVAL_INTERVAL_SOURCE_REQUIRED",
                    ("ORIGINAL_EVAL_INTERVAL_PRODUCER",),
                )
            if self._approval(evaluation):
                # Only the original native approval owner can establish this
                # effect. Its old EVAL publication is static evidence, not a new
                # persistence count. A pae_ string grants no exception.
                missing_interval = source.historical_pending(
                    writer, request, deadline_ns=operation.deadline_ns
                )
                if missing_interval is not None:
                    return self._hold(
                        evaluation, "EVAL_INTERVAL_SOURCE_UNAVAILABLE", (missing_interval.name,)
                    )
            else:
                interval = source.verify_pending(
                    writer,
                    snapshot,
                    request,
                    operation_id=operation.operation_id,
                    deadline_ns=operation.deadline_ns,
                )
                if isinstance(interval, MissingOwner):
                    return self._hold(
                        evaluation, "EVAL_INTERVAL_SOURCE_UNAVAILABLE", (interval.name,)
                    )
                evaluation = replace(evaluation, interval=interval)
        required = (owners.registry, owners.policy, owners.family) + (
            () if isinstance(request, ObserveStartInput) else (owners.risk,)
        )
        missing = tuple(sorted({item.name for item in required if isinstance(item, MissingOwner)}))
        if missing:
            return self._hold(evaluation, "PROMOTION_OWNERS_UNAVAILABLE", missing)
        registry, policy_source, family = (
            owners.registry,
            owners.policy,
            owners.family,
        )
        if (
            isinstance(registry, MissingOwner)
            or isinstance(policy_source, MissingOwner)
            or isinstance(family, MissingOwner)
        ):
            raise CoreDeskSourceError("PROMOTION_REQUIRED_OWNER_UNAVAILABLE")
        self._associate(evaluation, registry, policy_source, family)
        try:
            policy = self._policy(evaluation, policy_source)
        except (PromoGateError, CoreDeskSourceError) as error:
            incomplete = (
                error.code is GateRefusal.POLICY_INCOMPLETE
                if isinstance(error, PromoGateError)
                else str(error) == "SYS.POLICY_INCOMPLETE"
            )
            if not incomplete:
                raise
            return self._hold(evaluation, "SYS.POLICY_INCOMPLETE", ("EFFECTIVE_POLICY_OWNER",))
        return self._qualified(replace(evaluation, policy=policy), registry, family)

    def _qualified(
        self,
        evaluation: _Evaluation,
        registry: RegisteredStrategy,
        family: ForwardFamily,
    ) -> PromotionDecision | PromotionUnavailable:
        policy = evaluation.policy
        if policy is None:
            raise CoreDeskSourceError("PROMOTION_REQUIRED_POLICY_UNAVAILABLE")
        policy_source = policy.source
        if criterion_policy_values(
            _values(policy_source.producer_values)
        ) != criterion_policy_values(policy.effective.values):
            return self._hold(
                evaluation, "EFFECTIVE_POLICY_EVIDENCE_REQUIRED", ("POLICY_PROJECTION",)
            )
        state, niche = self._initial(evaluation, registry, policy, family)
        risk = evaluation.owners.risk
        if (
            isinstance(evaluation.request, PromotionInput)
            and not isinstance(risk, MissingOwner)
            and risk.niche_id != evaluation.request.niche_id
        ):
            raise CoreDeskSourceError("PROMOTION_OWNER_IDENTITIES_DIFFER")
        try:
            if isinstance(evaluation.request, ObserveStartInput):
                return self._observe(evaluation, state, niche, policy)
            if isinstance(risk, MissingOwner):
                return self._hold(evaluation, "PROMOTION_OWNERS_UNAVAILABLE", (risk.name,))
            if (
                not _current(risk.receipt, SourceKind.RISK, evaluation)
                or risk.status is not ReadinessStatus.PASS
            ):
                return self._hold(
                    evaluation, "FRESH_RISK_EVIDENCE_REQUIRED", ("FRESH_P6_RISK_OWNER",)
                )
            return self._gate(evaluation, state, niche, policy, registry, family, risk)
        except CoreDeskSourceError as error:
            if str(error) != "SYS.POLICY_INCOMPLETE":
                raise
            return self._hold(evaluation, "SYS.POLICY_INCOMPLETE", ("EFFECTIVE_POLICY_OWNER",))

    @staticmethod
    def _associate(
        evaluation: _Evaluation,
        registry: RegisteredStrategy,
        policy: EffectivePolicy,
        family: ForwardFamily,
    ) -> None:
        request = evaluation.request
        for receipt, kind in (
            (registry.receipt, SourceKind.STRATEGY),
            (policy.receipt, SourceKind.POLICY),
            (family.receipt, SourceKind.FAMILY),
        ):
            _receipt(receipt, kind, evaluation)
        if (
            registry.version_id != request.version_id
            or registry.niche_id != request.niche_id
            or policy.policy_ref != request.policy_ref
            or policy.producer_policy_ref != request.policy_ref
            or family.family_id != request.family_id
            or family.niche_id != request.niche_id
            or policy.receipt.reference.artifact_id != request.policy_ref
            or family.receipt.reference.artifact_id != request.family_id
        ):
            raise CoreDeskSourceError("PROMOTION_OWNER_IDENTITIES_DIFFER")
        roster = tuple(member.strategy.version_id for member in family.members)
        if roster != request.candidate_ids or roster != tuple(sorted(set(roster))):
            raise CoreDeskSourceError("PROMOTION_COMPLETE_FORWARD_FAMILY_REQUIRED")
        if evaluation.snapshot.niche is not None and (
            family.champion_id != evaluation.snapshot.niche.champion_id
        ):
            raise CoreDeskSourceError("PROMOTION_FAMILY_CHAMPION_CHANGED")

    @staticmethod
    def _policy(evaluation: _Evaluation, source: EffectivePolicy) -> _Policy:
        floor = _independent_floor(source.min_n_floor)
        pins = () if evaluation.snapshot.state is None else evaluation.snapshot.state.pins
        effective = effective_values(
            _values(source.active_values), tuple(pin.native() for pin in pins), evaluation.now_ns
        )
        native = policy_from_values(effective.values)
        try:
            allocation: AllocPolicy | None = alloc_policy_from_values(effective.values)
        except PromoGateError as error:
            if error.code is not GateRefusal.POLICY_INCOMPLETE:
                raise
            # Missing financial caps never become default shares. Their
            # absence does not deny an independently qualified zero-order read.
            allocation = None
        return _Policy(effective, native, allocation, source, floor)

    @staticmethod
    def _initial(
        evaluation: _Evaluation,
        registry: RegisteredStrategy,
        policy: _Policy,
        family: ForwardFamily,
    ) -> tuple[PromotionState, PromotionNiche]:
        state, niche = evaluation.snapshot.state, evaluation.snapshot.niche
        if state is None:
            if (
                registry.initial_stage is not Stage.LAB
                or registry.registered_utc_ns > evaluation.now_ns
            ):
                raise CoreDeskSourceError("PROMOTION_ORIGINAL_LAB_REGISTRATION_REQUIRED")
            state = PromotionState(
                version_id=evaluation.request.version_id,
                niche_id=evaluation.request.niche_id,
                stage=Stage.LAB,
                stage_entered_ns=registry.registered_utc_ns,
                policy_ref=policy.source.policy_ref,
                allocation_applied=None,
                alloc_policy_in_force=None,
            )
        if niche is None:
            if family.champion_id is not None:
                raise CoreDeskSourceError("PROMOTION_ORIGINAL_NICHE_STATE_REQUIRED")
            niche = PromotionNiche(
                niche_id=evaluation.request.niche_id,
                champion_id=None,
                challenger_ids=evaluation.request.candidate_ids,
            )
        return state, niche

    @staticmethod
    def _record(
        evaluation: _Evaluation,
        state: PromotionState,
        niche: PromotionNiche,
        verdict: DeskVerdict,
        reason: str,
        rows: tuple[CriterionRecord, ...],
        *,
        missing: tuple[str, ...] = (),
    ) -> PromotionDecision:
        request = evaluation.request
        before = evaluation.snapshot.state
        target = _target(request)
        return PromotionDecision(
            state=state,
            niche=niche,
            record=CorePromotionEvaluation(
                context=CorePromotionDesk._context(evaluation, missing),
                version_id=request.version_id,
                from_stage=Stage.LAB if before is None else before.stage,
                requested_stage=target,
                stage_after=state.stage,
                trigger=request.trigger,
                policy_ref=request.policy_ref,
                evidence_snapshot_id=request.evidence_snapshot_id,
                rows=rows,
                verdict=verdict,
                reason=reason,
                pins_used=()
                if evaluation.policy is None
                else evaluation.policy.effective.pins_used,
                overridden_keys=()
                if evaluation.policy is None
                else evaluation.policy.effective.overridden_keys,
            ),
        )

    def _hold(
        self, evaluation: _Evaluation, reason: str, missing: tuple[str, ...]
    ) -> PromotionDecision | PromotionUnavailable:
        state, niche = evaluation.snapshot.state, evaluation.snapshot.niche
        if state is None:
            return CorePromotionUnavailable(
                reason=reason,
                missing_owners=tuple(sorted(set(missing))),
                context=self._context(evaluation, missing),
            )
        if niche is None:
            raise CoreDeskSourceError("PROMOTION_ORIGINAL_NICHE_STATE_REQUIRED")
        held = state.model_copy(update={"persistence_count": 0})
        return self._record(
            evaluation,
            held,
            niche,
            DeskVerdict.HOLD,
            reason,
            tuple(_row(name, met=False) for name in missing),
            missing=missing,
        )

    @staticmethod
    def _context(evaluation: _Evaluation, missing: tuple[str, ...]) -> CoreEvaluationContext:
        owners = evaluation.owners
        receipts: tuple[
            tuple[
                Literal["HUMAN_APPROVAL", "LIVE_AUTHORITY", "PROBATION", "RISK"],
                CurrentOwnerReceipt | None,
            ],
            ...,
        ] = (
            (
                "HUMAN_APPROVAL",
                None if isinstance(owners.approval, MissingOwner) else owners.approval.receipt,
            ),
            (
                "LIVE_AUTHORITY",
                None if isinstance(owners.authority, MissingOwner) else owners.authority.receipt,
            ),
            (
                "PROBATION",
                None if isinstance(owners.probation, MissingOwner) else owners.probation.receipt,
            ),
            ("RISK", None if isinstance(owners.risk, MissingOwner) else owners.risk.receipt),
        )
        current = tuple(
            CurrentOwnerEvidence(
                owner=name,
                source=receipt.source,
                freshness=receipt.freshness,
                source_clock_ref=receipt.source_clock_ref,
                rechecked_utc_ns=receipt.rechecked_utc_ns,
                deadline_ns=receipt.deadline_ns,
                projection_json=receipt.original_projection_json,
                projection_sha256=receipt.original_projection_sha256,
            )
            for name, receipt in receipts
            if receipt is not None
        )
        absent = {
            item.name
            for item in (
                owners.registry,
                owners.policy,
                owners.family,
                owners.readiness,
                owners.observe,
                owners.shadow,
                owners.risk,
                owners.authority,
                owners.approval,
                owners.probation,
            )
            if isinstance(item, MissingOwner)
        }
        plan = None if isinstance(owners.risk, MissingOwner) else owners.risk.allocation
        allocation = (
            None
            if plan is None
            else CoreAllocationData(
                purpose=plan.purpose,
                version_id=plan.version_id,
                niche_id=plan.niche_id,
                policy_ref=plan.policy_ref,
                champion_id=plan.champion_id,
                account_rung_ref=plan.account_rung_ref,
                strategy_share=plan.strategy_share,
                champion_share=plan.champion_share,
            )
        )
        return CoreEvaluationContext(
            rechecked_utc_ns=evaluation.now_ns,
            deadline_ns=evaluation.operation.deadline_ns,
            current_owners=current,
            missing_owners=tuple(sorted(absent | set(missing))),
            allocation=allocation,
        )

    def _forward(
        self,
        evaluation: _Evaluation,
        evidence: ForwardStageEvidence | MissingOwner,
        policy: _Policy,
        kind: SourceKind,
    ) -> bool:
        if isinstance(evidence, MissingOwner):
            return False
        _receipt(evidence.receipt, kind, evaluation)
        if (
            evidence.version_id != evaluation.request.version_id
            or evidence.niche_id != evaluation.request.niche_id
            or evidence.policy_ref != policy.source.producer_policy_ref
            or evidence.policy_sha256 != policy.source.producer_policy_sha256
        ):
            raise CoreDeskSourceError("PROMOTION_FORWARD_EVIDENCE_IDENTITIES_DIFFER")
        registry = evaluation.owners.registry
        if isinstance(registry, MissingOwner) or evidence.lineage_ref != registry.lineage_ref:
            return False
        if kind in (SourceKind.OBSERVE, SourceKind.SHADOW) and (
            not evidence.stage_assignment_ref
            or evidence.stage_entered_utc_ns is None
            or evidence.first_recorded_utc_ns is None
            or evidence.first_recorded_utc_ns <= evidence.stage_entered_utc_ns
            or not _sample_passes(evidence.fresh_n_eff, policy)
        ):
            return False
        state = evaluation.snapshot.state
        if (
            state is not None
            and state.last_demotion_ns is not None
            and (
                evidence.first_recorded_utc_ns is None
                or evidence.first_recorded_utc_ns <= state.last_demotion_ns
            )
        ):
            return False
        return evidence.status is ReadinessStatus.PASS

    def _observe(
        self, evaluation: _Evaluation, state: PromotionState, niche: PromotionNiche, policy: _Policy
    ) -> PromotionDecision | PromotionUnavailable:
        if canonical_stage(state.stage) is not Stage.LAB:
            return self._hold(evaluation, "START_OBSERVE_NOT_LAB", ("LAB_STAGE",))
        # GL2.3 calls this edge bootstrap only. It creates no order or
        # statistical verdict; actual runtime and financial admission stay with
        # their owners. No removed standalone readiness evaluator is recreated.
        request, registry = evaluation.request, evaluation.owners.registry
        if not isinstance(request, ObserveStartInput) or isinstance(registry, MissingOwner):
            raise CoreDeskSourceError("PROMOTION_OBSERVE_OWNER_IDENTITIES_DIFFER")
        if request.registration_ref != registry.receipt.reference.artifact_id:
            raise CoreDeskSourceError("PROMOTION_OBSERVE_OWNER_IDENTITIES_DIFFER")
        if policy.native.require_user_approval and not self._approval(evaluation):
            # The actual LAB registration, policy and whole family have been
            # associated. Persist that honest LAB
            # cut so its original assessment can be displayed for approval.
            return self._record(
                evaluation,
                state,
                niche,
                DeskVerdict.HOLD,
                "APPROVAL_PENDING",
                (_row("human_promotion_approval", met=False),),
                missing=("HUMAN_PROMOTION_APPROVAL_OWNER",),
            )
        moved = state.model_copy(
            update={
                "stage": Stage.OBSERVE,
                "stage_entered_ns": evaluation.now_ns,
                "policy_ref": evaluation.request.policy_ref,
                "allocation_applied": None,
                "alloc_policy_in_force": None,
            }
        )
        return self._record(
            evaluation,
            moved,
            niche,
            DeskVerdict.PROMOTE,
            "OBSERVE_STARTED",
            (_row("bootstrap_registration", met=True),),
        )

    @staticmethod
    def _transition(gate: Gate) -> tuple[Stage, Stage] | None:
        return {
            Gate.LAB_TO_PAPER: (Stage.LAB, Stage.PAPER),
            Gate.OBSERVE_TO_PAPER: (Stage.OBSERVE, Stage.PAPER),
            Gate.PAPER_TO_SHADOW: (Stage.PAPER, Stage.SHADOW),
            Gate.SHADOW_TO_CONTROLLED_LIVE: (Stage.SHADOW, Stage.CONTROLLED_LIVE),
        }.get(gate)

    @classmethod
    def interval_command(cls, context: PromotionIntervalContext) -> PromotionInput | MissingOwner:
        state = context.command.snapshot.state
        origin = context.command.command_origin
        if state is None or origin is None:
            return MissingOwner("ORIGINAL_CURRENT_PROMOTION_COMMAND")
        original = origin.request
        if (
            not isinstance(original, (PromotionInput, ObserveStartInput))
            or original.family_id is None
        ):
            return MissingOwner("ORIGINAL_PROMOTION_COMMAND_FAMILY")
        stage = canonical_stage(state.stage)
        if stage in LIVE_TIERS:
            gate = Gate.CONTROLLED_LIVE_TO_FULL_LIVE
        else:
            gates = tuple(
                candidate
                for candidate in Gate
                if (target := cls._transition(candidate)) is not None
                and target[0] is stage
                and stage is not Stage.LAB
            )
            if len(gates) != 1:
                return MissingOwner("ORIGINAL_PROMOTION_STAGE_CONTEXT")
            gate = gates[0]
        return PromotionInput(
            version_id=context.member.version_id,
            niche_id=context.member.niche_id,
            trigger=EvaluationTrigger.EVAL_INTERVAL,
            gate=gate,
            policy_ref=context.policy_reference.artifact_id,
            recorded_ns=context.interval.recorded_utc_ns,
            family_id=original.family_id,
            candidate_ids=original.candidate_ids,
            sources=PromotionIntervalSource.references(context),
        )

    def _gate(
        self,
        evaluation: _Evaluation,
        state: PromotionState,
        niche: PromotionNiche,
        policy: _Policy,
        registry: RegisteredStrategy,
        family: ForwardFamily,
        risk: RiskOwnerFacts,
    ) -> PromotionDecision | PromotionUnavailable:
        request = evaluation.request
        if not isinstance(request, PromotionInput):
            raise CoreDeskSourceError("PROMOTION_GATE_INPUT_REQUIRED")
        stage = canonical_stage(state.stage)
        if stage in LIVE_TIERS and request.gate is Gate.CONTROLLED_LIVE_TO_FULL_LIVE:
            return self._probation(evaluation, state, niche, policy, risk)
        target = self._transition(request.gate)
        if target is None or stage is not target[0]:
            return self._hold(evaluation, "PROMOTION_STAGE_MISMATCH", ("ORIGINAL_STAGE",))
        failure = self._evidence_failure(evaluation, policy, registry, family, target[1])
        if failure is not None:
            return self._hold(evaluation, *failure)
        if not self._timing(evaluation, state, policy):
            return self._record(
                evaluation, state, niche, DeskVerdict.HOLD, "PROMO.DWELL_NOT_MET", ()
            )
        return self._admit(evaluation, state, niche, policy, risk, target[1])

    def _evidence_failure(
        self,
        evaluation: _Evaluation,
        policy: _Policy,
        registry: RegisteredStrategy,
        family: ForwardFamily,
        target: Stage,
    ) -> tuple[str, tuple[str, ...]] | None:
        request = evaluation.request
        if not isinstance(request, PromotionInput):
            raise CoreDeskSourceError("PROMOTION_GATE_INPUT_REQUIRED")
        if request.gate in (Gate.LAB_TO_PAPER, Gate.OBSERVE_TO_PAPER):
            lab_failure = self._lab_failure(evaluation, policy, registry)
            if lab_failure is not None or request.gate is Gate.LAB_TO_PAPER:
                return lab_failure
        if request.gate is Gate.OBSERVE_TO_PAPER:
            if not self._forward(evaluation, evaluation.owners.observe, policy, SourceKind.OBSERVE):
                return "ORIGINAL_OBSERVE_UNKNOWN", ("OBSERVE_EVIDENCE_OWNER",)
        else:
            paper, selected = self._cohort(evaluation, policy, family)
            if (
                paper is None
                or paper.status is not ReadinessStatus.PASS
                or request.version_id not in selected
            ):
                return "ORIGINAL_FORWARD_FAMILY_NOT_PASSED", ("FORWARD_FAMILY_EVIDENCE",)
            if not _candidate_sample_passes(paper, policy):
                return "INDEPENDENT_SAMPLE_FLOOR_NOT_MET", ("INDEPENDENT_SAMPLE_FLOOR",)
            if target in LIVE_TIERS and not self._first_live(evaluation, policy, paper):
                return "FIRST_LIVE_EVIDENCE_UNKNOWN", ("OBSERVE_SHADOW_OWNERS",)
        return None

    @staticmethod
    def _lab_failure(
        evaluation: _Evaluation, policy: _Policy, registry: RegisteredStrategy
    ) -> tuple[str, tuple[str, ...]] | None:
        if registry.lab_reference is None or registry.lab_origin is None:
            return "ORIGINAL_LAB_GATE_UNKNOWN", ("LAB_GATE_OWNER",)
        request = evaluation.request
        if not isinstance(request, PromotionInput):
            raise CoreDeskSourceError("PROMOTION_GATE_INPUT_REQUIRED")
        lab = load_lab_gate(
            _document(registry.lab_reference, evaluation),
            request,
            LabSourceContext(
                registry.spec_sha256, policy.source.producer_policy_sha256, registry.lab_origin
            ),
        )
        if lab.status is not LabGateStatus.PASS:
            return f"ORIGINAL_LAB_GATE_{lab.status.value}", ("LAB_GATE_PASS",)
        count = (
            None
            if lab.report is None
            else next(
                (metric.value for metric in lab.report.metrics if metric.name == "sample.n_eff"),
                None,
            )
        )
        if not _sample_passes(count, policy):
            return "INDEPENDENT_SAMPLE_FLOOR_NOT_MET", ("INDEPENDENT_SAMPLE_FLOOR",)
        return None

    def _admit(
        self,
        evaluation: _Evaluation,
        state: PromotionState,
        niche: PromotionNiche,
        policy: _Policy,
        risk: RiskOwnerFacts,
        target: Stage,
    ) -> PromotionDecision | PromotionUnavailable:
        request = evaluation.request
        count, counted = self._persistence(evaluation, state, policy)
        minimum = _duration(policy.effective.values, "promo.persistence_windows")
        if minimum < 1:
            raise CoreDeskSourceError("SYS.POLICY_INCOMPLETE")
        counted_state = state.model_copy(
            update={
                "persistence_count": count,
                "previous_counted_ns": counted,
                "policy_ref": request.policy_ref,
            }
        )
        if count < minimum:
            return self._record(
                evaluation,
                counted_state,
                niche,
                DeskVerdict.HOLD,
                "PERSISTENCE_PENDING",
                (_row("persistence", met=False),),
            )
        if policy.native.require_user_approval and not self._approval(evaluation):
            return self._record(
                evaluation,
                counted_state,
                niche,
                DeskVerdict.HOLD,
                "APPROVAL_PENDING",
                (_row("human_promotion_approval", met=False),),
            )
        facts = MoveFacts(live_authorized=False, go_live_approved=False)
        if target in LIVE_TIERS:
            admitted = self._live_facts(evaluation, niche, policy)
            if not isinstance(admitted, MoveFacts):
                return admitted
            facts = admitted
        move = upward_move(state.stage, target, facts)
        if not move.allowed:
            return self._hold(
                evaluation, "PROMOTION_MOVE_REFUSED", tuple(item.value for item in move.refusals)
            )
        return self._apply_move(evaluation, counted_state, niche, policy, risk, move)

    def _live_facts(
        self, evaluation: _Evaluation, niche: PromotionNiche, policy: _Policy
    ) -> MoveFacts | PromotionDecision | PromotionUnavailable:
        if policy.allocation is None:
            return self._hold(evaluation, "SYS.POLICY_INCOMPLETE", ("FINANCIAL_ALLOCATION_POLICY",))
        if not self._challenger_room(evaluation, niche, policy):
            return self._hold(
                evaluation, "LIVE_CHALLENGER_CAP_OR_ROSTER_UNKNOWN", ("LIVE_CHALLENGER_ADMISSION",)
            )
        authority = self._authority(evaluation)
        if authority is None:
            return self._hold(evaluation, "LIVE_AUTHORITY_UNKNOWN", ("LIVE_AUTHORITY_OWNER",))
        return authority

    @staticmethod
    def _challenger_room(evaluation: _Evaluation, niche: PromotionNiche, policy: _Policy) -> bool:
        count = 0
        for participant in evaluation.snapshot.participants:
            if participant.state is None:
                return False
            if (
                participant.version_id != niche.champion_id
                and participant.state.stage in LIVE_TIERS
            ):
                count += 1
        # This count is already validated by the same original PromoPolicy.
        # A count-only admission never fabricates the unrelated cap fields.
        return count < policy.native.max_concurrent_challengers

    def _apply_move(
        self,
        evaluation: _Evaluation,
        state: PromotionState,
        niche: PromotionNiche,
        policy: _Policy,
        risk: RiskOwnerFacts,
        move: MoveDecision,
    ) -> PromotionDecision | PromotionUnavailable:
        target = move.target
        request = evaluation.request
        # Nonlive book c=1 is a relative PAPER/SHADOW factor, never a percent
        # of the real account. It needs no invented financial allocation policy.
        applied = Decimal(1)
        applied_policy: AllocationPolicy | None = None
        changes: tuple[PromotionParticipantChange, ...] = ()
        if target not in LIVE_TIERS:
            if state.stage in (Stage.PAPER, Stage.SHADOW) and state.allocation_applied != Decimal(
                1
            ):
                return self._hold(
                    evaluation, "ORIGINAL_BOOK_ALLOCATION_UNKNOWN", ("PAPER_BOOK_ALLOCATION",)
                )
            # Preserve the original risk-flag validation without manufacturing
            # a complete financial policy for two relative nonlive c=1 views.
            loss_event_hold(raises=False, flags=risk.loss_flags, persistence_count=0)
        if target in LIVE_TIERS:
            if (
                policy.allocation is None
                or state.allocation_applied is None
                or (state.stage in LIVE_TIERS and state.alloc_policy_in_force is None)
            ):
                return self._hold(
                    evaluation, "SYS.POLICY_INCOMPLETE", ("FINANCIAL_ALLOCATION_POLICY",)
                )
            # A nonlive before-view has c=1 independently of caps. Use only
            # this actual current policy when no old financial policy exists.
            before_policy = (
                policy.allocation
                if state.alloc_policy_in_force is None
                else state.alloc_policy_in_force.native()
            )
            share = share_in_force(
                ShareView(before_policy, Placement(state.stage)),
                ShareView(policy.allocation, Placement(target)),
                applied=state.allocation_applied,
                flags=risk.loss_flags,
            )
            if share.held:
                return self._record(
                    evaluation,
                    state,
                    niche,
                    DeskVerdict.HOLD,
                    "LOSS_EVENT_ACTIVE",
                    (_row("loss_event_inactive", met=False),),
                )
            allocation = self._live_allocation(
                evaluation, niche, risk, share.share, completing=False
            )
            if allocation is None:
                return self._hold(
                    evaluation, "ORIGINAL_ALLOCATION_UNKNOWN", ("P6_ALLOCATION_OWNER",)
                )
            applied, changes = allocation
            applied_policy = AllocationPolicy.of(policy.allocation)
        promoted = state.model_copy(
            update={
                "stage": target,
                "stage_entered_ns": evaluation.now_ns,
                "policy_ref": request.policy_ref,
                "allocation_applied": applied,
                "alloc_policy_in_force": applied_policy,
                "sub_state": move.sub_state,
                "persistence_count": 0,
            }
        )
        decision = self._record(
            evaluation,
            promoted,
            niche,
            DeskVerdict.PROMOTE,
            "CRITERIA_PASSED",
            (_row("original_gate", met=True),),
        )
        return self._bundle(decision, changes)

    @staticmethod
    def _timing(evaluation: _Evaluation, state: PromotionState, policy: _Policy) -> bool:
        values = policy.effective.values
        cooldown = _duration(values, "promo.cooldown_s.after_demotion")
        if state.last_demotion_ns is not None and not counts_toward_persistence(
            state.last_demotion_ns, evaluation.now_ns, cooldown
        ):
            return False
        stage = canonical_stage(state.stage)
        if stage in (Stage.PAPER, Stage.SHADOW):
            dwell = _duration(values, f"promo.min_dwell_s.{stage.value}")
            return counts_toward_persistence(state.stage_entered_ns, evaluation.now_ns, dwell)
        return True

    @staticmethod
    def _persistence(
        evaluation: _Evaluation, state: PromotionState, policy: _Policy
    ) -> tuple[int, int | None]:
        interval = _duration(policy.effective.values, "promo.eval_interval_s")
        proof = evaluation.interval
        counted = (
            evaluation.request.trigger is EvaluationTrigger.EVAL_INTERVAL
            and proof is not None
            and proof.interval_s == interval
            and counts_toward_persistence(
                state.previous_counted_ns, proof.captured_utc_ns, interval
            )
        )
        return (
            state.persistence_count + int(counted),
            proof.captured_utc_ns if counted and proof is not None else state.previous_counted_ns,
        )

    @staticmethod
    def _cohort(
        evaluation: _Evaluation, policy: _Policy, family: ForwardFamily
    ) -> tuple[PaperGateSource | None, frozenset[str]]:
        request = evaluation.request
        if not isinstance(request, PromotionInput):
            raise CoreDeskSourceError("PROMOTION_FORWARD_GATE_INPUT_REQUIRED")
        reports: dict[str, PaperGateSource] = {}
        common: ComparisonBasis | None = None
        e_values: dict[str, Decimal] = {}
        for member in family.members:
            registry = member.strategy
            _receipt(registry.receipt, SourceKind.STRATEGY, evaluation)
            if registry.niche_id != request.niche_id:
                raise CoreDeskSourceError("PROMOTION_FAMILY_NICHE_MISMATCH")
            paper_reference = member.paper_reference
            if paper_reference is None:
                return None, frozenset()
            if registry.version_id == request.version_id:
                state = evaluation.snapshot.state
            else:
                matches = tuple(
                    item
                    for item in evaluation.snapshot.participants
                    if item.version_id == registry.version_id
                )
                if len(matches) != 1:
                    return None, frozenset()
                state = matches[0].state
            if state is None:
                return None, frozenset()  # Absence proves no recording/demotion cut.
            member_request = PromotionInput.model_validate(
                {**dict(request), "version_id": registry.version_id}, strict=True
            )
            paper = load_paper_gate(
                _document(paper_reference, evaluation),
                member_request,
                PaperSourceContext(
                    registry.lineage_ref,
                    policy.source.producer_policy_sha256,
                    registry.champion_ref,
                    state.last_demotion_ns,
                ),
            )
            basis = _basis(paper)
            if paper.status is ReadinessStatus.UNKNOWN or basis is None:
                return None, frozenset()
            if common is not None and basis != common:
                raise CoreDeskSourceError("PROMOTION_FAMILY_COMPARISON_BASIS_MISMATCH")
            common = basis
            facts = paper.artifact.facts
            if facts is None or facts.e_value is None:
                return None, frozenset()
            reports[registry.version_id] = paper
            e_values[registry.version_id] = facts.e_value
        selected = e_bh(e_values, policy.native.alpha, policy.native.max_concurrent_challengers)
        return reports.get(request.version_id), selected

    @staticmethod
    def _authority(evaluation: _Evaluation) -> MoveFacts | None:
        authority = evaluation.owners.authority
        if isinstance(authority, MissingOwner):
            return None
        if not _current(authority.receipt, SourceKind.LIVE_AUTHORITY, evaluation) or (
            authority.version_id,
            authority.niche_id,
            authority.policy_ref,
        ) != (
            evaluation.request.version_id,
            evaluation.request.niche_id,
            evaluation.request.policy_ref,
        ):
            return None
        if (
            authority.facts.live_authorized is not True
            or authority.facts.go_live_approved is not True
        ):
            return None
        return authority.facts

    @staticmethod
    def _live_bound(
        evaluation: _Evaluation,
        risk: RiskOwnerFacts,
        applied: Decimal,
        changes: tuple[PromotionParticipantChange, ...],
    ) -> bool:
        shares = [applied, *risk.other_niche_live_shares]
        changed = {item.state.version_id: item.state for item in changes}
        for participant in evaluation.snapshot.participants:
            state = changed.get(participant.version_id, participant.state)
            if state is None:
                return False
            if state.stage in LIVE_TIERS:
                if state.allocation_applied is None:
                    return False
                shares.append(state.allocation_applied)
        return within_live_share_bound(shares, risk.account_share_bound)

    @staticmethod
    def _bundle(
        decision: PromotionDecision, changes: tuple[PromotionParticipantChange, ...]
    ) -> PromotionDecision:
        if changes:
            return PromotionBundleDecision(
                state=decision.state,
                niche=decision.niche,
                record=decision.record,
                participants=changes,
            )
        return decision

    @staticmethod
    def _live_allocation(
        evaluation: _Evaluation,
        niche: PromotionNiche,
        risk: RiskOwnerFacts,
        strategy_cap: Decimal,
        *,
        completing: bool,
    ) -> tuple[Decimal, tuple[PromotionParticipantChange, ...]] | None:
        plan = risk.allocation
        if plan is None:
            return None
        if (
            (plan.version_id, plan.niche_id, plan.policy_ref, plan.champion_id)
            != (
                evaluation.request.version_id,
                evaluation.request.niche_id,
                evaluation.request.policy_ref,
                niche.champion_id,
            )
            or plan.purpose != ("COMPLETE_PROBATION" if completing else "ENTER_PROBATION")
            or not plan.account_rung_ref
        ):
            raise CoreDeskSourceError("PROMOTION_ALLOCATION_OWNER_IDENTITIES_DIFFER")
        applied = plan.strategy_share
        if (
            not applied.is_finite()
            or applied <= 0
            or applied > strategy_cap
            or applied > risk.account_rung_share
        ):
            return None
        changes = CorePromotionDesk._champion_changes(
            evaluation, niche, risk, plan, completing=completing
        )
        if changes is None:
            return None
        if not CorePromotionDesk._live_bound(evaluation, risk, applied, changes):
            return None
        return applied, changes

    @staticmethod
    def _champion_changes(
        evaluation: _Evaluation,
        niche: PromotionNiche,
        risk: RiskOwnerFacts,
        plan: LiveAllocationPlan,
        *,
        completing: bool,
    ) -> tuple[PromotionParticipantChange, ...] | None:
        changes: tuple[PromotionParticipantChange, ...] = ()
        handover = niche.champion_id is not None and niche.champion_id != plan.version_id
        if handover:
            champions = tuple(
                item
                for item in evaluation.snapshot.participants
                if item.version_id == niche.champion_id
            )
            if len(champions) != 1 or champions[0].state is None:
                return None
            champion = champions[0]
            old = champion.state
            if old is None or old.stage not in LIVE_TIERS:
                return None
            if completing:
                if plan.champion_share is not None:
                    raise CoreDeskSourceError("PROMOTION_EXITING_CHAMPION_HAS_LIVE_ALLOCATION")
                updated = CorePromotionDesk._demoted_champion(evaluation, old)
            else:
                updated = CorePromotionDesk._handover_champion(
                    evaluation, old, risk, plan.champion_share
                )
            if updated is None:
                return None
            changes = (
                PromotionParticipantChange(
                    expected_revision=champion.revision,
                    state=updated,
                    reason="CHAMPION_REPLACED" if completing else "CHAMPION_HANDOVER_SHARE",
                    verdict=DeskVerdict.DEMOTE if completing else DeskVerdict.HOLD,
                ),
            )
        elif plan.champion_share is not None:
            raise CoreDeskSourceError("PROMOTION_ABSENT_CHAMPION_HAS_ALLOCATION")
        return changes

    @staticmethod
    def _handover_champion(
        evaluation: _Evaluation, old: PromotionState, risk: RiskOwnerFacts, proposed: Decimal | None
    ) -> PromotionState | None:
        values = CorePromotionDesk._incumbent_values(evaluation, old)
        if values is None or old.alloc_policy_in_force is None or old.allocation_applied is None:
            return None
        current_policy = alloc_policy_from_values(values.values)
        allocation = share_in_force(
            ShareView(old.alloc_policy_in_force.native(), Placement(old.stage)),
            ShareView(current_policy, Placement(old.stage, handover=True)),
            applied=old.allocation_applied,
            flags=risk.loss_flags,
        )
        if (
            proposed is None
            or not proposed.is_finite()
            or proposed <= 0
            or allocation.held
            or proposed > min(allocation.share, old.allocation_applied)
        ):
            return None
        return old.model_copy(
            update={
                "allocation_applied": proposed,
                "alloc_policy_in_force": AllocationPolicy.of(current_policy),
                "policy_ref": evaluation.request.policy_ref,
            }
        )

    @staticmethod
    def _demoted_champion(evaluation: _Evaluation, old: PromotionState) -> PromotionState | None:
        policy = evaluation.policy
        incumbent_values = CorePromotionDesk._incumbent_values(evaluation, old)
        if policy is None or incumbent_values is None:
            return None
        _duration(incumbent_values.values, "promo.cooldown_s.after_demotion")
        _duration(incumbent_values.values, "promo.min_dwell_s.SHADOW")
        pin = demotion_pin(
            policy.source.policy_ref, incumbent_values.values, evaluation.now_ns, Stage.SHADOW.value
        )
        return old.model_copy(
            update={
                "stage": Stage.SHADOW,
                "stage_entered_ns": evaluation.now_ns,
                "last_demotion_ns": evaluation.now_ns,
                "sub_state": None,
                "persistence_count": 0,
                "allocation_applied": Decimal(1),
                "alloc_policy_in_force": None,
                "pins": (*old.pins, PolicyPin.of(pin)),
            }
        )

    @staticmethod
    def _incumbent_values(evaluation: _Evaluation, old: PromotionState) -> EffectiveValues | None:
        if evaluation.policy is None:
            return None
        return effective_values(
            _values(evaluation.policy.source.active_values),
            tuple(pin.native() for pin in old.pins),
            evaluation.now_ns,
        )

    def _first_live(self, evaluation: _Evaluation, policy: _Policy, paper: PaperGateSource) -> bool:
        observe, shadow = evaluation.owners.observe, evaluation.owners.shadow
        if not self._forward(evaluation, observe, policy, SourceKind.OBSERVE) or not self._forward(
            evaluation, shadow, policy, SourceKind.SHADOW
        ):
            return False
        if isinstance(observe, MissingOwner) or isinstance(shadow, MissingOwner):
            return False
        paper_basis = _basis(paper)
        if paper_basis is None or shadow.parallel_paper_basis is None:
            return False
        return (
            _conventions(observe.basis) == _conventions(shadow.basis) == _conventions(paper_basis)
            and shadow.parallel_paper_basis == shadow.basis
        )

    @staticmethod
    def _approval(evaluation: _Evaluation) -> bool:
        approval = evaluation.owners.approval
        if isinstance(approval, MissingOwner):
            return False
        assessment = approval.current_assessment
        evidence = tuple(
            sorted(
                (
                    item
                    for item in evaluation.request.sources
                    if item.kind
                    not in (
                        SourceKind.RISK,
                        SourceKind.LIVE_AUTHORITY,
                        SourceKind.HUMAN_APPROVAL,
                        SourceKind.MONITOR,
                    )
                ),
                key=lambda item: (item.kind.value, item.audit_sequence, item.artifact_id),
            )
        )
        if not _current(approval.receipt, SourceKind.HUMAN_APPROVAL, evaluation):
            return False
        source = approval.receipt.source
        native = approval.native_receipt
        if not isinstance(source, CoreAuditOwnerSource) or (
            source.reference.artifact_id != native.artifact_id
            or source.reference.audit_sequence != native.audit_sequence
            or source.reference.payload_sha256 != native.payload_sha256
            or evaluation.operation.operation_id != approved_effect_operation_id(native)
        ):
            return False
        identity = (
            assessment.version_id,
            assessment.niche_id,
            canonical_stage(assessment.target),
            assessment.policy_ref,
            assessment.evidence_references,
            assessment.expected_revision,
            assessment.expected_niche_revision,
        )
        expected = (
            evaluation.request.version_id,
            evaluation.request.niche_id,
            _target(evaluation.request),
            evaluation.request.policy_ref,
            evidence,
            evaluation.snapshot.revision,
            evaluation.snapshot.niche_revision,
        )
        hashes = (assessment.payload_sha256, assessment.display_sha256)
        complete = (
            bool(assessment.record_id)
            and bool(assessment.operation_id)
            and assessment.audit_sequence > 0
            and all(
                len(digest) == _SHA256_HEX_LENGTH
                and all(character in "0123456789abcdef" for character in digest)
                for digest in hashes
            )
        )
        return (
            complete
            and identity == expected
            and approval.approved_assessment == assessment
            and approval.outcome == "APPROVED"
        )

    def _probation(
        self,
        evaluation: _Evaluation,
        state: PromotionState,
        niche: PromotionNiche,
        policy: _Policy,
        risk: RiskOwnerFacts,
    ) -> PromotionDecision | PromotionUnavailable:
        evidence = self._completion_evidence(evaluation, policy)
        if not isinstance(evidence, PaperGateSource):
            return evidence
        waiting = self._probation_wait(evaluation, state, policy)
        if waiting is not None:
            return self._record(evaluation, state, niche, DeskVerdict.HOLD, waiting, ())
        if risk.loss_flags.active:
            return self._record(
                evaluation,
                state,
                niche,
                DeskVerdict.HOLD,
                "LOSS_EVENT_ACTIVE",
                (_row("loss_event_inactive", met=False),),
            )
        if policy.native.require_user_approval and not self._approval(evaluation):
            return self._hold(evaluation, "APPROVAL_PENDING", ("HUMAN_PROMOTION_APPROVAL_OWNER",))
        if self._authority(evaluation) is None:
            return self._hold(evaluation, "LIVE_AUTHORITY_UNKNOWN", ("LIVE_AUTHORITY_OWNER",))
        return self._activate(evaluation, state, niche, policy, risk)

    def _completion_evidence(
        self, evaluation: _Evaluation, policy: _Policy
    ) -> PaperGateSource | PromotionDecision | PromotionUnavailable:
        registry, family = evaluation.owners.registry, evaluation.owners.family
        if isinstance(registry, MissingOwner) or isinstance(family, MissingOwner):
            raise CoreDeskSourceError("PROMOTION_REQUIRED_OWNER_UNAVAILABLE")
        paper, selected = self._cohort(evaluation, policy, family)
        if (
            paper is None
            or paper.status is not ReadinessStatus.PASS
            or evaluation.request.version_id not in selected
        ):
            return self._hold(
                evaluation, "REPLACEMENT_EVIDENCE_UNKNOWN", ("FORWARD_FAMILY_EVIDENCE",)
            )
        if not _candidate_sample_passes(paper, policy):
            return self._hold(
                evaluation, "INDEPENDENT_SAMPLE_FLOOR_NOT_MET", ("INDEPENDENT_SAMPLE_FLOOR",)
            )
        if not self._first_live(evaluation, policy, paper):
            return self._hold(evaluation, "FIRST_LIVE_EVIDENCE_UNKNOWN", ("OBSERVE_SHADOW_OWNERS",))
        return paper

    @staticmethod
    def _probation_wait(
        evaluation: _Evaluation, state: PromotionState, policy: _Policy
    ) -> str | None:
        facts = evaluation.owners.probation
        if isinstance(facts, MissingOwner) or policy.source.probation is None:
            return "ORIGINAL_PROBATION_UNKNOWN"
        if not _current(facts.receipt, SourceKind.MONITOR, evaluation) or (
            facts.version_id != state.version_id
            or facts.entered_utc_ns != state.stage_entered_ns
            or facts.status is not ReadinessStatus.PASS
        ):
            return "ORIGINAL_PROBATION_UNKNOWN"
        status = probation_status(
            state.stage_entered_ns, facts.closed_trades, evaluation.now_ns, policy.source.probation
        )
        if status.sub_state is not LiveSubState.ACTIVE or state.sub_state is LiveSubState.ACTIVE:
            return "PROBATION_PENDING"
        return None

    def _activate(
        self,
        evaluation: _Evaluation,
        state: PromotionState,
        niche: PromotionNiche,
        policy: _Policy,
        risk: RiskOwnerFacts,
    ) -> PromotionDecision | PromotionUnavailable:
        if (
            policy.allocation is None
            or state.alloc_policy_in_force is None
            or state.allocation_applied is None
        ):
            return self._hold(evaluation, "SYS.POLICY_INCOMPLETE", ("FINANCIAL_ALLOCATION_POLICY",))
        share = share_in_force(
            ShareView(state.alloc_policy_in_force.native(), Placement(state.stage)),
            ShareView(policy.allocation, Placement(state.stage)),
            applied=state.allocation_applied,
            flags=risk.loss_flags,
        )
        if share.held:
            return self._record(
                evaluation,
                state,
                niche,
                DeskVerdict.HOLD,
                "LOSS_EVENT_ACTIVE",
                (_row("loss_event_inactive", met=False),),
            )
        allocation = self._live_allocation(evaluation, niche, risk, share.share, completing=True)
        if allocation is None:
            return self._hold(evaluation, "ORIGINAL_ALLOCATION_UNKNOWN", ("P6_ALLOCATION_OWNER",))
        applied, changes = allocation
        exiting = tuple(change.state.version_id for change in changes)
        active = state.model_copy(
            update={
                "sub_state": LiveSubState.ACTIVE,
                "policy_ref": evaluation.request.policy_ref,
                "allocation_applied": applied,
                "alloc_policy_in_force": AllocationPolicy.of(policy.allocation),
            }
        )
        replacement = niche.model_copy(
            update={
                "champion_id": state.version_id,
                "challenger_ids": tuple(
                    sorted({*niche.challenger_ids, *exiting} - {state.version_id})
                ),
            }
        )
        decision = self._record(
            evaluation,
            active,
            replacement,
            DeskVerdict.PROMOTE,
            "PROBATION_COMPLETED",
            (_row("original_probation", met=True),),
        )
        return self._bundle(decision, changes)
