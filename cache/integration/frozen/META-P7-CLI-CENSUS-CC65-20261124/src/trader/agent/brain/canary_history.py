"""Historical native canary dispositions, never replayed readiness or STATUS.

Only the held journal supplies facts. Missing verdicts remain unknown; original
legacy calls without actual invocation/HUMAN lineage remain unqualified DATA.
"""

from dataclasses import dataclass

from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader_domain.brain_canary import CANARY_SCHEMA_ID, canary_schema_bytes
from trader_domain.brain_catalog import Role
from trader_domain.brain_ids import canary_scope_id_of, signin_canary_scope_id_of
from trader_domain.brain_invocation import InvocationKind
from trader_domain.brain_records import (
    RECORD_PAIRS,
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    AiInvocationRecord,
    BrainAdminRecord,
    CanaryVerdict,
    CanaryVerdictRecordV1,
    CheckStatus,
    JournalEntry,
    JournalRecord,
    RecordKind,
    verify_chain,
)
from trader_domain.brain_wire import CallOutcome, CallPurpose
from trader_domain.canonical_json import canonical_sha256, loads_strict


@dataclass(frozen=True, slots=True)
class CanaryFact:
    """A past outcome; invocation/source None means unqualified legacy provenance."""

    entry: JournalEntry
    dispatch: JournalEntry
    call: JournalEntry
    invocation: JournalEntry | None
    source: JournalEntry | None


def _native_line(entry: object) -> bytes:
    if type(entry) is not JournalEntry or not isinstance(entry.record, JournalRecord):
        raise JournalBrokenError
    record = entry.record
    if (
        type(record.kind) is not RecordKind
        or type(record.v) is not int
        or type(record) is not RECORD_PAIRS.get((record.kind, record.v))
    ):
        raise JournalBrokenError
    return entry.line()


def _native_entries(journal: BrainJournal) -> tuple[JournalEntry, ...]:
    if type(journal) is not BrainJournal:
        raise JournalBrokenError
    try:
        return verify_chain(tuple(_native_line(entry) for entry in BrainJournal.replay(journal)))
    except (TypeError, ValueError):
        raise JournalBrokenError from None


def _call_facts(debit: AiDispatchRecord, call: AiCallRecord) -> None:
    fields = (
        "request_id",
        "cycle_id",
        "episode_id",
        "symbol",
        "role",
        "purpose",
        "round_no",
        "attempt",
        "output_schema_id",
        "pack_sha256",
        "pack_ref",
        "prompt_sha256",
        "deadline_utc_ns",
    )
    if (
        any(getattr(debit, field) != getattr(call, field) for field in fields)
        or (debit.provider_id, debit.account_id, debit.model_id)
        != (call.result.provider_id, call.result.account_id, call.result.model)
        or debit.purpose is not CallPurpose.PROBE
        or debit.output_schema_id != CANARY_SCHEMA_ID
        or call.check is not CheckStatus.NOT_CHECKED
        or call.check_reason is not None
        or call.check_message is not None
        or call.result.started_utc_ns < debit.at_utc_ns
        or call.result.received_utc_ns > call.at_utc_ns
    ):
        raise JournalBrokenError


def _invocation(
    entries: tuple[JournalEntry, ...], dispatch: JournalEntry, call: AiCallRecord
) -> JournalEntry | None:
    debit = dispatch.record
    if type(debit) is not AiDispatchRecord:
        raise JournalBrokenError
    matches = [
        entry
        for entry in entries
        if type(entry.record) is AiInvocationRecord
        and (
            entry.record.request_id == debit.request_id
            or entry.record.context.dispatch_record_hash == dispatch.record_hash
        )
    ]
    if not matches:
        return None
    if len(matches) != 1:
        raise JournalBrokenError
    entry = matches[0]
    record = entry.record
    if type(record) is not AiInvocationRecord:
        raise JournalBrokenError
    context = record.context
    if (
        record.request_id != debit.request_id
        or context.dispatch_record_hash != dispatch.record_hash
        or context.provider_id is not debit.provider_id
        or context.kind is not InvocationKind.PROBE
        or not context.probe_only
        or context.episode_id is not None
        or context.scope_record_hash is not None
        or context.output_schema_id != debit.output_schema_id
        or context.deadline_utc_ns != debit.deadline_utc_ns
        or context.schema_sha256 != canonical_sha256(loads_strict(canary_schema_bytes()))
        or not debit.at_utc_ns <= record.at_utc_ns <= call.result.started_utc_ns
    ):
        raise JournalBrokenError
    return entry


