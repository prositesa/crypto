"""Durable ChangeGate above the existing kernels and the existing Store writer.

Entry points take original Store input identifiers, never caller-supplied verdicts. The Store
atomically CASes the run and lineage epoch with the operation result. A stopped/restarted
coordinator reads those same snapshots; it has no private counter, timer or background task.
Activation and rollback effects belong to AdaptActivator, which reads the committed gate row.
"""

import hashlib

from trader.learn.gate.models import (
    AdmissionInput,
    BudgetState,
    EpochState,
    GateInput,
    GateResult,
    GateRun,
    MonitorInput,
    PaperInput,
    PendingGateAction,
    ProbationInput,
    RegisterInput,
    ReplayInput,
    ShadowInput,
    run_identity,
)
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.store.repos.learn_training import LearnTrainingRepository
from trader_domain.canonical_json import canonical_bytes
from trader_domain.lab_vocab import LabModel
from trader_domain.learn_adapt import ParamChange, ParamSpec, classify_change
from trader_domain.learn_admission import AdmissionFacts, CandidateChange, evaluate_admission
from trader_domain.learn_gate import (
    DAY_NS,
    LoosenEvidence,
    PairedEpisode,
    evaluate_paper_stage,
    evaluate_study,
)
from trader_domain.learn_rollback import (
    RollbackAction,
    RollbackDecision,
    TriggerStatus,
    rollback_triggers,
)
from trader_domain.learn_seq import ELondBudget
from trader_domain.learn_stage import (
    EvidenceBook,
    Stage,
    StageEvidence,
    StageVerdict,
    advance,
    evaluate_probation,
    register,
    screen_replay,
)
from trader_domain.learn_vocab import Direction, LearnLayer


def _updated[T: LabModel](record: T, **changes: object) -> T:
    # These are code-derived transitions of already-owned immutable DATA. External source
    # bytes were validated at the Store boundary; do not decode/revalidate nested DATA again.
    return record.model_copy(update=changes)


