"""B7 real journal debits/slots with ManualClock; no provider or native auth claims."""

from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.pack_builders import ACCOUNT
from trader.agent.brain import journal as journal_module
from trader.agent.brain.budget import BudgetRefusedError, CallBudget
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.settings import BrainSettings, ProviderBudget
from trader_domain.brain_catalog import ProviderId, Role, TermsStatus
from trader_domain.brain_ids import cycle_id_of, request_id_of
from trader_domain.brain_records import (
    AdminVerb,
    AiDispatchRecord,
    BrainAdminRecord,
    ChainError,
    ProviderBookState,
    ProviderStateRecord,
    read_entry,
)
from trader_domain.brain_wire import BrainReason, CallPurpose
from trader_domain.clock import NS_PER_S, ManualClock

P = ProviderId.CLAUDE_CLI
DAY = 86400 * NS_PER_S


def policy(*, max_hour: int = 12, ramp: bool = False, min_gap: int = 0) -> BrainSettings:
    return BrainSettings(
        (ProviderBudget(P, max_hour, 45, 150, 1050, min_gap, ramp, 1),),
        frozenset({P}),
        3,
        900,
        5000,
    )


def enabled(journal: BrainJournal, clock: ManualClock) -> None:
    journal.append(
        BrainAdminRecord(
            at_utc_ns=clock.now_utc_ns(),
            verb=AdminVerb.PROVIDER_ENABLE,
            actor="HUMAN",
            device_id="synthetic-device",
            provider_id=P,
            account_id=None,
            before_sha256="a" * 64,
            after_sha256="b" * 64,
            terms_status=TermsStatus.NOT_ALLOWED,
            switch_reason=None,
            code_chars=None,
        )
    )


def debit(clock: ManualClock, index: int = 0, **changes: object) -> AiDispatchRecord:
    cycle = cycle_id_of(1_700_000_100_000 + index * 900_000)
    fields: dict[str, object] = {
        "at_utc_ns": clock.now_utc_ns(),
        "request_id": request_id_of(cycle, Role.FORECASTER, P, 0),
        "cycle_id": cycle,
        "episode_id": None,
        "symbol": None,
        "provider_id": P,
        "account_id": ACCOUNT,
        "model_id": old.MODEL,
        "role": Role.FORECASTER,
        "purpose": CallPurpose.PROBE,
        "round_no": 0,
        "attempt": 0,
        "output_schema_id": "brain.canary.v1",
        "pack_sha256": None,
        "pack_ref": None,
        "prompt_sha256": "a" * 64,
        "charter_sha256": None,
        "context_ref": "core:synthetic",
        "context_generation": 1,
        "context_sha256": "b" * 64,
        "deadline_utc_ns": clock.now_utc_ns() + 10 * NS_PER_S,
    }
    fields.update(changes)
    return AiDispatchRecord.model_validate(fields, strict=True)


