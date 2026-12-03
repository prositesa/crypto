"""Bind baseline reads to the SAME MarketHub, PackStore and owned clock ports."""

from collections.abc import Callable

from trader.agent.brain.baselines import CapturedBaselinePack
from trader.agent.brain.pack import PackBuild
from trader.config.brain_keys import ENSEMBLE_WEIGHTS_HALF_LIFE_DAYS
from trader.marketdata.session import MarketHub
from trader.sys.service.brain_admin import SettingsFile
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_baseline_state import (
    BaselineLabelEvidenceV1,
    BaselinePageV1,
    BaselinePolicyV1,
    BaselineScheduleV1,
)
from trader_domain.brain_pack import PackSession
from trader_domain.brain_records import (
    BaselineCohortRecord,
    BaselineFeatureWitnessV1,
    BaselineSubjectV1,
    ExchangeTimingV1,
)
from trader_domain.brain_targets import (
    CLIMATOLOGY_HORIZONS_S,
    TARGET_HISTORY_HOURS,
    LabelPolicy,
    frozen_targets_of,
    reference_open_ms,
)
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock_service import ObservedExchangeTime
from trader_domain.contract_family import ContractFamily, SessionGroup


class HubBaselineSource:
    """Read-only borrower; a tuple or digest never creates a source publication."""

    def __init__(
        self, hub: MarketHub, packs: PackStore, exchange_time: ObservedExchangeTime
    ) -> None:
        self._hub, self._packs, self._exchange = hub, packs, exchange_time

    def capture(
        self,
        symbols: tuple[str, ...],
        *,
        build_pack: Callable[[int, tuple[str, ...]], PackBuild],
        observe: Callable[[], ExchangeTimingV1],
        exchange_ms: Callable[[], int],
    ) -> CapturedBaselinePack:
        store = self._hub.candles
        publications = {
            symbol: None
            if store is None
            else store.series_observation_publication(symbol, Timeframe.H1)
            for symbol in symbols
        }
        groups = {
            symbol: snapshot.record.session_group
            for symbol in symbols
            if (snapshot := self._hub.view.symbol(symbol)) is not None
        }
        timing = observe()
        cut = timing.exchange_ms if timing.exchange_ms is not None else exchange_ms()
        build = build_pack(cut, symbols)
        witnesses: dict[str, BaselineFeatureWitnessV1] = {}
        if build.pack is not None and timing.exchange_ms is not None and store is not None:
            for facts in build.pack.symbols:
                held = publications.get(facts.symbol)
                after = store.series_observation_publication(facts.symbol, Timeframe.H1)
                if held is None or after is None or held[:3] != after[:3] or facts.stats is None:
                    continue
                bars = tuple(
                    b
                    for b in held[3].closed
                    if b.closed and b.open_time_ms + Timeframe.H1.milliseconds <= cut
                )[-(TARGET_HISTORY_HOURS + 1) :]
                current = tuple(
                    b
                    for b in store.closed(facts.symbol, Timeframe.H1)
                    if b.closed and b.open_time_ms + Timeframe.H1.milliseconds <= cut
                )[-(TARGET_HISTORY_HOURS + 1) :]
                if not bars or bars != current:
                    continue
                targets = frozen_targets_of(bars, cut)
                if targets is None or targets.stats != facts.stats:
                    continue
                reading, _, corrected, _ = held
                witnesses[facts.symbol] = BaselineFeatureWitnessV1(
                    bars_sha256=canonical_sha256(tuple(bar.to_record() for bar in bars)),
                    bar_count=len(bars),
                    first_open_ms=bars[0].open_time_ms,
                    last_open_ms=bars[-1].open_time_ms,
                    stats_sha256=canonical_sha256(facts.stats.model_dump(mode="python")),
                    source_mono_before_ns=reading.monotonic_before_ns,
                    source_host_utc_ns=reading.host_utc_ns,
                    source_mono_after_ns=reading.monotonic_after_ns,
                    source_corrected_utc_ns=corrected,
                    confirmed=timing,
                )
        return CapturedBaselinePack(build, cut, timing, witnesses, groups)

    async def read_label(
        self, cohort: BaselineCohortRecord, subject: BaselineSubjectV1
    ) -> tuple[BaselineLabelEvidenceV1, ExchangeTimingV1] | None:
        target = subject.target
        pack = self._packs.get(cohort.pack_sha256)
        if target is None or pack is None or pack.content_sha256() != cohort.pack_sha256:
            return None
        facts = pack.facts_of(subject.symbol)
        if facts is None:
            return None
        continuous = (
            facts.family is not ContractFamily.TRADIFI_PERPETUAL
            and facts.family.is_known
            and facts.session is PackSession.CONTINUOUS
        )
        start = reference_open_ms(target.receipt_ms)
        end = start + subject.horizon_s * 1000
        page, completed = await self._hub.label_klines_snapshot(
            subject.symbol, end_ms=end - 1, limit=subject.horizon_s // 60
        )
        # Same owner, actual reading AFTER the awaited REST completion. The REST
        # page's fetched UTC is retained DATA, never projected into exchange time.
        available = ExchangeTimingV1.from_owned(self._exchange.observe())
        if available.exchange_ms is None:
            return None
        schedule = None
        schedule_mono = None
        if not continuous:
            original = self._hub.label_schedule_snapshot()
            if original is None or subject.session_group is SessionGroup.NONE:
                return None
            schedule = BaselineScheduleV1.of(original[0], subject.session_group, start, end)
            schedule_mono = original[1]
            if schedule.spans(subject.session_group, start, end) is None:
                return None
        evidence = BaselineLabelEvidenceV1(
            page=BaselinePageV1.of(page),
            completion_mono_ns=completed,
            continuous=continuous,
            schedule=schedule,
            schedule_observed_mono_ns=schedule_mono,
        )
        return evidence, available


def baseline_policy(
    files: SettingsFile, *, cadence_s: int, horizons_s: tuple[int, ...]
) -> BaselinePolicyV1:
    if not horizons_s or any(type(h) is not int for h in horizons_s):
        raise ValueError("BASELINE_CYCLE_SCOPE_REQUIRED")
    files.check()
    values = files.effective_values(files.values)
    half_life = values[ENSEMBLE_WEIGHTS_HALF_LIFE_DAYS.name]
    if type(half_life) is not int:
        raise ValueError("BASELINE_SCORE_POLICY_REQUIRED")
    # LabelPolicy is the existing explicit B3 contract. No label.* SettingsFile
    # producer exists on this source; do not pretend these values came from it.
    label = LabelPolicy()
    # The approved code recipes remain H1/H4 independently of an unsupported
    # ordinary900 scope; no900 forecast or paired comparison is invented.
    return BaselinePolicyV1(
        cadence_s=cadence_s,
        horizons_s=CLIMATOLOGY_HORIZONS_S,
        embargo_s=label.embargo_s,
        void_after_s=label.void_after_s,
        max_record_lag_s=label.max_record_lag_s,
        half_life_days=half_life,
    )
