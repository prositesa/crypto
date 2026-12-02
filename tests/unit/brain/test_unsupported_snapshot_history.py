"""A real Core cycle must not silently select V1 past unsupported Daily V2.

The old snapshot payloads and public serverTime are declared unit DATA. The
clock bundle, pre-START journal prefix, Core cycle, PackStore and pool are real
owners. These controls confer no native, training, ENTRY or publication-source
authority and never interpret the V2 payloads as supported pool weights.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import asdict
from typing import TYPE_CHECKING, Literal, cast

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_pool_runtime as pool_data
from tests.unit.marketdata.hubkit import VirtualWaiter
from tests.unit.marketdata.hubrig import FakeMarketRest
from tests.unit.marketdata.owned_clock_support import owned_test_clock
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pool import ForecastPool
from trader.agent.brain.providers_state import provider_state_digest
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_calibration import CalibrationSnapshot, calibration_snapshot
from trader_domain.brain_catalog import Role
from trader_domain.brain_records import (
    DAILY_UTC_DAY_NS,
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
    CycleStartedRecordV2,
    DailySnapshotPlannedRecord,
    ExchangeTimingV1,
    ExpectedWeightSnapshotV1,
    ScorePolicySnapshotV1,
    WeightPolicySnapshotV1,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_weights import DEFAULT_PARENT, DEFAULT_WEIGHT_POLICY, WeightSnapshot
from trader_domain.clock import (
    NS_PER_MS,
    ClockOffsetPolicy,
    ClockOffsetState,
    ManualClock,
    OffsetReason,
)
from trader_domain.clock_service import ClockRefreshResult

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader_domain.brain_pack import EvidencePack
    from trader_domain.clock_service import ObservedExchangeTime


BatchScope = Literal[
    "both", "weight", "calibration", "other_role", "other_horizon", "unknown_calibration"
]
Publication = Literal["known", "unknown", "future"]


def daily_payloads(
    weights: tuple[WeightSnapshot, ...],
    legacy_calibration: CalibrationSnapshot,
    as_of_ms: int,
    scope: BatchScope,
) -> tuple[tuple[WeightSnapshot, ...], CalibrationSnapshot]:
    """Strict DATA constructors change scope only for explicit unrelated controls."""
    new_weights = tuple(
        pool_data.changed(
            row,
            role=Role.SCREENER if scope in ("calibration", "other_role") else row.role,
            horizon_s=900 if scope == "other_horizon" else row.horizon_s,
            as_of_ms=as_of_ms,
        )
        for row in weights
    )
    cells = tuple(
        pool_data.changed(
            row,
            cell=pool_data.changed(
                row.cell,
                role=Role.SCREENER if scope in ("weight", "other_role") else row.cell.role,
                horizon_s=900 if scope == "other_horizon" else row.cell.horizon_s,
            ),
            as_of_ms=as_of_ms,
        )
        for row in legacy_calibration.cells
    )
    # Two native old horizons collapse onto one unrelated 900s scope.
    if scope == "other_horizon":
        new_weights, cells = new_weights[:1], cells[:1]
    elif scope == "unknown_calibration":
        # No expected weights or cell roster proves a scope for this global map.
        new_weights, cells = (), ()
    return new_weights, calibration_snapshot(cells, as_of_ms)


@contextmanager
def daily_history_world(
    directory: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    scope: BatchScope = "both",
    publication: Publication = "known",
    calibration_version: Literal[1, 2] = 2,
    retain_supported_calibration: bool = False,
) -> Iterator[pool_data.World]:
    """Insert typed snapshot DATA before the actual producer's START.

    The fixture's independently supplied pack cut is 380 seconds behind its
    host UTC. A scripted PUBLIC serverTime goes through the actual read parser,
    meter and owned clock installation; the journal UTC is never moved back.
    The large offset remains an ENTRY alarm, while corrected reads stay usable.
    The isolated weight positives retain a supported unchanged global map; that
    mixed-codec fixture is not a completed V2 daily publication producer.
    """
    clock = ManualClock(old.AT_NS)
    rest = FakeMarketRest(clock, VirtualWaiter(clock), round_trip_ns=0)
    rest.offset_ns = (packs.AS_OF_MS + 20_000) * NS_PER_MS - clock.now_utc_ns()
    owned = owned_test_clock(rest, clock, ClockOffsetPolicy())
    assert asyncio.run(owned.service.refresh_once()) is ClockRefreshResult.INSTALLED
    exchange = cast("ObservedExchangeTime", owned.service.exchange_time)
    estimate = exchange.estimate()
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert OffsetReason.OFFSET_ALARM in estimate.reasons
    assert estimate.usable_for_signing
    original_snapshots = pool_data.snapshots

    def same_clock(at_utc_ns: int) -> ManualClock:
        assert at_utc_ns == old.AT_NS
        return clock

    def snapshots(
        journal: BrainJournal,
        actual_clock: ManualClock,
        pack: EvidencePack,
        model: str,
        *,
        omit: str | None = None,
    ) -> None:
        assert actual_clock is clock
        original_snapshots(journal, actual_clock, pack, model, omit=omit)
        assert not any(isinstance(e.record, CycleStartedRecordV2) for e in journal.replay())
        if publication == "future":
            clock.advance_ns(NS_PER_MS)
        actual = ExchangeTimingV1.from_owned(exchange.observe())
        assert actual.observation is not None
        assert actual.observation.host_utc_ns == clock.now_utc_ns()
        assert actual.exchange_ms == pack.as_of_exch_ms + (publication == "future")
        published = (
            ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE")
            if publication == "unknown"
            else actual
        )
        assert actual.exchange_ms is not None
        at = clock.now_utc_ns()
        weights = tuple(
            e.record.snapshot
            for e in journal.replay()
            if isinstance(e.record, WeightSnapshotRecord)
        )
        legacy_calibration = next(
            e.record.snapshot
            for e in reversed(journal.replay())
            if isinstance(e.record, CalibrationSnapshotRecord)
        )

        new_weights, calibration = daily_payloads(
            weights, legacy_calibration, actual.exchange_ms, scope
        )
        if retain_supported_calibration:
            calibration = legacy_calibration
        plan = journal.append(
            DailySnapshotPlannedRecord(
                at_utc_ns=at,
                utc_day=at // DAILY_UTC_DAY_NS,
                observed=actual,
                as_of_ms=actual.exchange_ms,
                source_tip_hash=journal.tip,
                policy=ScorePolicySnapshotV1(
                    cadence_s=900,
                    weights=WeightPolicySnapshotV1(**asdict(DEFAULT_WEIGHT_POLICY)),
                    parent=DEFAULT_PARENT,
                ),
                expected_weights=tuple(
                    ExpectedWeightSnapshotV1(
                        role=row.role,
                        target_version=row.target_version,
                        horizon_s=row.horizon_s,
                        snapshot_sha256=row.sha256(),
                    )
                    for row in new_weights
                ),
                calibration_sha256=calibration.sha256(),
            )
        )
        for row in new_weights:
            journal.append(
                WeightSnapshotRecordV2(
                    at_utc_ns=at,
                    snapshot=row,
                    snapshot_sha256=row.sha256(),
                    daily_plan_record_hash=plan.record_hash,
                    published=published,
                )
            )
        if calibration_version == 1:
            journal.append(
                CalibrationSnapshotRecord(
                    at_utc_ns=at,
                    snapshot=calibration,
                    snapshot_sha256=calibration.sha256(),
                )
            )
        else:
            journal.append(
                CalibrationSnapshotRecordV2(
                    at_utc_ns=at,
                    snapshot=calibration,
                    snapshot_sha256=calibration.sha256(),
                    daily_plan_record_hash=plan.record_hash,
                    published=published,
                )
            )

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pool_data, "ManualClock", same_clock)
        patch.setattr(pool_data, "snapshots", snapshots)
        with pool_data.world(directory, monkeypatch, defer=True) as world:
            assert world.clock is clock
            entries = world.journal.replay()
            start = next(
                i for i, e in enumerate(entries) if isinstance(e.record, CycleStartedRecordV2)
            )
            daily = next(
                i for i, e in enumerate(entries) if isinstance(e.record, DailySnapshotPlannedRecord)
            )
            assert daily < start
            assert all(
                e.record.at_utc_ns >= old.AT_NS
                for e in entries
                if isinstance(
                    e.record,
                    DailySnapshotPlannedRecord
                    | WeightSnapshotRecordV2
                    | CalibrationSnapshotRecordV2,
                )
            )
            assert not pool_data.pool_rows(world)
            yield world


@pytest.mark.parametrize("scope", ["both", "weight", "calibration"])
@pytest.mark.parametrize("publication", ["known", "unknown"])
def test_relevant_daily_v2_never_falls_back_to_older_v1_or_publishes_pool(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    scope: BatchScope,
    publication: Publication,
) -> None:
    directory = tmp_path / "unsupported"
    with daily_history_world(directory, monkeypatch, scope=scope, publication=publication) as world:
        before = world.journal.replay()
        result = world.pool.persist(world.cycle_id)
        assert result.reason == "POOL_SNAPSHOT_HISTORY_UNSUPPORTED"
        assert result.record_hashes == ()
        assert world.journal.replay() == before
        assert not pool_data.pool_rows(world)
        cycle_id, clock = world.cycle_id, world.clock
    with (
        BrainJournal.open(
            directory / "journal", clock, state_digest=provider_state_digest
        ) as journal,
        PackStore(directory / "packs") as store,
    ):
        restored = ForecastPool(journal, clock, load_pack=store.get, minimum_ok=lambda: 1)
        assert restored.persist(cycle_id).reason == "POOL_SNAPSHOT_HISTORY_UNSUPPORTED"
        assert journal.replay() == before


@pytest.mark.parametrize("scope", ["other_role", "other_horizon"])
def test_proven_unrelated_daily_scope_preserves_legacy_pool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scope: BatchScope
) -> None:
    """Only Weight V2 is unrelated; the GLOBAL calibration stays supported V1."""
    with daily_history_world(
        tmp_path / "unrelated",
        monkeypatch,
        scope=scope,
        calibration_version=1,
        retain_supported_calibration=True,
    ) as world:
        calibrations = tuple(
            e.record
            for e in world.journal.replay()
            if isinstance(e.record, CalibrationSnapshotRecord | CalibrationSnapshotRecordV2)
        )
        assert tuple(row.v for row in calibrations) == (1, 1)
        assert calibrations[0].snapshot_sha256 == calibrations[1].snapshot_sha256
        assert all(row.cell.role is Role.FORECASTER for row in calibrations[1].snapshot.cells)
        result = world.pool.persist(world.cycle_id)
        assert result.reason is None
        assert len(result.record_hashes) == 4
        assert len(pool_data.pool_rows(world)) == 4


def test_known_future_daily_publication_does_not_retroactively_displace_legacy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with daily_history_world(tmp_path / "future", monkeypatch, publication="future") as world:
        result = world.pool.persist(world.cycle_id)
        assert result.reason is None
        assert len(result.record_hashes) == 4


def test_global_calibration_without_an_actual_scope_roster_never_falls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with daily_history_world(
        tmp_path / "unknown-scope", monkeypatch, scope="unknown_calibration"
    ) as world:
        prefix = world.journal.replay()
        plan = next(e.record for e in prefix if isinstance(e.record, DailySnapshotPlannedRecord))
        calibration = next(
            e.record for e in prefix if isinstance(e.record, CalibrationSnapshotRecordV2)
        )
        assert plan.expected_weights == ()
        assert calibration.snapshot.cells == ()
        assert world.pool.persist(world.cycle_id).reason == "POOL_SNAPSHOT_HISTORY_UNSUPPORTED"
        assert world.journal.replay() == prefix
        assert not pool_data.pool_rows(world)


def test_unchanged_legacy_only_cycle_remains_a_positive_sibling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pool_data.world(tmp_path / "legacy", monkeypatch, defer=True) as world:
        result = world.pool.persist(world.cycle_id)
        assert result.reason is None
        assert len(result.record_hashes) == 4


@pytest.mark.parametrize(
    ("calibration_version", "expected_reason"),
    [
        (1, "POOL_CALIBRATION_CELL_UNAVAILABLE"),
        (2, "POOL_SNAPSHOT_HISTORY_UNSUPPORTED"),
    ],
    ids=("legacy-global-map", "unsupported-global-map"),
)
def test_latest_global_calibration_cannot_keep_an_absent_forecaster_cell(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    calibration_version: Literal[1, 2],
    expected_reason: str,
) -> None:
    """Same global map, same source/cut: only its outer codec version changes.

    The SCREENER-only map replaces every cell of the prior FORECASTER map.
    It is explicit snapshot DATA before the actual Core START, not a Daily
    producer, model fitting, provider or native publication-authority proof.
    """
    with daily_history_world(
        tmp_path / "global-map",
        monkeypatch,
        scope="other_role",
        calibration_version=calibration_version,
    ) as world:
        prefix = world.journal.replay()
        calibrations = tuple(
            e.record
            for e in prefix
            if isinstance(e.record, CalibrationSnapshotRecord | CalibrationSnapshotRecordV2)
        )
        previous, latest = calibrations
        assert previous.snapshot.cells
        assert all(row.cell.role is Role.FORECASTER for row in previous.snapshot.cells)
        assert latest.v == calibration_version
        assert latest.snapshot.cells
        assert all(row.cell.role is Role.SCREENER for row in latest.snapshot.cells)
        assert latest.snapshot.as_of_ms == previous.snapshot.as_of_ms == world.pack.as_of_exch_ms
        # Each case passes the exact same snapshot body/hash to its codec.
        plan = next(e.record for e in prefix if isinstance(e.record, DailySnapshotPlannedRecord))
        assert latest.snapshot_sha256 == latest.snapshot.sha256() == plan.calibration_sha256
        expected_payload = daily_payloads(
            (), previous.snapshot, previous.snapshot.as_of_ms, "other_role"
        )[1]
        assert latest.snapshot.canonical() == expected_payload.canonical()
        result = world.pool.persist(world.cycle_id)
        assert result.reason == expected_reason
        assert result.record_hashes == ()
        assert world.journal.replay() == prefix
        assert not pool_data.pool_rows(world)
