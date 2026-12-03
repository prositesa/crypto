"""Quota-free baseline journal borrower on the existing cycle and service lifetime."""

from bisect import bisect_right
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader_domain.brain_baseline_state import (
    BaselineLabelEvidenceV1,
    BaselinePolicyV1,
    BaselineScoreV1,
    DirectionLabelPayloadV1,
    DirectionTargetPayloadV1,
)
from trader_domain.brain_baselines import (
    CLIMATOLOGY_V1,
    NAIVE_MOMENTUM_SIGN2_V1,
    BaselineForecastV1,
    BaselineId,
    BaselineSourceV1,
    BaselineTrainingRowV1,
    MomentumFitV1,
    PublishedMomentumFitV1,
    climatology_forecast,
    features_of,
    fit_momentum,
    momentum_forecast,
)
from trader_domain.brain_pack import EvidencePack, PackSession
from trader_domain.brain_records import (
    GENESIS_HASH,
    BaselineCohortRecord,
    BaselineFeatureWitnessV1,
    BaselineModelRecord,
    BaselineOutcomeRecord,
    BaselineScoreRecord,
    BaselineSubjectV1,
    ExchangeTimingV1,
    JournalEntry,
)
from trader_domain.brain_scoring import ScoredForecast, ScoreKind, forecast_metrics, probs_of_counts
from trader_domain.brain_targets import (
    CLIMATOLOGY_DAYS,
    CLIMATOLOGY_HORIZONS_S,
    DAY_MS,
    MINUTE_MS,
    SECOND_MS,
    LabelStatus,
    direction_label,
    reference_open_ms,
)
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractFamily, SessionGroup


class BaselineRefusedError(ValueError):
    """A missing original fact remains HOLD; it is never filled from current settings."""


@dataclass(frozen=True, slots=True)
class CapturedBaselinePack:
    build: PackBuild
    as_of_exch_ms: int
    captured: ExchangeTimingV1
    witnesses: Mapping[str, BaselineFeatureWitnessV1]
    session_groups: Mapping[str, SessionGroup]


class BaselineSource(Protocol):
    def capture(
        self,
        symbols: tuple[str, ...],
        *,
        build_pack: Callable[[int, tuple[str, ...]], PackBuild],
        observe: Callable[[], ExchangeTimingV1],
        exchange_ms: Callable[[], int],
    ) -> CapturedBaselinePack: ...

    async def read_label(
        self, cohort: BaselineCohortRecord, subject: BaselineSubjectV1
    ) -> tuple[BaselineLabelEvidenceV1, ExchangeTimingV1] | None: ...


@dataclass(frozen=True, slots=True)
class BaselineRun:
    outcomes: tuple[str, ...] = ()
    models: tuple[str, ...] = ()
    scores: tuple[str, ...] = ()


type _SubjectKey = tuple[str, str, int]
type _Scope = tuple[str, int]
type _ScoreScope = tuple[BaselineId, str | None, int]


