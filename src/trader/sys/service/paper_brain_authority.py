"""Non-LIVE D7 authorities from the Core-owned accepted brain journal and packs.

No TOOL request registers anything. V1/EARLY remains a prediction. The original
B2 parser, discussion quorum/veto and explicit BR-AUTH statement determine V2.
"""

from __future__ import annotations

from decimal import Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

from trader.agent.brain.call_timing import CallTimingState, assess_owned_call_timing
from trader.agent.brain.pool import original_call_plan
from trader.sys.service.brain_admin import SettingsRefusedError
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import (
    DecisionSource,
    OutcomeKind,
    RoleAnswer,
    discussion_outcome,
)
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_outputs import (
    AdvisorV1,
    DecisionAction,
    DecisionV1,
    DecisionV2,
    Parsed,
    SchemaMode,
    parse_recorded_output,
    structured_view,
)
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    BrainAdminRecord,
    BrainAdminRecordV2,
    CandidateRecord,
    CheckStatus,
    CycleStartedRecordV3,
    DecisionRecord,
    DecisionRecordV2,
    DecisionRecordV3,
    EpisodeOpenedRecord,
    FinalDecisionOrigin,
    GateVerdict,
    JournalEntry,
)
from trader_domain.brain_wire import CallOutcome, CallPurpose
from trader_domain.canonical_json import canonical_sha256
from trader_domain.guard_wire import RegisteredAuthority
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

    from trader.agent.brain.journal import BrainJournal
    from trader.sys.service.brain_packs import PackStore
    from trader_domain.brain_specs import ProviderSpec
    from trader_domain.clock import Clock


class BrainAuthorityUnavailableError(ValueError):
    """No currently readable accepted decision source; never an empty healthy source."""


# Compatibility names for the original Core-local exception API.
BrainAuthorityUnavailable = BrainAuthorityUnavailableError


def _parsed(
    record: AiCallRecord | AiCallRecordV3,
    specs: Mapping[ProviderId, ProviderSpec],
    *,
    schema_mode: SchemaMode | None = None,
) -> Parsed:
    if (
        record.check is not CheckStatus.PARSED
        or record.purpose is not CallPurpose.DECISION
        or record.result.outcome is not CallOutcome.OK
        or record.result.output_json is None
    ):
        raise BrainAuthorityUnavailableError("BRAIN_ACCEPTED_ANSWER_REQUIRED")
    if schema_mode is None:
        spec = specs.get(record.result.provider_id)
        if spec is None:
            raise BrainAuthorityUnavailableError("BRAIN_PROVIDER_SCHEMA_MODE_UNAVAILABLE")
        schema_mode = spec.schema_mode
    answer = parse_recorded_output(
        record.result.output_json, record.output_schema_id, mode=schema_mode
    )
    if not isinstance(answer, Parsed):
        raise BrainAuthorityUnavailableError("BRAIN_RECORDED_ANSWER_INVALID")
    return answer


def _answer(record: AiCallRecord, specs: Mapping[ProviderId, ProviderSpec]) -> RoleAnswer:
    parsed = _parsed(record, specs)
    if not isinstance(parsed.answer, AdvisorV1 | DecisionV1 | DecisionV2):
        raise BrainAuthorityUnavailableError("BRAIN_DISCUSSION_ANSWER_REQUIRED")
    return RoleAnswer(
        role=record.role,
        provider=record.result.provider_id,
        account_id=record.result.account_id,
        request_id=record.request_id,
        pack_ref=record.pack_ref or "",
        answer=parsed.answer,
    )


def _prior_entry(
    index: Mapping[str, tuple[int, JournalEntry]],
    record_hash: str,
    before: int,
) -> tuple[int, JournalEntry]:
    original = index.get(record_hash)
    if original is None or original[0] >= before:
        raise BrainAuthorityUnavailableError("BRAIN_ORIGINAL_ENTRY_REQUIRED")
    return original


