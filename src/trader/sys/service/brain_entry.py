"""Prepare one original PAPER entry from the existing Core owners.

The financial service still owns collection, Risk, PRIMARY and execution. This
borrower only maps an accepted decision after its original signal and the actual
net-expectancy source agree. It never constructs a positive expectancy.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import TYPE_CHECKING, Protocol

from trader.agent.brain.call_timing import assess_owned_call_timing
from trader.agent.brain.expectancy import ExpectancyComparison
from trader.agent.brain.intent import (
    CapturedEntryTerms,
    CoreIntentInputs,
    HeldIntent,
    MappedDecision,
    intent_of,
)
from trader.config.keys import EXEC_ENTRY_GTX_TTL_S, EXEC_INTENT_TTL_S, EXEC_REPORT_WAIT_MS
from trader.risk.inputs import CollectorUnavailable
from trader.sys.service import paper_inputs
from trader.sys.service.brain_admin import SettingsRefusedError
from trader.sys.service.brain_orders import BrainIntentPreparationHeld
from trader.sys.service.paper_brain_authority import (
    BrainAuthorityUnavailableError,
    _original_final,
)
from trader.sys.service.paper_processing_waits import paper_processing_wait_ms
from trader.sys.service.paper_service import NativePaperServiceUnavailableError
from trader_domain.brain_entry_terms import PreparedBrainEntry
from trader_domain.brain_records import DecisionRecordV3, OriginalDeadlineV1
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.risk_intent import INTENT_ID_VERSION, MAX_EVIDENCE_REFS, RiskBook

if TYPE_CHECKING:
    from decimal import Decimal

    from trader.agent.brain.expectancy import ExpectancyEstimate
    from trader.agent.brain.journal import BrainJournal
    from trader.agent.brain.runtime import BrainRuntime
    from trader.agent.brain.used_weights import OriginalUsedWeightsProducer
    from trader.config.settings import Settings
    from trader.store.runtime import ConfigurationGeneration
    from trader.sys.service.brain_admin import SettingsFile
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
    from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
    from trader.sys.service.paper_financial_source import _SourceOrigin
    from trader.sys.service.paper_service import NativePaperService
    from trader_domain.brain_expectancy import ExpectancyCohortV1, NetProfitTargetV1
    from trader_domain.brain_outputs import DecisionV2
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import (
        AiCallRecordV3,
        CycleStartedRecordV3,
        EpisodeOpenedRecord,
        JournalEntry,
    )
    from trader_domain.brain_used_weights import UsedWeightsBundleV1
    from trader_domain.clock import ClockBracketRead
    from trader_domain.guard_wire import RegisteredAuthority
    from trader_domain.venue_profile import VenueProfile

# This is the version of the actual mapper above, not an external strategy id.
# Its trigger is the original Core decision id, so replay keeps the same IntentKey.
BRAIN_ENTRY_STRATEGY_VERSION = (
    "brain_entry@v1.0#"
    + canonical_sha256(
        {
            "component": "trader.agent.brain.intent.intent_of",
            "mapping_version": 1,
            "entry": "SINGLE_PRICE_LIMIT_GTX_NO_TRIGGERS",
            "intent_key_version": INTENT_ID_VERSION,
        }
    )[:8]
)


@dataclass(frozen=True, slots=True)
class EntryExpectancy:
    """Actual producer capture; DATA alone supplies no acceptance or permission.

    ``configuration_generation`` remains in RAM and belongs to the SAME Core
    writer lifetime. The producer supplies its original finite Decimal under
    its financial conversion policy; this consumer invents no precision.
    Source refs retain the original scope and every outcome used by the estimate.
    """

    estimate: ExpectancyEstimate
    target: NetProfitTargetV1
    cohort: ExpectancyCohortV1
    expected_value_r: Decimal
    configuration_generation: ConfigurationGeneration
    settings_sha256: str
    source_refs: tuple[str, ...]
    recomputed_risk_reward: Decimal | None = None


class EntryExpectancySource(Protocol):
    async def for_entry(
        self,
        answer: DecisionV2,
        decision: JournalEntry,
        final: JournalEntry,
        pack: EvidencePack,
    ) -> EntryExpectancy | None:
        """Read the original prospectively declared native cohort, or UNKNOWN.

        The producer owns native source qualification and retained I/O/results.
        An estimated basis must remain estimated; this call grants no LIVE act.
        """
        ...


def _expectancy_matches(
    value: EntryExpectancy,
    generation: ConfigurationGeneration,
    settings_sha256: str,
    minimum: Decimal,
) -> bool:
    estimate, target, cohort = value.estimate, value.target, value.cohort
    return (
        value.configuration_generation == generation
        and value.settings_sha256 == settings_sha256
        and estimate.target_sha256 == target.content_sha256() == cohort.target_sha256
        and estimate.cohort_ref == cohort.cohort_ref
        and bool(cohort.case_refs)
        and len(set(cohort.case_refs)) == len(cohort.case_refs) == estimate.case_count
        and estimate.reason is None
        and estimate.expected_r is not None
        and estimate.compare(minimum) is ExpectancyComparison.AT_OR_ABOVE
        and value.expected_value_r.is_finite()
        and minimum <= value.expected_value_r
        and Fraction(value.expected_value_r) <= estimate.expected_r
        and bool(value.source_refs)
        and {cohort.cohort_ref, cohort.source_scope_ref, target.protocol_ref}
        <= set(value.source_refs)
    )


def _profile(parts: paper_inputs.NativePaperInputParts, answer: DecisionV2) -> VenueProfile | None:
    # The actual configured PAPER owner has already selected its venue. Never
    # choose the first ambiguous venue or translate an absent reference symbol.
    matches = tuple(
        row.profile
        for row in parts.policy.instruments
        if row.profile.key in parts.keys and row.profile.key.symbol == answer.symbol
    )
    return matches[0] if len(matches) == 1 else None


@dataclass(frozen=True, slots=True)
class _EntryCapture:
    service: NativePaperService
    preview: paper_inputs.NativePaperInputs
    origin: _SourceOrigin
    profile: VenueProfile
    authority: RegisteredAuthority
    terms: CapturedEntryTerms
    created_utc_ns: int
    clock: tuple[ClockBracketRead, str, str]


def _original_source(
    journal: BrainJournal, decision_entry: JournalEntry, final_entry: JournalEntry
) -> tuple[AiCallRecordV3, EpisodeOpenedRecord, CycleStartedRecordV3] | None:
    decision = decision_entry.record
    if not isinstance(decision, DecisionRecordV3):
        return None
    entries = journal.replay()
    index = {entry.record_hash: (position, entry) for position, entry in enumerate(entries)}
    selected = index.get(decision_entry.record_hash)
    if selected is None or selected[1] != decision_entry:
        return None
    # Reuse the authority owner's SAME physical join, not another parser.
    final, call, _plan, opened, started = _original_final(index, selected[0], decision)
    return (call, opened, started) if final == final_entry else None


class NativeBrainEntryPreparer:
    """One borrower of the existing PAPER, journal, file and clock owners."""

    def __init__(
        self,
        bootstrap: ProductionExecutionBootstrap,
        runtime: BrainRuntime,
        files: SettingsFile,
        authorities: BrainOrderAuthorities,
        expectancy: EntryExpectancySource,
        *,
        used_weights: OriginalUsedWeightsProducer | None = None,
    ) -> None:
        if files._journal is not runtime.journal:  # noqa: SLF001 -- Actual shared file/journal ownership.
            raise ValueError("BRAIN_ENTRY_JOURNAL_OWNER_REQUIRED")
        self._bootstrap, self._runtime, self._files = bootstrap, runtime, files
        self._authorities = authorities.for_book(RiskBook.PAPER)
        self._expectancy = expectancy
        self._used_weights = used_weights

    def _terms(
        self,
        answer: DecisionV2,
        decision_entry: JournalEntry,
        final_entry: JournalEntry,
        settings: Settings,
        authority: RegisteredAuthority,
        current: tuple[ClockBracketRead, str, str],
    ) -> tuple[CapturedEntryTerms, int] | None:
        original_source = _original_source(self._runtime.journal, decision_entry, final_entry)
        if original_source is None:
            return None
        call, opened, started = original_source
        decision = decision_entry.record
        if not isinstance(decision, DecisionRecordV3):
            return None
        parent, window = started.original_call_window, opened.original_call_window
        observation = call.received.observation
        bracket, boot, namespace = current
        if (
            parent is None
            or window is None
            or (parent.boot_id, parent.time_namespace) != (boot, namespace)
            or (window.boot_id, window.time_namespace) != (boot, namespace)
            or window.issued_mono_ns != parent.issued_mono_ns
            or window.expires_mono_ns > parent.expires_mono_ns
            or observation is None
            or call.received.exchange_ms is None
            or observation.estimate.offset_ns is None
            or bracket.monotonic_before_ns < observation.monotonic_ns
        ):
            return None
        received_ms = call.received.exchange_ms
        expires_ms = min(
            received_ms + answer.entry.ttl_min * 60_000,
            received_ms + answer.valid_for_min * 60_000,
            authority.valid_until_utc_ns // NS_PER_MS,
            received_ms + settings.get(EXEC_ENTRY_GTX_TTL_S) * 1000,
            received_ms + settings.get(EXEC_INTENT_TTL_S) * 1000,
        )
        original = OriginalDeadlineV1(
            deadline_utc_ns=expires_ms * NS_PER_MS - observation.estimate.offset_ns,
            deadline_exch_ms=expires_ms,
            origin=call.received,
        )
        assessed = assess_owned_call_timing(original, call.received)
        signal_cap = assessed.deadline_mono_ns
        if signal_cap is None:
            return None
        processing_cap = (
            bracket.monotonic_before_ns
            + paper_processing_wait_ms(settings.get(EXEC_REPORT_WAIT_MS)) * NS_PER_MS
        )
        deadline = min(signal_cap, processing_cap)
        if bracket.monotonic_after_ns >= deadline:
            return None
        created = observation.host_utc_ns + observation.estimate.offset_ns
        return (
            CapturedEntryTerms(
                decision_id=decision.decision_id,
                entry_ttl_min=answer.entry.ttl_min,
                valid_for_min=answer.valid_for_min,
                max_hold_min=answer.horizon.max_hold_min,
                entry_expires_utc_ns=expires_ms * NS_PER_MS,
                dispatch_deadline_mono_ns=deadline,
                entry_expires_mono_ns=signal_cap,
                boot_id=boot,
                time_namespace=namespace,
            ),
            created,
        )

    def _capture(
        self,
        answer: DecisionV2,
        decision_entry: JournalEntry,
        final_entry: JournalEntry,
    ) -> _EntryCapture | BrainIntentPreparationHeld:
        service = self._bootstrap.paper_service_for_admin()
        producer = self._runtime._invocations  # noqa: SLF001 -- SAME bound Core clock publisher.
        if service is None or producer is None:
            return BrainIntentPreparationHeld("BRAIN_NATIVE_ENTRY_OWNER_UNAVAILABLE")
        captured = producer.capture_completion_clock()
        preview = service.preview_inputs
        if captured is None or preview is None or preview.parts.clock is not self._runtime.clock:
            return BrainIntentPreparationHeld("BRAIN_NATIVE_ENTRY_CLOCK_UNAVAILABLE")
        parts = preview.parts
        profile = _profile(parts, answer)
        decision = decision_entry.record
        if profile is None or not isinstance(decision, DecisionRecordV3):
            return BrainIntentPreparationHeld("BRAIN_ENTRY_INSTRUMENT_UNAVAILABLE")
        authority = self._authorities.registered_authorities().get(decision.decision_id)
        if authority is None:
            return BrainIntentPreparationHeld("BRAIN_REGISTERED_ENTRY_UNAVAILABLE")
        timing = self._terms(
            answer, decision_entry, final_entry, parts.settings, authority, captured
        )
        if timing is None:
            return BrainIntentPreparationHeld("BRAIN_ORIGINAL_ENTRY_SCOPE_UNAVAILABLE")
        terms, created = timing
        _financial, origin, _funding = paper_inputs._financial_owner(parts)  # noqa: SLF001 -- Existing concrete source/lifetime join.
        return _EntryCapture(service, preview, origin, profile, authority, terms, created, captured)

    def _current(self, capture: _EntryCapture) -> bool:
        producer = self._runtime._invocations  # noqa: SLF001 -- Same original bound publisher.
        current = None if producer is None else producer.capture_completion_clock()
        if current is None:
            return False
        _financial, origin, _funding = paper_inputs._financial_owner(capture.preview.parts)  # noqa: SLF001 -- Recheck the original concrete source after I/O.
        return (
            self._runtime.available
            and current[1:] == capture.clock[1:]
            and current[0].monotonic_before_ns >= capture.clock[0].monotonic_after_ns
            and current[0].monotonic_after_ns < capture.terms.dispatch_deadline_mono_ns
            and origin is capture.origin
            and capture.service is self._bootstrap.paper_service_for_admin()
            and capture.preview is capture.service.preview_inputs
        )

    async def _expected(
        self,
        answer: DecisionV2,
        decision: JournalEntry,
        final: JournalEntry,
        pack: EvidencePack,
        capture: _EntryCapture,
    ) -> EntryExpectancy | BrainIntentPreparationHeld:
        remaining = capture.terms.dispatch_deadline_mono_ns - self._runtime.clock.monotonic_ns()
        if remaining <= 0:
            return BrainIntentPreparationHeld("BRAIN_ORIGINAL_ENTRY_DEADLINE_ELAPSED")
        origin = capture.origin
        try:
            async with asyncio.timeout(remaining / NS_PER_S):
                before = await origin.core.run(origin.store.configuration_generation)
                if before != origin.generation or not self._current(capture):
                    return BrainIntentPreparationHeld("BRAIN_ENTRY_CURRENT_SOURCE_CHANGED")
                self._files.check()
                settings_sha256 = self._files.current_digest
                minimum = self._files.minimum_net_expectancy_r()
                value = await self._expectancy.for_entry(answer, decision, final, pack)
                after = await origin.core.run(origin.store.configuration_generation)
        except TimeoutError:
            return BrainIntentPreparationHeld("BRAIN_ENTRY_EXPECTANCY_DEADLINE")
        self._files.check()
        if (
            before != after
            or after != origin.generation
            or self._files.current_digest != settings_sha256
            or self._files.minimum_net_expectancy_r() != minimum
            or not self._current(capture)
            or self._authorities.accepted_entry(capture.terms.decision_id)
            != (answer, decision, final)
        ):
            return BrainIntentPreparationHeld("BRAIN_ENTRY_CURRENT_SOURCE_CHANGED")
        if value is None or not _expectancy_matches(value, before, settings_sha256, minimum):
            return BrainIntentPreparationHeld("BRAIN_CORE_NET_EV_UNAVAILABLE")
        return value

    @staticmethod
    def _mapped(
        answer: DecisionV2,
        decision: JournalEntry,
        final: JournalEntry,
        pack: EvidencePack,
        capture: _EntryCapture,
        value: EntryExpectancy,
        used_weights: UsedWeightsBundleV1,
    ) -> PreparedBrainEntry | BrainIntentPreparationHeld:
        risk_reward = value.recomputed_risk_reward
        if risk_reward is None or not risk_reward.is_finite() or risk_reward < 0:
            return BrainIntentPreparationHeld("BRAIN_CORE_NET_RR_UNAVAILABLE")
        refs = tuple(
            dict.fromkeys(
                (decision.record_hash, final.record_hash, pack.pack_ref, *value.source_refs)
            )
        )
        if len(refs) > MAX_EVIDENCE_REFS:
            return BrainIntentPreparationHeld("BRAIN_ENTRY_EVIDENCE_SCOPE_UNAVAILABLE")
        mapped = intent_of(
            answer,
            core=CoreIntentInputs(
                book=RiskBook.PAPER,
                strategy_version_id=BRAIN_ENTRY_STRATEGY_VERSION,
                decision_id=capture.terms.decision_id,
                opportunity_id=None,
                trigger_ref=capture.terms.decision_id,
                instrument=capture.profile.key,
                reference_symbol=answer.symbol,
                contract_family=capture.profile.family,
                created_utc_ns=capture.created_utc_ns,
                margin_type_pref=None,
                evidence_refs=refs,
                risk_reward=risk_reward,
                expected_value_r=value.expected_value_r,
                registered_authority=capture.authority,
            ),
            entry_terms=capture.terms,
        )
        if isinstance(mapped, HeldIntent):
            return BrainIntentPreparationHeld(mapped.reason.value)
        if not isinstance(mapped, MappedDecision):
            return BrainIntentPreparationHeld("BRAIN_NO_ENTRY")
        return PreparedBrainEntry(
            mapped.intent, capture.terms.dispatch_deadline_mono_ns, capture.terms, used_weights
        )

    async def __call__(  # noqa: PLR0911 -- One original prefix/source agreement, with explicit incomplete-source holds.
        self,
        answer: DecisionV2,
        decision: JournalEntry,
        final: JournalEntry,
        pack: EvidencePack,
    ) -> PreparedBrainEntry | BrainIntentPreparationHeld:
        bundle: UsedWeightsBundleV1 | None = None
        try:
            producer = self._used_weights
            record = decision.record
            if producer is None or not isinstance(record, DecisionRecordV3):
                return BrainIntentPreparationHeld("BRAIN_ENTRY_USED_WEIGHTS_SOURCE_UNAVAILABLE")
            # SAME original prefix read, once, before expectancy/Core financial
            # I/O and outside financial locks. The later full generation/owner/
            # accepted-entry bracket in _expected remains mandatory unchanged.
            used = producer.capture(decision.record_hash, decision_id=record.decision_id)
            bundle = used.bundle
            if bundle is None:
                return BrainIntentPreparationHeld(
                    used.reason or "BRAIN_ENTRY_USED_WEIGHTS_UNAVAILABLE"
                )
            if (
                bundle.decision.record_hash != decision.record_hash
                or bundle.decision_id != record.decision_id
                or bundle.final_call.record_hash != final.record_hash
                or (bundle.pack_ref, bundle.pack_sha256) != (pack.pack_ref, pack.content_sha256())
            ):
                return BrainIntentPreparationHeld("BRAIN_ENTRY_USED_WEIGHTS_BINDING_REFUSED")
            capture = self._capture(answer, decision, final)
            if isinstance(capture, BrainIntentPreparationHeld):
                return replace(capture, used_weights=bundle)
            expected = await self._expected(answer, decision, final, pack, capture)
            if isinstance(expected, BrainIntentPreparationHeld):
                return replace(expected, used_weights=bundle)
            mapped = self._mapped(answer, decision, final, pack, capture, expected, bundle)
            return (
                replace(mapped, used_weights=bundle)
                if isinstance(mapped, BrainIntentPreparationHeld)
                else mapped
            )
        except (
            BrainAuthorityUnavailableError,
            CollectorUnavailable,
            NativePaperServiceUnavailableError,
            SettingsRefusedError,
        ):
            return BrainIntentPreparationHeld("BRAIN_ENTRY_NATIVE_SOURCE_UNAVAILABLE", bundle)
