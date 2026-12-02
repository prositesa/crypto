"""A batch document bound to the original registration and terminal outcome cells.

This uses the existing lab-ingest census representation. It neither verifies a
second trial seal nor computes metrics; the original ingest owner keeps those
checks and its one FULL commit. Content references do not authenticate a source.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import Field

from trader_domain.lab_ledger import MAX_GRID_POINTS, FailedTrial, TrialDelivery
from trader_domain.lab_spec import RegistrationSource  # noqa: TC001 -- Pydantic runtime field.
from trader_domain.lab_vocab import LabModel, Ref
from trader_domain.risk_records import Sha256Hex  # noqa: TC001 -- Pydantic runtime fields.

if TYPE_CHECKING:
    from trader_domain.lab_ledger import TrialOutcome


class SealedOutcomeBinding(LabModel):
    job: Sha256Hex
    seal: Sha256Hex


class FailedOutcomeBinding(LabModel):
    job: Sha256Hex
    outcome: Literal["FAILED", "ABORTED"]
    reason: Ref


type OutcomeBinding = SealedOutcomeBinding | FailedOutcomeBinding


def _outcome_bindings(outcomes: tuple[TrialOutcome, ...]) -> tuple[OutcomeBinding, ...]:
    if type(outcomes) is not tuple or not 0 < len(outcomes) <= MAX_GRID_POINTS:
        raise ValueError("LAB_RESULT_DOCUMENT_OUTCOMES_REQUIRED")
    if any(not isinstance(item, TrialDelivery | FailedTrial) for item in outcomes):
        raise TypeError("explicit sealed or failed/aborted outcomes are required")
    bindings: list[OutcomeBinding] = []
    for item in sorted(outcomes, key=lambda outcome: outcome.job.trial_ref):
        if isinstance(item, TrialDelivery):
            bindings.append(SealedOutcomeBinding(job=item.job.digest(), seal=item.seal.sha256))
        else:
            bindings.append(
                FailedOutcomeBinding(
                    job=item.job.digest(), outcome=item.outcome, reason=item.reason
                )
            )
    return tuple(bindings)


class BatchResultDocument(LabModel):
    batch_id: Sha256Hex
    source_sha256: Sha256Hex
    outcomes: Annotated[
        tuple[OutcomeBinding, ...],
        Field(min_length=1, max_length=MAX_GRID_POINTS),
    ]
    document: RegistrationSource

    @classmethod
    def for_inputs(
        cls,
        *,
        batch_id: str,
        source: RegistrationSource,
        outcomes: tuple[TrialOutcome, ...],
        document: RegistrationSource,
    ) -> Self:
        """Copy original terminal cells in the existing registered-trial order."""
        return cls(
            batch_id=batch_id,
            source_sha256=source.sha256,
            outcomes=_outcome_bindings(outcomes),
            document=document,
        )

    def require_inputs(
        self,
        *,
        batch_id: str,
        source: RegistrationSource | None,
        outcomes: tuple[TrialOutcome, ...],
    ) -> None:
        """Associate a retained document with the actual inputs of its original ingest."""
        if (
            source is None
            or self.batch_id != batch_id
            or self.source_sha256 != source.sha256
            or self.outcomes != _outcome_bindings(outcomes)
        ):
            raise ValueError("LAB_RESULT_DOCUMENT_INPUT_MISMATCH")
