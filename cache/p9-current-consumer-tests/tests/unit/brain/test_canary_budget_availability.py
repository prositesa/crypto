"""Original Journal budget DATA only; this projection never admits a provider call."""

from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain import test_budget as native
from tests.unit.brain.pack_builders import ACCOUNT
from trader.agent.brain.budget import BudgetRefusedError, CallBudget
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.settings import BrainSettings
from trader_domain.brain_catalog import ProviderId, Role, TermsStatus
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    BrainAdminRecord,
    CheckStatus,
    ProviderBookState,
    ProviderStateRecord,
)
from trader_domain.brain_wire import BrainReason
from trader_domain.clock import NS_PER_S, ManualClock

P = ProviderId.CLAUDE_CLI
OTHER = ProviderId.CODEX_CLI
SECOND_ACCOUNT = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"


def _prefix(journal: BrainJournal) -> tuple[bytes, ...]:
    return tuple(entry.line() for entry in journal.replay())


def _parity(
    budget: CallBudget,
    clock: ManualClock,
    reason: BrainReason,
    retry: int | None,
    *,
    provider: ProviderId = P,
    account: str = ACCOUNT,
) -> None:
    with pytest.raises(BudgetRefusedError) as advisory:
        budget.check_probe_availability(provider, account)
    cycle = native.debit(clock, 1).cycle_id
    candidate = native.debit(
        clock,
        1,
        provider_id=provider,
        account_id=account,
        request_id=request_id_of(cycle, Role.FORECASTER, provider, 0),
    )
    with pytest.raises(BudgetRefusedError) as original:
        budget.reserve(candidate)
    assert advisory.value.reason is reason
    assert original.value.reason is reason
    assert advisory.value.retry_utc_ns == retry
    assert original.value.retry_utc_ns == retry


def _limited(settings: BrainSettings, field: str, cap: int) -> BrainSettings:
    limits = settings.budgets[0]
    return replace(
        settings,
        budgets=(
            replace(
                limits,
                max_calls_hour=cap if field == "max_calls_hour" else limits.max_calls_hour,
                max_calls_5h=cap if field == "max_calls_5h" else limits.max_calls_5h,
                max_calls_day=cap if field == "max_calls_day" else limits.max_calls_day,
                max_calls_week=cap if field == "max_calls_week" else limits.max_calls_week,
            ),
        ),
    )


def _enable_other(journal: BrainJournal, clock: ManualClock) -> None:
    journal.append(
        BrainAdminRecord(
            at_utc_ns=clock.now_utc_ns(),
            verb=AdminVerb.PROVIDER_ENABLE,
            actor="HUMAN",
            device_id="budget-availability-DATA",
            provider_id=OTHER,
            account_id=None,
            before_sha256="a" * 64,
            after_sha256="b" * 64,
            terms_status=TermsStatus.NOT_ALLOWED,
            switch_reason=None,
            code_chars=None,
        )
    )


def _quota(
    journal: BrainJournal,
    clock: ManualClock,
    account: str | None,
    until: int | None,
) -> None:
    journal.append(
        ProviderStateRecord(
            at_utc_ns=clock.now_utc_ns(),
            provider_id=P,
            account_id=account,
            previous=None,
            state=ProviderBookState.QUOTA,
            until_utc_ns=until,
            disabled_reason=None,
            cause=BrainReason.QUOTA_EXHAUSTED,
            consecutive_faults=0,
        )
    )


