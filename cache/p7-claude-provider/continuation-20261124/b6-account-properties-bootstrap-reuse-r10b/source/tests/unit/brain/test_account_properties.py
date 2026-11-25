"""B6 property file 4: automatic outcomes never authorize an account switch.

The real journal, state owner and HUMAN admin writer run here. State/result DATA
does not establish CLI installation, sign-in, canary or native account readiness.
C13 may apply an earlier HUMAN command later; its original record must survive.
"""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from shutil import copyfile
from typing import cast

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from tests.unit.brain import record_builders as records
from tests.unit.brain.test_admin import owners
from tests.unit.brain.test_admin_accounts import activate, add, applied
from tests.unit.brain.test_budget import DAY, P
from tests.unit.brain.test_runner import HOME, OTHER_ACCOUNT, PINNED, RUN
from tests.unit.brain.test_wire import ACCOUNT, STARTED_NS, abstain_result, call_request, ok_result
from tests.unit.config.support import valid_bootstrap
from trader.agent.brain.accounts import AccountBook, Activation
from trader.agent.brain.journal import BrainJournal, StateDigest
from trader.agent.brain.runtime import BrainRuntime
from trader.config.keys import default_registry
from trader.config.registry import Registry
from trader.config.settings import Settings, build_settings
from trader.sys.service import brain_admin as admin
from trader_domain import brain_adminwire as aw
from trader_domain.brain_records import (
    AdminVerb,
    BrainAdminRecord,
    BrainAdminRecordV2,
    ProviderBookState,
    SwitchReason,
)
from trader_domain.brain_wire import BrainCallRequest, BrainCallResult, BrainReason, CallOutcome
from trader_domain.clock import NS_PER_S, Clock, ManualClock
from trader_harness.supervisor.runner import AdmissionRefusal, BrainRunner, RunnerScope


@pytest.fixture(scope="module")
def account_registry() -> Registry:
    """Validate this file's immutable code schema once; cache no settings or state."""
    return default_registry()


@contextmanager
def account_owners(
    directory: Path, registry: Registry, *, journal_seed: Path | None = None
) -> Iterator[
    tuple[Settings, ManualClock, BrainJournal, BrainRuntime, admin.SettingsFile, admin.BrainAdmin]
]:
    """Fresh original owners per example, sharing only their validated code schema."""
    base = build_settings(valid_bootstrap(), registry=registry)

    def actual_registry() -> Registry:
        return registry

    # Both actual snapshot and SettingsFile still parse each value. Restore this
    # module-local factory after the original owners close, including on failure.
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(admin, "default_registry", actual_registry)
        if journal_seed is not None:
            native_open = BrainJournal.open
            expected_journal = directory / "journal"
            seed_pending = True

            def open_seeded(
                cls: type[BrainJournal],
                journal_directory: Path,
                clock: Clock,
                *,
                state_digest: StateDigest,
            ) -> BrainJournal:
                nonlocal seed_pending
                if seed_pending and journal_directory == expected_journal:
                    seed_pending = False
                    for source in sorted(journal_seed.glob("brain-*.jsonl")):
                        target = journal_directory / source.name
                        copyfile(source, target)
                        target.chmod(0o600)
                # Dispatch the saved native classmethod function with its receiver;
                # the cast types Python's dynamic bound-method accessor only.
                return cast(
                    BrainJournal,
                    getattr(native_open, "__func__")(
                        cls, journal_directory, clock, state_digest=state_digest
                    ),
                )

            patch.setattr(BrainJournal, "open", classmethod(open_seeded))
        with owners(directory, base) as active:
            yield active


@pytest.fixture(scope="module")
def account_seed(tmp_path_factory: pytest.TempPathFactory, account_registry: Registry) -> Path:
    """Close one genuine fixed HUMAN prefix; each example recovers its own copy."""
    directory = tmp_path_factory.mktemp("account-seed")
    with account_owners(directory, account_registry) as (
        _base,
        _clock,
        _journal,
        runtime,
        _files,
        controller,
    ):
        try:
            accounts = tuple(add(controller) for _ in range(3))
            applied(activate(controller, accounts[0]))
        finally:
            asyncio.run(runtime.close())
    # No settings writes occur in add/activate; there is no settings.json to copy.
    return directory / "journal"


