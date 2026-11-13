"""Native historical scheduling facts, with no STATUS/readiness restoration.

The existing verdict projection stays unchanged: scheduled scopes still have
source=None there. This projection additionally proves their original source
hash chain. Missing verdicts remain UNKNOWN, including expired attempts.
"""

from dataclasses import dataclass

from trader.agent.brain.canary_history import CanaryFact, CanaryHistory, _native_entries
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader_domain.brain_canary import CANARY_SCHEMA_ID, canary_schema_bytes
from trader_domain.brain_canary_schedule import (
    IDLE_NS,
    CanaryTrigger,
    backoff_ns,
    due_after,
    scheduled_canary_scope_id_of,
)
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import canary_scope_id_of, request_id_of, signin_canary_scope_id_of
from trader_domain.brain_invocation import InvocationKind
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    AiInvocationRecord,
    BrainAdminRecord,
    CanaryVerdict,
    CanaryVerdictRecordV1,
    JournalEntry,
    ProviderBookState,
    ProviderStateRecord,
)
from trader_domain.brain_wire import CallPurpose
from trader_domain.canonical_json import canonical_sha256, loads_strict


@dataclass(frozen=True, slots=True)
class ScheduledCanary:
    """A past-source due suggestion, never an admission or a live permission."""

    trigger: CanaryTrigger
    source: JournalEntry
    due_utc_ns: int
    account_id: str

    @property
    def scope_id(self) -> str:
        return scheduled_canary_scope_id_of(self.trigger, self.source.record_hash)


@dataclass(frozen=True, slots=True)
class CanaryAttempt:
    dispatch: JournalEntry
    invocation: JournalEntry
    source: JournalEntry
    fact: CanaryFact | None


