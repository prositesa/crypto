"""Non-LIVE D7 authorities from the Core-owned accepted brain journal and packs.

No TOOL request registers anything. V1/EARLY remains a prediction. The original
B2 parser, discussion quorum/veto and explicit BR-AUTH statement determine V2.
"""

from __future__ import annotations

from decimal import Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal, cast

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import (
    DecisionSource,
    OutcomeKind,
    RoleAnswer,
    discussion_outcome,
)
from trader_domain.brain_outputs import (
    AdvisorV1,
    DecisionAction,
    DecisionV1,
    DecisionV2,
    Parsed,
    parse_recorded_output,
    structured_view,
)
from trader_domain.brain_records import (
    AiCallRecord,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecord,
    AiDispatchRecordV3,
    CheckStatus,
    DecisionRecord,
    DecisionRecordV2,
    DecisionRecordV3,
    JournalEntry,
)
from trader_domain.brain_wire import CallOutcome, CallPurpose
from trader_domain.canonical_json import canonical_sha256
from trader_domain.guard_wire import RegisteredAuthority
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from trader.agent.brain.journal import BrainJournal
    from trader.sys.service.brain_packs import PackStore
    from trader_domain.brain_specs import ProviderSpec
    from trader_domain.clock import Clock


class BrainAuthorityUnavailableError(ValueError):
    """No currently readable accepted decision source; never an empty healthy source."""


# Compatibility names for the original Core-local exception API.
BrainAuthorityUnavailable = BrainAuthorityUnavailableError


