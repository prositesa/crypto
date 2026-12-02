"""Finite FINAL label pass borrowed by the existing service market-task owner."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from trader.agent.brain.final_labels import (
    FinalLabelSubject,
    FinalUnavailable,
    final_scored_join,
    final_subjects,
    final_target_id,
    final_targets,
    paired_final_pool,
)
from trader.agent.brain.labels import LabelRefusedError, LabelRun
from trader_domain.brain_baseline_state import BaselineScheduleV1
from trader_domain.brain_final_label_state import (
    FinalLabelEvidenceV1,
    FinalLabelTargetV1,
    FinalPageV1,
)
from trader_domain.brain_outputs import EntryKind
from trader_domain.brain_pack import PackSession
from trader_domain.brain_records import (
    BarrierPart,
    DirectionPart,
    ExchangeTimingV1,
    LabelKind,
    OutcomeLabelRecordV3,
)
from trader_domain.brain_targets import (
    DEFAULT_LABEL_POLICY,
    LabelPolicy,
    LabelStatus,
    barrier_label,
    direction_label,
)
from trader_domain.candles import KLINE_MAX_LIMIT
from trader_domain.contract_family import ContractFamily, SessionGroup
from trader_domain.market_ports import MarketRestError

if TYPE_CHECKING:
    from trader.agent.brain.final_labels import FinalPoolPair, FinalScoredJoin
    from trader.agent.brain.journal import BrainJournal
    from trader.agent.brain.labels import PackLoader
    from trader.agent.brain.scores import BookRun, ScoreBook
    from trader.marketdata.session import MarketHub
    from trader_domain.brain_targets import SessionSpan
    from trader_domain.clock import Clock
    from trader_domain.clock_service import ObservedExchangeTime


class FinalHubSource:
    """Original metered Hub reads and owned observations; no second market cache."""

    def __init__(self, hub: MarketHub, exchange_time: ObservedExchangeTime) -> None:
        self._hub, self._exchange = hub, exchange_time

    def observe(self) -> ExchangeTimingV1:
        return ExchangeTimingV1.from_owned(self._exchange.observe())

    async def read(
        self, subject: FinalLabelSubject, target: FinalLabelTargetV1
    ) -> tuple[FinalLabelEvidenceV1, ExchangeTimingV1] | None:
        current = self._hub.view.symbol(subject.answer.symbol)
        if current is None or (current.record.family, current.record.venue) != (
            subject.facts.family,
            subject.facts.venue,
        ):
            return None
        pages: list[FinalPageV1] = []
        completions: list[int] = []
        cursor = target.start_ms
        while cursor < target.end_ms:
            end = min(target.end_ms, cursor + KLINE_MAX_LIMIT * 60000)
            page, completed = await self._hub.label_klines_snapshot(
                subject.answer.symbol, end_ms=end - 1, limit=(end - cursor) // 60000
            )
            pages.append(FinalPageV1.of(page))
            completions.append(completed)
            cursor = end
        continuous = (
            subject.facts.family.is_known
            and subject.facts.family is not ContractFamily.TRADIFI_PERPETUAL
            and subject.facts.session is PackSession.CONTINUOUS
        )
        schedule, schedule_mono = None, None
        if not continuous:
            original = self._hub.label_schedule_snapshot()
            group = current.record.session_group
            if original is None or group is SessionGroup.NONE:
                return None
            schedule = BaselineScheduleV1.of(original[0], group, target.start_ms, target.end_ms)
            schedule_mono = original[1]
            if schedule.spans(group, target.start_ms, target.end_ms) is None:
                return None
        evidence = FinalLabelEvidenceV1(
            pages=tuple(pages),
            completion_mono_ns=tuple(completions),
            continuous=continuous,
            schedule=schedule,
            schedule_observed_mono_ns=schedule_mono,
        )
        available = self.observe()
        return None if available.exchange_ms is None else (evidence, available)


def _sessions(
    evidence: FinalLabelEvidenceV1, target: FinalLabelTargetV1
) -> tuple[SessionSpan, ...] | None:
    if evidence.continuous:
        return ()
    if evidence.schedule is None:
        return None
    groups = {row.group for row in evidence.schedule.sessions}
    if len(groups) != 1:
        return None
    return evidence.schedule.spans(next(iter(groups)), target.start_ms, target.end_ms)


def final_label(
    subject: FinalLabelSubject,
    target: FinalLabelTargetV1,
    evidence: FinalLabelEvidenceV1,
    available: ExchangeTimingV1,
    *,
    policy: LabelPolicy,
    at_utc_ns: int,
) -> OutcomeLabelRecordV3 | None:
    """Existing B3 truth kernels, independently of any hypothetical success probability."""
    if target.policy.to_policy() != policy:
        raise LabelRefusedError("FINAL_ORIGINAL_POLICY_REFUSED")
    now = available.exchange_ms
    spans = _sessions(evidence, target)
    if (
        now is None
        or spans is None
        or any(
            (page.symbol, page.venue) != (subject.answer.symbol, subject.facts.venue)
            for page in evidence.pages
        )
    ):
        return None
    bars = evidence.candles()
    direction, barrier = None, None
    if target.direction is not None:
        resolved = direction_label(
            target.direction.to_target(), bars, now, policy=policy, sessions=spans
        )
        status, void, ready = resolved.status, resolved.void_reason, resolved.ready_ms
        direction = DirectionPart(
            outcome=resolved.outcome,
            log_return=resolved.log_return,
            p_ref=resolved.p_ref,
            p_end=resolved.p_end,
            ref_open_ms=resolved.ref_open_ms,
            end_ms=resolved.end_ms,
        )
    else:
        if target.barrier is None:
            raise LabelRefusedError("FINAL_ORIGINAL_TARGET_UNAVAILABLE")
        original = target.barrier
        if original.entry_kind is EntryKind.MARKET:
            reference = next((bar for bar in bars if bar.open_time_ms == target.start_ms), None)
            if (
                reference is not None
                and not original.entry_low <= reference.open <= original.entry_high
            ):
                return None  # Original activation bounds are not silently removed.
        result = barrier_label(original.to_target(), bars, now, policy=policy, sessions=spans)
        status, void, ready = result.status, result.void_reason, result.ready_ms
        barrier = BarrierPart(
            outcome=result.outcome,
            scored_as=result.scored_as,
            ambiguous=result.ambiguous,
            fill_open_ms=result.fill_open_ms,
            fill_price=result.fill_price,
            exit_open_ms=result.exit_open_ms,
            r_multiple=result.r_multiple,
            mfe_r=result.mfe_r,
            mae_r=result.mae_r,
        )
    if status is LabelStatus.PENDING:
        return None
    return OutcomeLabelRecordV3(
        at_utc_ns=at_utc_ns,
        label_id=final_target_id(subject, target),
        subject_id=subject.decision.decision_id,
        horizon_s=target.horizon_s,
        label_kind=LabelKind(target.label_kind),
        status=status,
        void_reason=void,
        ready_ms=ready,
        direction=direction,
        barrier=barrier,
        decision_record_hash=subject.decision_record_hash,
        episode_opened_record_hash=subject.decision.episode_opened_record_hash,
        final_call_record_hash=subject.final_call_record_hash,
        pack_sha256=subject.pack.content_sha256(),
        target=target,
        target_sha256=target.sha256(),
        evidence=evidence,
        available=available,
    )


class FinalLabelProducer:
    """One caller-owned pass, with each append durable before the next await."""

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        load_pack: PackLoader,
        source: FinalHubSource,
        score_book: ScoreBook,
        policy: LabelPolicy = DEFAULT_LABEL_POLICY,
    ) -> None:
        self._journal, self._clock, self._load = journal, clock, load_pack
        self._source, self._policy = source, policy
        self._scores = score_book
        self.last_score: BookRun | None = None
        self._closed = self._running = False
        self.last_run = LabelRun((), (), None)
        self.unavailable: tuple[FinalUnavailable, ...] = ()
        self.scored: tuple[FinalScoredJoin, ...] = ()
        self.paired: tuple[FinalPoolPair, ...] = ()

    def close(self) -> None:
        self._closed = True

    def _existing(self, subject: FinalLabelSubject, target: FinalLabelTargetV1) -> bool:
        matches = [
            entry.record
            for entry in self._journal.replay()
            if isinstance(entry.record, OutcomeLabelRecordV3)
            and entry.record.label_id == final_target_id(subject, target)
        ]
        if not matches:
            return False
        if (
            any(
                row.model_copy(update={"at_utc_ns": matches[0].at_utc_ns}) != matches[0]
                for row in matches
            )
            or matches[0].decision_record_hash != subject.decision_record_hash
            or matches[0].target != target
        ):
            raise LabelRefusedError("FINAL_LABEL_CONFLICT_REFUSED")
        return True

    async def advance(self) -> LabelRun:  # noqa: C901, PLR0912 -- One finite pass retains source refusals and completed durable appends across each awaited read.
        if self._closed or self._running:
            return LabelRun((), (), "FINAL_LABEL_CLOSED" if self._closed else "FINAL_LABEL_BUSY")
        self._running = True
        ids: list[str] = []
        hashes: list[str] = []
        missing: list[FinalUnavailable] = []
        reason = None
        try:
            cut = self._source.observe()
            if cut.exchange_ms is None:
                raise LabelRefusedError("FINAL_LABEL_EXCHANGE_OBSERVATION_UNAVAILABLE")  # noqa: TRY301 -- Retain completed durable results in this finite caller-owned pass.
            selected = final_subjects(self._journal.replay(), self._load)
            missing.extend(selected.unavailable)
            for subject in selected.subjects:
                targets, unavailable = final_targets(subject, policy=self._policy)
                missing.extend(unavailable)
                for target in targets:
                    if (
                        self._existing(subject, target)
                        or cut.exchange_ms < target.end_ms + self._policy.embargo_s * 1000
                    ):
                        continue
                    read = await self._source.read(subject, target)
                    if self._closed:
                        raise LabelRefusedError("FINAL_LABEL_CLOSED")  # noqa: TRY301 -- Retain completed durable results in this finite caller-owned pass.
                    if read is None:
                        missing.append(
                            FinalUnavailable(
                                subject.decision.decision_id, "FINAL_LABEL_SOURCE_UNAVAILABLE"
                            )
                        )
                        continue
                    evidence, available = read
                    label = final_label(
                        subject,
                        target,
                        evidence,
                        available,
                        policy=self._policy,
                        at_utc_ns=self._clock.now_utc_ns(),
                    )
                    if label is None:
                        missing.append(
                            FinalUnavailable(
                                subject.decision.decision_id,
                                "FINAL_LABEL_PENDING_OR_ACTIVATION_UNAVAILABLE",
                            )
                        )
                    if label is not None and not self._existing(subject, target):
                        entry = self._journal.append(label)
                        ids.append(label.label_id)
                        hashes.append(entry.record_hash)
                    if target.barrier is not None:
                        missing.append(
                            FinalUnavailable(
                                subject.decision.decision_id,
                                "FINAL_BARRIER_PROBABILITY_SEMANTICS_UNAVAILABLE",
                            )
                        )
            known = self._source.observe().exchange_ms
            if known is not None:
                prefix = self._journal.replay()
                self.scored = final_scored_join(prefix, self._load, as_of_ms=known)
                self.paired = paired_final_pool(prefix, self.scored)
                if (ids or self.last_score is None) and self.scored:
                    self.last_score = self._scores.publish(known)
        except asyncio.CancelledError:
            reason = "FINAL_LABEL_CANCELLED"
            raise
        except (LabelRefusedError, MarketRestError, ValueError) as error:
            reason = (
                error.code if isinstance(error, LabelRefusedError) else "FINAL_LABEL_SOURCE_REFUSED"
            )
        finally:
            self._running = False
            self.unavailable = tuple(missing)
            self.last_run = LabelRun(tuple(ids), tuple(hashes), reason)
        return self.last_run