def _native_invocation(
    entries: tuple[JournalEntry, ...], dispatch: JournalEntry
) -> JournalEntry | None:
    debit = dispatch.record
    if type(debit) is not AiDispatchRecord:
        raise JournalBrokenError
    matches = [
        row
        for row in entries
        if type(row.record) is AiInvocationRecord
        and (
            row.record.request_id == debit.request_id
            or row.record.context.dispatch_record_hash == dispatch.record_hash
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
        or not debit.at_utc_ns <= record.at_utc_ns <= debit.deadline_utc_ns
        or entries.index(entry) <= entries.index(dispatch)
    ):
        raise JournalBrokenError
    return entry


def _root_source(
    prefix: tuple[JournalEntry, ...], debit: AiDispatchRecord
) -> JournalEntry | None:
    matches = [
        row
        for row in prefix
        if type(row.record) is BrainAdminRecord
        and (row.record.provider_id, row.record.account_id) == (debit.provider_id, debit.account_id)
        and (
            (
                row.record.verb is AdminVerb.TEST
                and row.record.before_sha256 == row.record.after_sha256
                and canary_scope_id_of(row.record_hash) == debit.cycle_id
            )
            or (
                row.record.verb is AdminVerb.SIGNIN_START
                and signin_canary_scope_id_of(row.record_hash) == debit.cycle_id
            )
        )
    ]
    if len(matches) > 1:
        raise JournalBrokenError
    return matches[0] if matches else None


def _scheduled_source(
    prefix: tuple[JournalEntry, ...],
    debit: AiDispatchRecord,
    attempts: list[CanaryAttempt],
) -> JournalEntry | None:
    matches = []
    qualified = {attempt.dispatch.record_hash for attempt in attempts}
    for row in prefix:
        record = row.record
        trigger = None
        if (
            type(record) is AiDispatchRecord
            and row.record_hash in qualified
            and (record.provider_id, record.account_id) == (debit.provider_id, debit.account_id)
        ):
            trigger = CanaryTrigger.BACKOFF
        elif (
            type(record) is ProviderStateRecord
            and record.provider_id is debit.provider_id
            and record.account_id in {None, debit.account_id}
            and record.state is ProviderBookState.QUOTA
            and record.until_utc_ns is not None
            and record.until_utc_ns <= debit.at_utc_ns
        ):
            trigger = CanaryTrigger.QUOTA_RESET
        elif (
            type(record) is AiDispatchRecord
            and record.provider_id is debit.provider_id
            and due_after(record.at_utc_ns, IDLE_NS) <= debit.at_utc_ns
        ) or (
            type(record) is AiCallRecord
            and record.result.provider_id is debit.provider_id
            and due_after(record.at_utc_ns, IDLE_NS) <= debit.at_utc_ns
        ):
            trigger = CanaryTrigger.IDLE24H
        if trigger is not None and scheduled_canary_scope_id_of(trigger, row.record_hash) == debit.cycle_id:
            matches.append(row)
    if len(matches) > 1:
        raise JournalBrokenError
    return matches[0] if matches else None


class CanaryScheduleHistory:
    """Fresh immutable projection over the exact held journal; no independent state."""

    def __init__(self, journal: BrainJournal) -> None:
        self.entries = _native_entries(journal)
        native = {fact.dispatch.record_hash: fact for fact in CanaryHistory(journal).snapshot()}
        attempts: list[CanaryAttempt] = []
        for index, row in enumerate(self.entries):
            debit = row.record
            if type(debit) is not AiDispatchRecord or debit.purpose is not CallPurpose.PROBE:
                continue
            if debit.output_schema_id != CANARY_SCHEMA_ID:
                continue
            invocation = _native_invocation(self.entries, row)
            source = _root_source(self.entries[:index], debit)
            if source is None:
                source = _scheduled_source(self.entries[:index], debit, attempts)
            if source is None or invocation is None:
                continue
            if (
                debit.role is not Role.FORECASTER
                or debit.attempt
                or debit.round_no
                or debit.episode_id is not None
                or debit.symbol is not None
            ):
                raise JournalBrokenError
            attempts.append(CanaryAttempt(row, invocation, source, native.get(row.record_hash)))
        self.attempts = tuple(attempts)

    def consumed(self, provider: ProviderId, scope: str) -> bool:
        request = request_id_of(scope, Role.FORECASTER, provider, 0)
        return any(
            isinstance(row.record, (AiDispatchRecord, AiCallRecord))
            and row.record.request_id == request
            for row in self.entries
        )

    def backoff(self, provider: ProviderId) -> ScheduledCanary | None:
        failures = 0
        last = None
        for attempt in self.attempts:
            debit = attempt.dispatch.record
            if type(debit) is not AiDispatchRecord or debit.provider_id is not provider:
                continue
            fact = attempt.fact
            if fact is not None:
                verdict = fact.entry.record
                if type(verdict) is not CanaryVerdictRecordV1:
                    raise JournalBrokenError
                if verdict.verdict is CanaryVerdict.ACCEPTED_CURRENT:
                    failures, last = 0, None
                    continue
            failures += 1
            last = attempt
        if last is None:
            return None
        debit = last.dispatch.record
        if type(debit) is not AiDispatchRecord:
            raise JournalBrokenError
        at = debit.deadline_utc_ns if last.fact is None else last.fact.entry.record.at_utc_ns
        return ScheduledCanary(
            CanaryTrigger.BACKOFF,
            last.dispatch,
            due_after(at, backoff_ns(failures)),
            debit.account_id,
        )

    def quota(self, provider: ProviderId, account: str) -> ScheduledCanary | None:
        states: dict[str | None, JournalEntry] = {}
        for row in self.entries:
            record = row.record
            if (
                type(record) is ProviderStateRecord
                and record.provider_id is provider
                and record.account_id in {None, account}
            ):
                states[record.account_id] = row
        candidates = []
        for row in states.values():
            record = row.record
            if type(record) is not ProviderStateRecord or record.state is not ProviderBookState.QUOTA:
                continue
            if record.until_utc_ns is None:
                return None
            if any(
                type(entry.record) is AiDispatchRecord
                and entry.record.provider_id is provider
                and entry.record.purpose is CallPurpose.PROBE
                and entry.record.at_utc_ns >= record.until_utc_ns
                and self.entries.index(entry) > self.entries.index(row)
                for entry in self.entries
            ):
                continue
            candidates.append(ScheduledCanary(CanaryTrigger.QUOTA_RESET, row, record.until_utc_ns, account))
        return max(candidates, key=lambda source: source.due_utc_ns) if candidates else None

    def idle(self, provider: ProviderId, account: str) -> ScheduledCanary | None:
        activity = [
            row
            for row in self.entries
            if (type(row.record) is AiDispatchRecord and row.record.provider_id is provider)
            or (type(row.record) is AiCallRecord and row.record.result.provider_id is provider)
        ]
        if not activity:
            return None
        source = max(activity, key=lambda row: (row.record.at_utc_ns, self.entries.index(row)))
        return ScheduledCanary(CanaryTrigger.IDLE24H, source, due_after(source.record.at_utc_ns, IDLE_NS), account)
