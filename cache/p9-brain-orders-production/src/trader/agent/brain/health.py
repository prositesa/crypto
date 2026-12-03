"""The AI-health producer: measured brain state from Core's durable brain journal.

Decision AI-HEALTH-PRODUCER-20261121 with amendment AI-HEALTH-QUORUM-ONE-20261121: G07/RK-81 stay
unchanged and this producer reports, from the brains' actual journaled state (never a constant),

- ``ai_available`` True when at least ONE external brain is healthy on fresh measured evidence;
- ``malformed_ai_response`` True only when no brain is healthy and an OK brain's latest answer
  was malformed (a malformed answer counts against that brain only);
- both None (unknown, fail-closed) when the journal is broken or closed.

A brain is a provider with its account in effect (``AccountBook.current``). It is healthy when its
family is not LOCAL (GLOSSARY AI_LOCAL_ONLY: the local model never admits an entry), its recorded
state is OK or OK_WARN and has been for ``recover_hold_ns`` (GL O-01, ``ai.aal.recover_hold_s``),
its last good evidence (the OK transition a good canary echo records, or a PARSED DECISION answer)
is at most ``evidence_max_age_ns`` old, and no malformed DECISION answer came after it.

Times are the brain's own SystemClock readings, the clock that stamped the journal records; the
exchange-corrected cut never enters (lesson 35). The journal is folded incrementally only when its
tip changes; the short lock holds no I/O.
"""

import threading
from collections.abc import Iterable

from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader_domain.ai_health import UNKNOWN_AI_HEALTH, AiHealthFacts
from trader_domain.brain_catalog import FAMILY_OF, ProviderFamily, ProviderId
from trader_domain.brain_records import (
    AiCallRecord,
    AiCallRecordV2,
    AiCallRecordV3,
    AiCallRecordV4,
    AiCallRecordV5,
    BrainAdminRecord,
    BrainAdminRecordV2,
    CheckStatus,
    JournalEntry,
    NativeAiCall,
    ProviderBookState,
    ProviderStateRecord,
    WorkCheckedCompletionV1,
    WorkRefusedCompletionV1,
)
from trader_domain.brain_wire import NTC_MALFORMED_AI_RESPONSE, CallOutcome, CallPurpose
from trader_domain.clock import Clock

_HEALTHY_STATES = frozenset({ProviderBookState.OK, ProviderBookState.OK_WARN})
type _Key = tuple[ProviderId, str | None]


def _work_malformed(record: AiCallRecordV5) -> bool:
    completion = record.completion
    if isinstance(completion, WorkRefusedCompletionV1):
        return True
    if completion.check is CheckStatus.ABSTAIN and completion.check_reason is not None:
        return completion.check_reason.ntc_name == NTC_MALFORMED_AI_RESPONSE
    reason = completion.result.reason
    return reason is not None and reason.ntc_name == NTC_MALFORMED_AI_RESPONSE


def _malformed(record: NativeAiCall) -> bool:
    """A DECISION answer that arrived but cannot be used (GLOSSARY 2.12 MALFORMED_AI_RESPONSE)."""
    if isinstance(record, AiCallRecordV5):
        return _work_malformed(record)
    if isinstance(record, AiCallRecordV4):
        return record.dispatch.purpose is CallPurpose.DECISION
    if record.purpose is not CallPurpose.DECISION:
        return False
    if record.check is CheckStatus.ABSTAIN and record.check_reason is not None:
        return record.check_reason.ntc_name == NTC_MALFORMED_AI_RESPONSE
    reason = record.result.reason
    return (
        record.result.outcome is CallOutcome.ABSTAIN
        and reason is not None
        and reason.ntc_name == NTC_MALFORMED_AI_RESPONSE
    )


