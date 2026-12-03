"""Actual daily factory/journal controls; declared inputs confer no native authority."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import record_builders as source
from tests.unit.brain.discussion_builders import PACK, PACK_REF
from tests.unit.brain.pack_builders import (
    ACCOUNT,
    AS_OF_MS,
    CYCLE,
    evidence_pack,
    forecast_answer,
    text,
)
from tests.unit.brain.test_admin import request
from tests.unit.config.support import valid_bootstrap
from trader.agent.brain import journal as journal_module
from trader.agent.brain.daily_snapshots import DailySnapshotRefusedError
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime
from trader.config.brain_keys import AI_BOOK, DAILY_WEIGHT_H_KEYS
from trader.config.secret_scan import looks_like_prompt_secret
from trader.config.settings import build_settings
from trader.sys.service.brain_admin import (
    BrainAdmin,
    SettingsFile,
    SettingsRefusedError,
    _effective,
    _scope,
    snapshot,
)
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.brain_snapshots import daily_score_policy, production_daily_snapshots
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import cycle_id_of, request_id_of
from trader_domain.brain_outputs import ForecastV1
from trader_domain.brain_records import (
    CalibrationSnapshotRecordV2,
    CycleStartedRecord,
    DailySnapshotPlannedRecord,
    ForecastCall,
    JournalRecord,
    PredictionRecord,
    WeightSnapshotRecordV2,
    read_entry,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ClockOffsetUnavailableError,
    ManualClock,
    OffsetEstimate,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.daily_snapshots import DailySnapshots
    from trader_domain.brain_records import JournalEntry


DAY_NS = 86_400 * NS_PER_S
DUE_NS = (source.AT_NS // DAY_NS + 1) * DAY_NS + 1800 * NS_PER_S


@dataclass
class ClockData:
    """Original public offset DATA projected by the same actual test clock."""

    clock: ManualClock
    offset_ns: int = 0
    unavailable: bool = False

    def observe(self) -> OwnedExchangeObservation:
        utc, mono = self.clock.now_utc_ns(), self.clock.monotonic_ns()
        sample = OffsetSample(self.offset_ns, 0, 0, utc, mono, (utc + self.offset_ns) // NS_PER_MS)
        state = ClockOffsetSnapshot(
            policy=ClockOffsetPolicy(),
            samples=() if self.unavailable else (sample,),
            invalidated=self.unavailable,
        )
        return OwnedExchangeObservation(
            VenueId.BINANCE, state.project(host_utc_ns=utc, monotonic_ns=mono)
        )

    def estimate(self) -> OffsetEstimate:
        return self.observe().point.estimate

    def corrected_utc_ns(self) -> int:
        point = self.observe().point
        if not point.estimate.usable_for_signing or point.estimate.offset_ns is None:
            raise ClockOffsetUnavailableError
        return point.host_utc_ns + point.estimate.offset_ns

    def signing_timestamp_ms(self) -> int:
        return self.corrected_utc_ns() // NS_PER_MS


def directories(root: Path) -> tuple[Path, Path, Path]:
    paths = root / "journal", root / "settings", root / "packs"
    for path in paths:
        path.mkdir(mode=0o700)
    return paths


def seed_forecast(journal: BrainJournal, clock: ManualClock, packs: PackStore) -> None:
    """Existing real constructors; no snapshot, score, label or authority is seeded."""
    assert PACK.content_sha256() == source.PACK_SHA
    packs.put(PACK)
    journal.append(
        CycleStartedRecord(
            at_utc_ns=clock.now_utc_ns(),
            cycle_id=CYCLE,
            boundary_exch_ms=AS_OF_MS,
            pack_sha256=source.PACK_SHA,
            pack_ref=PACK_REF,
            symbols=PACK.symbol_names(),
            providers=(ProviderId.CLAUDE_CLI,),
        )
    )
    journal.append(source.ai_call())
    journal.append(source.prediction())


def append_later_forecast(journal: BrainJournal, clock: ManualClock, packs: PackStore) -> None:
    """Actual later source DATA after the frozen daily plan, not a supplied snapshot."""
    boundary = AS_OF_MS + 86_400_000
    at = boundary * NS_PER_MS
    pack = evidence_pack(as_of_ms=boundary)
    cycle = cycle_id_of(boundary)
    request_id = request_id_of(cycle, Role.FORECASTER, ProviderId.CODEX_CLI, 0)
    answer = text(forecast_answer(pack))
    parsed = ForecastV1.model_validate_json(answer, strict=True)
    clock.advance_ns(at + 2 - clock.now_utc_ns())
    packs.put(pack)
    journal.append(
        CycleStartedRecord(
            at_utc_ns=at,
            cycle_id=cycle,
            boundary_exch_ms=boundary,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            symbols=pack.symbol_names(),
            providers=(ProviderId.CODEX_CLI,),
        )
    )
    result = source.call_result(
        request_id=request_id,
        provider_id=ProviderId.CODEX_CLI,
        output_json=answer,
        output_sha256=hashlib.sha256(answer.encode()).hexdigest(),
        started_utc_ns=at,
        received_utc_ns=at + 1,
        latency_ms=0,
    )
    journal.append(
        source.ai_call(
            at_utc_ns=at + 1,
            request_id=request_id,
            cycle_id=cycle,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            deadline_utc_ns=at + NS_PER_S,
            result=result,
        )
    )
    call = ForecastCall(
        cycle_id=cycle,
        request_id=request_id,
        provider=ProviderId.CODEX_CLI,
        account_id=ACCOUNT,
        model_id=source.MODEL,
        role=Role.FORECASTER,
        pack_ref=pack.pack_ref,
        as_of_exch_ms=boundary,
        receipt_exch_ms=boundary,
    )
    for row in parsed.forecasts:
        journal.append(PredictionRecord.of_row(row, call, at_utc_ns=at + 2))


@pytest.mark.parametrize("known_forecast", [False, True])
def test_actual_factory_cold_or_insufficient_history_publishes_only_computed_rows(
    tmp_path: Path, known_forecast: bool
) -> None:
    journal_dir, settings_dir, packs_dir = directories(tmp_path)
    clock = ManualClock(source.AT_NS)
    base = build_settings(valid_bootstrap())
    policy, models = snapshot(base)
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            {},
            models,
            prompt_guard=looks_like_prompt_secret,
            charter_hash=None,
        )
        packs, files = PackStore(packs_dir), SettingsFile(settings_dir, journal, base)
        try:
            if known_forecast:
                seed_forecast(journal, clock, packs)
            clock.advance_ns(DUE_NS - clock.now_utc_ns())
            daily = production_daily_snapshots(runtime, files, packs, ClockData(clock))
            result = daily.tick()
            assert result.state == "COMPLETE"
            entries = journal.replay()
            plans = [e for e in entries if isinstance(e.record, DailySnapshotPlannedRecord)]
            assert len(plans) == 1
            plan = plans[0].record
            assert isinstance(plan, DailySnapshotPlannedRecord)
            assert plan.policy.weights.to_policy() == daily_score_policy(files).weights
            assert plan.policy.weights.min_n_eff == 150
            weights = [e.record for e in entries if isinstance(e.record, WeightSnapshotRecordV2)]
            calibrations = [
                e.record for e in entries if isinstance(e.record, CalibrationSnapshotRecordV2)
            ]
            assert len(weights) == (2 if known_forecast else 0)
            assert len(calibrations) == (1 if known_forecast else 0)
            if known_forecast:
                assert all(m.n_eff == 0 for row in weights for m in row.snapshot.members)
                assert all(row.snapshot.w_clim == Decimal("0.25") for row in weights)
            else:
                assert plan.expected_weights == ()
                assert plan.calibration_sha256 is None
                assert result.record_hashes == ()
            before = tuple(e.line() for e in entries)
            assert daily.tick() == result
            assert tuple(e.line() for e in journal.replay()) == before
            assert all(read_entry(e.line()) == e for e in entries)
        finally:
            files.close()
            packs.close()


def test_actual_factory_due_unknown_cutoff_and_restart_once_per_day(tmp_path: Path) -> None:
    journal_dir, settings_dir, packs_dir = directories(tmp_path)
    clock = ManualClock(DUE_NS - 1)
    base = build_settings(valid_bootstrap())
    policy, models = snapshot(base)
    observation = ClockData(clock, offset_ns=37 * NS_PER_S)
    original_lines: tuple[bytes, ...]
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            {},
            models,
            prompt_guard=looks_like_prompt_secret,
            charter_hash=None,
        )
        packs, files = PackStore(packs_dir), SettingsFile(settings_dir, journal, base)
        try:
            daily = production_daily_snapshots(runtime, files, packs, observation)
            assert daily.tick().state == "NOT_DUE"
            assert journal.replay() == ()
            clock.advance_ns(1)
            observation.unavailable = True
            assert daily.tick().reason == "DAILY_EXCHANGE_TIME_UNAVAILABLE"
            assert journal.replay() == ()
            observation.unavailable = False
            published = daily.tick()
            assert published.as_of_ms == (DUE_NS + observation.offset_ns) // NS_PER_MS
            original_lines = tuple(e.line() for e in journal.replay())
        finally:
            files.close()
            packs.close()
    clock.advance_ns(NS_PER_S)
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            {},
            models,
            prompt_guard=looks_like_prompt_secret,
            charter_hash=None,
        )
        packs, files = PackStore(packs_dir), SettingsFile(settings_dir, journal, base)
        try:
            daily = production_daily_snapshots(runtime, files, packs, observation)
            assert daily.tick().state == "COMPLETE"
            assert tuple(e.line() for e in journal.replay()) == original_lines
            clock.advance_ns(DAY_NS)
            assert daily.tick().state == "COMPLETE"
            assert (
                sum(isinstance(e.record, DailySnapshotPlannedRecord) for e in journal.replay()) == 2
            )
        finally:
            files.close()
            packs.close()


def interrupt_actual_second_output_write(
    journal: BrainJournal, daily: DailySnapshots, monkeypatch: pytest.MonkeyPatch
) -> dict[str, JournalEntry]:
    saved: dict[str, JournalEntry] = {}
    append, write = journal.append, journal_module._write
    outputs = 0
    failing_write = False

    def actual_write(fd: int, data: bytes) -> int:
        if failing_write:
            raise OSError("declared second daily output write failure")
        return write(fd, data)

    def tracked_append(record: JournalRecord) -> JournalEntry:
        nonlocal outputs, failing_write
        output = isinstance(record, (WeightSnapshotRecordV2, CalibrationSnapshotRecordV2))
        if output:
            outputs += 1
        failing_write = output and outputs == 2
        try:
            entry = append(record)
        finally:
            failing_write = False
        if isinstance(record, DailySnapshotPlannedRecord):
            saved["plan"] = entry
        elif output and "first" not in saved:
            saved["first"] = entry
        return entry

    with monkeypatch.context() as patch:
        patch.setattr(journal_module, "_write", actual_write)
        patch.setattr(journal, "append", tracked_append)
        with pytest.raises(JournalBrokenError):
            daily.tick()
    assert journal.broken
    with pytest.raises(JournalBrokenError):
        journal.replay()
    with pytest.raises(JournalBrokenError):
        daily.tick()
    assert set(saved) == {"plan", "first"}
    return saved


def test_actual_factory_partial_restart_retains_original_policy_prefix_and_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    journal_dir, settings_dir, packs_dir = directories(tmp_path)
    clock = ManualClock(source.AT_NS)
    base = build_settings(valid_bootstrap())
    policy, models = snapshot(base)
    saved: dict[str, JournalEntry]
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            {},
            models,
            prompt_guard=looks_like_prompt_secret,
            charter_hash=None,
        )
        packs, files = PackStore(packs_dir), SettingsFile(settings_dir, journal, base)
        try:
            seed_forecast(journal, clock, packs)
            clock.advance_ns(DUE_NS - clock.now_utc_ns())
            daily = production_daily_snapshots(runtime, files, packs, ClockData(clock))
            saved = interrupt_actual_second_output_write(journal, daily, monkeypatch)
        finally:
            files.close()
            packs.close()
    clock.advance_ns(600 * NS_PER_S)
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            {},
            models,
            prompt_guard=looks_like_prompt_secret,
            charter_hash=None,
        )
        packs, files = PackStore(packs_dir), SettingsFile(settings_dir, journal, base)
        try:
            append_later_forecast(journal, clock, packs)
            result = production_daily_snapshots(runtime, files, packs, ClockData(clock)).tick()
            assert result.state == "COMPLETE"
            assert result.plan_record_hash == saved["plan"].record_hash
            assert len(result.record_hashes) == 3
            assert result.record_hashes.count(saved["first"].record_hash) == 1
            assert all(
                member.provider is ProviderId.CLAUDE_CLI
                for entry in journal.replay()
                if isinstance(entry.record, WeightSnapshotRecordV2)
                for member in entry.record.snapshot.members
            )
            assert (
                sum(isinstance(e.record, DailySnapshotPlannedRecord) for e in journal.replay()) == 1
            )
            assert all(read_entry(e.line()) == e for e in journal.replay())
        finally:
            files.close()
            packs.close()


def test_new_weight_settings_use_original_human_writer_and_preserve_unset_legacy_scope(
    tmp_path: Path,
) -> None:
    journal_dir, settings_dir, _ = directories(tmp_path)
    clock = ManualClock(DUE_NS)
    base = build_settings(valid_bootstrap())
    policy, models = snapshot(base)
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            {},
            models,
            prompt_guard=looks_like_prompt_secret,
            charter_hash=None,
        )
        files = SettingsFile(settings_dir, journal, base)
        try:
            for revision in (1, 2):
                effective = _effective(base, (), registry=files._registry, revision=revision)
                legacy_keys = {
                    name: key
                    for name, key in _scope(revision).items()
                    if key is not AI_BOOK and key not in DAILY_WEIGHT_H_KEYS
                }
                expected = {name: base.get_optional(key) for name, key in legacy_keys.items()}
                assert all(key.name not in effective for key in DAILY_WEIGHT_H_KEYS)
                assert canonical_bytes(effective) == canonical_bytes(expected)
                unset_models = [name for name in legacy_keys if ".models." in name]
                assert unset_models
                assert all(name in effective and effective[name] is None for name in unset_models)
            with pytest.raises(SettingsRefusedError):
                _scope(3)
            old_digest = files.current_digest
            assert old_digest == canonical_sha256(files.effective_values(()))
            assert daily_score_policy(files).weights.min_n_eff == 150
            controller = BrainAdmin(base, runtime, files)
            reply = controller.handle(
                request(
                    files,
                    changes=(
                        aw.SettingChangeV2(key="ensemble.pool.w_clim_initial", value="0.35"),
                        aw.SettingChangeV2(key="ensemble.weights.min_n_eff", value=200),
                        aw.SettingChangeV2(key="ensemble.weights.shrink_n0", value=400),
                        aw.SettingChangeV2(key="ensemble.weights.step_cap", value="0.12"),
                    ),
                )
            )
            assert isinstance(reply, aw.AdminStateV2)
            actual = daily_score_policy(files).weights
            assert (actual.min_n_eff, actual.shrink_n0, actual.step_cap, actual.w_clim_initial) == (
                200,
                400,
                Decimal("0.12"),
                Decimal("0.35"),
            )
            assert files.current_digest != old_digest
            assert files.generation == 1
        finally:
            files.close()


def test_actual_factory_refuses_another_settings_journal(tmp_path: Path) -> None:
    journal_dir, settings_dir, packs_dir = directories(tmp_path)
    other = tmp_path / "other"
    other.mkdir(mode=0o700)
    clock = ManualClock(DUE_NS)
    base = build_settings(valid_bootstrap())
    policy, models = snapshot(base)
    with (
        BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal,
        BrainJournal.open(other, clock, state_digest=provider_state_digest) as foreign,
    ):
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            {},
            models,
            prompt_guard=looks_like_prompt_secret,
            charter_hash=None,
        )
        packs, files = PackStore(packs_dir), SettingsFile(settings_dir, foreign, base)
        try:
            with pytest.raises(DailySnapshotRefusedError, match="DAILY_SETTINGS_JOURNAL_REQUIRED"):
                production_daily_snapshots(runtime, files, packs, ClockData(clock))
            assert journal.replay() == foreign.replay() == ()
        finally:
            files.close()
            packs.close()
