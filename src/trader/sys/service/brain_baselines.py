"""Bind baseline reads to the SAME MarketHub, PackStore and owned clock ports."""

from collections.abc import Callable

from trader.agent.brain.baselines import CapturedBaselinePack
from trader.agent.brain.pack import PackBuild
from trader.config.brain_keys import ENSEMBLE_WEIGHTS_HALF_LIFE_DAYS
from trader.marketdata.session import MarketHub
from trader.sys.service.brain_admin import SettingsFile
from trader_domain.brain_baseline_state import (
    BaselinePolicyV1,
)
from trader_domain.brain_records import (
    BaselineFeatureWitnessV1,
    ExchangeTimingV1,
)
from trader_domain.brain_targets import (
    CLIMATOLOGY_HORIZONS_S,
    TARGET_HISTORY_HOURS,
    LabelPolicy,
    frozen_targets_of,
)
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_sha256


class HubBaselineSource:
    """Read-only borrower; a tuple or digest never creates a source publication."""

    def __init__(self, hub: MarketHub) -> None:
        self._hub = hub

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


def baseline_policy(
    files: SettingsFile, *, cadence_s: int, horizons_s: tuple[int, ...]
) -> BaselinePolicyV1:
    if not horizons_s or any(type(h) is not int for h in horizons_s):
        raise ValueError("BASELINE_CYCLE_SCOPE_REQUIRED")
    values = files.cycle_values()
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