class BrainJournalHealth:
    """``AiHealthPort`` over the started brain's own journal and clock."""

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        evidence_max_age_ns: int,
        recover_hold_ns: int,
    ) -> None:
        if type(journal) is not BrainJournal:
            raise TypeError("the started brain's own BrainJournal is required")
        if type(evidence_max_age_ns) is not int or evidence_max_age_ns <= 0:
            raise ValueError("a positive evidence age in nanoseconds is required")
        if type(recover_hold_ns) is not int or recover_hold_ns < 0:
            raise ValueError("a non-negative recover hold in nanoseconds is required")
        self._journal, self._clock = journal, clock
        self._max_age, self._hold = evidence_max_age_ns, recover_hold_ns
        self._lock = threading.Lock()
        self._tip: str | None = None
        self._folded = 0
        self._book: AccountBook | None = None
        self._states: dict[_Key, ProviderStateRecord] = {}
        self._ok_since: dict[_Key, int] = {}
        self._good: dict[_Key, tuple[int, int]] = {}
        """(journal index, record UTC ns) of the last good evidence of each account."""
        self._bad: dict[_Key, int] = {}
        """Journal index of the last malformed DECISION answer of each account."""

    def facts(self) -> AiHealthFacts:
        with self._lock:
            try:
                self._refold()
                book = self._book
                if book is None:
                    return UNKNOWN_AI_HEALTH
                return self._judge(book, self._clock.now_utc_ns())
            except JournalBrokenError:
                return UNKNOWN_AI_HEALTH

    def _refold(self) -> None:
        tip = self._journal.tip
        if tip == self._tip:
            return
        entries = self._journal.replay()
        if self._folded and (
            len(entries) < self._folded or entries[self._folded - 1].record_hash != self._tip
        ):
            raise JournalBrokenError  # An append-only journal never rewrites a folded prefix.
        accounts_changed = self._fold(entries[self._folded :], self._folded)
        if self._book is None or accounts_changed:
            self._book = AccountBook(entries)
        self._folded, self._tip = len(entries), tip

    def _fold(self, entries: Iterable[JournalEntry], start: int) -> bool:
        """Fold new entries; True when an account or state record changes the AccountBook."""
        accounts_changed = False
        for index, entry in enumerate(entries, start):
            record = entry.record
            if isinstance(record, ProviderStateRecord):
                accounts_changed = True
                key = (record.provider_id, record.account_id)
                self._states[key] = record
                if record.state not in _HEALTHY_STATES:
                    self._ok_since.pop(key, None)
                elif record.previous not in _HEALTHY_STATES:
                    self._ok_since[key] = record.at_utc_ns
                if record.state is ProviderBookState.OK:
                    self._good[key] = (index, record.at_utc_ns)
            elif isinstance(record, BrainAdminRecord | BrainAdminRecordV2):
                accounts_changed = True
            elif isinstance(record, AiCallRecordV4 | AiCallRecordV5):
                self._fold_work(record, index)
            elif (
                isinstance(record, (AiCallRecord, AiCallRecordV2, AiCallRecordV3))
                and record.purpose is CallPurpose.DECISION
            ):
                key = (record.result.provider_id, record.result.account_id)
                if record.check is CheckStatus.PARSED:
                    self._good[key] = (index, record.at_utc_ns)
                elif _malformed(record):
                    self._bad[key] = index
        return accounts_changed

    def _fold_work(self, record: AiCallRecordV4 | AiCallRecordV5, index: int) -> None:
        key = (record.dispatch.provider_id, record.dispatch.account_id)
        if isinstance(record, AiCallRecordV4):
            if _malformed(record):
                self._bad[key] = index
            return
        if (
            isinstance(record.completion, WorkCheckedCompletionV1)
            and record.completion.check is CheckStatus.PARSED
        ):
            self._good[key] = (index, record.at_utc_ns)
        elif _malformed(record):
            self._bad[key] = index

    def _judge(self, book: AccountBook, now: int) -> AiHealthFacts:
        healthy = False
        malformed = False
        for provider in ProviderId:
            if FAMILY_OF.get(provider) is ProviderFamily.LOCAL:
                continue
            activation = book.current(provider, now)
            if activation is None:
                continue
            key = (provider, activation.account_id)
            provider_row = self._states.get((provider, None))
            row = self._states.get(key)
            if (
                row is None
                or row.state not in _HEALTHY_STATES
                or (provider_row is not None and provider_row.state not in _HEALTHY_STATES)
            ):
                continue
            good = self._good.get(key)
            bad = self._bad.get(key)
            if bad is not None and (good is None or bad > good[0]):
                malformed = True  # This OK brain's latest answer was malformed.
                continue
            since = self._ok_since.get(key)
            if (
                good is not None
                and since is not None
                and now - since >= self._hold
                and 0 <= now - good[1] <= self._max_age
            ):
                healthy = True
        return AiHealthFacts(ai_available=healthy, malformed_ai_response=malformed and not healthy)