class BaselineBook:
    """Maintained original cohorts/results; no provider, budget, timer or second journal."""

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        load_pack: Callable[[str], EvidencePack | None],
        observe: Callable[[], ExchangeTimingV1],
        source: BaselineSource | None = None,
    ) -> None:
        self.journal, self.clock = journal, clock
        self._load, self._observe, self._source = load_pack, observe, source
        self._count = 0
        self._tip = GENESIS_HASH
        self._prefixes = {GENESIS_HASH}
        self._cohorts: dict[int, JournalEntry] = {}
        self._subjects: dict[_SubjectKey, tuple[BaselineCohortRecord, BaselineSubjectV1]] = {}
        self._pending: dict[_SubjectKey, int] = {}
        self._pending_after: tuple[int, _SubjectKey] | None = None
        self._outcomes: dict[_SubjectKey, JournalEntry] = {}
        self._models: dict[_Scope, list[JournalEntry]] = {}
        self._scores: dict[_ScoreScope, JournalEntry] = {}
        self._maintenance = False
        self._capture_generation = 0
        self._last_attempt_boundary: int | None = None
        self.last_refusal: str | None = None
        self._refresh()

    @property
    def capture_count(self) -> int:
        self._refresh()
        return len(self._cohorts)

    @property
    def maintenance_generation(self) -> int:
        """Existing cycle boundary attempts, including an unavailable current pack."""
        return self._capture_generation

    def _refresh(self) -> None:
        if self.journal.tip == self._tip:
            return
        entries = self.journal.replay()
        if len(entries) < self._count or (
            self._count and entries[self._count - 1].record_hash != self._tip
        ):
            raise BaselineRefusedError("BASELINE_ORIGINAL_PREFIX_REQUIRED")
        for entry in entries[self._count :]:
            self._fold(entry)
            self._prefixes.add(entry.record_hash)
        self._count, self._tip = len(entries), entries[-1].record_hash if entries else GENESIS_HASH

    def _fold(self, entry: JournalEntry) -> None:
        row = entry.record
        if isinstance(row, BaselineCohortRecord):
            self._fold_cohort(entry, row)
        elif isinstance(row, BaselineOutcomeRecord):
            self._fold_outcome(entry, row)
        elif isinstance(row, BaselineModelRecord):
            if row.fit.source.prefix_sha256 not in self._prefixes:
                raise BaselineRefusedError("BASELINE_MODEL_ORIGINAL_PREFIX_REQUIRED")
            self._models.setdefault((row.fit.symbol, row.fit.horizon_s), []).append(entry)
        elif isinstance(row, BaselineScoreRecord):
            if row.source_tip_hash not in self._prefixes:
                raise BaselineRefusedError("BASELINE_SCORE_ORIGINAL_PREFIX_REQUIRED")
            self._scores[(row.baseline, row.symbol, row.horizon_s)] = entry

    def _fold_cohort(self, entry: JournalEntry, row: BaselineCohortRecord) -> None:
        if row.source_tip_hash not in self._prefixes:
            raise BaselineRefusedError("BASELINE_ORIGINAL_PREFIX_REQUIRED")
        if row.boundary_exch_ms in self._cohorts:
            raise BaselineRefusedError("BASELINE_COHORT_CONFLICT")
        self._cohorts[row.boundary_exch_ms] = entry
        for subject in row.subjects:
            key = entry.record_hash, subject.symbol, subject.horizon_s
            self._subjects[key] = row, subject
            if subject.target is not None:
                self._pending[key] = (
                    reference_open_ms(subject.target.receipt_ms)
                    + (subject.horizon_s + row.policy.embargo_s) * SECOND_MS
                )

    def _fold_outcome(self, entry: JournalEntry, row: BaselineOutcomeRecord) -> None:
        key = row.cohort_record_hash, row.symbol, row.horizon_s
        held = self._subjects.get(key)
        if held is None or held[1].target is None or key in self._outcomes:
            raise BaselineRefusedError("BASELINE_ORIGINAL_TARGET_REQUIRED")
        target = held[1].target.to_target()
        ref = reference_open_ms(target.receipt_ms)
        end = ref + target.horizon_s * SECOND_MS
        if (row.label.ref_open_ms, row.label.end_ms, row.label.ready_ms) != (
            ref,
            end,
            end + held[0].policy.embargo_s * SECOND_MS,
        ):
            raise BaselineRefusedError("BASELINE_ORIGINAL_LABEL_GEOMETRY_REQUIRED")
        if row.evidence.page.end_ms != end - 1:
            raise BaselineRefusedError("BASELINE_ORIGINAL_PAGE_REQUIRED")
        self._outcomes[key] = entry
        self._pending.pop(key, None)

    def _pack(self, cohort: BaselineCohortRecord) -> EvidencePack:
        pack = self._load(cohort.pack_sha256)
        if pack is None or (pack.pack_ref, pack.content_sha256()) != (
            cohort.pack_ref,
            cohort.pack_sha256,
        ):
            raise BaselineRefusedError("BASELINE_ORIGINAL_PACK_REQUIRED")
        return pack

    def _model(self, symbol: str, horizon: int, cut: int) -> PublishedMomentumFitV1 | None:
        eligible: list[BaselineModelRecord] = []
        for entry in self._models.get((symbol, horizon), ()):
            row = entry.record
            if (
                isinstance(row, BaselineModelRecord)
                and row.published.exchange_ms is not None
                and row.published.exchange_ms <= cut
                and row.fit.input_cut_exch_ms <= cut
            ):
                eligible.append(row)
        if not eligible:
            return None
        row = max(
            enumerate(eligible), key=lambda item: (item[1].published.exchange_ms or 0, item[0])
        )[1]
        return PublishedMomentumFitV1(fit=row.fit, published_exch_ms=row.published.exchange_ms)

    def capture(
        self,
        boundary_exch_ms: int,
        symbols: tuple[str, ...],
        policy: BaselinePolicyV1,
        *,
        build_pack: Callable[[int, tuple[str, ...]], PackBuild],
        exchange_ms: Callable[[], int],
    ) -> CapturedBaselinePack:
        """Capture synchronously before AI route/quota admission; never await here."""
        self._refresh()
        existing = self._cohorts.get(boundary_exch_ms)
        if existing is not None:
            row = existing.record
            if not isinstance(row, BaselineCohortRecord):
                raise BaselineRefusedError("BASELINE_COHORT_REQUIRED")
            old_pack = self._pack(row)
            return CapturedBaselinePack(
                PackBuild(old_pack, ()),
                old_pack.as_of_exch_ms,
                row.captured,
                {
                    s.symbol: s.feature_witness
                    for s in row.subjects
                    if s.feature_witness is not None
                },
                {s.symbol: s.session_group for s in row.subjects},
            )
        if self._last_attempt_boundary != boundary_exch_ms:
            self._last_attempt_boundary = boundary_exch_ms
            self._capture_generation += 1
        prefix = self.journal.tip
        if self._source is None:
            timing = self._observe()
            cut = timing.exchange_ms if timing.exchange_ms is not None else exchange_ms()
            capture = CapturedBaselinePack(build_pack(cut, symbols), cut, timing, {}, {})
        else:
            capture = self._source.capture(
                symbols, build_pack=build_pack, observe=self._observe, exchange_ms=exchange_ms
            )
        pack = capture.build.pack
        if pack is None:
            return capture
        if pack.as_of_exch_ms != capture.as_of_exch_ms:
            raise BaselineRefusedError("BASELINE_ORIGINAL_PACK_CUT_REQUIRED")
        subjects: list[BaselineSubjectV1] = []
        for facts in sorted(pack.symbols, key=lambda f: f.symbol):
            features = features_of(pack, facts.symbol)
            witness = capture.witnesses.get(facts.symbol)
            source = BaselineSourceV1(
                prefix_sha256=prefix,
                source_sha256=canonical_sha256(witness.model_dump(mode="python"))
                if witness is not None
                else canonical_sha256(
                    {"pack": pack.content_sha256(), "symbol": facts.symbol, "source": "UNKNOWN"}
                ),
                available_exch_ms=capture.captured.exchange_ms if witness is not None else None,
            )
            for horizon in policy.horizons_s:
                target = None
                subjects.append(
                    BaselineSubjectV1(
                        symbol=facts.symbol,
                        horizon_s=horizon,
                        session_group=capture.session_groups.get(facts.symbol, SessionGroup.NONE),
                        feature_witness=witness,
                        target=target,
                        climatology=climatology_forecast(
                            features, source=source, horizon_s=horizon
                        ),
                        momentum=momentum_forecast(
                            features,
                            source=source,
                            horizon_s=horizon,
                            model=self._model(facts.symbol, horizon, pack.as_of_exch_ms),
                        ),
                    )
                )
        produced = self._observe()
        final_subjects: list[BaselineSubjectV1] = []
        for subject in subjects:
            features = features_of(pack, subject.symbol)
            target = None
            if (
                subject.feature_witness is not None
                and features is not None
                and produced.exchange_ms is not None
                and produced.exchange_ms >= pack.as_of_exch_ms
            ):
                theta = (
                    features.stats.theta_1h
                    if subject.horizon_s == CLIMATOLOGY_HORIZONS_S[0]
                    else features.stats.theta_4h
                )
                target = DirectionTargetPayloadV1(
                    as_of_ms=pack.as_of_exch_ms,
                    receipt_ms=produced.exchange_ms,
                    recorded_ms=produced.exchange_ms,
                    horizon_s=subject.horizon_s,
                    theta=theta,
                )
            final_subjects.append(
                BaselineSubjectV1.model_validate(
                    {**subject.model_dump(mode="python"), "target": target}, strict=True
                )
            )
        if final_subjects:
            self.journal.append(
                BaselineCohortRecord(
                    at_utc_ns=self.clock.now_utc_ns(),
                    boundary_exch_ms=boundary_exch_ms,
                    pack_sha256=pack.content_sha256(),
                    pack_ref=pack.pack_ref,
                    source_tip_hash=prefix,
                    policy=policy,
                    captured=capture.captured,
                    produced=produced,
                    subjects=tuple(final_subjects),
                )
            )
            self._refresh()
        return capture

    async def advance(self) -> BaselineRun:
        """One bounded mature-label pass on the existing event-task lifetime."""
        if self._maintenance:
            raise BaselineRefusedError("BASELINE_MAINTENANCE_BUSY")
        self._maintenance = True
        outcomes: list[str] = []
        try:
            self._refresh()
            current = self._observe().exchange_ms
            ready = (
                []
                if current is None
                else sorted((at, key) for key, at in self._pending.items() if at <= current)
            )
            # Unavailable original ranges remain pending. Continue after the
            # last attempted target, then wrap, so they cannot monopolize each
            # bounded pass. Reopen restores every original target from the
            # journal; this marker only belongs to the existing book lifetime.
            start = 0 if self._pending_after is None else bisect_right(ready, self._pending_after)
            for at, key in (ready[start:] + ready[:start])[:16]:
                entry = await self._advance_subject(key)
                self._pending_after = at, key
                if entry is not None:
                    outcomes.append(entry.record_hash)
                    self._refresh()
            models, scores = self._publish()
            self.last_refusal = None
            return BaselineRun(tuple(outcomes), models, scores)
        except BaselineRefusedError as error:
            self.last_refusal = str(error)
            return BaselineRun(tuple(outcomes))
        finally:
            self._maintenance = False

    async def _advance_subject(self, key: _SubjectKey) -> JournalEntry | None:
        cohort, subject = self._subjects[key]
        if self._source is None or subject.target is None:
            return None
        result = await self._source.read_label(cohort, subject)
        if result is None:
            return None
        evidence, available = result
        label = self._label(cohort, subject, evidence, available)
        if label is None:
            return None
        return self.journal.append(
            BaselineOutcomeRecord(
                at_utc_ns=self.clock.now_utc_ns(),
                cohort_record_hash=key[0],
                symbol=key[1],
                horizon_s=key[2],
                label=label,
                evidence=evidence,
                available=available,
                source_sha256=evidence.sha256(),
            )
        )

    def _label(
        self,
        cohort: BaselineCohortRecord,
        subject: BaselineSubjectV1,
        evidence: BaselineLabelEvidenceV1,
        available: ExchangeTimingV1,
    ) -> DirectionLabelPayloadV1 | None:
        if subject.target is None or available.exchange_ms is None:
            return None
        target = subject.target.to_target()
        facts = self._pack(cohort).facts_of(subject.symbol)
        continuous = (
            facts is not None
            and facts.family is not ContractFamily.TRADIFI_PERPETUAL
            and facts.family.is_known
            and facts.session is PackSession.CONTINUOUS
        )
        if evidence.continuous != continuous:
            raise BaselineRefusedError("BASELINE_ORIGINAL_FAMILY_REQUIRED")
        start = reference_open_ms(target.receipt_ms)
        end = start + target.horizon_s * SECOND_MS
        spans = (
            ()
            if continuous
            else None
            if evidence.schedule is None
            else evidence.schedule.spans(subject.session_group, start, end)
        )
        if spans is None or any(span.session is PackSession.UNKNOWN for span in spans):
            return None
        candles = evidence.page.candles()
        expected = tuple(range(start, end, MINUTE_MS))
        closed = any(span.session is PackSession.NO_TRADING for span in spans)
        actual = tuple(c.open_time_ms for c in candles)
        known_range = actual == expected or (
            len(actual) == len(expected) and actual[0] <= start and actual[-1] >= end - MINUTE_MS
        )
        if not known_range and not closed:
            return None
        label = direction_label(
            target,
            candles,
            available.exchange_ms,
            policy=cohort.policy.label_policy(),
            sessions=spans,
        )
        return None if label.status is LabelStatus.PENDING else DirectionLabelPayloadV1.of(label)

    def _training(self, scope: _Scope, cut: int) -> tuple[BaselineTrainingRowV1, ...]:
        rows: list[BaselineTrainingRowV1] = []
        for key, (cohort, subject) in self._subjects.items():
            if (subject.symbol, subject.horizon_s) != scope or subject.target is None:
                continue
            entry = self._outcomes.get(key)
            if entry is None or not isinstance(entry.record, BaselineOutcomeRecord):
                continue
            outcome = entry.record
            if (
                outcome.label.status is not LabelStatus.RESOLVED
                or outcome.available.exchange_ms is None
                or outcome.available.exchange_ms > cut
            ):
                continue
            pack = self._pack(cohort)
            features = features_of(pack, subject.symbol)
            if (
                features is None
                or not max(0, cut - CLIMATOLOGY_DAYS * DAY_MS) <= features.as_of_exch_ms < cut
            ):
                continue
            rows.append(
                BaselineTrainingRowV1.from_label(
                    features,
                    subject.target.to_target(),
                    outcome.label.to_label(),
                    label_policy=cohort.policy.label_policy(),
                    label_available_exch_ms=outcome.available.exchange_ms,
                    source_ref=entry.record_hash,
                )
            )
        return tuple(rows)

    def _publish(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        timing = self._observe()
        cut = timing.exchange_ms
        if cut is None:
            return (), ()
        models: list[str] = []
        scores: list[str] = []
        scopes = sorted({(s.symbol, s.horizon_s) for _, s in self._subjects.values()})
        for scope in scopes:
            rows = self._training(scope, cut)
            digest = canonical_sha256(
                tuple(sorted(row.canonical().decode("ascii") for row in rows))
            )
            old = self._models.get(scope, ())
            last = old[-1].record if old else None
            if rows and (
                not isinstance(last, BaselineModelRecord) or last.fit.source.source_sha256 != digest
            ):
                fit = fit_momentum(
                    rows,
                    source=BaselineSourceV1(
                        prefix_sha256=self.journal.tip, source_sha256=digest, available_exch_ms=cut
                    ),
                    symbol=scope[0],
                    horizon_s=scope[1],
                    input_cut_exch_ms=cut,
                )
                if isinstance(fit, MomentumFitV1):
                    published = self._observe()
                    if published.exchange_ms is not None and published.exchange_ms < cut:
                        continue
                    entry = self.journal.append(
                        BaselineModelRecord(
                            at_utc_ns=self.clock.now_utc_ns(),
                            fit=fit,
                            fit_sha256=fit.sha256(),
                            published=published,
                        )
                    )
                    models.append(entry.record_hash)
                    self._refresh()
            for baseline in BaselineId:
                scored = self._score(scope, baseline, cut)
                if scored is not None:
                    scores.append(scored.record_hash)
        return tuple(models), tuple(scores)

    def _score(self, scope: _Scope, baseline: BaselineId, cut: int) -> JournalEntry | None:
        items = []
        observations: dict[tuple[int, str], ScoredForecast] = {}
        counts = dict.fromkeys(
            ("total", "available", "unavailable", "pending", "resolved", "void", "late"), 0
        )
        policy: BaselinePolicyV1 | None = None
        for key, (cohort, subject) in self._subjects.items():
            if (subject.symbol, subject.horizon_s) != scope:
                continue
            pack = self._pack(cohort)
            if pack.as_of_exch_ms > cut:
                continue
            policy = cohort.policy
            forecast = (
                subject.climatology if baseline is BaselineId.CLIMATOLOGY else subject.momentum
            )
            entry = self._outcomes.get(key)
            outcome = (
                entry.record
                if entry is not None and isinstance(entry.record, BaselineOutcomeRecord)
                else None
            )
            if outcome is not None and (
                outcome.available.exchange_ms is None or outcome.available.exchange_ms > cut
            ):
                outcome = None
            counts["total"] += 1
            known = isinstance(forecast, BaselineForecastV1)
            counts["available" if known else "unavailable"] += 1
            status = outcome.label.status if outcome is not None else LabelStatus.PENDING
            counts[
                {
                    LabelStatus.PENDING: "pending",
                    LabelStatus.RESOLVED: "resolved",
                    LabelStatus.VOID: "void",
                    LabelStatus.EXCLUDED_LATE: "late",
                }[status]
            ] += 1
            items.append(
                (key, entry.record_hash if outcome is not None and entry is not None else None)
            )
            if (
                isinstance(forecast, BaselineForecastV1)
                and outcome is not None
                and outcome.label.outcome is not None
                and outcome.available.exchange_ms is not None
            ):
                clim = (
                    forecast.features.stats.clim_1h
                    if scope[1] == CLIMATOLOGY_HORIZONS_S[0]
                    else forecast.features.stats.clim_4h
                )
                obs = ScoredForecast(
                    cycle_ms=pack.as_of_exch_ms,
                    symbol=scope[0],
                    kind=ScoreKind.FORECAST,
                    label=outcome.label.status,
                    resolved_ms=outcome.available.exchange_ms,
                    probs=forecast.probabilities,
                    clim=probs_of_counts(clim),
                    outcome=outcome.label.outcome,
                )
                index = obs.cycle_ms, obs.symbol
                previous = observations.get(index)
                if previous is not None and previous != obs:
                    raise BaselineRefusedError("BASELINE_SCORE_EVENT_CONFLICT")
                observations[index] = obs
        if policy is None:
            return None
        digest = canonical_sha256(tuple(items))
        old = self._scores.get((baseline, scope[0], scope[1]))
        if (
            old is not None
            and isinstance(old.record, BaselineScoreRecord)
            and old.record.input_sha256 == digest
        ):
            return None
        score = BaselineScoreV1(
            baseline=baseline,
            recipe_id=CLIMATOLOGY_V1
            if baseline is BaselineId.CLIMATOLOGY
            else NAIVE_MOMENTUM_SIGN2_V1,
            cadence_s=policy.cadence_s,
            half_life_days=policy.half_life_days,
            n_total=counts["total"],
            n_available=counts["available"],
            n_unavailable=counts["unavailable"],
            n_pending=counts["pending"],
            n_resolved=counts["resolved"],
            n_void=counts["void"],
            n_late=counts["late"],
            n_scored=len(observations),
            metrics=forecast_metrics(
                tuple(observations.values()),
                horizon_s=scope[1],
                as_of_ms=cut,
                cadence_s=policy.cadence_s,
                half_life_days=policy.half_life_days,
            ),
        )
        published = self._observe()
        if published.exchange_ms is not None and published.exchange_ms < cut:
            return None
        entry = self.journal.append(
            BaselineScoreRecord(
                at_utc_ns=self.clock.now_utc_ns(),
                baseline=baseline,
                symbol=scope[0],
                horizon_s=scope[1],
                source_tip_hash=self.journal.tip,
                input_sha256=digest,
                as_of_ms=cut,
                published=published,
                score=score,
                score_sha256=score.sha256(),
            )
        )
        self._refresh()
        return entry