def _source(entries: tuple[JournalEntry, ...], debit: AiDispatchRecord) -> JournalEntry | None:
    matches = []
    for entry in entries:
        record = entry.record
        if type(record) is not BrainAdminRecord:
            continue
        if (record.provider_id, record.account_id) != (debit.provider_id, debit.account_id):
            continue
        if (
            record.verb is AdminVerb.TEST
            and record.before_sha256 == record.after_sha256
            and canary_scope_id_of(entry.record_hash) == debit.cycle_id
        ) or (
            record.verb is AdminVerb.SIGNIN_START
            and signin_canary_scope_id_of(entry.record_hash) == debit.cycle_id
        ):
            matches.append(entry)
    if len(matches) > 1:
        raise JournalBrokenError
    return matches[0] if matches else None


def _project(entries: tuple[JournalEntry, ...]) -> tuple[CanaryFact, ...]:
    by_hash = {entry.record_hash: (index, entry) for index, entry in enumerate(entries)}
    dispatches: dict[str, JournalEntry] = {}
    calls: dict[str, JournalEntry] = {}
    seen: set[str] = set()
    facts = []
    for index, entry in enumerate(entries):
        record = entry.record
        if type(record) is AiDispatchRecord:
            if record.request_id in dispatches or record.request_id in calls:
                raise JournalBrokenError
            dispatches[record.request_id] = entry
        elif type(record) is AiCallRecord:
            if record.request_id in calls:
                raise JournalBrokenError
            calls[record.request_id] = entry
        elif type(record) is CanaryVerdictRecordV1:
            dispatched = by_hash.get(record.dispatch_record_hash)
            completed = by_hash.get(record.call_record_hash)
            if dispatched is None or completed is None or record.request_id in seen:
                raise JournalBrokenError
            debit_index, dispatch = dispatched
            call_index, call_entry = completed
            debit, call = dispatch.record, call_entry.record
            if (
                type(debit) is not AiDispatchRecord
                or type(call) is not AiCallRecord
                or not debit_index < call_index < index
                or record.request_id != debit.request_id
                or dispatches.get(record.request_id) != dispatch
                or calls.get(record.request_id) != call_entry
                or record.at_utc_ns != call.at_utc_ns
            ):
                raise JournalBrokenError
            _call_facts(debit, call)
            if record.verdict is CanaryVerdict.ACCEPTED_CURRENT and (
                call.result.outcome is not CallOutcome.OK
                or call.result.received_utc_ns > debit.deadline_utc_ns
                or call.at_utc_ns > debit.deadline_utc_ns
            ):
                raise JournalBrokenError
            invocation = _invocation(entries, dispatch, call)
            if (
                invocation is not None
                and not debit_index < by_hash[invocation.record_hash][0] < call_index
            ):
                raise JournalBrokenError
            source = _source(entries[:debit_index], debit)
            if source is not None and (
                debit.role is not Role.FORECASTER
                or debit.attempt
                or debit.round_no
                or debit.episode_id is not None
                or debit.symbol is not None
            ):
                raise JournalBrokenError
            facts.append(CanaryFact(entry, dispatch, call_entry, invocation, source))
            seen.add(record.request_id)
    return tuple(facts)


class CanaryHistory:
    """Immutable historical rows over the actual held journal, with no call authority."""

    def __init__(self, journal: BrainJournal) -> None:
        if type(journal) is not BrainJournal:
            raise JournalBrokenError
        self._journal = journal
        self._broken = False
        self._facts: tuple[CanaryFact, ...] = ()
        self.rebuild()

    def rebuild(self) -> None:
        if self._broken:
            raise JournalBrokenError
        try:
            facts = _project(_native_entries(self._journal))
        except JournalBrokenError:
            self._broken = True
            raise
        self._facts = facts

    def snapshot(self) -> tuple[CanaryFact, ...]:
        if self._broken:
            raise JournalBrokenError
        BrainJournal.replay(self._journal)
        return self._facts
