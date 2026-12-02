"""Physical native snapshot DATA selection, beyond the preserved daily causal.

The tie control supplies typed full-roster calibration DATA; it does not claim
that a fitter accepted a map, provider sign-in or native trading authority.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING

from tests.unit.brain import test_daily_pool_original as original_data
from tests.unit.brain import test_pool_runtime as pool_data
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing bounded private Unix-socket fixture.
from tests.unit.brain.test_cycle import policy
from tests.unit.brain.test_daily_snapshots import POLICY
from trader.agent.brain import pool as pool_kernel
from trader.agent.brain.daily_snapshots import daily_batches
from trader.agent.brain.scores import WeightBook
from trader_domain.brain_calibration import CalibrationSource, calibration_snapshot
from trader_domain.brain_records import (
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_latest_global_calibration_is_independent_of_weight_scope_and_publication_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with original_data.original_world(tmp_path / "source", monkeypatch) as (w, settings):
        earlier, daily = original_data.original_daily(w)
        assert daily.tick().state == "COMPLETE"
        (batch,) = daily_batches(w.journal.replay())
        assert batch.complete
        # The next actual cycle policy point is later than the daily cut. Only
        # its genuine full GLOBAL payload is published; weights stay at the cut.
        global_cut = batch.plan.as_of_ms + policy().cycle_offset_s * NS_PER_S // NS_PER_MS
        w.clock.advance_ns(global_cut * NS_PER_MS - w.clock.now_utc_ns())
        books = WeightBook(w.journal, w.clock, load_pack=w.store.get, policy=lambda: POLICY)
        prepared = books.prepare_daily(w.journal.replay(), global_cut)
        fresh = prepared.calibration
        assert fresh is not None
        w.journal.append(fresh)
        assert earlier.calibration is not None
        old = earlier.calibration
        w.journal.append(
            CalibrationSnapshotRecord(
                at_utc_ns=w.clock.now_utc_ns(),
                snapshot=old.snapshot,
                snapshot_sha256=old.snapshot_sha256,
            )
        )
        target = tmp_path / "target"
        target.mkdir(mode=0o700)
        cycle_id = asyncio.run(original_data.target_cycle(w, target, settings))
        assert w.pool.persist(cycle_id).reason is None
        cycle = pool_kernel._cycle(w.journal.replay(), cycle_id, w.store.get)
        weight, global_calibration = pool_kernel._snapshots(cycle, 3600)
        assert (weight.as_of_ms, weight.w_clim) == (
            batch.plan.as_of_ms,
            original_data.FRESH_SHARE,
        )
        assert global_calibration == fresh.snapshot
        assert global_calibration.as_of_ms == global_cut > weight.as_of_ms


def test_equal_payload_asof_keeps_last_physical_weight_and_full_global_calibration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with original_data.original_world(tmp_path / "source", monkeypatch) as (w, settings):
        _earlier, daily = original_data.original_daily(w)
        assert daily.tick().state == "COMPLETE"
        (batch,) = daily_batches(w.journal.replay())
        weight = next(
            entry.record.snapshot
            for entry in batch.outputs
            if isinstance(entry.record, WeightSnapshotRecordV2)
            and entry.record.snapshot.horizon_s == 3600
        )
        global_calibration = next(
            entry.record.snapshot
            for entry in batch.outputs
            if isinstance(entry.record, CalibrationSnapshotRecordV2)
        )
        # Typed native input variants retain the exact scope/as-of/full roster.
        # They exercise publication ties, without fabricating fitted evidence.
        tied_weight = pool_data.changed(weight, w_clim=Decimal("0.3"))
        tied_calibration = calibration_snapshot(
            tuple(
                pool_data.changed(cell, a=Decimal("0.9"), source=CalibrationSource.PRIOR)
                for cell in global_calibration.cells
            ),
            global_calibration.as_of_ms,
        )
        w.journal.append(
            WeightSnapshotRecord(
                at_utc_ns=w.clock.now_utc_ns(),
                snapshot=tied_weight,
                snapshot_sha256=tied_weight.sha256(),
            )
        )
        w.journal.append(
            CalibrationSnapshotRecord(
                at_utc_ns=w.clock.now_utc_ns(),
                snapshot=tied_calibration,
                snapshot_sha256=tied_calibration.sha256(),
            )
        )
        target = tmp_path / "target"
        target.mkdir(mode=0o700)
        cycle_id = asyncio.run(original_data.target_cycle(w, target, settings, horizons_s=(3600,)))
        assert w.pool.persist(cycle_id).reason is None
        cycle = pool_kernel._cycle(w.journal.replay(), cycle_id, w.store.get)
        selected_weight, selected_global = pool_kernel._snapshots(cycle, 3600)
        assert selected_weight == tied_weight
        assert selected_global == tied_calibration
        assert len(selected_global.cells) == len(global_calibration.cells)
        assert {row.pool.w_clim for row in original_data.target_rows(w.journal, cycle_id)} == {
            Decimal("0.3")
        }