class Event(StrEnum):
    QUOTA = "QUOTA"
    SIGN_IN_EXPIRED = "SIGN_IN_EXPIRED"
    ACCOUNT_BLOCKED = "ACCOUNT_BLOCKED"
    OK = "OK"
    USER_SWITCH = "USER_SWITCH"


@dataclass(frozen=True)
class Step:
    event: Event
    target: int = 0
    advance: int = 0
    quota_delay: int | None = None
    reason: SwitchReason = SwitchReason.OTHER


@st.composite
def steps(draw: st.DrawFn) -> Step:
    event = draw(st.sampled_from(tuple(Event)))
    return Step(
        event,
        target=draw(st.integers(min_value=0, max_value=2)),
        advance=draw(st.sampled_from((0, NS_PER_S, DAY, 3 * DAY))),
        quota_delay=draw(st.sampled_from((None, 30 * NS_PER_S, 3 * DAY)))
        if event is Event.QUOTA
        else None,
        reason=draw(st.sampled_from(tuple(SwitchReason)))
        if event is Event.USER_SWITCH
        else SwitchReason.OTHER,
    )


@dataclass
class Authorization:
    """Expected effect of one successful original HUMAN command, not a journal row."""

    target: int
    record_hash: str
    recorded: int
    effective: int | None
    reason: SwitchReason


class HumanCommands:
    """Small causal oracle driven by commands and declared C13 rules only."""

    def __init__(self, first_hash: str, now: int) -> None:
        self.history = [Authorization(0, first_hash, now, now, SwitchReason.OTHER)]
        self.current = self.history[0]
        self.pending: Authorization | None = None
        self.states: dict[int, tuple[ProviderBookState, int | None]] = {}

    def reset(self, now: int) -> None:
        if self.pending is not None:
            at = self.pending.effective
            if at is not None and now >= at:
                self.current, self.pending = self.pending, None

    def parked(self, now: int) -> tuple[bool, int | None]:
        state, until = self.states.get(self.current.target, (ProviderBookState.NEW, None))
        return state is ProviderBookState.QUOTA and (until is None or now < until), until

    def refusal(self, step: Step, now: int) -> str | None:
        if self.pending is None and self.current.target == step.target:
            return "ACCOUNT_REFUSED"
        if step.reason is not SwitchReason.BLOCKED and now - self.history[-1].recorded < DAY:
            return "SWITCH_TOO_SOON"
        if (
            self.states.get(step.target, (ProviderBookState.NEW, None))[0]
            is not ProviderBookState.OK
        ):
            return "ACCOUNT_REFUSED"
        return None

    def authorize(self, step: Step, now: int, record_hash: str) -> None:
        parked, until = self.parked(now)
        effective = until if parked and step.reason is not SwitchReason.BLOCKED else now
        command = Authorization(step.target, record_hash, now, effective, step.reason)
        self.history.append(command)
        self.pending = None
        if effective == now:
            self.current = command
        else:
            self.pending = command

    def transition(self, step: Step, state: ProviderBookState, now: int) -> None:
        previous = self.states.get(step.target)
        if previous is not None and previous[0] is state:
            return  # The actual state owner journals transitions, not repeated results.
        until = now + step.quota_delay if step.quota_delay is not None else None
        self.states[step.target] = state, until
        if self.pending is not None and self.pending.effective is None and not self.parked(now)[0]:
            self.pending.effective = now
            self.reset(now)


REASONS = {
    Event.QUOTA: BrainReason.QUOTA_EXHAUSTED,
    Event.SIGN_IN_EXPIRED: BrainReason.NOT_SIGNED_IN,
    Event.ACCOUNT_BLOCKED: BrainReason.ACCOUNT_BLOCKED,
}
STATES = {
    Event.QUOTA: ProviderBookState.QUOTA,
    Event.SIGN_IN_EXPIRED: ProviderBookState.SIGN_IN_NEEDED,
    Event.ACCOUNT_BLOCKED: ProviderBookState.DISABLED,
    Event.OK: ProviderBookState.OK,
}


