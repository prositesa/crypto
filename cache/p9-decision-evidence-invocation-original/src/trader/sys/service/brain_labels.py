"""Ordinary labels from the existing Hub, journal, pack and clock owners.

The service's existing market task awaits ``advance``. There is no timer, queue,
background task or replacement market cache here. A completed label is appended
before the next read, so cancellation cannot discard already durable evidence.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from trader.agent.brain.labels import (
    LabelRefusedError,
    LabelRun,
    LabelSubject,
    label_already_published,
    label_subjects,
)
from trader.agent.brain.scores import BookRun, ScoreBook
from trader.sys.service.brain_snapshots import daily_score_policy
from trader_domain.brain_baseline_state import (
    BaselineLabelEvidenceV1,
    BaselinePageV1,
    BaselineScheduleV1,
)
from trader_domain.brain_pack import PackSession
from trader_domain.brain_records import ExchangeTimingV1, OutcomeLabelRecord, OutcomeLabelRecordV2
from trader_domain.brain_targets import (
    DEFAULT_LABEL_POLICY,
    LabelPolicy,
    LabelStatus,
    direction_label,
    reference_open_ms,
)
from trader_domain.contract_family import ContractFamily, SessionGroup
from trader_domain.market_ports import MarketRestError

if TYPE_CHECKING:
    from trader.agent.brain.journal import BrainJournal
    from trader.agent.brain.labels import PackLoader
    from trader.agent.brain.runtime import BrainRuntime
    from trader.marketdata.session import MarketHub
    from trader.sys.service.brain_admin import SettingsFile
    from trader.sys.service.brain_packs import PackStore
    from trader_domain.brain_targets import SessionSpan
    from trader_domain.clock import Clock
    from trader_domain.clock_service import ObservedExchangeTime


class HubOutcomeSource:
    """Borrow the Hub's metered closed1m reader and its actual schedule snapshot."""

    def __init__(self, hub: MarketHub, exchange_time: ObservedExchangeTime) -> None:
        self._hub, self._exchange = hub, exchange_time

    def observe(self) -> ExchangeTimingV1:
        return ExchangeTimingV1.from_owned(self._exchange.observe())

    async def read_label(
        self, subject: LabelSubject
    ) -> tuple[BaselineLabelEvidenceV1, ExchangeTimingV1] | None:
        row, facts, target = subject.prediction, subject.facts, subject.target
        current = self._hub.view.symbol(row.symbol)
        if current is None or (current.record.family, current.record.venue) != (
            facts.family,
            facts.venue,
        ):
            return None
        continuous = (
            facts.family.is_known
            and facts.family is not ContractFamily.TRADIFI_PERPETUAL
            and facts.session is PackSession.CONTINUOUS
        )
        start = reference_open_ms(target.receipt_ms)
        end = start + target.horizon_s * 1000
        page, completed = await self._hub.label_klines_snapshot(
            row.symbol, end_ms=end - 1, limit=target.horizon_s // 60
        )
        schedule, schedule_mono = None, None
        if not continuous:
            group = current.record.session_group
            original = self._hub.label_schedule_snapshot()
            if original is None or group is SessionGroup.NONE:
                return None
            schedule = BaselineScheduleV1.of(original[0], group, start, end)
            schedule_mono = original[1]
            if schedule.spans(group, start, end) is None:
                return None
        evidence = BaselineLabelEvidenceV1(
            page=BaselinePageV1.of(page),
            completion_mono_ns=completed,
            continuous=continuous,
            schedule=schedule,
            schedule_observed_mono_ns=schedule_mono,
        )
        # Actual owned reading AFTER the REST response and schedule selection.
        # fetched UTC and theoretical ready_ms never stand in for availability.
        available = self.observe()
        if available.exchange_ms is None:
            return None
        return evidence, available


def _spans(
    evidence: BaselineLabelEvidenceV1, subject: LabelSubject
) -> tuple[SessionSpan, ...] | None:
    if evidence.continuous:
        return ()
    if evidence.schedule is None:
        return None
    groups = {row.group for row in evidence.schedule.sessions}
    if len(groups) != 1:
        return None
    start = reference_open_ms(subject.target.receipt_ms)
    return evidence.schedule.spans(
        next(iter(groups)), start, start + subject.target.horizon_s * 1000
    )


