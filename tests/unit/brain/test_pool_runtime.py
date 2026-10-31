"""Real B8 journal, pack files and Core cycle with synthetic native facts only.

These tests exercise Linux FD ownership under the gate UID and a synthetic
channel. They prove no provider login, IMAGE provisioning or snapshot training.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from pydantic import BaseModel

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_cycle import activate_probe, policy, prepare
from tests.unit.brain.test_runtime import Channel, owner
from tests.unit.service import brain_status_fixture as status_data
from trader.agent.brain.cycle import BrainCycleEngine
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.pool import ForecastPool, PoolRun
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_calibration import CalibrationSource, CellCalibration, calibration_snapshot
from trader_domain.brain_catalog import Role
from trader_domain.brain_outputs import Triplet
from trader_domain.brain_records import (
    AiCallRecord,
    CalibrationSnapshotRecord,
    CheckpointRecord,
    CheckpointRecordV2,
    CycleFinishedRecord,
    CycleFinishState,
    CycleStartedRecord,
    CycleStartedRecordV2,
    DayAnchorRecord,
    JournalRecord,
    PoolRecord,
    PredictionRecord,
    WeightSnapshotRecord,
)
from trader_domain.brain_scoring import ScoreCell
from trader_domain.brain_weights import MemberWeight, WeightSnapshot
from trader_domain.brain_wire import BrainCallRequest
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from trader_domain.brain_pack import EvidencePack


@dataclass
class World:
    journal: BrainJournal
    clock: ManualClock
    pack: EvidencePack
    store: PackStore
    pool: ForecastPool
    cycle_id: str
    minimum: list[int]


def changed[Model: BaseModel](row: Model, **fields: object) -> Model:
    values = {name: getattr(row, name) for name in type(row).model_fields}
    values.update(fields)
    return type(row).model_validate(values, strict=True)


def snapshots(
    journal: BrainJournal,
    clock: ManualClock,
    pack: EvidencePack,
    model: str,
    *,
    omit: str | None = None,
) -> None:
    cells = []
    for horizon in (3600, 14400):
        weight = WeightSnapshot(
            role=Role.FORECASTER,
            target_version=1,
            horizon_s=horizon,
            as_of_ms=pack.as_of_exch_ms,
            min_n_eff=150,
            shrink_n0=300,
            step_cap=Decimal("0.1"),
            local_weight_cap=Decimal("0.15"),
            parent=Decimal(0),
            w_clim=Decimal("0.25"),
            members=(
                MemberWeight(
                    provider=P,
                    model_id=model,
                    cli_major=2,
                    n_eff=Decimal(0),
                    skill=Decimal(0),
                    lcb90=Decimal(0),
                    ucb90=Decimal(0),
                    trust=Decimal(0),
                    target=Decimal(1),
                    weight=Decimal(1),
                    excluded=False,
                    local_capped=False,
                ),
            ),
        )
        if omit != "weight":
            journal.append(
                WeightSnapshotRecord(
                    at_utc_ns=clock.now_utc_ns(), snapshot=weight, snapshot_sha256=weight.sha256()
                )
            )
        cells.append(
            CellCalibration(
                cell=ScoreCell(
                    provider=P,
                    model_id=model,
                    cli_major=2,
                    role=Role.FORECASTER,
                    target_version=1,
                    horizon_s=horizon,
                ),
                as_of_ms=pack.as_of_exch_ms,
                a=Decimal(1),
                source=CalibrationSource.IDENTITY,
                n_eff=Decimal(0),
                rows=0,
                eval_rows=0,
                gain_nats=None,
            )
        )
    calibration = calibration_snapshot(cells, pack.as_of_exch_ms)
    if omit != "calibration":
        journal.append(
            CalibrationSnapshotRecord(
                at_utc_ns=clock.now_utc_ns(),
                snapshot=calibration,
                snapshot_sha256=calibration.sha256(),
            )
        )


@contextmanager
def world(
    directory: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    defer: bool = False,
    omit: str | None = None,
) -> Iterator[World]:
    directory.mkdir(mode=0o700)
    journal_dir, pack_dir = directory / "journal", directory / "packs"
    journal_dir.mkdir(mode=0o700)
    pack_dir.mkdir(mode=0o700)
    clock = ManualClock(old.AT_NS)
    pack = packs.evidence_pack(as_of_ms=packs.AS_OF_MS + 20_000)
    with (
        BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal,
        PackStore(pack_dir) as store,
    ):
        with pytest.MonkeyPatch.context() as patch:
            root = status_data.provision_owned_status_files(directory, patch)
            store.put(pack)
            runtime = owner(journal, clock, charter=True)
            channel = Channel(journal)
            minimum = [1]
            pool = ForecastPool(journal, clock, load_pack=store.get, minimum_ok=lambda: minimum[0])
            original = pool.persist
            if defer:
                monkeypatch.setattr(
                    pool, "persist", lambda cycle_id: PoolRun(cycle_id, (), "UNIT_DEFERRED")
                )
            engine = BrainCycleEngine(
                runtime,
                clock,
                build_pack=lambda _cut, _symbols: PackBuild(pack, ()),
                exchange_ms=lambda: pack.as_of_exch_ms,
                policy=policy,
                prepare=prepare,
                pool=pool,
            )

            async def run() -> str:
                async with status_data.owned_runtime(runtime, root, directory) as owner_data:
                    connected = await owner_data.connect(channel)
                    session = connected.session
                    answer = connected.answer
                    await activate_probe(runtime, channel, session, clock, completed=connected)
                    route = runtime.forecast_routes()[0]
                    snapshots(journal, clock, pack, route.model_id, omit=omit)
                    task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
                    frame = await asyncio.wait_for(channel.sent.get(), 1)
                    assert type(frame.body) is BrainCallRequest
                    job = BrainJob(P, frame.body, None, None, 0, 0, pack, None)
                    raw = json.dumps(packs.forecast_answer(pack))
                    receipt = runtime.receive(
                        session,
                        answer(
                            clock,
                            job,
                            output_json=raw,
                            output_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                        ),
                    )
                    assert receipt is not None
                    result = await asyncio.wait_for(task, 2)
                    assert result.state == "COMPLETE"
                    await engine.close()
                    await runtime.close()
                    return result.cycle_id

            cycle_id = asyncio.run(run())
            if defer:
                monkeypatch.setattr(pool, "persist", original)
            yield World(journal, clock, pack, store, pool, cycle_id, minimum)


def pool_rows(world: World) -> tuple[PoolRecord, ...]:
    return tuple(
        entry.record for entry in world.journal.replay() if isinstance(entry.record, PoolRecord)
    )


def test_pool_actual_core_cycle_records_native_start_policy_and_four_pools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with world(tmp_path / "actual", monkeypatch) as w:
        starts = [
            entry.record
            for entry in w.journal.replay()
            if isinstance(entry.record, CycleStartedRecordV2)
        ]
        assert len(starts) == 1
        assert starts[0].horizons_s == (3600, 14400)
        assert starts[0].pool_min_ok == 1
        rows = pool_rows(w)
        assert len(rows) == 4
        assert {(row.pool.symbol, row.pool.horizon_s) for row in rows} == {
            (s, h) for s in ("BTCUSDT", "ETHUSDT") for h in (3600, 14400)
        }
        assert all(row.pool.ok_voters == 1 and row.pool.quorum_met for row in rows)
        assert all(row.pool.members[0].provider is P for row in rows)
        assert w.pool.last_refusal is None


def test_pool_replay_uses_recorded_policy_and_byte_identical_durable_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with world(tmp_path / "replay", monkeypatch) as w:
        before = tuple(entry.line() for entry in w.journal.replay())
        expected = tuple(row.pool_sha256 for row in pool_rows(w))
        w.minimum[0] = 9
        restored = ForecastPool(w.journal, w.clock, load_pack=w.store.get, minimum_ok=lambda: 9)
        runs = restored.recover()
        assert len(runs) == 1
        assert runs[0].reason is None
        assert tuple(entry.line() for entry in w.journal.replay()) == before
        assert tuple(row.pool_sha256 for row in pool_rows(w)) == expected
        assert all(row.pool.quorum_met for row in pool_rows(w))


def test_pool_reopens_real_files_and_backfills_only_missing_original_subjects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "restart"
    with world(directory, monkeypatch, defer=True) as w:
        assert not pool_rows(w)
        cycle_id, clock = w.cycle_id, w.clock
        original_lines = tuple(entry.line() for entry in w.journal.replay())
    with (
        BrainJournal.open(
            directory / "journal", clock, state_digest=provider_state_digest
        ) as journal,
        PackStore(directory / "packs") as store,
    ):
        restored = ForecastPool(journal, clock, load_pack=store.get, minimum_ok=lambda: 9)
        result = restored.persist(cycle_id)
        assert result.reason is None
        assert len(result.record_hashes) == 4
        assert (
            tuple(entry.line() for entry in journal.replay())[: len(original_lines)]
            == original_lines
        )
        assert all(
            entry.record.pool.quorum_met
            for entry in journal.replay()
            if isinstance(entry.record, PoolRecord)
        )
        before = journal.replay()
        assert restored.persist(cycle_id).record_hashes == result.record_hashes
        assert journal.replay() == before


@pytest.mark.parametrize("missing", ["weight", "calibration", "pack"])
def test_pool_missing_durable_facts_never_get_zero_uniform_or_current_substitution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    with world(tmp_path / "missing", monkeypatch, defer=True, omit=missing) as w:
        load = (lambda _digest: None) if missing == "pack" else w.store.get
        restored = ForecastPool(w.journal, w.clock, load_pack=load, minimum_ok=lambda: 1)
        before = w.journal.replay()
        result = restored.persist(w.cycle_id)
        assert result.reason in {"POOL_SNAPSHOT_UNAVAILABLE", "POOL_ORIGINAL_PACK_UNAVAILABLE"}
        assert not result.record_hashes
        assert w.journal.replay() == before


def test_pool_post_start_snapshots_cannot_fill_missing_original_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with world(tmp_path / "late", monkeypatch, defer=True, omit="weight") as w:
        call = next(
            entry.record
            for entry in w.journal.replay()
            if isinstance(entry.record, AiCallRecord)
            and entry.record.result.output_json is not None
        )
        snapshots(w.journal, w.clock, w.pack, call.result.model)
        before = w.journal.replay()
        assert w.pool.persist(w.cycle_id).reason == "POOL_SNAPSHOT_UNAVAILABLE"
        assert w.journal.replay() == before


@contextmanager
def rebuilt(
    source: World, directory: Path, transform: Callable[[JournalRecord], JournalRecord]
) -> Iterator[tuple[BrainJournal, ForecastPool]]:
    directory.mkdir(mode=0o700)
    mapping: dict[str, str] = {}
    with BrainJournal.open(directory, source.clock, state_digest=provider_state_digest) as journal:
        for entry in source.journal.replay():
            if isinstance(
                entry.record, (DayAnchorRecord, CheckpointRecord, CheckpointRecordV2, PoolRecord)
            ):
                continue
            row = transform(entry.record)
            if isinstance(row, CycleFinishedRecord):
                requests = tuple(
                    changed(
                        item,
                        result_record_hash=mapping.get(
                            item.result_record_hash, item.result_record_hash
                        ),
                    )
                    if item.result_record_hash is not None
                    else item
                    for item in row.requests
                )
                row = changed(
                    row, started_record_hash=mapping[row.started_record_hash], requests=requests
                )
            copied = journal.append(row)
            mapping[entry.record_hash] = copied.record_hash
        yield (
            journal,
            ForecastPool(journal, source.clock, load_pack=source.store.get, minimum_ok=lambda: 1),
        )


def _mutate_prediction(row: PredictionRecord, attack: str) -> PredictionRecord:
    if attack == "account":
        return changed(row, account_id="acc_" + "0" * 26)
    if attack == "probabilities":
        return changed(row, h1=Triplet(up_pct=60, flat_pct=20, down_pct=20))
    return row


def _mutate_weight(row: WeightSnapshotRecord, attack: str, w: World) -> WeightSnapshotRecord:
    snapshot = row.snapshot
    if attack == "weight_model":
        snapshot = changed(
            snapshot,
            members=tuple(
                changed(member, model_id="different-model") for member in snapshot.members
            ),
        )
    elif attack == "weight_target" or (
        attack == "weight_h4_target" and snapshot.horizon_s == 14400
    ):
        snapshot = changed(snapshot, target_version=2)
    elif attack == "snapshot_future":
        snapshot = changed(snapshot, as_of_ms=w.pack.as_of_exch_ms + 1)
    if snapshot is not row.snapshot:
        return changed(row, snapshot=snapshot, snapshot_sha256=snapshot.sha256())
    if attack == "snapshot_clock_future":
        return changed(row, at_utc_ns=w.clock.now_utc_ns() + 1)
    return row


def _mutate_other(row: JournalRecord, attack: str) -> JournalRecord:
    if isinstance(row, CalibrationSnapshotRecord) and attack == "calibration_h4_missing":
        snapshot = changed(
            row.snapshot,
            cells=tuple(cell for cell in row.snapshot.cells if cell.cell.horizon_s != 14400),
        )
        return changed(row, snapshot=snapshot, snapshot_sha256=snapshot.sha256())
    if isinstance(row, CalibrationSnapshotRecord) and attack == "calibration_model":
        snapshot = changed(
            row.snapshot,
            cells=tuple(
                changed(cell, cell=changed(cell.cell, model_id="different-model"))
                for cell in row.snapshot.cells
            ),
        )
        return changed(row, snapshot=snapshot, snapshot_sha256=snapshot.sha256())
    if isinstance(row, CycleFinishedRecord) and attack == "incomplete":
        return changed(row, state=CycleFinishState.INCOMPLETE)
    if isinstance(row, CycleStartedRecordV2) and attack == "legacy":
        return CycleStartedRecord.model_validate(
            {name: getattr(row, name) for name in CycleStartedRecord.model_fields if name != "v"},
            strict=True,
        )
    return row


def _mutate(row: JournalRecord, attack: str, w: World) -> JournalRecord:
    if isinstance(row, PredictionRecord):
        return _mutate_prediction(row, attack)
    if (
        isinstance(row, AiCallRecord)
        and row.result.output_json is not None
        and attack.startswith("cli_")
    ):
        return changed(
            row,
            result=changed(
                row.result, cli_version="unqualified" if attack == "cli_unknown" else "3.1.0"
            ),
        )
    if isinstance(row, WeightSnapshotRecord):
        return _mutate_weight(row, attack, w)
    return _mutate_other(row, attack)


@pytest.mark.parametrize(
    "attack",
    [
        "account",
        "probabilities",
        "cli_unknown",
        "cli_major",
        "weight_model",
        "weight_target",
        "weight_h4_target",
        "calibration_h4_missing",
        "calibration_model",
        "snapshot_future",
        "snapshot_clock_future",
        "incomplete",
        "legacy",
    ],
)
def test_pool_native_cross_record_contradictions_refuse_before_any_pool_append(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, attack: str
) -> None:
    with world(tmp_path / "source", monkeypatch, defer=True) as w:

        def mutate(row: JournalRecord) -> JournalRecord:
            return _mutate(row, attack, w)

        with rebuilt(w, tmp_path / "reconstructed", mutate) as (journal, consumer):
            before = journal.replay()
            result = consumer.persist(w.cycle_id)
            assert result.reason is not None
            assert not result.record_hashes
            assert journal.replay() == before
            assert not any(isinstance(entry.record, PoolRecord) for entry in journal.replay())


def test_later_snapshot_with_old_asof_cannot_change_the_original_pool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with world(tmp_path / "later", monkeypatch, defer=True) as w:
        originals = [
            entry.record
            for entry in w.journal.replay()
            if isinstance(entry.record, WeightSnapshotRecord)
        ]
        for row in originals:
            snapshot = changed(row.snapshot, w_clim=Decimal("0.5"))
            w.journal.append(changed(row, snapshot=snapshot, snapshot_sha256=snapshot.sha256()))
        assert w.pool.persist(w.cycle_id).reason is None
        assert all(row.pool.w_clim == Decimal("0.25") for row in pool_rows(w))


def test_partial_durable_pool_prefix_is_retained_and_only_missing_subjects_append(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with world(tmp_path / "source", monkeypatch) as w:
        first = pool_rows(w)[0]
        with rebuilt(w, tmp_path / "partial", lambda row: row) as (journal, consumer):
            kept = journal.append(first)
            prefix = tuple(entry.line() for entry in journal.replay())
            result = consumer.persist(w.cycle_id)
            assert result.reason is None
            assert len(result.record_hashes) == 4
            assert result.record_hashes[0] == kept.record_hash
            assert tuple(entry.line() for entry in journal.replay())[: len(prefix)] == prefix
            assert sum(isinstance(entry.record, PoolRecord) for entry in journal.replay()) == 4