def automatic(runtime: BrainRuntime, account: str, step: Step, now: int) -> None:
    if step.event is Event.OK:
        # Original state owner with explicit historical DATA, not a canary completion.
        runtime.set_account_state(P, account, ProviderBookState.OK)
    else:
        until = now + step.quota_delay if step.quota_delay is not None else None
        result = records.call_result(
            account_id=account,
            outcome=CallOutcome.ABSTAIN,
            reason=REASONS[step.event],
            detail_code="account_property_DATA",
            output_json=None,
            output_sha256=None,
            started_utc_ns=now,
            received_utc_ns=now,
            latency_ms=0,
            exit_code=1,
            quota_until_utc_ns=until,
        )
        runtime._state(result)  # The original receive-path result/state owner.


def activation_matches(
    actual: Activation | None, expected: Authorization | None, accounts: tuple[str, ...]
) -> None:
    if expected is None:
        assert actual is None
    else:
        assert actual is not None
        assert actual.account_id == accounts[expected.target]
        assert actual.record_hash == expected.record_hash
        assert actual.recorded_utc_ns == expected.recorded
        assert actual.effective_utc_ns == expected.effective
        assert actual.reason is expected.reason


def assert_causal_history(
    journal: BrainJournal, expected: HumanCommands, accounts: tuple[str, ...], now: int
) -> None:
    book = AccountBook.of(journal)
    activation_matches(book.current(P, now), expected.current, accounts)
    activation_matches(book.waiting(P, now), expected.pending, accounts)
    history = book.activations(P)
    assert len(history) == len(expected.history)
    for generation, (actual, command) in enumerate(zip(history, expected.history, strict=True), 1):
        activation_matches(actual, command, accounts)
        assert actual.generation == generation
    writers = [
        entry
        for entry in journal.replay()
        if isinstance(entry.record, (BrainAdminRecord, BrainAdminRecordV2))
        and entry.record.verb is AdminVerb.ACCOUNT_ACTIVATE
    ]
    assert [entry.record_hash for entry in writers] == [a.record_hash for a in expected.history]
    for entry, command in zip(writers, expected.history, strict=True):
        record = entry.record
        assert isinstance(record, (BrainAdminRecord, BrainAdminRecordV2))
        assert record.actor == "HUMAN"
        assert record.account_id == accounts[command.target]
        assert record.switch_reason is command.reason


@given(sequence=st.lists(steps(), min_size=1, max_size=8))
@example(
    sequence=[
        Step(Event.OK, 1),
        Step(Event.QUOTA),
        Step(Event.SIGN_IN_EXPIRED),
        Step(Event.ACCOUNT_BLOCKED),
        Step(Event.OK),
        Step(Event.QUOTA, quota_delay=30 * NS_PER_S),
    ]
)
@example(
    sequence=[
        Step(Event.OK, 1),
        Step(Event.OK, 2),
        Step(Event.QUOTA),
        Step(Event.USER_SWITCH, 1, DAY),
        Step(Event.USER_SWITCH, 2, DAY),
        Step(Event.SIGN_IN_EXPIRED, 0, NS_PER_S),
        Step(Event.ACCOUNT_BLOCKED, 2),
        Step(Event.OK, 2),
    ]
)
@example(
    sequence=[
        Step(Event.OK, 1),
        Step(Event.QUOTA, quota_delay=3 * DAY),
        Step(Event.USER_SWITCH, 1, DAY),
        Step(Event.OK, 0, NS_PER_S),
        Step(Event.ACCOUNT_BLOCKED, 0, NS_PER_S),
        Step(Event.OK, 0, 2 * DAY),
    ]
)
@example(
    sequence=[
        Step(Event.OK, 1),
        Step(Event.QUOTA),
        Step(Event.USER_SWITCH, 1, reason=SwitchReason.BLOCKED),
    ]
)
def test_only_human_commands_authorize_immediate_or_deferred_account_changes(
    tmp_path_factory: pytest.TempPathFactory,
    account_registry: Registry,
    account_seed: Path,
    sequence: list[Step],
) -> None:
    # Session-scoped factory: each example owns fresh real files; no fixture-health override.
    with account_owners(
        tmp_path_factory.mktemp("account-properties"), account_registry, journal_seed=account_seed
    ) as (
        _base,
        clock,
        journal,
        runtime,
        _files,
        controller,
    ):
        book = AccountBook.of(journal)
        order = {entry.record_hash: index for index, entry in enumerate(journal.replay())}
        accounts = tuple(
            row.account_id
            for row in sorted(book.accounts(P), key=lambda row: order[row.added_hash])
        )
        first = book.activations(P)[0]
        expected = HumanCommands(first.record_hash, clock.now_utc_ns())
        assert_causal_history(journal, expected, accounts, clock.now_utc_ns())
        for step in sequence:
            clock.advance_ns(step.advance)
            now = clock.now_utc_ns()
            expected.reset(now)
            if step.event is Event.USER_SWITCH:
                refusal = expected.refusal(step, now)
                reply = activate(controller, accounts[step.target], step.reason)
                if refusal is not None:
                    assert isinstance(reply, aw.AdminRefusedV2)
                    assert reply.code == refusal
                else:
                    accepted = applied(reply)
                    assert accepted.action is AdminVerb.ACCOUNT_ACTIVATE
                    assert accepted.account_id == accounts[step.target]
                    expected.authorize(step, now, accepted.journal_hash)
                    command = expected.history[-1]
                    assert accepted.effective_utc_ns == command.effective
                    assert accepted.state == ("APPLIED" if command.effective == now else "DEFERRED")
            else:
                automatic(runtime, accounts[step.target], step, now)
                expected.transition(step, STATES[step.event], now)
            assert_causal_history(journal, expected, accounts, now)


