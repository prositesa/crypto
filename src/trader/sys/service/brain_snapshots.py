"""Daily snapshots over the existing private settings, pack and clock owners."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from trader.agent.brain.daily_snapshots import DailySnapshotRefusedError, DailySnapshots
from trader.agent.brain.scores import ScorePolicy, WeightBook, forecast_roster_cells
from trader.config.brain_keys import (
    AI_EARLY_CADENCE_S,
    ENSEMBLE_LOCAL_WEIGHT_CAP,
    ENSEMBLE_POOL_W_CLIM_INITIAL,
    ENSEMBLE_WEIGHTS_HALF_LIFE_DAYS,
    ENSEMBLE_WEIGHTS_MIN_N_EFF,
    ENSEMBLE_WEIGHTS_SHRINK_N0,
    ENSEMBLE_WEIGHTS_STEP_CAP,
)
from trader_domain.brain_weights import DEFAULT_PARENT, WeightPolicy
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.agent.brain.runtime import BrainRuntime
    from trader.config.registry import Key
    from trader.sys.service.brain_admin import SettingsFile
    from trader.sys.service.brain_packs import PackStore
    from trader_domain.brain_adminwire import SettingValueV2
    from trader_domain.clock_service import ObservedExchangeTime
    from trader_domain.brain_scoring import ScoreCell


def _setting[T](files: SettingsFile, values: Mapping[str, SettingValueV2], key: Key[T]) -> T:
    # Reuse this actual file owner's registry. Its IPC projection carries Decimal
    # as text; the registered key parser restores the strict native bounded value.
    return cast(
        "T",
        files._registry.parse_value(key, canonical_bytes(values[key.name]).decode("utf-8")),  # noqa: SLF001 -- Same actual Core file registry.
    )


def daily_score_policy(files: SettingsFile) -> ScorePolicy:
    """Read every configurable policy field from current validated HUMAN settings."""
    files.check()
    values = files.effective_values(files.values)
    return ScorePolicy(
        cadence_s=_setting(files, values, AI_EARLY_CADENCE_S),
        weights=WeightPolicy(
            min_n_eff=_setting(files, values, ENSEMBLE_WEIGHTS_MIN_N_EFF),
            shrink_n0=_setting(files, values, ENSEMBLE_WEIGHTS_SHRINK_N0),
            half_life_days=_setting(files, values, ENSEMBLE_WEIGHTS_HALF_LIFE_DAYS),
            step_cap=_setting(files, values, ENSEMBLE_WEIGHTS_STEP_CAP),
            local_weight_cap=_setting(files, values, ENSEMBLE_LOCAL_WEIGHT_CAP),
            w_clim_initial=_setting(files, values, ENSEMBLE_POOL_W_CLIM_INITIAL),
        ),
        parent=DEFAULT_PARENT,
    )


def _ready_forecast_roster(runtime: BrainRuntime) -> tuple[ScoreCell, ...]:
    """Read the same current ready route and authenticated native session version."""
    cells: list[ScoreCell] = []
    for route in runtime.forecast_routes():
        session = runtime._sessions.get(route.provider_id)  # noqa: SLF001 -- Same synchronous Core route owner; no await or independent readiness source.
        if session is None:
            raise DailySnapshotRefusedError("DAILY_FORECAST_ROSTER_UNAVAILABLE")
        cells.extend(
            forecast_roster_cells(route.provider_id, route.model_id, session.hello.cli_version)
        )
    if not cells:
        raise DailySnapshotRefusedError("DAILY_FORECAST_ROSTER_UNAVAILABLE")
    return tuple(cells)


def production_daily_snapshots(
    runtime: BrainRuntime,
    files: SettingsFile,
    packs: PackStore,
    exchange_time: ObservedExchangeTime,
) -> DailySnapshots:
    """One injected full policy and the same Core journal/clock/pack loader."""
    if files._journal is not runtime.journal:  # noqa: SLF001 -- Actual settings publication journal, not a caller readiness flag.
        raise DailySnapshotRefusedError("DAILY_SETTINGS_JOURNAL_REQUIRED")
    books = WeightBook(
        runtime.journal,
        runtime.clock,
        load_pack=packs.get,
        policy=lambda: daily_score_policy(files),
        roster=lambda: _ready_forecast_roster(runtime),
    )
    return DailySnapshots(
        runtime.journal, runtime.clock, books=books, observe=exchange_time.observe
    )
