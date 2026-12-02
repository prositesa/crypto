"""Retain an original committed retune proposal and enter the existing S0 ChangeGate.

P12 owns registration, successful sealed deliveries and the FULL lab commit. P14 owns the
original-input Store and ChangeGate. This adapter creates their existing typed records and
uses those owners; it starts no worker and creates no ledger, queue, activation or replay.
An accepted Lab proposal remains S0/WAITING until a separate original R/2x replay arrives.
"""

import hashlib
from dataclasses import dataclass

from trader.learn.gate.models import (
    GateInput,
    GatePolicies,
    GateResult,
    RegisterInput,
    run_identity,
)
from trader.learn.gate.runtime import ChangeGate
from trader.store.repos.base import RepositoryError
from trader.store.repos.lab import LabRepository
from trader.store.repos.learn_training import LearnTrainingRepository
from trader_domain.canonical_json import canonical_bytes, content_id
from trader_domain.lab_ledger import TrialDelivery
from trader_domain.lab_retune_gate import RetuneProposal
from trader_domain.lab_retune_grid import RetuneGrid, quantize_plateau_score
from trader_domain.lab_retune_grid_codec import grid_sha256
from trader_domain.lab_retune_jobs import parameters_for_candidate
from trader_domain.lab_retune_plan import RetuneStudyPlan
from trader_domain.lab_retune_study import RetuneStudyResult
from trader_domain.learn_adapt import ParamChange, Proposer
from trader_domain.learn_admission import MAX_PAIR, AdmissionCandidate, AdmissionScope
from trader_domain.learn_queue import ProposalSource, QueueEntry
from trader_domain.learn_stage import EvidenceBook, PairingKey, PreRegistration
from trader_domain.risk_records import content_hash, plain_object


@dataclass(frozen=True, slots=True)
class RetuneOrigin:
    """Original completed Core inputs; source_json is retained byte for byte, never rewritten."""

    plan: RetuneStudyPlan
    grid: RetuneGrid
    result: RetuneStudyResult
    batch_id: str
    delivery: TrialDelivery
    source_event_id: str
    source_json: bytes
    received_ns: int