def _original_opening(
    index: Mapping[str, tuple[int, JournalEntry]],
    position: int,
    decision: DecisionRecordV3,
) -> tuple[int, EpisodeOpenedRecord, CycleStartedRecordV3]:
    opened_index, entry = _prior_entry(index, decision.episode_opened_record_hash, position)
    opened = entry.record
    if not isinstance(opened, EpisodeOpenedRecord):
        raise BrainAuthorityUnavailableError("BRAIN_ORIGINAL_OPENING_REQUIRED")
    started_index, started_entry = _prior_entry(index, opened.started_record_hash, opened_index)
    candidate_index, candidate_entry = _prior_entry(
        index, opened.candidate_record_hash, opened_index
    )
    started, candidate = started_entry.record, candidate_entry.record
    if (
        not isinstance(started, CycleStartedRecordV3)
        or not isinstance(candidate, CandidateRecord)
        or not started_index < candidate_index
        or candidate.verdict is not GateVerdict.CANDIDATE
        or (candidate.cycle_id, candidate.episode_id, candidate.symbol, candidate.pack_ref)
        != (opened.cycle_id, opened.episode_id, opened.symbol, opened.pack_ref)
        or (started.cycle_id, started.pack_ref, started.pack_sha256)
        != (opened.cycle_id, opened.pack_ref, opened.pack_sha256)
        or (opened.cycle_id, opened.episode_id, opened.symbol, opened.pack_ref)
        != (
            decision.cycle_id,
            decision.episode_id,
            decision.outcome.symbol,
            decision.outcome.pack_ref,
        )
    ):
        raise BrainAuthorityUnavailableError("BRAIN_ORIGINAL_OPENING_JOIN_CHANGED")
    return opened_index, opened, started


def _original_final(
    index: Mapping[str, tuple[int, JournalEntry]],
    position: int,
    decision: DecisionRecordV3,
) -> tuple[
    JournalEntry,
    AiCallRecordV3,
    AiCallPlannedRecord,
    EpisodeOpenedRecord,
    CycleStartedRecordV3,
    AiDispatchRecordV3,
]:
    opened_index, opened, started = _original_opening(index, position, decision)
    if decision.final_call_record_hash is None:
        raise BrainAuthorityUnavailableError("BRAIN_ORIGINAL_FINAL_REQUIRED")
    call_index, final_entry = _prior_entry(index, decision.final_call_record_hash, position)
    final = final_entry.record
    if not isinstance(final, AiCallRecordV3):
        raise BrainAuthorityUnavailableError("BRAIN_ORIGINAL_FINAL_REQUIRED")
    debit_index, debit_entry = _prior_entry(index, final.dispatch_record_hash, call_index)
    debit = debit_entry.record
    if not isinstance(debit, AiDispatchRecordV3):
        raise BrainAuthorityUnavailableError("BRAIN_ORIGINAL_DEBIT_REQUIRED")
    plan_index, plan_entry = _prior_entry(index, debit.planned_record_hash, debit_index)
    plan = original_call_plan(final, debit_entry, plan_entry)
    if (
        not opened_index < plan_index
        or plan.episode_opened_record_hash != decision.episode_opened_record_hash
        or plan.started_record_hash != opened.started_record_hash
        or (
            final.cycle_id,
            final.episode_id,
            final.symbol,
            final.pack_ref,
            final.pack_sha256,
            final.role,
        )
        != (
            decision.cycle_id,
            decision.episode_id,
            opened.symbol,
            opened.pack_ref,
            opened.pack_sha256,
            Role.FINAL,
        )
        or plan.original_deadline.deadline_exch_ms > opened.deadline.deadline_exch_ms
        or plan.original_deadline.deadline_utc_ns > opened.deadline.deadline_utc_ns
    ):
        raise BrainAuthorityUnavailableError("BRAIN_ORIGINAL_FINAL_JOIN_CHANGED")
    return final_entry, final, plan, opened, started, debit


def _original_vote(decision: DecisionRecordV3, final: AiCallRecordV3, answer: DecisionV2) -> None:
    vote = decision.outcome.final
    logical = request_id_of(
        decision.episode_id, Role.FINAL, final.result.provider_id, 0, round_no=final.round_no
    )
    if (
        vote is None
        or (vote.request_id, vote.provider, vote.account_id, vote.structured_sha256)
        != (
            logical,
            final.result.provider_id,
            final.result.account_id,
            canonical_sha256(structured_view(answer)),
        )
        or answer.pack_hash != final.pack_ref
        or answer.symbol != decision.outcome.symbol
        or answer.action is not decision.outcome.action
    ):
        raise BrainAuthorityUnavailableError("BRAIN_ORIGINAL_FINAL_VOTE_CHANGED")