def published_label(
    subject: LabelSubject,
    evidence: BaselineLabelEvidenceV1,
    available: ExchangeTimingV1,
    *,
    policy: LabelPolicy,
    at_utc_ns: int,
) -> OutcomeLabelRecordV2 | None:
    """The existing direction kernel, bound to original source and learned cut."""
    now = available.exchange_ms
    if now is None or (evidence.page.symbol, evidence.page.venue) != (
        subject.prediction.symbol,
        subject.facts.venue,
    ):
        return None
    spans = _spans(evidence, subject)
    if spans is None:
        return None
    label = direction_label(
        subject.target, evidence.page.candles(), now, policy=policy, sessions=spans
    )
    if label.status is LabelStatus.PENDING:
        return None
    original = OutcomeLabelRecord.of_direction(
        label,
        subject_id=subject.prediction.prediction_id,
        horizon_s=subject.target.horizon_s,
        at_utc_ns=at_utc_ns,
    )
    return OutcomeLabelRecordV2(
        **original.model_dump(mode="python", exclude={"v"}),
        prediction_record_hash=subject.prediction_record_hash,
        evidence=evidence,
        available=available,
    )


class OrdinaryLabelOwner:
    """One caller-owned pass; same market task owns all awaited reads and cleanup."""

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        load_pack: PackLoader,
        source: HubOutcomeSource,
        scores: ScoreBook,
        policy: LabelPolicy = DEFAULT_LABEL_POLICY,
    ) -> None:
        self._journal, self._clock, self._load = journal, clock, load_pack
        self._source, self._scores, self._policy = source, scores, policy
        self._closed = self._running = False
        self.last_run = LabelRun((), (), None)
        self.last_score: BookRun | None = None

    def close(self) -> None:
        """Close admission before the service cancels/joins its original market task."""
        self._closed = True

    def _publish_score(self, *, changed: bool) -> str | None:
        # Publish on new durable outcomes, or once from this owner's actual
        # current cut after restart. Repeated market notifications do not append
        # identical knowledge under a succession of new timestamps.
        if not changed and self.last_score is not None:
            return self.last_score.reason
        cut = self._source.observe()
        if cut.exchange_ms is None or not any(
            isinstance(entry.record, OutcomeLabelRecordV2) for entry in self._journal.replay()
        ):
            return None
        self.last_score = self._scores.publish(cut.exchange_ms)
        return self.last_score.reason

    async def advance(self) -> LabelRun:
        if self._closed or self._running:
            return LabelRun((), (), "LABEL_OWNER_CLOSED" if self._closed else "LABEL_OWNER_BUSY")
        self._running = True
        ids: list[str] = []
        hashes: list[str] = []
        reason = None
        try:
            cut = self._source.observe()
            if cut.exchange_ms is None:
                raise LabelRefusedError("LABEL_EXCHANGE_OBSERVATION_UNAVAILABLE")  # noqa: TRY301 -- One pass retains a typed source refusal and any earlier durable results.
            subjects = label_subjects(
                self._journal.replay(),
                load_pack=self._load,
                now_ms=cut.exchange_ms,
                policy=self._policy,
            )
            for subject in subjects:
                try:
                    read = await self._source.read_label(subject)
                except MarketRestError:
                    reason = "LABEL_SOURCE_UNAVAILABLE"
                    continue
                if self._closed:
                    raise LabelRefusedError("LABEL_OWNER_CLOSED")  # noqa: TRY301 -- Recheck after the same owner's awaited market read.
                if read is None:
                    reason = "LABEL_SOURCE_UNAVAILABLE"
                    continue
                evidence, available = read
                label = published_label(
                    subject,
                    evidence,
                    available,
                    policy=self._policy,
                    at_utc_ns=self._clock.now_utc_ns(),
                )
                if label is None:
                    reason = "LABEL_SOURCE_PENDING"
                    continue
                if label_already_published(self._journal.replay(), subject):
                    continue
                entry = self._journal.append(label)
                ids.append(label.label_id)
                hashes.append(entry.record_hash)
                # No await between the source cut, final recheck and append.
            reason = self._publish_score(changed=bool(hashes)) or reason
        except LabelRefusedError as error:
            reason = error.code
        except asyncio.CancelledError:
            reason = "LABEL_CANCELLED"
            raise
        finally:
            self._running = False
            self.last_run = LabelRun(tuple(ids), tuple(hashes), reason)
        return self.last_run


def production_labels(
    runtime: BrainRuntime,
    files: SettingsFile,
    packs: PackStore,
    hub: MarketHub,
    exchange_time: ObservedExchangeTime,
) -> OrdinaryLabelOwner:
    """Use the same journal, native Hub, validated HUMAN policy and original packs."""
    if files._journal is not runtime.journal:  # noqa: SLF001 -- Same existing Settings publication owner.
        raise LabelRefusedError("LABEL_SETTINGS_JOURNAL_REQUIRED")
    # The label rule is the existing explicit B3 LabelPolicy default. This tree
    # has no label.* Settings producer; only the scoring policy is read below.
    return OrdinaryLabelOwner(
        runtime.journal,
        runtime.clock,
        load_pack=packs.get,
        source=HubOutcomeSource(hub, exchange_time),
        scores=ScoreBook(
            runtime.journal,
            runtime.clock,
            load_pack=packs.get,
            policy=lambda: daily_score_policy(files),
        ),
    )
