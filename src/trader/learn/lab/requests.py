"""BT15 admission over the original Core catalogue, FULL registration and spool.

The composition owner supplies its actual original experiment resolver; this
module defines no catalogue, endpoint, dispatcher or producer of financial data.
An unwired resolver is unavailable, never a request to construct missing facts.
"""

from collections.abc import Callable

from trader.learn.lab.jobs import LabCoordinator
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader_domain.lab_request import ExperimentDraft
from trader_domain.lab_vocab import INT64_MAX, Origin


class LabProposalRefusedError(ValueError):
    """A draft cannot resolve to an original, AI-proposal experiment."""


class LabProposalInterruptedError(RuntimeError):
    """Admission committed before processing/staging failed; retain its original batch."""

    def __init__(self, admitted_batch: RegisteredBatch, cause: BaseException) -> None:
        super().__init__("LAB_PROPOSAL_ADMITTED_BEFORE_INTERRUPTION")
        self.admitted_batch = admitted_batch
        self.cause = cause


class LabProposalIntake:
    def __init__(
        self,
        repository: LabRepository,
        coordinator: LabCoordinator,
        resolve_core_batch: Callable[[str], RegisteredBatch | None],
        *,
        maximum_jobs_per_day: int,
        check_budget: Callable[[], None],
    ) -> None:
        if coordinator.repository is not repository:
            raise ValueError("LAB_PROPOSAL_ORIGINAL_REPOSITORY_REQUIRED")
        if type(maximum_jobs_per_day) is not int or not 0 <= maximum_jobs_per_day <= INT64_MAX:
            raise ValueError("LAB_AI_CONFIGURED_DAILY_JOB_LIMIT_REQUIRED")
        self.repository, self.coordinator = repository, coordinator
        self._resolve = resolve_core_batch
        self._maximum = maximum_jobs_per_day
        self._check_budget = check_budget

    def handle_bytes(self, payload: bytes, *, max_draft_bytes: int) -> RegisteredBatch:
        """The original brain ingress supplies its actual admitted frame allocation."""
        self._check_budget()
        if type(max_draft_bytes) is not int or not 0 < max_draft_bytes <= INT64_MAX:
            raise ValueError("LAB_PROPOSAL_CONFIGURED_FRAME_BOUND_REQUIRED")
        if type(payload) is not bytes or len(payload) > max_draft_bytes:
            raise LabProposalRefusedError("LAB_PROPOSAL_FRAME_BOUND")
        return self.handle(ExperimentDraft.from_bytes(payload))

    def handle(self, draft: ExperimentDraft) -> RegisteredBatch:
        """Resolve only a hash, atomically admit actual jobs, then use existing staging.

        Parsing the brain's structured JSON uses handle_bytes at the original
        ingress. Its peer/answer provenance remains that ingress's
        responsibility; the digest identifies data and grants no authority.
        """
        self._check_budget()
        batch = self._resolve(draft.spec_sha256)
        self._check_budget()
        if batch is None:
            raise LabProposalRefusedError("LAB_PROPOSAL_ORIGINAL_SPEC_UNAVAILABLE")
        experiment = batch.registration.experiment
        if experiment.digest() != draft.spec_sha256:
            raise LabProposalRefusedError("LAB_PROPOSAL_SPEC_HASH_MISMATCH")
        if experiment.origin is not Origin.AI_PROPOSAL:
            raise LabProposalRefusedError("LAB_PROPOSAL_AI_ORIGIN_REQUIRED")
        admitted = self.repository.register_ai_proposal(
            batch, maximum_jobs_per_day=self._maximum, check_budget=self._check_budget
        )
        try:
            self._check_budget()
            started = self.coordinator.start(admitted, check_budget=self._check_budget)
            self._check_budget()
        except BaseException as cause:
            # Do not discard a completed FULL admission or extend its deadline.
            # The original coordinator's retry/recovery owns further staging.
            raise LabProposalInterruptedError(admitted, cause) from cause
        else:
            return started