class ResultDataPort:
    """Native typed DATA only; no CLI, status, account readiness or attestd claim."""

    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.event = Event.OK
        self.calls: list[BrainCallRequest] = []

    async def execute(self, request: BrainCallRequest) -> BrainCallResult:
        self.calls.append(request)
        now = self.clock.now_utc_ns()
        fields: dict[str, object] = {
            "request_id": request.request_id,
            "account_id": request.account_id,
            "model": request.model_id,
            "started_utc_ns": now,
            "received_utc_ns": now,
            "latency_ms": 0,
        }
        reason = REASONS.get(self.event)
        return ok_result(**fields) if reason is None else abstain_result(reason, **fields)


@given(
    sequence=st.lists(
        st.tuples(st.sampled_from(tuple(Event)), st.booleans()), min_size=1, max_size=10
    )
)
@example(
    sequence=[
        (Event.QUOTA, False),
        (Event.SIGN_IN_EXPIRED, False),
        (Event.ACCOUNT_BLOCKED, False),
        (Event.OK, False),
        (Event.USER_SWITCH, True),
        (Event.OK, False),
    ]
)
def test_runner_never_selects_another_account_from_results_or_requested_accounts(
    sequence: list[tuple[Event, bool]],
) -> None:
    async def run() -> None:
        clock = ManualClock(STARTED_NS)
        port = ResultDataPort(clock)
        scope = RunnerScope(PINNED, ACCOUNT, HOME)
        runner = BrainRunner(scope, clock, port)
        for event, foreign_account in sequence:
            port.event = event
            before = len(port.calls)
            request = call_request(
                account_id=OTHER_ACCOUNT if foreign_account else ACCOUNT,
                deadline_utc_ns=clock.now_utc_ns() + 30 * NS_PER_S,
            )
            result = await runner.run(request, run_dir=RUN)
            if foreign_account:
                assert isinstance(result, AdmissionRefusal)
                assert (result.reason, result.detail_code) == (
                    BrainReason.DISABLED,
                    "account_scope",
                )
                assert len(port.calls) == before
            else:
                assert isinstance(result, BrainCallResult)
                assert result.reason is REASONS.get(event)
                assert len(port.calls) == before + 1
                assert port.calls[-1].account_id == ACCOUNT
            assert runner.scope == scope
            assert runner.scope.account_id == ACCOUNT
        assert all(request.account_id == ACCOUNT for request in port.calls)

    asyncio.run(run())