class ChangeGate:
    def __init__(self, repository: LearnTrainingRepository) -> None:
        self.repository = repository

    def recover(self, run_id: str) -> GateRun:
        saved, _ = self.repository.gate_capture(run_id, run_id)
        if saved is None:
            raise RepositoryError("LEARN_GATE_RUN_MISSING")
        return GateRun.from_bytes(saved[1])

    def consume(self, input_id: str, *, operation_id: str) -> GateResult:
        """Compute from an original durable input and commit once, or return that operation."""
        source = GateInput.from_bytes(self.repository.gate_input(input_id))
        if source.input_id != input_id:
            raise RepositoryError("LEARN_GATE_INPUT_ID_MISMATCH")
        request_hash = hashlib.sha256(source.canonical_bytes()).hexdigest()
        prior = self.repository.gate_operation(operation_id)
        if prior is not None:
            if prior[0] != request_hash:
                raise RepositoryConflictError("LEARN_GATE_OPERATION_CONFLICT")
            return GateResult.from_bytes(prior[1])
        if isinstance(source.payload, RegisterInput):
            return self._register(source, operation_id, request_hash)
        # The run key is independent of any caller's epoch claim. Read the exact run first;
        # a second atomic capture binds its actual persisted epoch to the CAS below.
        saved, _ = self.repository.gate_capture(source.run_id, source.run_id)
        if saved is None:
            raise RepositoryError("LEARN_GATE_RUN_MISSING")
        run = GateRun.from_bytes(saved[1])
        saved, epoch_saved = self.repository.gate_capture(source.run_id, run.epoch_key)
        if saved is None or epoch_saved is None:
            raise RepositoryError("LEARN_GATE_CUSTODY_MISSING")
        run = GateRun.from_bytes(saved[1])
        epoch = EpochState.from_bytes(epoch_saved[1])
        if input_id in run.input_ids:
            return self._commit(operation_id, request_hash, saved[0], epoch_saved[0], run, epoch)
        if source.recorded_ns < run.prereg.registered_ns:
            raise ValueError("gate input predates its durable registration")
        updated, budget = self._evaluate(run, epoch, source)
        updated = _updated(updated, input_ids=(*run.input_ids, input_id))
        return self._commit(operation_id, request_hash, saved[0], epoch_saved[0], updated, budget)

    @staticmethod
    def _registration(source: GateInput) -> RegisterInput:
        payload = source.payload
        if not isinstance(payload, RegisterInput):
            raise TypeError("registration input required")
        entry, prereg, policies = payload.entry, payload.prereg, payload.policies
        policies.require_bound()
        if prereg.policy_hash != policies.content_hash:
            raise ValueError("registration binds the actual policy content")
        if source.recorded_ns != prereg.registered_ns:
            raise ValueError("registration time is its original durable input time")
        if payload.window_close_ns <= prereg.window_open_ns:
            raise ValueError("registered evidence window has an immutable ordered end")
        if entry.received_ns > prereg.registered_ns:
            raise ValueError("a proposal is received before registration")
        if entry.candidate.scope.lineage_id != prereg.lineage_id:
            raise ValueError("proposal and registration name the same lineage")
        if prereg.scope not in entry.candidate.changes:
            raise ValueError("registration names the exact proposed change")
        if any(
            not isinstance(change, ParamChange) or change.new_rule_version_id != payload.variant_ref
            for change in entry.candidate.changes
        ):
            raise ValueError("this parameter gate binds every member to its registered variant")
        return payload

    def _register(self, source: GateInput, operation_id: str, request_hash: str) -> GateResult:
        payload = self._registration(source)
        entry, prereg, policies = payload.entry, payload.prereg, payload.policies
        identity = run_identity(prereg, payload.variant_ref)
        if source.run_id != identity:
            raise ValueError("run identity binds the registration and exact variant")
        span = policies.epoch_days * DAY_NS
        start = prereg.registered_ns // span * span
        epoch_key = hashlib.sha256(
            canonical_bytes({"lineage_id": prereg.lineage_id, "start_ns": start})
        ).hexdigest()
        saved, epoch_saved = self.repository.gate_capture(identity, epoch_key)
        if saved is not None:
            existing = GateRun.from_bytes(saved[1])
            if source.input_id not in existing.input_ids:
                raise RepositoryConflictError("LEARN_GATE_REGISTRATION_CONFLICT")
            if epoch_saved is None:
                raise RepositoryError("LEARN_GATE_EPOCH_MISSING")
            return self._commit(
                operation_id,
                request_hash,
                saved[0],
                epoch_saved[0],
                existing,
                EpochState.from_bytes(epoch_saved[1]),
            )
        epoch = (
            EpochState(
                lineage_id=prereg.lineage_id,
                start_ns=start,
                end_ns=start + span,
                budget=BudgetState.of(ELondBudget(policies.gate.fdr_alpha)),
                pending_run_id=None,
            )
            if epoch_saved is None
            else EpochState.from_bytes(epoch_saved[1])
        )
        if epoch.budget.alpha != policies.gate.fdr_alpha or epoch.end_ns != start + span:
            raise ValueError("an existing epoch cannot reset its FDR policy")
        tightening = self._tighten(entry.candidate.changes, policies.specs)
        if not tightening and epoch.pending_run_id is not None:
            raise RepositoryConflictError("LEARN_GATE_LINEAGE_STUDY_PENDING")
        # One outstanding study per lineage keeps discovery-dependent e-LOND levels ordered.
        # It is resumed from this same row and never replaced by a fresh j=1 budget.
        if not tightening:
            epoch = _updated(epoch, pending_run_id=identity)
        run = GateRun(
            run_id=identity,
            proposal_id=entry.proposal_id,
            before_hash=payload.before_hash,
            entry=entry,
            prereg=prereg,
            window_close_ns=payload.window_close_ns,
            variant_ref=payload.variant_ref,
            policies=policies,
            epoch_key=epoch_key,
            budget_before=epoch.budget,
            stage=register(
                prereg,
                policy=policies.stage,
                variant_ref=payload.variant_ref,
            ),
            evidence=(),
            input_ids=(source.input_id,),
            study=None,
            study_input=None,
            paper=None,
            admission=None,
            admission_facts=None,
            rollback=None,
            status="WAITING",
        )
        return self._commit(
            operation_id, request_hash, 0, 0 if epoch_saved is None else epoch_saved[0], run, epoch
        )

    def _evaluate(
        self,
        run: GateRun,
        epoch: EpochState,
        source: GateInput,
    ) -> tuple[GateRun, EpochState]:
        # The audited S3/S4 REFUSED state with no outstanding action is published only
        # by the rollback's same-FULL effect ACK. Preserve that terminal variant on
        # later clear observations; S2 admission refusals remain WAITING and retryable.
        if (
            run.status == "REFUSED"
            and run.stage.stage in (Stage.S3_PROBATION, Stage.S4_ACTIVE)
            and not run.pending_actions
            and run.rollback is None
        ):
            return run, epoch
        payload = source.payload
        if isinstance(payload, ReplayInput):
            return self._replay(run, epoch, source, payload)
        if isinstance(payload, ShadowInput):
            return self._shadow(run, epoch, source, payload)
        if isinstance(payload, PaperInput):
            return self._paper(run, epoch, source, payload)
        if isinstance(payload, AdmissionInput):
            self._source(source, EvidenceBook(run.prereg.book))
            return self._admit(run, source, payload.facts, payload.before_hash), epoch
        if isinstance(payload, MonitorInput | ProbationInput):
            return self._monitor(run, epoch, source, payload)
        raise ValueError("registration is processed only at its own boundary")

    def _replay(
        self,
        run: GateRun,
        epoch: EpochState,
        source: GateInput,
        payload: ReplayInput,
    ) -> tuple[GateRun, EpochState]:
        self._at(run, Stage.S0_PROPOSED)
        self._source(source, EvidenceBook.HYPOTHETICAL)
        verdict = screen_replay(payload.result, prereg=run.prereg, policy=run.policies.stage)
        if not verdict.passed:
            return _updated(run, status="REFUSED"), _updated(epoch, pending_run_id=None)
        return self._advance(run, source, verdict, Stage.S1_SHADOW), epoch

    def _shadow(
        self,
        run: GateRun,
        epoch: EpochState,
        source: GateInput,
        payload: ShadowInput,
    ) -> tuple[GateRun, EpochState]:
        self._at(run, Stage.S1_SHADOW)
        self._source(source, EvidenceBook.HYPOTHETICAL)
        self._shadow_grid(run, payload)
        if epoch.pending_run_id != run.run_id or epoch.budget != run.budget_before:
            raise RepositoryConflictError("LEARN_GATE_EPOCH_ORDER_CONFLICT")
        if run.study_input is not None:

            def key(row: PairedEpisode) -> tuple[int, str]:
                return row.at_ns, row.episode_ref

            previous = tuple(sorted(run.study_input.episodes, key=key))
            current = tuple(sorted(payload.episodes, key=key))
            if current[: len(previous)] != previous:
                raise ValueError("a study extends its immutable original episode prefix")
        if any(
            row.at_ns < run.prereg.window_open_ns
            or row.at_ns > min(source.recorded_ns, run.window_close_ns)
            for row in payload.episodes
        ):
            raise ValueError("study outcomes lie inside their registered available window")
        verdict = evaluate_study(
            payload.episodes,
            policy=run.policies.gate,
            budget=run.budget_before.budget(),
            overlap_lags=payload.overlap_lags,
            evidence=LoosenEvidence(
                grid_point=payload.grid_point,
                neighbour_centres=payload.neighbour_centres,
                long_mean=payload.long_mean,
                recent_mean=payload.recent_mean,
                uses_estimate_features=run.policies.uses_estimate_features,
            ),
            prereg_hash=run.prereg.prereg_hash,
            variant_ref=run.variant_ref,
        )
        result = _updated(run, study=verdict, study_input=payload, status="WAITING")
        if verdict.passed or source.recorded_ns >= run.window_close_ns:
            budget, discovered = epoch.budget.budget().advance(log_e_value=verdict.log_e)
            if discovered != verdict.discovered:
                raise ValueError("discovery and e-LOND accounting use one threshold")
            epoch = _updated(epoch, budget=BudgetState.of(budget), pending_run_id=None)
            if verdict.passed:
                result = self._advance(result, source, verdict, Stage.S2_PAPER)
            else:
                result = _updated(result, status="REFUSED")
        return result, epoch

    @staticmethod
    def _shadow_grid(run: GateRun, payload: ShadowInput) -> None:
        scope = run.prereg.scope
        if (
            not isinstance(scope, ParamChange)
            or payload.grid_point.spec not in run.policies.specs
            or payload.grid_point.spec.name != scope.name
            or payload.grid_point.value != run.prereg.after
        ):
            raise ValueError("plateau evidence uses the exact registered parameter grid and value")

    def _paper(
        self,
        run: GateRun,
        epoch: EpochState,
        source: GateInput,
        payload: PaperInput,
    ) -> tuple[GateRun, EpochState]:
        self._at(run, Stage.S2_PAPER)
        self._source(source, EvidenceBook.PAPER)
        if run.study is None:
            raise RepositoryError("LEARN_GATE_STUDY_MISSING")
        if any(row.at_ns > source.recorded_ns for row in payload.episodes):
            raise ValueError("paper outcomes are available at the durable source cut")
        verdict = evaluate_paper_stage(
            payload.episodes,
            policy=run.policies.gate,
            s1=run.study,
            overlap_lags=payload.overlap_lags,
            slippage=payload.slippage,
            predicted_trades_per_day=payload.predicted_trades_per_day,
            protection_incidents=payload.protection_incidents,
            prereg_hash=run.prereg.prereg_hash,
            variant_ref=run.variant_ref,
        )
        result = _updated(run, paper=verdict, status="WAITING")
        if verdict.passed:
            result = self._admit(result, source, payload.admission, payload.before_hash)
        return result, epoch

    def _monitor(
        self,
        run: GateRun,
        epoch: EpochState,
        source: GateInput,
        payload: MonitorInput | ProbationInput,
    ) -> tuple[GateRun, EpochState]:
        if run.stage.stage not in (Stage.S3_PROBATION, Stage.S4_ACTIVE):
            raise ValueError("rollback monitoring follows an actual admitted stage")
        self._source(source, EvidenceBook(run.prereg.book))
        facts = payload.facts
        if (payload.proposal_id, payload.variant_ref) != (run.proposal_id, run.variant_ref):
            raise ValueError("monitoring binds the admitted proposal and registered variant")
        if facts.layer is not LearnLayer.RULE_PARAM or facts.in_probation is not (
            run.stage.stage is Stage.S3_PROBATION
        ):
            raise ValueError("monitoring uses the actual parameter stage and layer")
        if facts.change_ref not in source.original_refs:
            raise ValueError("rollback facts bind their original committed change")
        decision = rollback_triggers(facts, policy=run.policies.rollback)
        status = (
            "ROLLBACK_REQUIRED"
            if decision.component_action is not RollbackAction.NONE
            or decision.rollback_refs
            or decision.revert_refs
            or decision.raise_cost_model
            else "SAFE_HOLD"
            if decision.missing or decision.pause_clock
            else "WAITING"
        )
        pending = run.pending_actions
        if status == "ROLLBACK_REQUIRED" and all(
            self._action(item.decision) != self._action(decision) for item in pending
        ):
            pending = (
                *pending,
                PendingGateAction(
                    input_id=source.input_id,
                    source_event_id=source.source_event_id,
                    source_sha256=source.source_sha256,
                    recorded_ns=source.recorded_ns,
                    decision=decision,
                ),
            )
        if pending:
            # A new observation is no acknowledgment of an applied effect. Keep the original
            # request/source until the Store supplies its real publication event and audit.
            return _updated(
                run,
                rollback=pending[0].decision,
                pending_actions=pending,
                status="ROLLBACK_REQUIRED",
            ), epoch
        result = _updated(run, rollback=decision, status=status)
        if isinstance(payload, ProbationInput) and status == "WAITING":
            self._at(run, Stage.S3_PROBATION)
            alarms = sum(row.status is TriggerStatus.FIRED for row in decision.rows)
            if payload.record.alarms != alarms or payload.record.end_ns > source.recorded_ns:
                raise ValueError("probation counts original alarms and available outcomes")
            verdict = evaluate_probation(
                payload.record, prereg=run.prereg, policy=run.policies.stage
            )
            if verdict.passed:
                result = self._advance(result, source, verdict, Stage.S4_ACTIVE)
        return result, epoch

    @staticmethod
    def _action(decision: RollbackDecision) -> tuple[object, ...]:
        return (
            decision.component_action,
            decision.rollback_refs,
            decision.revert_refs,
            decision.raise_cost_model,
            decision.pause_clock,
        )

    def _admit(
        self,
        run: GateRun,
        source: GateInput,
        facts: AdmissionFacts,
        before_hash: str,
    ) -> GateRun:
        tightening = self._tighten(run.entry.candidate.changes, run.policies.specs)
        self._at(run, Stage.S0_PROPOSED if tightening else Stage.S2_PAPER)
        if not tightening and (run.study is None or run.paper is None or not run.paper.passed):
            raise RepositoryError("LEARN_GATE_PAPER_EVIDENCE_MISSING")
        if facts.now_ns != source.recorded_ns:
            raise ValueError("admission facts are measured at the actual durable input cut")
        verdict = evaluate_admission(
            run.entry.candidate,
            facts,
            policy=run.policies.admission,
            gate=run.policies.gate,
            specs=run.policies.specs,
            study=None if tightening else run.study,
            budget=run.budget_before.budget(),
        )
        result = _updated(
            run,
            admission=verdict,
            admission_facts=facts,
            before_hash=before_hash,
            status="WAITING",
        )
        if verdict.admitted:
            if tightening:
                return _updated(result, status="READY")
            if run.paper is None:
                raise RepositoryError("LEARN_GATE_PAPER_EVIDENCE_MISSING")
            result = self._advance(
                result,
                source,
                run.paper,
                Stage.S3_PROBATION,
                evidence_source=EvidenceBook.PAPER,
            )
        return result

    @staticmethod
    def _tighten(changes: tuple[CandidateChange, ...], specs: tuple[ParamSpec, ...]) -> bool:
        return all(classify_change(change, specs) is Direction.TIGHTEN for change in changes)

    @staticmethod
    def _source(source: GateInput, expected: EvidenceBook) -> None:
        if source.source is not expected:
            raise ValueError("gate input comes from its actual stage book")

    @staticmethod
    def _at(run: GateRun, expected: Stage) -> None:
        if run.stage.stage is not expected or run.status in ("REFUSED", "ROLLBACK_REQUIRED"):
            raise ValueError("gate input belongs to the actual current nonterminal stage")

    @staticmethod
    def _advance(
        run: GateRun,
        source: GateInput,
        verdict: StageVerdict,
        target: Stage,
        *,
        evidence_source: EvidenceBook | None = None,
    ) -> GateRun:
        evidence = StageEvidence(
            prereg_hash=run.prereg.prereg_hash,
            pairing_key=run.prereg.pairing_key,
            source=source.source if evidence_source is None else evidence_source,
            verdict=verdict,
        )
        state = advance(
            run.stage,
            target=target,
            prereg=run.prereg,
            policy=run.policies.stage,
            evidence=evidence,
            at_ns=source.recorded_ns,
        )
        return _updated(
            run,
            stage=state,
            evidence=(*run.evidence, evidence),
            status="READY" if target in (Stage.S3_PROBATION, Stage.S4_ACTIVE) else "WAITING",
        )

    def _commit(
        self,
        operation_id: str,
        request_hash: str,
        run_revision: int,
        epoch_revision: int,
        run: GateRun,
        epoch: EpochState,
    ) -> GateResult:
        result = GateResult(
            operation_id=operation_id,
            run_revision=run_revision + 1,
            epoch_revision=epoch_revision + 1,
            run=run,
            epoch=epoch,
        )
        committed = self.repository.gate_commit(
            operation_id=operation_id,
            request_sha256=request_hash,
            run_id=run.run_id,
            expected_run_revision=run_revision,
            run_json=run.canonical_bytes(),
            epoch_key=run.epoch_key,
            expected_epoch_revision=epoch_revision,
            epoch_json=epoch.canonical_bytes(),
            result_json=result.canonical_bytes(),
        )
        return GateResult.from_bytes(committed)
