"""Actual pending cohorts over declared unit Source DATA, without native authority.

Unavailable original ranges remain pending while a bounded pass reaches later
known targets. The fixture uses physical journal refs and original target geometry.
"""

import asyncio
from pathlib import Path

from tests.unit.brain.test_baseline_original import COUNTS, CUT
from tests.unit.brain.test_baseline_production import MovingMarketData, UnitSource
from trader.agent.brain.baselines import BaselineBook
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild, PackBuilder, PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_baseline_state import BaselineLabelEvidenceV1, BaselinePolicyV1
from trader_domain.brain_pack import MAX_PACK_SYMBOLS
from trader_domain.brain_records import (
    BaselineCohortRecord,
    BaselineOutcomeRecord,
    BaselineSubjectV1,
    ExchangeTimingV1,
)
from trader_domain.brain_targets import (
    CLIMATOLOGY_HORIZONS_S,
    SECOND_MS,
    LabelPolicy,
    LabelStatus,
    reference_open_ms,
)
from trader_domain.clock import NS_PER_MS, ManualClock

type SourceKey = tuple[int, str, int]


class SelectiveSource(UnitSource):
    """Original range availability is explicit DATA keyed by actual cohort subjects."""

    def __init__(self, clock: ManualClock, facts: MovingMarketData) -> None:
        super().__init__(clock, facts)
        self.unavailable: frozenset[SourceKey] = frozenset()
        self.seen: list[SourceKey] = []

    async def read_label(
        self, cohort: BaselineCohortRecord, subject: BaselineSubjectV1
    ) -> tuple[BaselineLabelEvidenceV1, ExchangeTimingV1] | None:
        assert subject in cohort.subjects
        key = cohort.boundary_exch_ms, subject.symbol, subject.horizon_s
        self.seen.append(key)
        if key in self.unavailable:
            return None
        return await super().read_label(cohort, subject)


def test_unavailable_old_targets_do_not_starve_later_ready_original_targets(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        clock = ManualClock(CUT * NS_PER_MS)
        journal_path, packs_path = tmp_path / "journal", tmp_path / "packs"
        journal_path.mkdir(mode=0o700)
        packs_path.mkdir(mode=0o700)
        labels = LabelPolicy()
        policy = BaselinePolicyV1(
            cadence_s=900,
            horizons_s=CLIMATOLOGY_HORIZONS_S,
            embargo_s=labels.embargo_s,
            void_after_s=labels.void_after_s,
            max_record_lag_s=labels.max_record_lag_s,
            half_life_days=30,
        )
        # This is the existing maximum subjects in a single valid cohort, not
        # a guessed retry/wait policy. The backlog exceeds one bounded pass.
        pass_subjects = MAX_PACK_SYMBOLS * len(policy.horizons_s)
        cohort_count = pass_subjects // len(policy.horizons_s) + 1
        with (
            BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal,
            PackStore(packs_path) as packs,
        ):
            facts = MovingMarketData(clock)
            source = SelectiveSource(clock, facts)
            builder = PackBuilder(facts, PackPolicy(COUNTS))
            book = BaselineBook(
                journal, clock, load_pack=packs.get, observe=source.timing, source=source
            )

            def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
                built = builder.build(cut, symbols)
                assert built.pack is not None
                packs.put(built.pack)
                return built

            for index in range(cohort_count):
                boundary = CUT + index * policy.cadence_s * SECOND_MS
                clock.advance_ns(boundary * NS_PER_MS - clock.now_utc_ns())
                captured = book.capture(
                    boundary,
                    ("BTCUSDT",),
                    policy,
                    build_pack=build,
                    exchange_ms=lambda: clock.now_utc_ns() // NS_PER_MS,
                )
                assert captured.build.pack is not None

            original = tuple(
                entry
                for entry in journal.replay()
                if isinstance(entry.record, BaselineCohortRecord)
            )
            assert len(original) == cohort_count
            ready: list[tuple[int, SourceKey, tuple[str, str, int]]] = []
            for entry in original:
                row = entry.record
                assert isinstance(row, BaselineCohortRecord)
                for subject in row.subjects:
                    assert subject.target is not None
                    at = (
                        reference_open_ms(subject.target.receipt_ms)
                        + (subject.horizon_s + row.policy.embargo_s) * SECOND_MS
                    )
                    ready.append(
                        (
                            at,
                            (row.boundary_exch_ms, subject.symbol, subject.horizon_s),
                            (entry.record_hash, subject.symbol, subject.horizon_s),
                        )
                    )
            # Source availability follows original target facts, never an
            # implementation cursor or reassigned frozen record field.
            ready.sort()
            assert len(ready) > pass_subjects
            assert len({at for at, _, _ in ready}) == len(ready)
            source.unavailable = frozenset(key for _, key, _ in ready[:pass_subjects])
            available = {key for _, key, _ in ready[pass_subjects:]}
            expected_outcomes = {key for _, _, key in ready[pass_subjects:]}
            blocked_outcomes = {key for _, _, key in ready[:pass_subjects]}
            original_lines = tuple(entry.line() for entry in original)
            clock.advance_ns(ready[-1][0] * NS_PER_MS - clock.now_utc_ns())

            await book.advance()
            await book.advance()

            assert available <= set(source.seen), (
                "two bounded pending passes must reach later available original targets"
            )
            assert len(source.seen) <= 2 * pass_subjects
            outcomes = tuple(
                entry.record
                for entry in journal.replay()
                if isinstance(entry.record, BaselineOutcomeRecord)
            )
            actual_outcomes = {
                (row.cohort_record_hash, row.symbol, row.horizon_s) for row in outcomes
            }
            assert actual_outcomes == expected_outcomes
            assert not actual_outcomes & blocked_outcomes
            assert all(row.label.status is LabelStatus.RESOLVED for row in outcomes)
            # Unavailable targets stay original and pending, without VOID/drop,
            # timestamp renewal or reinterpretation using a newer policy.
            assert (
                tuple(
                    entry.line()
                    for entry in journal.replay()
                    if isinstance(entry.record, BaselineCohortRecord)
                )
                == original_lines
            )

    asyncio.run(run())