def test_actual_fsync_dispatch_survives_reopen_and_cannot_be_refunded(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        budget = CallBudget(journal, clock, policy())
        row = budget.reserve(debit(clock))
        assert read_entry(journal.replay()[-1].line()).record == row
        assert budget.view(P).hour == budget.view(P).in_flight == 1
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as restored:
        budget = CallBudget(restored, clock, policy())
        assert budget.view(P).hour == budget.view(P).in_flight == 1
        with pytest.raises(BudgetRefusedError):
            budget.reserve(row)
        clock.advance_ns(10 * NS_PER_S + 1)
        assert budget.view(P).in_flight == 0
        assert budget.view(P).hour == 1


@pytest.mark.parametrize(
    ("field", "window"),
    [
        ("max_calls_hour", 3600),
        ("max_calls_5h", 18000),
        ("max_calls_day", 86400),
        ("max_calls_week", 604800),
    ],
)
def test_exact_window_boundary_reopens_without_deleting_debit(
    tmp_path: Path, field: str, window: int
) -> None:
    clock = ManualClock(old.AT_NS)
    settings = policy()
    settings = replace(
        settings,
        budgets=(
            replace(
                settings.budgets[0],
                max_calls_hour=1 if field == "max_calls_hour" else 12,
                max_calls_5h=1 if field == "max_calls_5h" else 45,
                max_calls_day=1 if field == "max_calls_day" else 150,
                max_calls_week=1 if field == "max_calls_week" else 1050,
            ),
        ),
    )
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        budget = CallBudget(journal, clock, settings)
        budget.reserve(debit(clock))
        clock.advance_ns(window * NS_PER_S - 1)
        with pytest.raises(BudgetRefusedError) as caught:
            budget.reserve(debit(clock, 1))
        assert caught.value.reason is BrainReason.PACING_DEFERRED
        assert caught.value.retry_utc_ns == old.AT_NS + window * NS_PER_S
        clock.advance_ns(1)
        budget.reserve(debit(clock, 1))
        assert len([e for e in journal.replay() if type(e.record) is AiDispatchRecord]) == 2


def test_gap_and_provider_slot_are_measured_and_account_change_does_not_reset(
    tmp_path: Path,
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        budget = CallBudget(journal, clock, policy(min_gap=20))
        budget.reserve(debit(clock))
        with pytest.raises(BudgetRefusedError) as caught:
            budget.reserve(debit(clock, 1, account_id="acc_01JABCDEFGHJKMNPQRSTVWXYZ1"))
        assert caught.value.retry_utc_ns == old.AT_NS + 20 * NS_PER_S
        assert budget.view(P).hour == 1
        clock.advance_ns(20 * NS_PER_S)
        budget.reserve(debit(clock, 1, account_id="acc_01JABCDEFGHJKMNPQRSTVWXYZ1"))
        assert budget.view(P).hour == 2


def test_open_slot_blocks_other_request_even_with_zero_gap(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        budget = CallBudget(journal, clock, policy())
        budget.reserve(debit(clock))
        with pytest.raises(BudgetRefusedError) as caught:
            budget.reserve(debit(clock, 1))
        assert caught.value.reason is BrainReason.SLOT_BUSY
        assert caught.value.retry_utc_ns == old.AT_NS + 10 * NS_PER_S + 1


@pytest.mark.parametrize("known_until", [True, False])
def test_quota_parking_is_not_a_call_or_an_account_switch(
    tmp_path: Path, *, known_until: bool
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        until = clock.now_utc_ns() + 100 * NS_PER_S if known_until else None
        journal.append(
            ProviderStateRecord(
                at_utc_ns=clock.now_utc_ns(),
                provider_id=P,
                account_id=ACCOUNT,
                previous=None,
                state=ProviderBookState.QUOTA,
                until_utc_ns=until,
                disabled_reason=None,
                cause=BrainReason.QUOTA_EXHAUSTED,
                consecutive_faults=0,
            )
        )
        budget = CallBudget(journal, clock, policy())
        with pytest.raises(BudgetRefusedError) as caught:
            budget.reserve(debit(clock))
        assert caught.value.reason is BrainReason.QUOTA_EXHAUSTED
        assert caught.value.retry_utc_ns == until
        assert budget.view(P).hour == 0
        assert not any(type(e.record) is AiDispatchRecord for e in journal.replay())


def test_ramp_progresses_only_through_clean_days_and_quota_steps_back(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        budget = CallBudget(journal, clock, policy(ramp=True))
        assert budget.view(P).effective_cadence_s == 3600
        clock.advance_ns(DAY)
        assert budget.view(P).effective_cadence_s == 1800
        clock.advance_ns(DAY)
        assert budget.view(P).effective_cadence_s == 900
        journal.append(
            ProviderStateRecord(
                at_utc_ns=clock.now_utc_ns(),
                provider_id=P,
                account_id=ACCOUNT,
                previous=None,
                state=ProviderBookState.QUOTA,
                until_utc_ns=None,
                disabled_reason=None,
                cause=BrainReason.QUOTA_EXHAUSTED,
                consecutive_faults=0,
            )
        )
        assert budget.view(P).effective_cadence_s == 1800
        clock.advance_ns(DAY)
        assert budget.view(P).effective_cadence_s == 900


def test_legacy_completed_calls_still_count_but_have_no_open_slot(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        journal.append(old.ai_call())
        budget = CallBudget(journal, clock, policy(max_hour=1))
        assert budget.view(P).hour == 1
        assert budget.view(P).in_flight == 0
        with pytest.raises(BudgetRefusedError) as caught:
            budget.reserve(debit(clock, 1))
        assert caught.value.reason is BrainReason.PACING_DEFERRED


def test_host_clock_regression_never_reopens_a_window(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        budget = CallBudget(journal, clock, policy())
        budget.reserve(debit(clock))
        clock.step_utc_ns(-1)
        with pytest.raises(BudgetRefusedError) as caught:
            budget.view(P)
        assert caught.value.reason is BrainReason.STALE_RESPONSE


def test_failed_fsync_latches_owner_and_never_authorizes_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        budget = CallBudget(journal, clock, policy())

        def fail(_fd: int) -> None:
            raise OSError("synthetic uncertain fsync")

        monkeypatch.setattr(journal_module, "_sync", fail)
        with pytest.raises(JournalBrokenError):
            budget.reserve(debit(clock))
        assert journal.broken
        with pytest.raises(JournalBrokenError):
            budget.view(P)


def test_mutated_dispatch_bool_is_not_a_native_timestamp_debit(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        row = debit(clock)
        object.__setattr__(row, "deadline_utc_ns", True)
        with pytest.raises(ChainError):
            CallBudget(journal, clock, policy()).reserve(row)
        assert not any(type(e.record) is AiDispatchRecord for e in journal.replay())


@pytest.mark.parametrize(("wall_forward_s", "max_hour"), [(11, 12), (3601, 1)])
def test_wall_forward_without_monotonic_progress_cannot_reopen_budget_or_live_slot(
    tmp_path: Path, wall_forward_s: int, max_hour: int
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        budget = CallBudget(journal, clock, policy(max_hour=max_hour))
        budget.reserve(debit(clock))
        clock.step_utc_ns(wall_forward_s * NS_PER_S)
        assert clock.monotonic_ns() == 0
        with pytest.raises(BudgetRefusedError) as caught:
            budget.reserve(debit(clock, 1))
        assert caught.value.reason is BrainReason.STALE_RESPONSE
        assert len([e for e in journal.replay() if type(e.record) is AiDispatchRecord]) == 1


@pytest.mark.parametrize("elapsed_s", [0, 3600])
def test_existing_clock_allowance_equality_holds_but_repeated_small_steps_do_not_reset_anchor(
    tmp_path: Path, elapsed_s: int
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        budget = CallBudget(journal, clock, policy())
        assert budget.view(P).hour == 0
        clock.advance_ns(elapsed_s * NS_PER_S)
        # Literal existing clock.py policy:20ms noise +100ppm elapsed drift.
        clock.step_utc_ns(20000000 + elapsed_s * 100000)
        assert budget.view(P).hour == 0
        clock.step_utc_ns(1)
        with pytest.raises(BudgetRefusedError) as caught:
            budget.view(P)
        assert caught.value.reason is BrainReason.STALE_RESPONSE
        assert not any(type(e.record) is AiDispatchRecord for e in journal.replay())
