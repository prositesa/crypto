"""Actual baseline journal/PackStore/cycle lifetimes over explicit unit source DATA.

The injected source's observations and witness are DATA, not native Source,
provider custody, signing or trading authority. No AI completion is fabricated.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.brain import score_builders as scoring
from tests.unit.brain.baseline_builders import baseline_records
from tests.unit.brain.test_baseline_original import COUNTS, CUT, OriginalMarketData
from tests.unit.brain.test_original_timing_runtime import Observations
from tests.unit.config.support import valid_bootstrap
from trader.agent.brain.baselines import BaselineBook, BaselineRun, CapturedBaselinePack
from trader.agent.brain.cycle import BrainCycleEngine, CycleRefusedError
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild, PackBuilder, PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection
from trader.agent.brain.runtime import BrainRuntime
from trader.config.secret_scan import looks_like_secret
from trader.config.settings import build_settings
from trader.sys.service.brain_admin import SettingsFile, snapshot
from trader.sys.service.brain_cycle import production_cycle
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_baseline_state import BaselineLabelEvidenceV1, BaselinePageV1
from trader_domain.brain_baselines import (
    BaselineForecastV1,
    BaselineSourceV1,
    BaselineUnavailable,
    MomentumFitV1,
)
from trader_domain.brain_pack import OutcomeClass
from trader_domain.brain_records import (
    RECORD_PAIRS,
    RECORD_READER_REVISION,
    BaselineCohortRecord,
    BaselineFeatureWitnessV1,
    BaselineModelRecord,
    BaselineOutcomeRecord,
    BaselineScoreRecord,
    BaselineSubjectV1,
    ExchangeTimingV1,
    RecordKind,
    read_entry,
)
from trader_domain.brain_scoring import cell_score, forecast_metrics
from trader_domain.brain_specs import SPECS
from trader_domain.brain_targets import (
    HOUR_MS,
    MINUTE_MS,
    SECOND_MS,
    LabelPolicy,
    LabelStatus,
    VoidReason,
    reference_open_ms,
)
from trader_domain.candles import Candle, Timeframe
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetUnavailableError,
    ManualClock,
    OffsetEstimate,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.contract_family import ContractVenue, SessionGroup
from trader_domain.market_models import KlineBar, KlinePage


class MovingMarketData(OriginalMarketData):
    """Same real PackBuilder inputs, with a declared fresh unit hour history."""

    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock

    def closed_candles(
        self, _symbol: str, timeframe: Timeframe, count: int, _until_exch_ms: int
    ) -> tuple[Candle, ...]:
        if timeframe is not Timeframe.H1 or count == 0:
            return ()
        end = self.clock.now_utc_ns() // NS_PER_MS // HOUR_MS * HOUR_MS
        return tuple(scoring.hours(scoring.alternating_closes(200), end_ms=end))[-count:]


class UnitSource:
    """Explicit DATA port; actual native Source publication is a separate acceptance row."""

    known = True
    missing = False
    gappy = False
    known_gap = False
    no_current_pack = False
    reads = 0
    build_delay_ns = 0
    produced_missing = False
    corrected_unavailable = False

    def __init__(self, clock: ManualClock, facts: MovingMarketData) -> None:
        self.clock, self.facts = clock, facts
        self.observations = Observations(clock)

    def timing(self) -> ExchangeTimingV1:
        return ExchangeTimingV1.from_owned(self.observations.observe())

    def capture(
        self,
        symbols: tuple[str, ...],
        *,
        build_pack: Callable[[int, tuple[str, ...]], PackBuild],
        observe: Callable[[], ExchangeTimingV1],
        exchange_ms: Callable[[], int],
    ) -> CapturedBaselinePack:
        before = self.clock.monotonic_ns()
        utc = self.clock.now_utc_ns()
        after = self.clock.monotonic_ns()
        timing = observe()
        cut = timing.exchange_ms if timing.exchange_ms is not None else exchange_ms()
        build = PackBuild(None, ()) if self.no_current_pack else build_pack(cut, symbols)
        witnesses: dict[str, BaselineFeatureWitnessV1] = {}
        if self.known and build.pack is not None:
            for facts in build.pack.symbols:
                if facts.stats is None or timing.exchange_ms is None:
                    continue
                bars = self.facts.closed_candles(facts.symbol, Timeframe.H1, 893, cut)
                witnesses[facts.symbol] = BaselineFeatureWitnessV1(
                    bars_sha256=canonical_sha256(tuple(b.to_record() for b in bars)),
                    bar_count=len(bars),
                    first_open_ms=bars[0].open_time_ms,
                    last_open_ms=bars[-1].open_time_ms,
                    stats_sha256=canonical_sha256(facts.stats.model_dump(mode="python")),
                    source_mono_before_ns=before,
                    source_host_utc_ns=utc,
                    source_mono_after_ns=after,
                    source_corrected_utc_ns=utc,
                    confirmed=timing,
                )
        if self.produced_missing:
            self.observations.unavailable = True
        return CapturedBaselinePack(
            build, cut, timing, witnesses, dict.fromkeys(symbols, SessionGroup.NONE)
        )

    async def read_label(
        self, cohort: BaselineCohortRecord, subject: BaselineSubjectV1
    ) -> tuple[BaselineLabelEvidenceV1, ExchangeTimingV1] | None:
        assert subject in cohort.subjects
        self.reads += 1
        if self.missing or subject.target is None:
            return None
        start = reference_open_ms(subject.target.receipt_ms)
        end = start + subject.horizon_s * SECOND_MS
        candles = tuple(scoring.flat_minute(at) for at in range(start, end, MINUTE_MS))
        if self.gappy:
            candles = candles[1:]
        if self.known_gap:
            candles = (scoring.flat_minute(start - MINUTE_MS), *candles)
        bars = tuple(
            KlineBar(**{name: getattr(c, name) for name in KlineBar.__dataclass_fields__})
            for c in candles
        )
        page = KlinePage(
            venue=ContractVenue.USD_M,
            symbol=subject.symbol,
            interval="1m",
            bars=bars,
            forming_dropped=False,
            requested_limit=subject.horizon_s // 60,
            end_ms=end - 1,
            fetched_utc_ns=self.clock.now_utc_ns(),
        )
        return BaselineLabelEvidenceV1(
            page=BaselinePageV1.of(page),
            completion_mono_ns=self.clock.monotonic_ns(),
            continuous=True,
            schedule=None,
            schedule_observed_mono_ns=None,
        ), self.timing()


@dataclass
class World:
    clock: ManualClock
    journal: BrainJournal
    packs: PackStore
    source: UnitSource
    book: BaselineBook
    engine: BrainCycleEngine
    builds: list[int]


@asynccontextmanager
async def world(tmp_path: Path) -> AsyncIterator[World]:
    clock = ManualClock(CUT * NS_PER_MS)
    paths = [tmp_path / name for name in ("journal", "packs", "settings")]
    for path in paths:
        path.mkdir(mode=0o700)
    base = build_settings(valid_bootstrap())
    settings, models = snapshot(base)
    with (
        BrainJournal.open(paths[0], clock, state_digest=provider_state_digest) as journal,
        PackStore(paths[1]) as packs,
    ):
        runtime = BrainRuntime(
            journal,
            clock,
            settings,
            SPECS,
            models,
            prompt_guard=looks_like_secret,
            charter_hash=None,
        )
        files = SettingsFile(paths[2], journal, base)
        facts = MovingMarketData(clock)
        source = UnitSource(clock, facts)
        book = BaselineBook(
            journal, clock, load_pack=packs.get, observe=source.timing, source=source
        )
        builder = PackBuilder(facts, PackPolicy(COUNTS))
        builds: list[int] = []

        def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
            builds.append(cut)
            built = builder.build(cut, symbols)
            if built.pack is not None:
                packs.put(built.pack)
            if source.build_delay_ns:
                clock.advance_ns(source.build_delay_ns)
            return built

        exchange = source.observations

        class Exchange:
            def observe(self) -> OwnedExchangeObservation:
                return exchange.observe()

            def corrected_utc_ns(self) -> int:
                if source.corrected_unavailable:
                    raise ClockOffsetUnavailableError("declared unit source unavailable")
                return clock.now_utc_ns()

            def estimate(self) -> OffsetEstimate:
                return exchange.observe().point.estimate

            def signing_timestamp_ms(self) -> int:
                raise RuntimeError("unit DATA supplies no signing authority")

        engine = production_cycle(runtime, files, build, Exchange(), packs, baselines=book)
        try:
            yield World(clock, journal, packs, source, book, engine, builds)
        finally:
            await engine.close()
            await runtime.close()
            files.close()


def cohorts(w: World) -> list[BaselineCohortRecord]:
    return [e.record for e in w.journal.replay() if isinstance(e.record, BaselineCohortRecord)]


def test_actual_disabled_cycle_captures_once_without_ai_or_budget(tmp_path: Path) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            assert (await w.engine.run_boundary(CUT)).state == "DISABLED"
            assert w.builds == [CUT]
            assert len(cohorts(w)) == 1
            assert all(s.target is not None for s in cohorts(w)[0].subjects)
            before = w.journal.replay()
            await w.engine.run_boundary(CUT)
            assert w.journal.replay() == before
            assert w.builds == [CUT]
            assert not any(
                e.record.kind
                in {RecordKind.AI_DISPATCH, RecordKind.AI_CALL, RecordKind.AI_INVOCATION}
                for e in before
            )
            assert all(read_entry(e.line()) == e for e in before)

    asyncio.run(run())


def test_original_matured_cohorts_publish_models_before_fresh_later_pack(tmp_path: Path) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            await w.engine.run_boundary(CUT)
            w.clock.advance_ns(6 * HOUR_MS * NS_PER_MS)
            result = await w.book.advance()
            assert len(result.outcomes) == 2
            assert len(result.models) == 2
            before = w.journal.replay()
            assert sum(isinstance(e.record, BaselineScoreRecord) for e in before) == 4
            await w.engine.run_boundary(CUT + 6 * HOUR_MS)
            later = cohorts(w)[-1]
            assert all(isinstance(s.momentum, BaselineForecastV1) for s in later.subjects)
            assert all(
                s.momentum.model_sha256
                in {
                    e.record.fit_sha256 for e in before if isinstance(e.record, BaselineModelRecord)
                }
                for s in later.subjects
                if isinstance(s.momentum, BaselineForecastV1)
            )
            assert not any(
                e.record.kind
                in {RecordKind.AI_DISPATCH, RecordKind.AI_CALL, RecordKind.AI_INVOCATION}
                for e in w.journal.replay()
            )

    asyncio.run(run())


@pytest.mark.parametrize("missing", ["page", "range"])
def test_missing_original_range_stays_pending_without_final_void(
    tmp_path: Path, missing: str
) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            await w.engine.run_boundary(CUT)
            w.source.missing = missing == "page"
            w.source.gappy = missing == "range"
            w.clock.advance_ns(6 * HOUR_MS * NS_PER_MS)
            result = await w.book.advance()
            assert result.outcomes == ()
            assert not any(isinstance(e.record, BaselineOutcomeRecord) for e in w.journal.replay())
            scores = [
                e.record for e in w.journal.replay() if isinstance(e.record, BaselineScoreRecord)
            ]
            assert scores
            assert all(s.score.n_pending == 1 and s.score.n_scored == 0 for s in scores)

    asyncio.run(run())


def test_original_unknown_capture_is_never_backfilled_from_new_source_or_policy(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            w.source.known = False
            await w.engine.run_boundary(CUT)
            original = cohorts(w)[0]
            assert all(
                s.target is None and isinstance(s.climatology, BaselineUnavailable)
                for s in original.subjects
            )
            w.source.known = True
            changed = original.policy.model_copy(update={"cadence_s": 600, "half_life_days": 60})

            def forbidden(_cut: int, _symbols: tuple[str, ...]) -> PackBuild:
                raise AssertionError("an original cohort must never rebuild")

            before = w.journal.replay()
            w.book.capture(
                CUT, ("BTCUSDT",), changed, build_pack=forbidden, exchange_ms=lambda: CUT
            )
            assert w.journal.replay() == before
            assert cohorts(w)[0] == original

    asyncio.run(run())


def test_pending_only_existing_boundary_attempt_advances_after_current_pack_missing(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            await w.engine.run_boundary(CUT)
            generation = w.book.maintenance_generation
            w.clock.advance_ns(6 * HOUR_MS * NS_PER_MS)
            w.source.no_current_pack = True
            await w.engine.run_boundary(CUT + 6 * HOUR_MS)
            assert w.book.maintenance_generation > generation
            assert len(cohorts(w)) == 1
            assert len((await w.book.advance()).outcomes) == 2

    asyncio.run(run())


def test_physical_reopen_restores_frozen_policy_results_and_maintained_scoreboard(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            await w.engine.run_boundary(CUT)
            projection = BrainReadProjection(w.journal.replay())
            count = len(w.journal.replay())
            w.clock.advance_ns(6 * HOUR_MS * NS_PER_MS)
            await w.book.advance()
            all_entries = w.journal.replay()
            projection.extend(all_entries[count:])
            cut = w.clock.now_utc_ns() // NS_PER_MS
            view = projection.scoreboard_view(as_of_ms=cut)
            assert len(view.baselines) == 4
            assert projection.scoreboard_view(as_of_ms=CUT).baselines == ()
            w.journal.close()
            with BrainJournal.open(
                tmp_path / "journal", w.clock, state_digest=provider_state_digest
            ) as reopened:
                restored = BaselineBook(
                    reopened,
                    w.clock,
                    load_pack=w.packs.get,
                    observe=w.source.timing,
                    source=w.source,
                )
                assert restored.capture_count == 1
                assert await restored.advance() == BaselineRun()
                assert BrainReadProjection(reopened.replay()).scoreboard_view(as_of_ms=cut) == view
                assert reopened.replay() == all_entries

    asyncio.run(run())


def test_pending_original_ranges_resume_after_physical_reopen_without_recapture(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            await w.engine.run_boundary(CUT)
            original = tuple(
                entry
                for entry in w.journal.replay()
                if isinstance(entry.record, BaselineCohortRecord)
            )
            assert len(original) == 1
            assert isinstance(original[0].record, BaselineCohortRecord)
            assert all(subject.target is not None for subject in original[0].record.subjects)
            original_lines = tuple(entry.line() for entry in original)
            w.source.missing = True
            w.clock.advance_ns(6 * HOUR_MS * NS_PER_MS)
            assert (await w.book.advance()).outcomes == ()
            assert w.source.reads == len(original[0].record.subjects)
            w.journal.close()
            with BrainJournal.open(
                tmp_path / "journal", w.clock, state_digest=provider_state_digest
            ) as reopened:
                restored = BaselineBook(
                    reopened,
                    w.clock,
                    load_pack=w.packs.get,
                    observe=w.source.timing,
                    source=w.source,
                )
                w.source.missing = False
                result = await restored.advance()
                assert len(result.outcomes) == len(original[0].record.subjects)
                assert restored.capture_count == 1
                assert w.source.reads == 2 * len(original[0].record.subjects)
                assert (
                    tuple(
                        entry.line()
                        for entry in reopened.replay()
                        if isinstance(entry.record, BaselineCohortRecord)
                    )
                    == original_lines
                )
                outcomes = [
                    entry.record
                    for entry in reopened.replay()
                    if isinstance(entry.record, BaselineOutcomeRecord)
                ]
                assert all(row.cohort_record_hash == original[0].record_hash for row in outcomes)
                assert all(row.label.status is LabelStatus.RESOLVED for row in outcomes)

    asyncio.run(run())


def test_shared_closed_baseline_codecs_and_scalar_strictness() -> None:
    assert RECORD_READER_REVISION == 10
    assert len(RECORD_PAIRS) == 47
    assert all(
        (kind, 1) in RECORD_PAIRS
        for kind in (
            RecordKind.BASELINE_COHORT,
            RecordKind.BASELINE_OUTCOME,
            RecordKind.BASELINE_MODEL,
            RecordKind.BASELINE_SCORE,
        )
    )
    rows = baseline_records(at=CUT * NS_PER_MS)
    for row in rows.values():
        with pytest.raises(ValidationError):
            type(row).model_validate({**row.model_dump(mode="python"), "v": True}, strict=True)
        with pytest.raises(ValidationError):
            type(row).model_validate({**row.model_dump(mode="python"), "foreign": 1}, strict=True)


def test_neutral_arithmetic_matches_the_existing_real_provider_cell_envelope() -> None:
    rows = (
        scoring.observation(CUT, OutcomeClass.UP),
        scoring.observation(CUT + 900000, OutcomeClass.FLAT),
    )
    old = cell_score(scoring.cell(), rows, as_of_ms=CUT + 6 * HOUR_MS, cadence_s=900)
    neutral = forecast_metrics(
        rows, horizon_s=scoring.cell().horizon_s, as_of_ms=CUT + 6 * HOUR_MS, cadence_s=900
    )
    old_fields = old.model_dump(mode="python")
    neutral_fields = neutral.model_dump(mode="python")
    assert {key: old_fields[key] for key in neutral_fields} == neutral_fields
    assert old.n_forecast == len(rows)


def test_future_model_publication_cannot_enter_an_older_fresh_pack_cut(tmp_path: Path) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            await w.engine.run_boundary(CUT)
            w.clock.advance_ns(6 * HOUR_MS * NS_PER_MS)
            # One exact exchange millisecond is the existing observation resolution,
            # not a guessed retry or production waiting policy.
            w.source.observations.offset_ns = NS_PER_MS
            await w.book.advance()
            models = [
                e.record for e in w.journal.replay() if isinstance(e.record, BaselineModelRecord)
            ]
            assert len(models) == 2
            w.source.observations.offset_ns = 0
            await w.engine.run_boundary(CUT + 6 * HOUR_MS)
            later = cohorts(w)[-1]
            assert all(isinstance(s.momentum, BaselineUnavailable) for s in later.subjects)
            assert all(
                m.published.exchange_ms is not None
                and m.published.exchange_ms > later.captured.exchange_ms
                for m in models
                if later.captured.exchange_ms is not None
            )

    asyncio.run(run())


def test_missing_original_pack_remains_held_without_rebuilding(tmp_path: Path) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            await w.engine.run_boundary(CUT)
            original = cohorts(w)[0]
            missing = BaselineBook(
                w.journal,
                w.clock,
                load_pack=lambda _sha: None,
                observe=w.source.timing,
                source=w.source,
            )
            before = w.journal.replay()
            with pytest.raises(ValueError, match="BASELINE_ORIGINAL_PACK_REQUIRED"):
                missing.capture(
                    CUT,
                    ("BTCUSDT",),
                    original.policy,
                    build_pack=lambda _cut, _symbols: PackBuild(None, ()),
                    exchange_ms=lambda: CUT,
                )
            assert w.journal.replay() == before

    asyncio.run(run())


def test_slow_pack_write_keeps_original_cut_and_actual_late_computation_target(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            w.source.build_delay_ns = (LabelPolicy().max_record_lag_s + 1) * NS_PER_S
            await w.engine.run_boundary(CUT)
            cohort = cohorts(w)[0]
            assert cohort.captured.exchange_ms == CUT
            assert cohort.produced.exchange_ms == w.clock.now_utc_ns() // NS_PER_MS
            assert cohort.produced.exchange_ms > cohort.captured.exchange_ms
            assert all(
                s.target is not None
                and s.target.as_of_ms == CUT
                and s.target.receipt_ms == cohort.produced.exchange_ms
                and s.target.recorded_ms == cohort.produced.exchange_ms
                for s in cohort.subjects
            )
            w.clock.advance_ns(6 * HOUR_MS * NS_PER_MS)
            await w.book.advance()
            outcomes = [
                e.record for e in w.journal.replay() if isinstance(e.record, BaselineOutcomeRecord)
            ]
            assert len(outcomes) == 2
            assert all(row.label.status is LabelStatus.EXCLUDED_LATE for row in outcomes)
            assert not any(isinstance(e.record, BaselineModelRecord) for e in w.journal.replay())

    asyncio.run(run())


def test_missing_produced_mapping_keeps_valid_pack_and_target_unknown(tmp_path: Path) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            w.source.produced_missing = True
            assert (await w.engine.run_boundary(CUT)).state == "DISABLED"
            cohort = cohorts(w)[0]
            assert cohort.captured.exchange_ms == CUT
            assert cohort.produced.exchange_ms is None
            assert w.packs.get(cohort.pack_sha256) is not None
            assert all(s.target is None for s in cohort.subjects)
            assert all(isinstance(s.climatology, BaselineForecastV1) for s in cohort.subjects)
            original = w.journal.replay()
            w.source.observations.unavailable = False
            await w.engine.run_boundary(CUT)
            assert w.journal.replay() == original
            assert w.builds == [CUT]

    asyncio.run(run())


def test_known_complete_query_range_uses_original_gap_void_kernel(tmp_path: Path) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            await w.engine.run_boundary(CUT)
            w.source.gappy = True
            w.source.known_gap = True
            w.clock.advance_ns(6 * HOUR_MS * NS_PER_MS)
            await w.book.advance()
            outcomes = [
                e.record for e in w.journal.replay() if isinstance(e.record, BaselineOutcomeRecord)
            ]
            assert len(outcomes) == 2
            assert all(
                row.label.status is LabelStatus.VOID and row.label.void_reason is VoidReason.GAP
                for row in outcomes
            )
            assert not any(isinstance(e.record, BaselineModelRecord) for e in w.journal.replay())

    asyncio.run(run())


def test_unknown_model_history_stays_ineligible_and_immutable_through_reopen(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            await w.engine.run_boundary(CUT)
            w.clock.advance_ns(6 * HOUR_MS * NS_PER_MS)
            await w.book.advance()
            known = next(
                e.record for e in w.journal.replay() if isinstance(e.record, BaselineModelRecord)
            )
            assert isinstance(known, BaselineModelRecord)
            cut = known.fit.input_cut_exch_ms + 1
            # Closed external history DATA, not a claim of a second actual fit producer.
            fit = MomentumFitV1.model_validate(
                {
                    **known.fit.model_dump(mode="python"),
                    "input_cut_exch_ms": cut,
                    "window_start_exch_ms": max(0, cut - 30 * 86400000),
                    "source": BaselineSourceV1(
                        prefix_sha256=w.journal.tip,
                        source_sha256=known.fit.source.source_sha256,
                        available_exch_ms=cut,
                    ),
                },
                strict=True,
            )
            unknown = w.journal.append(
                BaselineModelRecord(
                    at_utc_ns=w.clock.now_utc_ns(),
                    fit=fit,
                    fit_sha256=fit.sha256(),
                    published=ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE"),
                )
            )
            w.clock.advance_ns(900 * SECOND_MS * NS_PER_MS)
            await w.engine.run_boundary(CUT + 6 * HOUR_MS + 900 * SECOND_MS)
            later = cohorts(w)[-1]
            assert all(
                s.momentum.model_sha256 != fit.sha256()
                for s in later.subjects
                if isinstance(s.momentum, BaselineForecastV1)
            )
            await w.book.advance()
            before = w.journal.replay()
            w.journal.close()
            with BrainJournal.open(
                tmp_path / "journal", w.clock, state_digest=provider_state_digest
            ) as reopened:
                restored = BaselineBook(
                    reopened,
                    w.clock,
                    load_pack=w.packs.get,
                    observe=w.source.timing,
                    source=w.source,
                )
                assert await restored.advance() == BaselineRun()
                assert reopened.replay() == before
                assert (
                    next(e for e in reopened.replay() if e.record_hash == unknown.record_hash)
                    == unknown
                )

    asyncio.run(run())


def test_actual_missing_clock_mapping_is_held_by_existing_cycle_refusal(tmp_path: Path) -> None:
    async def run() -> None:
        async with world(tmp_path) as w:
            w.source.observations.unavailable = True
            w.source.corrected_unavailable = True
            with pytest.raises(CycleRefusedError) as held:
                await w.engine.run_boundary(CUT)
            assert held.value.code == "EXCHANGE_CLOCK_UNAVAILABLE"
            assert cohorts(w) == []
            assert not any(
                e.record.kind
                in {RecordKind.AI_CALL, RecordKind.AI_DISPATCH, RecordKind.AI_INVOCATION}
                for e in w.journal.replay()
            )

    asyncio.run(run())
