"""B8 privileged composition: actual persisted packs, owned exchange clock and settings.

The pure compiler is bound only with the owned observation port. Runtime still
requires the actual charter, provider context and current admission facts; this
composition grants no readiness or native execution authority.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.agent.brain.baselines import BaselineBook, BaselineRefusedError, CapturedBaselinePack
from trader.agent.brain.cycle import BrainCycleEngine, CyclePolicy, CycleRefusedError
from trader.agent.brain.pool import ForecastPool
from trader.agent.brain.prompts import compile_forecast_call
from trader.config.brain_keys import (
    AI_EARLY_CADENCE_S,
    AI_EARLY_CYCLE_OFFSET_S,
    AI_EARLY_ENABLED,
    AI_EARLY_FORECAST_DEADLINE_S,
    AI_EARLY_HORIZONS_S,
    AI_EARLY_SYMBOLS,
    ENSEMBLE_POOL_MIN_OK,
    EPISODE_MAX_REPAIR,
)
from trader.sys.service.brain_admin import SettingsFile
from trader.sys.service.brain_baselines import baseline_policy
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_ensemble import MAX_MIN_OK
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_records import ExchangeTimingV1
from trader_domain.clock import NS_PER_MS, ClockOffsetUnavailableError
from trader_domain.clock_service import ObservedExchangeTime

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.agent.brain.pack import PackBuild
    from trader.agent.brain.runtime import BrainRuntime
    from trader_domain.clock_service import OwnedExchangeTime


def cycle_policy(files: SettingsFile) -> CyclePolicy:
    if type(files) is not SettingsFile:
        raise CycleRefusedError("NATIVE_SETTINGS_OWNER_REQUIRED")
    files.check()
    values = files.effective_values(files.values)
    # Re-enter the exact native policy constructor; no bool/int/string coercion.
    enabled = values[AI_EARLY_ENABLED.name]
    symbols = values[AI_EARLY_SYMBOLS.name]
    offset = values[AI_EARLY_CYCLE_OFFSET_S.name]
    deadline = values[AI_EARLY_FORECAST_DEADLINE_S.name]
    horizons = values[AI_EARLY_HORIZONS_S.name]
    max_repair = values[EPISODE_MAX_REPAIR.name]
    cadence = values[AI_EARLY_CADENCE_S.name]
    if (
        type(enabled) is not bool
        or type(symbols) is not tuple
        or any(type(s) is not str for s in symbols)
        or type(offset) is not int
        or type(deadline) is not int
        or type(max_repair) is not int
        or type(cadence) is not int
        or type(horizons) is not tuple
        or any(type(h) is not int for h in horizons)
    ):
        raise CycleRefusedError("NATIVE_CYCLE_SETTINGS_REQUIRED")
    # Tuple alternatives retain their exact heterogeneous native types above.
    text_symbols = tuple(s for s in symbols if type(s) is str)
    int_horizons = tuple(h for h in horizons if type(h) is int)
    return CyclePolicy(enabled, text_symbols, offset, deadline, int_horizons, max_repair, cadence)


def production_cycle(
    runtime: BrainRuntime,
    files: SettingsFile,
    build_pack: Callable[[int, tuple[str, ...]], PackBuild],
    exchange_time: OwnedExchangeTime,
    packs: PackStore,
    *,
    baselines: BaselineBook | None = None,
) -> BrainCycleEngine:
    if type(packs) is not PackStore:
        raise CycleRefusedError("NATIVE_PERSISTED_PACK_OWNER_REQUIRED")

    def minimum_ok() -> int:
        files.check()
        value = files.effective_values(files.values)[ENSEMBLE_POOL_MIN_OK.name]
        if type(value) is not int or not 1 <= value <= MAX_MIN_OK:
            raise CycleRefusedError("NATIVE_POOL_POLICY_REQUIRED")
        return value

    def exchange_ms() -> int:
        reading = exchange_time.corrected_utc_ns()
        if type(reading) is not int or not 0 <= reading <= MAX_INT64:
            raise CycleRefusedError("EXCHANGE_CLOCK_READING_REFUSED")
        return reading // NS_PER_MS

    observed = isinstance(exchange_time, ObservedExchangeTime)

    def observe() -> ExchangeTimingV1:
        return (
            ExchangeTimingV1.from_owned(exchange_time.observe())
            if isinstance(exchange_time, ObservedExchangeTime)
            else ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE")
        )

    book = (
        baselines
        if baselines is not None
        else BaselineBook(runtime.journal, runtime.clock, load_pack=packs.get, observe=observe)
    )

    def capture(boundary: int, policy: CyclePolicy) -> CapturedBaselinePack:
        try:
            return book.capture(
                boundary,
                policy.symbols,
                baseline_policy(files, cadence_s=policy.cadence_s, horizons_s=policy.horizons_s),
                build_pack=build_pack,
                exchange_ms=exchange_ms,
            )
        except ClockOffsetUnavailableError as error:
            raise CycleRefusedError("EXCHANGE_CLOCK_UNAVAILABLE") from error
        except BaselineRefusedError as error:
            raise CycleRefusedError(str(error)) from error

    engine = BrainCycleEngine(
        runtime,
        runtime.clock,
        build_pack=build_pack,
        exchange_ms=exchange_ms,
        policy=lambda: cycle_policy(files),
        prepare=compile_forecast_call if observed else None,
        baselines=book,
        capture_baseline=capture,
        pool=ForecastPool(
            runtime.journal, runtime.clock, load_pack=packs.get, minimum_ok=minimum_ok
        ),
    )
    if observed:
        engine.bind_original_timing()
    return engine