class RetuneIntake:
    def __init__(
        self,
        repository: LearnTrainingRepository,
        lab_repository: LabRepository,
    ) -> None:
        if repository.owner is not lab_repository.owner:
            raise RepositoryError("RETUNE_SAME_CORE_WRITER_REQUIRED")
        self.repository = repository
        self.lab_repository = lab_repository
        self.gate = ChangeGate(repository)

    def _proposal(self, origin: RetuneOrigin, candidate_id: str) -> RetuneProposal:
        plan, result, job = origin.plan, origin.result, origin.delivery.job
        if (result.study_id, result.lineage_id) != (plan.study_id, plan.lineage_id):
            raise ValueError("the retune result belongs to its registered study and lineage")
        if job.trial_ref != candidate_id:
            raise ValueError("the original delivery belongs to the selected candidate")
        progress = self.lab_repository.get(origin.batch_id)
        if progress.result is None:
            raise RepositoryError("RETUNE_COMMITTED_RESULT_REQUIRED")
        if job not in progress.batch.jobs or not any(
            report.trial_ref == candidate_id for report in progress.result.reports
        ):
            raise RepositoryError("RETUNE_COMMITTED_CANDIDATE_REQUIRED")
        if job.experiment.experiment_ref != plan.study_id:
            raise ValueError("the original job belongs to the registered retune study")
        if job.experiment.grid_sha256 != grid_sha256(origin.grid):
            raise ValueError("the original job binds the registered retune grid")
        candidate = next(
            (row for row in origin.grid.candidates if row.candidate_id == candidate_id), None
        )
        if candidate is None or content_hash(parameters_for_candidate(candidate)) != job.parameters_sha256:
            raise ValueError("the original job binds the selected candidate parameters")
        proposal = next((row for row in result.proposals if row.candidate_id == candidate_id), None)
        if proposal is None:
            raise ValueError("the selected candidate is an ordered retune proposal")
        return proposal

    @staticmethod
    def _changes(
        proposal: RetuneProposal,
        changes: tuple[ParamChange, ...],
        policies: GatePolicies,
    ) -> str:
        if not changes or tuple((row.name, row.old, row.new) for row in changes) != tuple(
            (row.name, row.before, row.after) for row in proposal.changes
        ):
            raise ValueError("version-bound changes are the exact tested candidate changes")
        versions = {(row.rule_version_id, row.new_rule_version_id) for row in changes}
        if len(versions) != 1:
            raise ValueError("one retune candidate binds one original and one proposed version")
        specs = {spec.name: spec for spec in policies.specs}
        if any(
            change.name not in specs
            or not specs[change.name].contains(change.old)
            or not specs[change.name].contains(change.new)
            for change in changes
        ):
            raise ValueError("retune changes use the actual registered parameter specifications")
        return changes[0].new_rule_version_id

    def register(  # noqa: PLR0913 -- Original provenance, policy, window and operation budgets are distinct inputs.
        self,
        origin: RetuneOrigin,
        *,
        candidate_id: str,
        changes: tuple[ParamChange, ...],
        policies: GatePolicies,
        before_hash: str,
        window_open_ns: int,
        window_close_ns: int,
        input_id: str,
        operation_id: str,
        deadline_ns: int,
    ) -> GateResult:
        """Register one released candidate through the original FULL Store and ChangeGate.

        The Store captures the registration instant inside the original FULL transaction.
        A pure factory uses that one instant for preregistration and run identity. Retries
        return the original durable input before recapture. No ReplayInput or effect is built.
        input_id is the caller's stable semantic request identity, independent of capture time.
        """
        proposal = self._proposal(origin, candidate_id)
        policies.require_bound()
        variant_ref = self._changes(proposal, changes, policies)
        proposer = Proposer(
            kind="CODE",
            provider=None,
            model=None,
            cli_version=None,
            episode_ref=None,
            actor_ref=origin.source_event_id,
        )
        candidate = AdmissionCandidate(
            candidate_ref=candidate_id,
            scope=AdmissionScope(
                lineage_id=origin.plan.lineage_id, family=None, regime_bucket=None
            ),
            changes=changes,
            lab_pair_ref=origin.result.result_id if len(changes) == MAX_PAIR else None,
            pair_frequency_before=None,
            pair_frequency_after=None,
            vector_hash=origin.delivery.job.parameters_sha256,
        )
        entry = QueueEntry(
            proposal_id=content_id(
                "prp_",
                {
                    "study_id": origin.plan.study_id,
                    "result_id": origin.result.result_id,
                    "candidate_id": candidate_id,
                    "source_event_id": origin.source_event_id,
                },
            ),
            source=ProposalSource.LAB_RESULT,
            source_ref=origin.result.result_id,
            proposer=proposer,
            candidate=candidate,
            received_ns=origin.received_ns,
            plateau_score=quantize_plateau_score(proposal.plateau_score),
            evidence_end_ns=origin.plan.window_end_ns,
        )
        request_json = canonical_bytes(
            plain_object(
                {
                    "kind": "RETUNE_REGISTER",
                    "input_id": input_id,
                    "study": origin.plan.to_payload(),
                    "result_id": origin.result.result_id,
                    "candidate_id": candidate_id,
                    "batch_id": origin.batch_id,
                    "job_sha256": origin.delivery.job.digest(),
                    "seal_sha256": origin.delivery.seal.sha256,
                    "source_event_id": origin.source_event_id,
                    "source_sha256": hashlib.sha256(origin.source_json).hexdigest(),
                    "entry": entry.model_dump(mode="python"),
                    "policies": policies.model_dump(mode="python"),
                    "before_hash": before_hash,
                    "window_open_ns": window_open_ns,
                    "window_close_ns": window_close_ns,
                    "deadline_ns": deadline_ns,
                }
            )
        )

        def factory(captured_ns: int) -> bytes:
            prereg = PreRegistration(
                schema_version=1,
                lineage_id=origin.plan.lineage_id,
                scope=changes[0],
                before=changes[0].old,
                after=changes[0].new,
                policy_hash=policies.content_hash,
                proposer=proposer,
                variants=(variant_ref,),
                pairing_key=PairingKey(kind="STUDY", ref=origin.plan.study_id),
                book="PAPER",
                registered_ns=captured_ns,
                window_open_ns=window_open_ns,
            )
            payload = RegisterInput(
                kind="REGISTER",
                entry=entry,
                prereg=prereg,
                variant_ref=variant_ref,
                policies=policies,
                before_hash=before_hash,
                window_close_ns=window_close_ns,
            )
            source = GateInput(
                input_id=input_id,
                run_id=run_identity(prereg, variant_ref),
                source_event_id=origin.source_event_id,
                source_sha256=hashlib.sha256(origin.source_json).hexdigest(),
                recorded_ns=captured_ns,
                source=EvidenceBook.HYPOTHETICAL,
                original_refs=(
                    origin.plan.study_id,
                    origin.result.result_id,
                    candidate_id,
                    origin.batch_id,
                    origin.delivery.job.digest(),
                    origin.delivery.seal.sha256,
                    origin.source_event_id,
                ),
                payload=payload,
            )
            return source.canonical_bytes()

        self.repository.retain_gate_input(
            input_id,
            origin.source_event_id,
            origin.source_json,
            request_json,
            deadline_ns=deadline_ns,
            factory=factory,
        )
        completed = self.repository.gate_operation(operation_id)
        if completed is None and self.repository.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("RETUNE_ORIGINAL_INTAKE_DEADLINE_EXPIRED")
        return self.gate.consume(input_id, operation_id=operation_id)