def _paper_origin_holds(
    index: Mapping[str, tuple[int, JournalEntry]],
    decision: DecisionRecordV3,
    opened: EpisodeOpenedRecord,
    started: CycleStartedRecordV3,
    origin: FinalDecisionOrigin,
) -> None:
    started_index, _started_entry = index[opened.started_record_hash]
    _settings_index, settings_entry = _prior_entry(
        index, origin.settings_record_hash, started_index
    )
    settings = settings_entry.record
    if (
        not isinstance(settings, BrainAdminRecord | BrainAdminRecordV2)
        or settings.after_sha256 != origin.settings_sha256
        or decision.final_origin != origin
        or opened.final_origin != origin
        or started.final_origin != origin
        or opened.original_final_book is not RiskBook.PAPER
        or started.original_final_book is not RiskBook.PAPER
        or opened.original_settings_sha256 is None
        or started.original_settings_sha256 is None
        or opened.original_settings_sha256 != started.original_settings_sha256
        or opened.original_ensemble_policy != started.original_ensemble_policy
        or opened.original_routing != started.original_routing
        or opened.original_drift_sigma != started.original_drift_sigma
    ):
        raise BrainAuthorityUnavailableError("BRAIN_PAPER_ORIGINAL_ORIGIN_REQUIRED")


