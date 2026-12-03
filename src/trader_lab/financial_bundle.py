"""Generated caller for original closed episodes, with a retained sealed prefix.

Only actual closed financial DATA is emitted. This contains no trial completion,
report, filesystem writer, accounting calculation or new seal grammar. Legacy
recorded input has no registered batch binding and does not use this caller.
"""

from collections.abc import Callable
from typing import TYPE_CHECKING

from trader_domain.lab_bundle import JobBundle
from trader_domain.lab_input import GeneratedJobInput
from trader_domain.lab_worker import WorkerOutput
from trader_domain.latency_model import Profile
from trader_lab.finance import ReferenceFinanceSnapshot
from trader_lab.financial_document import (
    FinancialEpisodeReferences,
    financial_episode_document,
    financial_episode_record,
)
from trader_lab.lifecycle import (
    ReferenceEpisodeSource,
    bind_reference_closure_candidate,
    reference_lifecycle_prefix,
)
from trader_lab.runner import RunnerCancelledError, RunnerDeadlineError

if TYPE_CHECKING:
    from trader_domain.lab_records import FinancialEpisodeRecord


class FinancialBindingError(ValueError):
    """An original closed source cannot yet be bound to its required financial document."""


# Keep source imports/catches compatible. The unqualified GEN diagnostic now
# reports the actual compact class name, retaining the same binding message.
FinancialSourceBindingError = FinancialBindingError


class FinancialOutputBudgetError(ValueError):
    """The next financial profile does not fit the actual complete output envelope."""


def _fits(output: WorkerOutput, max_bytes: int) -> bool:
    # This is the emitter's actual UTF-8 JSONL unit, including escaped embedded
    # wire strings and the final LF. No raw-bundle/JSON size conversion is guessed.
    return len(output.canonical_bytes()) + 1 <= max_bytes


class GeneratedFinancialBundle:
    """Seal after each actual profile; retain that prefix if a later profile fails.

    There are two independent profiles, so this reuses the original public seal
    with at most two successful whole-prefix builds rather than quadratic
    per-episode resealing. An unfinished profile remains in native finance DATA;
    it is not serialized into a new document after the processing lifetime ends.
    """

    def __init__(
        self,
        packet: GeneratedJobInput,
        *,
        envelope: WorkerOutput,
        max_bytes: int,
        checkpoint: Callable[[], None],
    ) -> None:
        if type(max_bytes) is not int or max_bytes <= 0:
            raise ValueError("financial DATA shares the original positive output byte allocation")
        self.packet, self._max_bytes, self._checkpoint = packet, max_bytes, checkpoint
        self._envelope = envelope
        self._records: list[FinancialEpisodeRecord] = []
        self._sealed: list[str] = []
        self.wire: str | None = None
        self._references = FinancialEpisodeReferences(
            registration_source=packet.registered_batch_source,
            paired_result_ref=None,
            registered_pair_ref=None,
            registered_pair_role_ref=None,
            matched_stratum_ref=None,
            cluster_ref=None,
            dependence_lags=None,
            cost_policy_ref=None,
            source_ref=None,
            source_sha256=None,
        )

    def _episode(self, source: ReferenceEpisodeSource, snapshot: ReferenceFinanceSnapshot) -> None:
        self._checkpoint()
        instrument = source.accepted.instrument
        if instrument is None:
            raise FinancialSourceBindingError("ORIGINAL_ACCEPTED_INSTRUMENT_UNAVAILABLE")
        closure = bind_reference_closure_candidate(
            source,
            snapshot,
            job=self.packet.job,
            batch_id=self.packet.registered_batch_id,
            instrument=instrument,
        )
        if closure is None:
            raise FinancialSourceBindingError("ORIGINAL_CLOSED_RISK_UNIT_UNAVAILABLE")
        self._checkpoint()
        document = financial_episode_document(self.packet.job, closure, snapshot, self._references)
        self._checkpoint()
        self._records.append(financial_episode_record(document, sequence=len(self._records)))
        self._checkpoint()

    def _seal(self) -> None:
        self._checkpoint()
        bundle = JobBundle.build(self.packet.job, self._records)
        self._checkpoint()
        raw = bytearray()
        for line in bundle.lines():
            self._checkpoint()
            if len(raw) + len(line) > self._max_bytes:
                raise FinancialOutputBudgetError(
                    "financial DATA exceeded the original output byte allocation"
                )
            raw.extend(line)
        self._checkpoint()
        wire = raw.decode("utf-8")
        candidate = self._envelope.model_copy(update={"financial_bundle_wire": wire})
        failures = (
            ("ERROR", FinancialBindingError.__name__),
            ("ERROR", FinancialOutputBudgetError.__name__),
            ("TIMED_OUT", RunnerDeadlineError.__name__),
            ("CANCELLED", RunnerCancelledError.__name__),
        )
        if not _fits(candidate, self._max_bytes) or any(
            not _fits(
                candidate.model_copy(update={"status": status, "error_type": error_type}),
                self._max_bytes,
            )
            for status, error_type in failures
        ):
            raise FinancialOutputBudgetError(
                "financial DATA exceeded the original output byte allocation"
            )
        self._checkpoint()
        self._sealed.append(wire)
        self.wire = wire

    def output(self, envelope: WorkerOutput) -> WorkerOutput:
        """Select an already-sealed prefix for the actual final status, without new binding.

        The original diagnostics remain fixed. Final delivery serialization is
        allowed after a processing stop; it neither recomputes financial facts
        nor makes a new seal. At most two previously encoded prefixes are tried.
        """
        for wire in reversed(self._sealed):
            candidate = envelope.model_copy(update={"financial_bundle_wire": wire})
            if _fits(candidate, self._max_bytes):
                return candidate
        return envelope.model_copy(update={"financial_bundle_wire": None})

    def build(self, finance: tuple[ReferenceFinanceSnapshot, ...]) -> None:
        """Use only actual closed prefixes, leaving missing metadata and tail issues explicit."""
        if tuple(snapshot.profile for snapshot in finance) != (Profile.BASE, Profile.STRESS):
            raise FinancialSourceBindingError("ORIGINAL_FINANCIAL_PROFILES_UNAVAILABLE")
        for snapshot in finance:
            self._checkpoint()
            prefix = reference_lifecycle_prefix(snapshot)
            previous = len(self._records)
            for source in prefix.closed:
                self._episode(source, snapshot)
            if len(self._records) != previous:
                self._seal()
            if prefix.issues:
                raise FinancialSourceBindingError(prefix.issues[0])
        self._checkpoint()
