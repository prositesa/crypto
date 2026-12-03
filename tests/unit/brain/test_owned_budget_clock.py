"""Owned duration accounting on actual Core producers; all native replies UNIT DATA.

No provider/auth/native-actor grant follows. The original finite production driver
creates every scope/Plan/debit/INV/export. Faults affect only the actual clock
observation port or the actual configured quota, never journal clock fields.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain import test_pre_final_clock as pre
from tests.unit.brain.test_budget import P, debit, enabled, policy
from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.brain.test_original_window_producer import BracketClock
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Original native owner/file fixture.
from trader.agent.brain.budget import CallBudget
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import CoreInvocationProducer
from trader_domain.brain_catalog import Role
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecord,
    AiCallRecordV2,
    AiCallRecordV3,
    AiDispatchRecord,
    AiDispatchRecordV2,
    AiDispatchRecordV3,
    AiDispatchRecordV4,
    BrainAdminRecord,
    JournalEntry,
    RecordedClockObservationV1,
    read_entry,
)
from trader_domain.brain_wire import BrainReason
from trader_domain.clock import NS_PER_MS, NS_PER_S, ClockBracketRead, ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.brain.test_hb1_actual_producers import ProducerWorld
    from trader.agent.brain.budget import BudgetView
    from trader_domain.brain_catalog import ProviderId

_NATIVE_DEBITS = (AiDispatchRecord, AiDispatchRecordV2, AiDispatchRecordV3, AiDispatchRecordV4)


class ReadLatencyClock(BracketClock):
    """Declared UNIT clock with one millisecond of real supplied bracket width."""

    def read_bracket(self) -> ClockBracketRead:
        before, utc = self.monotonic_ns(), self.now_utc_ns()
        self.advance_ns(NS_PER_MS)
        return ClockBracketRead(
            monotonic_before_ns=before,
            host_utc_ns=utc,
            monotonic_after_ns=self.monotonic_ns(),
        )


def observed_view(
    given: ProducerWorld, provider: ProviderId
) -> tuple[RecordedClockObservationV1, BudgetView]:
    point = given.runtime.capture_clock_observation()
    assert point is not None
    return point, given.runtime.budget.view_observed(provider, point)


@pytest.mark.parametrize("constraint", ["hour", "gap"])
def test_actual_final_quota_cannot_be_reopened_by_forward_wall(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    constraint: str,
) -> None:
    step = pre._step_after_durable_advisors
    charges_before: tuple[str, ...] = ()

    def configure_after_original_risk(
        given: ProducerWorld, move: pre.Move
    ) -> tuple[JournalEntry, JournalEntry] | None:
        nonlocal charges_before
        result = step(given, move)
        if result is None:
            return None
        entries = given.journal.replay()
        charges_before = tuple(
            e.record_hash for e in entries if isinstance(e.record, _NATIVE_DEBITS)
        )
        limits = []
        for limit in given.runtime.settings.budgets:
            count = sum(
                isinstance(e.record, _NATIVE_DEBITS) and e.record.provider_id is limit.provider_id
                for e in entries
            )
            limits.append(
                replace(limit, max_calls_hour=count)
                if constraint == "hour"
                else replace(limit, min_gap_s=given.runtime.settings.configured_cadence_s)
            )
        given.runtime.budget.configure(replace(given.runtime.settings, budgets=tuple(limits)))
        return result

    monkeypatch.setattr(pre, "_step_after_durable_advisors", configure_after_original_risk)

    async def run() -> None:
        async with production_world(
            tmp_path,
            owned_status_files,
            clock=BracketClock(old.AT_NS),
            native_invocations=True,
        ) as (given, cycle, pack, boundary):
            result, finals, moved, _frames = await pre._drive_before_final(
                given, cycle, owned_status_files, pack, boundary, "forward"
            )
            assert moved is not None
            assert result.handoff_reason == BrainReason.PACING_DEFERRED.value
            assert not finals
            entries = given.journal.replay()
            assert (
                tuple(e.record_hash for e in entries if isinstance(e.record, _NATIVE_DEBITS))
                == charges_before
            )
            assert any(
                isinstance(e.record, AiCallPlannedRecord) and e.record.request.role is Role.FINAL
                for e in entries
            ), "quota refusal must follow actual original FINAL preparation"
            assert not any(
                isinstance(e.record, AiDispatchRecordV3) and e.record.role is Role.FINAL
                for e in entries
            ), "a real cap/gap cannot be waived by a healthy original role window"

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["missing", "other-domain"])
def test_original_current_clock_absence_holds_before_final_debit(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    original_capture = CoreInvocationProducer.capture_completion_clock
    step = pre._step_after_durable_advisors
    armed = False
    charges_before: tuple[str, ...] = ()

    def observed(owner: CoreInvocationProducer) -> tuple[ClockBracketRead, str, str] | None:
        value = original_capture(owner)
        if not armed:
            return value
        if value is None or fault == "missing":
            return None
        reading, boot, namespace = value
        changed = "00000000-0000-0000-0000-000000000000"
        assert boot != changed
        return reading, changed, namespace

    def arm_after_original_risk(
        given: ProducerWorld, move: pre.Move
    ) -> tuple[JournalEntry, JournalEntry] | None:
        nonlocal armed, charges_before
        result = step(given, move)
        if result is not None:
            charges_before = tuple(
                e.record_hash
                for e in given.journal.replay()
                if isinstance(e.record, _NATIVE_DEBITS)
            )
            armed = True
        return result

    monkeypatch.setattr(CoreInvocationProducer, "capture_completion_clock", observed)
    monkeypatch.setattr(pre, "_step_after_durable_advisors", arm_after_original_risk)

    async def run() -> None:
        async with production_world(
            tmp_path,
            owned_status_files,
            clock=BracketClock(old.AT_NS),
            native_invocations=True,
        ) as (given, cycle, pack, boundary):
            nonlocal armed
            try:
                result, finals, moved, frames = await pre._drive_before_final(
                    given, cycle, owned_status_files, pack, boundary, "baseline"
                )
                assert moved is not None
                assert not finals
                assert result.handoff_reason == "ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE"
                assert all(role != "FINAL" for _call, _request, _kind, role in frames)
                assert (
                    tuple(
                        e.record_hash
                        for e in given.journal.replay()
                        if isinstance(e.record, _NATIVE_DEBITS)
                    )
                    == charges_before
                )
            finally:
                # Restore the real observation port before owner teardown, even on failure.
                armed = False

    asyncio.run(run())


def test_all_rolling_windows_and_original_charges_rebuild_without_wall_refund(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    clock = ReadLatencyClock(old.AT_NS)
    retained: tuple[JournalEntry, ...] = ()
    observed: RecordedClockObservationV1 | None = None
    settings = None
    provider = None

    async def run() -> None:
        nonlocal retained, observed, settings, provider
        async with production_world(
            tmp_path,
            owned_status_files,
            clock=clock,
            native_invocations=True,
        ) as (given, cycle, pack, boundary):
            result, finals, moved, _frames = await pre._drive_before_final(
                given, cycle, owned_status_files, pack, boundary, "baseline"
            )
            assert moved is not None
            assert len(finals) == 1
            assert len(result.decision_record_hashes) == 1
            provider = finals[0].result.provider_id
            settings = given.runtime.settings
            point, baseline = observed_view(given, provider)
            assert baseline.hour > 0
            original = given.journal.replay()
            # A whole-week host jump at zero MONO age cannot refund any window.
            clock.step_utc_ns(604800 * NS_PER_S)
            point, view = observed_view(given, provider)
            assert view == baseline
            last = max(
                row.clock_observation.monotonic_after_ns
                for e in original
                if isinstance((row := e.record), _NATIVE_DEBITS)
                and row.clock_observation is not None
            )
            final_debit = next(
                e.record
                for e in reversed(original)
                if isinstance(e.record, AiDispatchRecordV3) and e.record.role is Role.FINAL
            )
            final_point = final_debit.clock_observation
            assert final_point is not None
            assert final_point.monotonic_before_ns < final_point.monotonic_after_ns
            # A UTC reading inside a nonzero bracket is not exactly mono-before.
            clock.advance_ns(
                final_point.monotonic_before_ns + 3600 * NS_PER_S - clock.monotonic_ns()
            )
            point, view = observed_view(given, provider)
            assert view.hour >= 1
            point, view = observed_view(given, provider)
            assert point.monotonic_before_ns >= final_point.monotonic_after_ns + 3600 * NS_PER_S
            assert view.hour == 0
            for field, seconds in (
                ("five_hours", 18000),
                ("day", 86400),
                ("week", 604800),
            ):
                clock.advance_ns(last + seconds * NS_PER_S - clock.monotonic_ns())
                point, view = observed_view(given, provider)
                assert getattr(view, field) == 0
                assert given.journal.replay() == original
            retained = original
            observed = point

    asyncio.run(run())
    assert settings is not None
    assert provider is not None
    assert observed is not None
    # Sequential reopen of the SAME original journal; no second live writer.
    with BrainJournal.open(
        tmp_path / "journal", clock, state_digest=provider_state_digest
    ) as reopened:
        assert reopened.replay() == retained
        restored = CallBudget(reopened, clock, settings)
        view = restored.view_observed(provider, observed)
        assert (view.hour, view.five_hours, view.day, view.week) == (0, 0, 0, 0)
        assert reopened.replay() == retained


def test_none_clock_metadata_keeps_original_record_lines_and_no_backfill() -> None:
    for record in old.sample_records().values():
        original = JournalEntry.seal("0" * 64, record).line()
        restored = read_entry(original)
        assert restored.line() == original
        if isinstance(record, (*_NATIVE_DEBITS, AiCallRecord, AiCallRecordV2, AiCallRecordV3)):
            assert record.clock_observation is None
            assert b'"clock_observation"' not in original


def test_legacy_unknown_age_never_gets_current_boot_or_utc_ramp_credit(tmp_path: Path) -> None:
    # Original B7 component DATA with no native invocation or authority claim.

    clock = ManualClock(old.AT_NS)
    settings = policy(ramp=True)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        original = CallBudget(journal, clock, settings)
        charged = original.reserve(debit(clock))
        assert charged.clock_observation is None
        entries = journal.replay()
        clock.step_utc_ns(604800 * NS_PER_S)
        # Current observation DATA is not assigned to either historical record.
        point = RecordedClockObservationV1(
            monotonic_before_ns=clock.monotonic_ns(),
            host_utc_ns=clock.now_utc_ns(),
            monotonic_after_ns=clock.monotonic_ns(),
            boot_id="01234567-0123-4567-89ab-0123456789ab",
            time_namespace="kernel-global",
            prefix_hash=journal.tip,
        )
        view = original.view_observed(P, point)
        assert (view.hour, view.five_hours, view.day, view.week) == (1, 1, 1, 1)
        assert view.effective_cadence_s == 3600
        assert journal.replay() == entries
        assert all(
            row.clock_observation is None
            for entry in entries
            if isinstance((row := entry.record), (AiDispatchRecord, BrainAdminRecord))
        )


def test_unfinished_legacy_probe_still_blocks_owned_final_after_wall_and_reopen(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    step = pre._step_after_durable_advisors
    observed: RecordedClockObservationV1 | None = None
    retained: tuple[JournalEntry, ...] = ()
    settings = None
    clock = BracketClock(old.AT_NS)
    uncertain: AiDispatchRecord | None = None

    def original_uncertain_charge(
        given: ProducerWorld, move: pre.Move
    ) -> tuple[JournalEntry, JournalEntry] | None:
        nonlocal uncertain, settings
        # An original fsynced B7 debit is deliberately not delivered or completed.
        # This is ledger uncertainty DATA, not a claimed native actor/Probe success.
        entries = given.journal.replay()
        if uncertain is not None:
            return step(given, move)
        if not any(
            isinstance(e.record, AiCallRecordV3) and e.record.role is Role.RISK for e in entries
        ):
            return step(given, move)
        uncertain = given.runtime.budget.reserve(debit(given.clock, len(entries)))
        settings = replace(given.runtime.settings, max_concurrent_calls=1)
        given.runtime.budget.configure(settings)
        return step(given, move)

    monkeypatch.setattr(pre, "_step_after_durable_advisors", original_uncertain_charge)

    async def run() -> None:
        nonlocal observed, retained
        async with production_world(
            tmp_path,
            owned_status_files,
            clock=clock,
            native_invocations=True,
        ) as (given, cycle, pack, boundary):
            result, finals, moved, _frames = await pre._drive_before_final(
                given, cycle, owned_status_files, pack, boundary, "forward"
            )
            assert moved is not None
            assert uncertain is not None
            assert result.handoff_reason == BrainReason.SLOT_BUSY.value
            assert not finals
            assert given.clock.now_utc_ns() > uncertain.deadline_utc_ns
            observed = given.runtime.capture_clock_observation()
            assert observed is not None
            assert given.runtime.budget.view_observed(P, observed).in_flight == 1
            retained = given.journal.replay()
            assert any(e.record == uncertain for e in retained)
            assert not any(
                isinstance(e.record, AiDispatchRecordV3) and e.record.role is Role.FINAL
                for e in retained
            )

    asyncio.run(run())
    assert settings is not None
    assert observed is not None
    with BrainJournal.open(
        tmp_path / "journal", clock, state_digest=provider_state_digest
    ) as reopened:
        assert reopened.replay() == retained
        restored = CallBudget(reopened, clock, settings)
        assert restored.view_observed(P, observed).in_flight == 1
        assert reopened.replay() == retained