class BrainOrderAuthorities:
    """Actual journal/pack borrower. Lifetime closes before either underlying owner."""

    def __init__(
        self,
        journal: BrainJournal,
        packs: PackStore,
        clock: Clock,
        specs: Mapping[ProviderId, ProviderSpec],
        *,
        current_paper_origin: Callable[[], FinalDecisionOrigin | None] | None = None,
    ) -> None:
        self._journal, self._packs, self._clock, self._specs = journal, packs, clock, specs
        self._current_paper_origin = current_paper_origin
        self._maps_origin: FinalDecisionOrigin | None = None
        self._closed = False
        self._failure: BrainAuthorityUnavailableError | None = None
        self._tip: str | None = None
        self._maps: dict[RiskBook, Mapping[str, RegisteredAuthority]] = {}
        self._recover_accepted()

    def _recover_accepted(self) -> None:
        """Finish only accepted V2 discussions left between the two durable appends.

        A fresh journal owner has already recovered/verified the real prefix.
        Reuse the same quorum, original pack, structured statement and expiry;
        existing decisions (including V1/EARLY) are never replaced or upgraded.
        """
        entries = self._prefix()
        completed = {
            entry.record.episode_id
            for entry in entries
            if isinstance(entry.record, DecisionRecord | DecisionRecordV2)
        }
        pending = dict.fromkeys(
            entry.record.episode_id
            for entry in entries
            if isinstance(entry.record, AiCallRecord)
            and entry.record.check is CheckStatus.PARSED
            and entry.record.role is Role.FINAL
            and entry.record.output_schema_id == "brain.decision.v2"
            and entry.record.episode_id is not None
            and entry.record.episode_id not in completed
        )
        for episode in pending:
            self._publish(episode)

    def close(self) -> None:
        self._closed = True
        self._maps.clear()

    def for_book(self, book: RiskBook) -> BookBrainAuthorities:
        if book not in (RiskBook.PAPER, RiskBook.SIMULATION):
            raise BrainAuthorityUnavailableError("BRAIN_NONLIVE_BOOK_REQUIRED")
        return BookBrainAuthorities(self, book)

    def _prefix(self) -> tuple[JournalEntry, ...]:
        if self._closed or self._failure is not None:
            raise BrainAuthorityUnavailableError("BRAIN_AUTHORITY_SOURCE_UNAVAILABLE")
        return self._journal.replay()

    def observe_result(self, record: AiCallRecord) -> None:
        """Called only after the actual Core runtime appended its accepted response."""
        if record.episode_id is None or record.check is not CheckStatus.PARSED:
            return
        try:
            self._publish(record.episode_id)
        except (OSError, ValueError) as error:
            # The provider result remains its real result. Its failed authorization
            # publication is retained here and makes every authority read unavailable.
            self._failure = BrainAuthorityUnavailableError("BRAIN_DECISION_PUBLICATION_UNAVAILABLE")
            self._failure.__cause__ = error

    def observe_decision(self, entry: JournalEntry) -> None:
        """Original owner notification after durable append/projection; no authority grant.

        Notification DATA never replaces the complete actual journal/pack join.
        The next read consumes the same owner prefix, including later failures.
        """
        del entry
        self._tip = None

    def _publish(self, episode_id: str) -> None:
        entries = self._prefix()
        if any(
            isinstance(entry.record, DecisionRecord | DecisionRecordV2)
            and entry.record.episode_id == episode_id
            for entry in entries
        ):
            return
        calls = tuple(
            entry.record
            for entry in entries
            if isinstance(entry.record, AiCallRecord)
            and entry.record.episode_id == episode_id
            and entry.record.check is CheckStatus.PARSED
        )
        finals = tuple(
            row
            for row in calls
            if row.role is Role.FINAL and row.output_schema_id == "brain.decision.v2"
        )
        if not finals:
            return
        if len(finals) != 1:
            raise BrainAuthorityUnavailableError("BRAIN_ONE_FINAL_REQUIRED")
        final = finals[0]
        parsed = _parsed(final, self._specs)
        if not isinstance(parsed.answer, DecisionV2) or final.pack_sha256 is None:
            raise BrainAuthorityUnavailableError("BRAIN_ORDER_FINAL_REQUIRED")
        pack = self._packs.get(final.pack_sha256)
        if pack is None or (pack.pack_ref, pack.content_sha256()) != (
            final.pack_ref,
            final.pack_sha256,
        ):
            raise BrainAuthorityUnavailableError("BRAIN_ORIGINAL_PACK_REQUIRED")
        statement = parsed.answer.authority
        if statement is not None and statement.valid_until_utc_ms != (
            pack.as_of_exch_ms + parsed.answer.valid_for_min * 60_000
        ):
            raise BrainAuthorityUnavailableError("BRAIN_ORIGINAL_PLAN_EXPIRY_REQUIRED")
        scoped = tuple(
            row
            for row in calls
            if row.cycle_id == final.cycle_id
            and row.symbol == final.symbol
            and row.pack_sha256 == final.pack_sha256
            and row.pack_ref == final.pack_ref
            and (row.role is not Role.FINAL or row.request_id == final.request_id)
        )
        outcome = discussion_outcome(
            tuple(_answer(row, self._specs) for row in scoped),
            pack_ref=pack.pack_ref,
            symbol=parsed.answer.symbol,
        )
        if outcome.kind is not OutcomeKind.DECIDED:
            return  # Another genuine role response may complete this discussion later.
        if outcome.final is None or outcome.final.structured_sha256 != canonical_sha256(
            structured_view(parsed.answer)
        ):
            raise BrainAuthorityUnavailableError("BRAIN_FINAL_STRUCTURED_JOIN_CHANGED")
        book: Literal["PAPER", "SIMULATION"] = (
            "PAPER" if parsed.answer.book is RiskBook.PAPER else "SIMULATION"
        )
        self._journal.append(
            DecisionRecordV2.of(
                outcome, cycle_id=final.cycle_id, at_utc_ns=self._clock.now_utc_ns(), book=book
            )
        )

    def _accepted_sources(
        self,
        entries: tuple[JournalEntry, ...],
        origin: FinalDecisionOrigin | None,
    ) -> Iterator[tuple[JournalEntry, JournalEntry, DecisionV2, RegisteredAuthority]]:
        """One original legacy B2/FINAL/pack join shared by both read projections."""
        calls = {
            entry.record.request_id: entry
            for entry in entries
            if isinstance(entry.record, AiCallRecord)
        }
        for entry in entries:
            decision = entry.record
            if not isinstance(decision, DecisionRecordV2):
                continue
            outcome = decision.outcome
            if (
                outcome.kind is not OutcomeKind.DECIDED
                or outcome.source is not DecisionSource.FINAL
                or outcome.action not in (DecisionAction.ENTER_LONG, DecisionAction.ENTER_SHORT)
                or outcome.final is None
            ):
                continue
            final_entry = calls.get(outcome.final.request_id)
            if final_entry is None:
                raise BrainAuthorityUnavailableError("BRAIN_FINAL_RECORD_JOIN_CHANGED")
            final = final_entry.record
            if not isinstance(final, AiCallRecord) or (
                final.episode_id,
                final.cycle_id,
                final.symbol,
                final.pack_ref,
                final.result.provider_id,
                final.result.account_id,
            ) != (
                decision.episode_id,
                decision.cycle_id,
                outcome.symbol,
                outcome.pack_ref,
                outcome.final.provider,
                outcome.final.account_id,
            ):
                raise BrainAuthorityUnavailableError("BRAIN_FINAL_RECORD_JOIN_CHANGED")
            parsed = _parsed(final, self._specs)
            if not isinstance(parsed.answer, DecisionV2) or final.pack_sha256 is None:
                raise BrainAuthorityUnavailableError("BRAIN_ORDER_STATEMENT_REQUIRED")
            answer = parsed.answer
            statement = answer.authority
            pack = self._packs.get(final.pack_sha256)
            if (
                statement is None
                or pack is None
                or answer.book.value != decision.book
                or answer.symbol != outcome.symbol
                or answer.action is not outcome.action
                or pack.pack_ref != outcome.pack_ref
                or statement.valid_until_utc_ms
                != pack.as_of_exch_ms + answer.valid_for_min * 60_000
                or canonical_sha256(structured_view(answer)) != outcome.final.structured_sha256
            ):
                raise BrainAuthorityUnavailableError("BRAIN_ORDER_STATEMENT_JOIN_CHANGED")
            authority = RegisteredAuthority(
                kind=statement.kind,
                symbols=statement.symbols,
                families=statement.families,
                excluded_symbols=statement.excluded_symbols,
                exclude_venues=statement.exclude_venues,
                sides=statement.sides,
                size_factor=Decimal(statement.size_factor),
                valid_until_utc_ns=statement.valid_until_utc_ms * 1_000_000,
            )
            yield entry, final_entry, answer, authority

        index = {entry.record_hash: (position, entry) for position, entry in enumerate(entries)}
        for position, entry in enumerate(entries):
            decision = entry.record
            if isinstance(decision, DecisionRecordV3):
                accepted = self._accepted_v3(index, position, entry, decision, origin)
                if accepted is not None:
                    yield accepted

    def _paper_origin(self) -> FinalDecisionOrigin | None:
        read = self._current_paper_origin
        if read is None:
            return None
        try:
            return read()
        except (OSError, ValueError, SettingsRefusedError) as error:
            raise BrainAuthorityUnavailableError(
                "BRAIN_CURRENT_PAPER_ORIGIN_UNAVAILABLE"
            ) from error

    def _origin_unchanged(self, origin: FinalDecisionOrigin | None) -> None:
        if self._paper_origin() != origin:
            raise BrainAuthorityUnavailableError("BRAIN_CURRENT_PAPER_ORIGIN_CHANGED")

    def _accepted_v3(
        self,
        index: Mapping[str, tuple[int, JournalEntry]],
        position: int,
        entry: JournalEntry,
        decision: DecisionRecordV3,
        current: FinalDecisionOrigin | None,
    ) -> tuple[JournalEntry, JournalEntry, DecisionV2, RegisteredAuthority] | None:
        outcome = decision.outcome
        if (
            decision.final_origin is None
            or outcome.kind is not OutcomeKind.DECIDED
            or outcome.source is not DecisionSource.FINAL
            or outcome.action not in (DecisionAction.ENTER_LONG, DecisionAction.ENTER_SHORT)
            or outcome.final is None
        ):
            return None  # Legacy EARLY, no FINAL, no trade or a standing veto never grants.
        if self._current_paper_origin is None:
            raise BrainAuthorityUnavailableError("BRAIN_CURRENT_PAPER_ORIGIN_UNAVAILABLE")
        if current is None or current != decision.final_origin:
            return None  # A real changed/predict-only policy does not renew an old decision.
        final_entry, final, plan, opened, started, debit = _original_final(
            index, position, decision
        )
        _paper_origin_holds(index, decision, opened, started, current)
        parsed = _parsed(final, self._specs, schema_mode=plan.schema_mode)
        if final.output_schema_id != "brain.decision.v2" or not isinstance(
            parsed.answer, DecisionV2
        ):
            raise BrainAuthorityUnavailableError("BRAIN_PAPER_FINAL_REQUIRED")
        answer = parsed.answer
        _original_vote(decision, final, answer)
        pack = self._packs.get(final.pack_sha256)
        statement = answer.authority
        if (
            answer.book is not RiskBook.PAPER
            or statement is None
            or pack is None
            or (pack.pack_ref, pack.content_sha256()) != (final.pack_ref, final.pack_sha256)
            or statement.valid_until_utc_ms != pack.as_of_exch_ms + answer.valid_for_min * 60_000
            or final.received.exchange_ms is None
            or started.started.exchange_ms is None
            or opened.opened.exchange_ms is None
            or decision.published.exchange_ms is None
            or assess_owned_call_timing(
                plan.original_deadline, final.received, after=debit.dispatched
            ).state
            is not CallTimingState.IN_WINDOW
        ):
            raise BrainAuthorityUnavailableError("BRAIN_PAPER_ORIGINAL_STATEMENT_REQUIRED")
        return (
            entry,
            final_entry,
            answer,
            RegisteredAuthority(
                kind=statement.kind,
                symbols=statement.symbols,
                families=statement.families,
                excluded_symbols=statement.excluded_symbols,
                exclude_venues=statement.exclude_venues,
                sides=statement.sides,
                size_factor=Decimal(statement.size_factor),
                valid_until_utc_ns=statement.valid_until_utc_ms * 1_000_000,
            ),
        )

    def authorities(self, book: RiskBook) -> Mapping[str, RegisteredAuthority]:
        if self._closed or self._failure is not None:
            raise BrainAuthorityUnavailableError("BRAIN_AUTHORITY_SOURCE_UNAVAILABLE")
        origin = self._paper_origin()
        tip = self._journal.tip
        if self._tip == tip and self._maps_origin == origin and book in self._maps:
            return self._maps[book]
        entries = self._prefix()
        mapped: dict[RiskBook, dict[str, RegisteredAuthority]] = {
            RiskBook.PAPER: {},
            RiskBook.SIMULATION: {},
        }
        for decision_entry, _final_entry, answer, authority in self._accepted_sources(
            entries, origin
        ):
            decision = decision_entry.record
            if isinstance(decision, DecisionRecordV2 | DecisionRecordV3):
                mapped[answer.book][decision.decision_id] = authority
        self._origin_unchanged(origin)
        self._maps_origin = origin
        self._maps = {key: MappingProxyType(value) for key, value in mapped.items()}
        self._tip = tip
        return self._maps[book]

    def accepted_entry(
        self, book: RiskBook, decision_id: str
    ) -> tuple[DecisionV2, JournalEntry, JournalEntry] | None:
        """Borrow original accepted DATA and physical refs; validate the complete prefix."""
        entries = self._prefix()
        origin = self._paper_origin()
        found: tuple[DecisionV2, JournalEntry, JournalEntry] | None = None
        for decision_entry, final_entry, answer, _authority in self._accepted_sources(
            entries, origin
        ):
            decision = decision_entry.record
            if (
                isinstance(decision, DecisionRecordV2 | DecisionRecordV3)
                and answer.book is book
                and decision.decision_id == decision_id
            ):
                found = answer, decision_entry, final_entry
        self._origin_unchanged(origin)
        return found


class BookBrainAuthorities:
    def __init__(self, owner: BrainOrderAuthorities, book: RiskBook) -> None:
        self._owner, self._book = owner, book

    def registered_authorities(self) -> Mapping[str, RegisteredAuthority]:
        return self._owner.authorities(self._book)

    def accepted_entry(
        self, decision_id: str
    ) -> tuple[DecisionV2, JournalEntry, JournalEntry] | None:
        """Borrow the same committed entry under the original book/owner lifetime."""
        return self._owner.accepted_entry(self._book, decision_id)