def _parsed(record: AiCallRecord, specs: Mapping[ProviderId, ProviderSpec]) -> Parsed:
    if (
        record.check is not CheckStatus.PARSED
        or record.purpose is not CallPurpose.DECISION
        or record.result.outcome is not CallOutcome.OK
        or record.result.output_json is None
    ):
        raise BrainAuthorityUnavailableError("BRAIN_ACCEPTED_ANSWER_REQUIRED")
    spec = specs.get(record.result.provider_id)
    if spec is None:
        raise BrainAuthorityUnavailableError("BRAIN_PROVIDER_SCHEMA_MODE_UNAVAILABLE")
    answer = parse_recorded_output(
        record.result.output_json, record.output_schema_id, mode=spec.schema_mode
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


def _unsupported_history(
    entries: tuple[JournalEntry, ...],
    specs: Mapping[ProviderId, ProviderSpec],
    *,
    book: RiskBook | None = None,
    episode_id: str | None = None,
) -> bool:
    """Unknown ordinary history blocks only the accepted legacy order subject.

    Neither a timed EARLY decision nor a screened answer supplies a PAPER book.
    That scope still comes from the actual accepted legacy FINAL's V2 parser.
    Management and forecaster-only subjects cannot match a discussion subject.
    """
    decisions: set[tuple[str, str, str, str]] = set()
    calls: set[tuple[str, str | None, str | None, str | None, str | None]] = set()
    for entry in entries:
        record = entry.record
        if isinstance(record, DecisionRecordV3):
            decisions.add(
                (record.cycle_id, record.episode_id, record.outcome.symbol, record.outcome.pack_ref)
            )
        elif isinstance(record, AiCallRecordV3):
            calls.add(
                (
                    record.cycle_id,
                    record.episode_id,
                    record.symbol,
                    record.pack_ref,
                    record.pack_sha256,
                )
            )
        elif isinstance(record, AiCallRecordV4) and isinstance(
            record.dispatch, (AiDispatchRecord, AiDispatchRecordV3)
        ):
            debit = record.dispatch
            if debit.purpose is CallPurpose.DECISION:
                calls.add(
                    (
                        debit.cycle_id,
                        debit.episode_id,
                        debit.symbol,
                        debit.pack_ref,
                        debit.pack_sha256,
                    )
                )
    for entry in entries:
        final = entry.record
        if not (
            isinstance(final, AiCallRecord)
            and final.role is Role.FINAL
            and final.purpose is CallPurpose.DECISION
            and final.check is CheckStatus.PARSED
            and final.output_schema_id == "brain.decision.v2"
            and final.episode_id is not None
            and final.symbol is not None
            and final.pack_ref is not None
            and final.pack_sha256 is not None
            and (episode_id is None or final.episode_id == episode_id)
        ):
            continue
        subject = (final.cycle_id, final.episode_id, final.symbol, final.pack_ref)
        if subject not in decisions and (*subject, final.pack_sha256) not in calls:
            continue
        parsed = _parsed(final, specs)
        if isinstance(parsed.answer, DecisionV2) and (book is None or parsed.answer.book is book):
            return True
    return False


class BrainOrderAuthorities:
    """Actual journal/pack borrower. Lifetime closes before either underlying owner."""

    def __init__(
        self,
        journal: BrainJournal,
        packs: PackStore,
        clock: Clock,
        specs: Mapping[ProviderId, ProviderSpec],
    ) -> None:
        self._journal, self._packs, self._clock, self._specs = journal, packs, clock, specs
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
            if not _unsupported_history(entries, self._specs, episode_id=episode):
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

    def _publish(self, episode_id: str) -> None:
        entries = self._prefix()
        if _unsupported_history(entries, self._specs, episode_id=episode_id):
            return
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

    def _accepted_prefix(self, book: RiskBook) -> tuple[JournalEntry, ...]:
        entries = self._prefix()
        if _unsupported_history(entries, self._specs, book=book):
            raise BrainAuthorityUnavailableError("BRAIN_UNSUPPORTED_HISTORY")
        return entries

    def _accepted_sources(
        self, entries: tuple[JournalEntry, ...]
    ) -> Iterator[tuple[JournalEntry, JournalEntry, DecisionV2, RegisteredAuthority]]:
        """The existing original B2/decision/pack joins, shared by both read projections."""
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
            final = None if final_entry is None else final_entry.record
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
            yield (
                entry,
                cast("JournalEntry", final_entry),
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
        tip = self._journal.tip
        entries = self._accepted_prefix(book)
        if self._tip == tip and book in self._maps:
            return self._maps[book]
        mapped: dict[RiskBook, dict[str, RegisteredAuthority]] = {
            RiskBook.PAPER: {},
            RiskBook.SIMULATION: {},
        }
        for decision_entry, _final_entry, _answer, authority in self._accepted_sources(entries):
            decision = cast("DecisionRecordV2", decision_entry.record)
            mapped[RiskBook(decision.book)][decision.decision_id] = authority
        self._maps = {key: MappingProxyType(value) for key, value in mapped.items()}
        self._tip = tip
        return self._maps[book]

    def accepted_entry(
        self, book: RiskBook, decision_id: str
    ) -> tuple[DecisionV2, JournalEntry, JournalEntry] | None:
        """Original accepted non-LIVE entry DATA and refs; no new authority or parsing path."""
        entries = self._accepted_prefix(book)
        found: tuple[DecisionV2, JournalEntry, JournalEntry] | None = None
        # Consume the same complete prefix validation used by authorities, even
        # when a requested row appears before a later source failure.
        for decision_entry, final_entry, answer, _authority in self._accepted_sources(entries):
            decision = cast("DecisionRecordV2", decision_entry.record)
            if decision.book == book.value and decision.decision_id == decision_id:
                found = answer, decision_entry, final_entry
        return found


class BookBrainAuthorities:
    def __init__(self, owner: BrainOrderAuthorities, book: RiskBook) -> None:
        self._owner, self._book = owner, book

    def registered_authorities(self) -> Mapping[str, RegisteredAuthority]:
        return self._owner.authorities(self._book)

    def accepted_entry(
        self, decision_id: str
    ) -> tuple[DecisionV2, JournalEntry, JournalEntry] | None:
        """Borrow the same committed entry under this original book and owner lifetime."""
        return self._owner.accepted_entry(self._book, decision_id)
