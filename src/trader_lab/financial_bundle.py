"""Generated caller for original closed episodes, with a retained sealed prefix.

Only actual closed financial DATA is emitted. This contains no trial completion,
report, filesystem writer, accounting calculation or new seal grammar. Legacy
recorded input has no registered batch binding and does not use this caller.
"""

from collections.abc import Callable
from typing import TYPE_CHECKING

from trader_domain.lab_bundle import JobBundle
from trader_domain.lab_input import GeneratedJobInput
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

if TYPE_CHECKING:
    from trader_domain.lab_records import FinancialEpisodeRecord


class FinancialSourceBindingError(ValueError):
    """An original closed source cannot yet be bound to its required financial document."""


class GeneratedFinancialBundle:
    """Seal after each actual profile; retain that prefix if a later profile fails.

    There are two independent profiles, so this reuses the original public seal
    with at most two successful whole-prefix builds rather than quadratic
    per-episode resealing. An unfinished profile remains in native finance DATA;
    it is not serialized into a new document after the processing lifetime ends.
    """

    def __init__(
        self, packet: GeneratedJobInput, *, max_bytes: int, checkpoint: Callable[[], None]
    ) -> None:
        if type(max_bytes) is not int or max_bytes <= 0:
            raise ValueError("financial DATA shares the original positive output byte allocation")
        self.packet, self._max_bytes, self._checkpoint = packet, max_bytes, checkpoint
        self._records: list[FinancialEpisodeRecord] = []
        self.wire: str | None = None
        self._references = FinancialEpisodeReferences(
            registration_source=packet.strategy.registration,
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
                raise ValueError("financial DATA exceeded the original output byte allocation")
            raw.extend(line)
        self._checkpoint()
        self.wire = raw.decode("utf-8")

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