def test_probe_availability_has_no_admission_effect_and_original_reserve_still_wins(
    tmp_path: Path,
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        native.enabled(journal, clock)
        budget = CallBudget(journal, clock, native.policy())
        before, tip = _prefix(journal), journal.tip
        budget.check_probe_availability(P, ACCOUNT)
        budget.check_probe_availability(P, ACCOUNT)
        assert _prefix(journal) == before
        assert journal.tip == tip
        assert budget.view(P).hour == 0
        assert budget.view(P).in_flight == 0
        debit = budget.reserve(native.debit(clock))
        after = _prefix(journal)
        _parity(budget, clock, BrainReason.SLOT_BUSY, debit.deadline_utc_ns + 1)
        assert _prefix(journal) == after
        assert budget.view(P).hour == 1
        assert budget.view(P).in_flight == 1


@pytest.mark.parametrize(
    ("field", "window"),
    [
        ("max_calls_hour", 3600),
        ("max_calls_5h", 18000),
        ("max_calls_day", 86400),
        ("max_calls_week", 604800),
    ],
)
def test_original_rolling_window_retry_is_exact_and_does_not_reset_at_day_boundary(
    tmp_path: Path, field: str, window: int
) -> None:
    clock = ManualClock(old.AT_NS)
    settings = native.policy()
    settings = _limited(settings, field, 1)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        native.enabled(journal, clock)
        budget = CallBudget(journal, clock, settings)
        budget.reserve(native.debit(clock))
        clock.advance_ns(window * NS_PER_S - 1)
        before = _prefix(journal)
        _parity(
            budget,
            clock,
            BrainReason.PACING_DEFERRED,
            old.AT_NS + window * NS_PER_S,
            account=SECOND_ACCOUNT,
        )
        assert _prefix(journal) == before
        clock.advance_ns(1)
        budget.check_probe_availability(P, SECOND_ACCOUNT)
        assert _prefix(journal) == before
        budget.reserve(native.debit(clock, 1, account_id=SECOND_ACCOUNT))
        dispatches = [entry for entry in journal.replay() if type(entry.record) is AiDispatchRecord]
        assert len(dispatches) == 2


@pytest.mark.parametrize(
    "field", ["max_calls_hour", "max_calls_5h", "max_calls_day", "max_calls_week"]
)
def test_zero_caps_are_event_held_with_no_fabricated_retry_or_debit(
    tmp_path: Path, field: str
) -> None:
    clock = ManualClock(old.AT_NS)
    settings = native.policy()
    settings = _limited(settings, field, 0)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        native.enabled(journal, clock)
        budget = CallBudget(journal, clock, settings)
        before = _prefix(journal)
        _parity(budget, clock, BrainReason.PACING_DEFERRED, None)
        assert _prefix(journal) == before
        assert budget.view(P).hour == 0


@pytest.mark.parametrize("enabled_in_settings", [False, True])
def test_disabled_policy_or_absent_durable_enable_cannot_become_a_projection_grant(
    tmp_path: Path, *, enabled_in_settings: bool
) -> None:
    clock = ManualClock(old.AT_NS)
    settings = native.policy()
    if not enabled_in_settings:
        settings = replace(settings, enabled=frozenset())
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        if not enabled_in_settings:
            native.enabled(journal, clock)
        budget = CallBudget(journal, clock, settings)
        before = _prefix(journal)
        _parity(budget, clock, BrainReason.DISABLED, None)
        assert _prefix(journal) == before


def test_min_gap_precedes_slot_and_changing_account_preserves_the_original_debit(
    tmp_path: Path,
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        native.enabled(journal, clock)
        budget = CallBudget(journal, clock, native.policy(min_gap=20))
        budget.reserve(native.debit(clock))
        before = _prefix(journal)
        _parity(
            budget,
            clock,
            BrainReason.PACING_DEFERRED,
            old.AT_NS + 20 * NS_PER_S,
            account=SECOND_ACCOUNT,
        )
        clock.advance_ns(20 * NS_PER_S - 1)
        _parity(
            budget,
            clock,
            BrainReason.PACING_DEFERRED,
            old.AT_NS + 20 * NS_PER_S,
            account=SECOND_ACCOUNT,
        )
        clock.advance_ns(1)
        budget.check_probe_availability(P, SECOND_ACCOUNT)
        assert _prefix(journal) == before
        assert budget.view(P).hour == 1
        assert budget.view(P).in_flight == 0


@pytest.mark.parametrize("global_slot", [False, True])
def test_actual_global_and_provider_slots_return_original_deadline_plus_one(
    tmp_path: Path, *, global_slot: bool
) -> None:
    clock = ManualClock(old.AT_NS)
    settings = native.policy()
    settings = BrainSettings(
        (settings.budgets[0], replace(settings.budgets[0], provider_id=OTHER)),
        frozenset({P, OTHER}),
        1 if global_slot else 3,
        settings.configured_cadence_s,
        settings.frame_timeout_ms,
    )
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        native.enabled(journal, clock)
        _enable_other(journal, clock)
        budget = CallBudget(journal, clock, settings)
        debit = budget.reserve(native.debit(clock))
        before = _prefix(journal)
        target = OTHER if global_slot else P
        _parity(budget, clock, BrainReason.SLOT_BUSY, debit.deadline_utc_ns + 1, provider=target)
        assert _prefix(journal) == before
        clock.advance_ns(10 * NS_PER_S + 1)
        budget.check_probe_availability(target, ACCOUNT)
        assert budget.view(P).hour == 1
        assert budget.view(P).in_flight == 0
        assert _prefix(journal) == before


@pytest.mark.parametrize(
    ("provider_scope", "known"), [(False, False), (False, True), (True, False), (True, True)]
)
def test_actual_unknown_and_known_quota_remain_parked_without_account_rotation(
    tmp_path: Path, *, provider_scope: bool, known: bool
) -> None:
    clock = ManualClock(old.AT_NS)
    until = old.AT_NS + 100 * NS_PER_S if known else None
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        native.enabled(journal, clock)
        _quota(journal, clock, None if provider_scope else ACCOUNT, until)
        budget = CallBudget(journal, clock, native.policy())
        before = _prefix(journal)
        _parity(budget, clock, BrainReason.QUOTA_EXHAUSTED, until)
        clock.advance_ns(100 * NS_PER_S - 1)
        _parity(budget, clock, BrainReason.QUOTA_EXHAUSTED, until)
        clock.advance_ns(1)
        if known:
            budget.check_probe_availability(P, ACCOUNT)
        else:
            _parity(budget, clock, BrainReason.QUOTA_EXHAUSTED, None)
        assert _prefix(journal) == before
        assert budget.view(P).hour == 0


def test_provider_and_account_quota_use_latest_native_state_and_greatest_known_hold(
    tmp_path: Path,
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        native.enabled(journal, clock)
        _quota(journal, clock, None, old.AT_NS + 100 * NS_PER_S)
        _quota(journal, clock, ACCOUNT, old.AT_NS + 200 * NS_PER_S)
        budget = CallBudget(journal, clock, native.policy())
        _parity(budget, clock, BrainReason.QUOTA_EXHAUSTED, old.AT_NS + 200 * NS_PER_S)
        journal.append(
            ProviderStateRecord(
                at_utc_ns=clock.now_utc_ns(),
                provider_id=P,
                account_id=None,
                previous=ProviderBookState.QUOTA,
                state=ProviderBookState.CHECKING,
                until_utc_ns=None,
                disabled_reason=None,
                cause=None,
                consecutive_faults=0,
            )
        )
        before = _prefix(journal)
        clock.advance_ns(100 * NS_PER_S)
        _parity(budget, clock, BrainReason.QUOTA_EXHAUSTED, old.AT_NS + 200 * NS_PER_S)
        clock.advance_ns(100 * NS_PER_S)
        budget.check_probe_availability(P, ACCOUNT)
        assert _prefix(journal) == before


def test_actual_completion_releases_only_slot_and_never_refunds_window_debit(
    tmp_path: Path,
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        native.enabled(journal, clock)
        budget = CallBudget(journal, clock, native.policy(max_hour=1))
        debit = budget.reserve(native.debit(clock))
        result = old.call_result(
            request_id=debit.request_id,
            started_utc_ns=clock.now_utc_ns(),
            received_utc_ns=clock.now_utc_ns(),
            latency_ms=0,
        )
        journal.append(
            AiCallRecord(
                at_utc_ns=clock.now_utc_ns(),
                request_id=debit.request_id,
                cycle_id=debit.cycle_id,
                episode_id=None,
                symbol=None,
                role=debit.role,
                purpose=debit.purpose,
                round_no=0,
                attempt=0,
                output_schema_id=debit.output_schema_id,
                pack_sha256=None,
                pack_ref=None,
                prompt_sha256=debit.prompt_sha256,
                deadline_utc_ns=debit.deadline_utc_ns,
                result=result,
                check=CheckStatus.NOT_CHECKED,
                check_reason=None,
                check_message=None,
            )
        )
        before = _prefix(journal)
        _parity(budget, clock, BrainReason.PACING_DEFERRED, old.AT_NS + 3600 * NS_PER_S)
        assert budget.view(P).hour == 1
        assert budget.view(P).in_flight == 0
        assert _prefix(journal) == before


def test_day_roll_and_reopen_preserve_actual_rolling_day_debit(tmp_path: Path) -> None:
    day = 86400 * NS_PER_S
    clock = ManualClock((old.AT_NS // day + 1) * day - NS_PER_S)
    started = clock.now_utc_ns()
    settings = native.policy()
    settings = replace(settings, budgets=(replace(settings.budgets[0], max_calls_day=1),))
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        native.enabled(journal, clock)
        budget = CallBudget(journal, clock, settings)
        budget.reserve(native.debit(clock))
    clock.advance_ns(2 * NS_PER_S)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        budget = CallBudget(journal, clock, settings)
        before = _prefix(journal)
        _parity(budget, clock, BrainReason.PACING_DEFERRED, started + day)
        assert budget.view(P).day == 1
        assert _prefix(journal) == before
        clock.advance_ns(day - 2 * NS_PER_S)
        budget.check_probe_availability(P, ACCOUNT)
        assert budget.view(P).day == 0
        assert _prefix(journal) == before


@pytest.mark.parametrize("wall_step", [-1, 11 * NS_PER_S])
def test_original_clock_progress_refusal_propagates_without_window_or_slot_reset(
    tmp_path: Path, wall_step: int
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        native.enabled(journal, clock)
        budget = CallBudget(journal, clock, native.policy())
        budget.reserve(native.debit(clock))
        before = _prefix(journal)
        clock.step_utc_ns(wall_step)
        with pytest.raises(BudgetRefusedError) as caught:
            budget.check_probe_availability(P, ACCOUNT)
        assert caught.value.reason is BrainReason.STALE_RESPONSE
        assert caught.value.retry_utc_ns is None
        assert _prefix(journal) == before


def test_closed_original_journal_error_propagates_instead_of_availability_hold(
    tmp_path: Path,
) -> None:
    clock = ManualClock(old.AT_NS)
    journal = BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest)
    native.enabled(journal, clock)
    budget = CallBudget(journal, clock, native.policy())
    journal.close()
    with pytest.raises(JournalBrokenError):
        budget.check_probe_availability(P, ACCOUNT)


def test_canary_budget_availability_pins_its_subject_constants() -> None:
    assert NS_PER_S == 1000000000
    assert ProviderId.CLAUDE_CLI.value == "claude_cli"
    assert ProviderId.CODEX_CLI.value == "codex_cli"
