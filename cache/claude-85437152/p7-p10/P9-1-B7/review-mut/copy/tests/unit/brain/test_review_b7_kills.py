"""Adversarial review kill tests for B7 (review scratch copy only; never committed).

Each test pins one behaviour a surviving mutant broke. Synthetic accounts, plans,
URLs and codes only; a direct PROVIDER_STATE append stands in for the absent canary
producer exactly as tests/unit/brain/test_admin_accounts.py does.
"""

import asyncio
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_admin import action, enable_through_admin, owners, request, rows
from tests.unit.brain.test_admin_accounts import (
    activate,
    add,
    applied,
    book,
    code_request,
    event,
    model_base,
    moved,
    refused,
    state_of,
)
from tests.unit.brain.test_budget import DAY, P
from tests.unit.brain.test_runtime import Channel, answer, connect, hello, probe
from trader.agent.brain import accounts
from trader.agent.brain import journal as journal_module
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError, Session
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import TermsStatus, VendorPlan
from trader_domain.brain_records import (
    GENESIS_HASH,
    AdminVerb,
    DisabledReason,
    ProviderBookState,
    ProviderStateRecord,
    SecurityEventKind,
    SecurityEventRecord,
    SwitchReason,
)
from trader_domain.brain_wire import BrainReason, LinkVerb, SignInState
from trader_domain.clock import NS_PER_S, ManualClock

FOREIGN = "https://evil.example/login"
S = NS_PER_S


def state(
    journal: BrainJournal,
    clock: ManualClock,
    account: str | None,
    value: ProviderBookState,
    *,
    until: int | None = None,
    disabled: DisabledReason | None = None,
) -> None:
    """One native transition for ``account`` (None: provider-wide), previous chained."""
    previous = None
    for entry in journal.replay():
        record = entry.record
        if (
            isinstance(record, ProviderStateRecord)
            and record.provider_id is P
            and record.account_id == account
        ):
            previous = record.state
    journal.append(
        ProviderStateRecord(
            at_utc_ns=clock.now_utc_ns(),
            provider_id=P,
            account_id=account,
            previous=previous,
            state=value,
            until_utc_ns=until,
            disabled_reason=disabled,
            cause=BrainReason.QUOTA_EXHAUSTED if value is ProviderBookState.QUOTA else None,
            consecutive_faults=0,
        )
    )


def _fail_writes(monkeypatch: pytest.MonkeyPatch) -> None:
    def failed(_fd: int, _data: bytes) -> int:
        raise OSError("synthetic durable write failure")

    monkeypatch.setattr(journal_module, "_write", failed)


# --- C13 projection ---------------------------------------------------------------------------


def test_k01_provider_wide_quota_defers_a_switch_to_the_latest_reset(tmp_path: Path) -> None:
    with owners(tmp_path) as (_b, clock, journal, _rt, _f, controller):
        first, second = add(controller), add(controller)
        applied(activate(controller, first))
        clock.advance_ns(DAY)
        state(journal, clock, second, ProviderBookState.OK)
        now = clock.now_utc_ns()
        state(journal, clock, first, ProviderBookState.QUOTA, until=now + 100 * S)
        state(journal, clock, None, ProviderBookState.QUOTA, until=now + 500 * S)
        reply = applied(activate(controller, second, SwitchReason.PLAN_CHANGE))
        assert (reply.state, reply.effective_utc_ns) == ("DEFERRED", now + 500 * S)
        clock.advance_ns(200 * S)
        current = book(journal).current(P, clock.now_utc_ns())
        assert current is not None
        assert current.account_id == first


def test_k02_a_published_reset_holds_even_if_the_old_account_leaves_quota_early(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (_b, clock, journal, _rt, _f, controller):
        first, second = add(controller), add(controller)
        applied(activate(controller, first))
        clock.advance_ns(DAY)
        state(journal, clock, second, ProviderBookState.OK)
        until = clock.now_utc_ns() + 100 * S
        state(journal, clock, first, ProviderBookState.QUOTA, until=until)
        deferred = applied(activate(controller, second))
        assert (deferred.state, deferred.effective_utc_ns) == ("DEFERRED", until)
        clock.advance_ns(10 * S)
        state(journal, clock, first, ProviderBookState.OK)
        clock.advance_ns(10 * S)
        now = clock.now_utc_ns()
        current, waiting = book(journal).current(P, now), book(journal).waiting(P, now)
        assert current is not None
        assert waiting is not None
        assert (current.account_id, waiting.account_id) == (first, second)
        clock.advance_ns(80 * S)
        current = book(journal).current(P, clock.now_utc_ns())
        assert current is not None
        assert current.account_id == second


def test_k03_an_effective_switch_stays_current_while_a_later_one_waits(tmp_path: Path) -> None:
    with owners(tmp_path) as (_b, clock, journal, runtime, _f, controller):
        a, b, c = add(controller), add(controller), add(controller)
        applied(activate(controller, a))
        clock.advance_ns(DAY)
        state(journal, clock, b, ProviderBookState.OK)
        state(journal, clock, c, ProviderBookState.OK)
        state(journal, clock, a, ProviderBookState.QUOTA, until=clock.now_utc_ns() + 100 * S)
        assert applied(activate(controller, b)).state == "DEFERRED"
        clock.advance_ns(DAY)
        current = book(journal).current(P, clock.now_utc_ns())
        assert current is not None
        assert current.account_id == b
        state(journal, clock, b, ProviderBookState.QUOTA)
        later = applied(activate(controller, c))
        assert (later.state, later.effective_utc_ns) == ("DEFERRED", None)
        now = clock.now_utc_ns()
        current, waiting = book(journal).current(P, now), book(journal).waiting(P, now)
        assert current is not None
        assert waiting is not None
        assert (current.account_id, waiting.account_id) == (b, c)
        assert runtime._activation(P, b)[1] == 2


def test_k04_a_remove_record_carries_distinct_before_and_after_account_hashes(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (_b, _c, journal, _rt, _f, controller):
        first, spare = add(controller), add(controller)
        applied(activate(controller, first))
        before = book(journal).digest()
        reply = applied(controller.handle(action(AdminVerb.ACCOUNT_REMOVE, account=spare)))
        record = rows(journal)[-1]
        assert record.verb is AdminVerb.ACCOUNT_REMOVE
        assert record.before_sha256 == before
        assert record.after_sha256 != record.before_sha256
        assert record.after_sha256 == reply.accounts_sha256 == book(journal).digest()


# --- BrainAdmin prechecks -------------------------------------------------------------------


def test_k05_the_active_account_cannot_be_removed(tmp_path: Path) -> None:
    with owners(tmp_path) as (_b, _c, journal, _rt, _f, controller):
        first = add(controller)
        applied(activate(controller, first))
        count = len(journal.replay())
        refused(
            controller.handle(action(AdminVerb.ACCOUNT_REMOVE, account=first)), "ACCOUNT_REFUSED"
        )
        assert len(journal.replay()) == count


def test_k06_a_switch_within_24h_of_a_waiting_switch_is_too_soon(tmp_path: Path) -> None:
    with owners(tmp_path) as (_b, clock, journal, _rt, _f, controller):
        a, b, c = add(controller), add(controller), add(controller)
        applied(activate(controller, a))
        clock.advance_ns(DAY)
        state(journal, clock, b, ProviderBookState.OK)
        state(journal, clock, c, ProviderBookState.OK)
        state(journal, clock, a, ProviderBookState.QUOTA)
        assert applied(activate(controller, b)).state == "DEFERRED"
        clock.advance_ns(3600 * S)
        count = len(journal.replay())
        refused(activate(controller, c), "SWITCH_TOO_SOON")
        assert len(journal.replay()) == count


def test_k07_a_first_activation_of_a_disabled_account_is_refused(tmp_path: Path) -> None:
    with owners(tmp_path) as (_b, clock, journal, _rt, _f, controller):
        first = add(controller)
        state(journal, clock, first, ProviderBookState.DISABLED, disabled=DisabledReason.BLOCKED)
        count = len(journal.replay())
        refused(activate(controller, first), "ACCOUNT_REFUSED")
        assert len(journal.replay()) == count


def test_k08_a_switch_target_in_quota_is_refused(tmp_path: Path) -> None:
    with owners(tmp_path) as (_b, clock, journal, _rt, _f, controller):
        first, second = add(controller), add(controller)
        applied(activate(controller, first))
        clock.advance_ns(DAY)
        state(journal, clock, second, ProviderBookState.OK)
        state(journal, clock, second, ProviderBookState.QUOTA, until=clock.now_utc_ns() + 100 * S)
        count = len(journal.replay())
        refused(activate(controller, second, SwitchReason.BLOCKED), "ACCOUNT_REFUSED")
        assert len(journal.replay()) == count


def test_k17_signout_without_a_runner_is_refused_before_the_journal(tmp_path: Path) -> None:
    with owners(tmp_path) as (_b, _c, journal, runtime, _f, controller):
        account = add(controller)
        count = len(journal.replay())
        refused(
            controller.handle(action(AdminVerb.ACCOUNT_SIGNOUT, account=account)),
            "RUNNER_UNAVAILABLE",
        )
        assert len(journal.replay()) == count
        assert state_of(runtime, account) is ProviderBookState.NEW


def test_k19_enable_shows_the_terms_of_the_account_in_effect_not_a_waiting_one(
    tmp_path: Path,
) -> None:
    with owners(tmp_path, model_base()) as (_b, clock, journal, _rt, files, controller):
        first = add(controller, VendorPlan.CLAUDE_TEAM)
        second = add(controller, VendorPlan.CLAUDE_PRO)
        applied(activate(controller, first))
        clock.advance_ns(DAY)
        state(journal, clock, second, ProviderBookState.OK)
        state(journal, clock, first, ProviderBookState.QUOTA)
        assert applied(activate(controller, second)).state == "DEFERRED"
        reply = controller.handle(
            request(files, verb=AdminVerb.PROVIDER_ENABLE, provider=P, changes=())
        )
        assert type(reply) is aw.AdminStateV2, reply
        record = rows(journal)[-1]
        assert (record.verb, record.account_id, record.terms_status) == (
            AdminVerb.PROVIDER_ENABLE,
            first,
            TermsStatus.ALLOWED,
        )


def test_k20_an_action_missing_one_field_of_its_verb_is_refused_by_the_wire() -> None:
    account = accounts.account_id_of(P, GENESIS_HASH)
    with pytest.raises(ValidationError):
        action(AdminVerb.ACCOUNT_ACTIVATE, account=account)
    with pytest.raises(ValidationError):
        action(AdminVerb.ACCOUNT_ACTIVATE, reason=SwitchReason.BLOCKED)


def test_k21_a_removed_account_cannot_be_activated_even_when_blocked(tmp_path: Path) -> None:
    with owners(tmp_path) as (_b, clock, journal, _rt, _f, controller):
        first, second = add(controller), add(controller)
        applied(activate(controller, first))
        state(journal, clock, second, ProviderBookState.OK)
        applied(controller.handle(action(AdminVerb.ACCOUNT_REMOVE, account=second)))
        count = len(journal.replay())
        refused(activate(controller, second, SwitchReason.BLOCKED), "ACCOUNT_REFUSED")
        assert len(journal.replay()) == count


def test_k22_a_removed_account_cannot_start_a_sign_in(tmp_path: Path) -> None:
    with owners(tmp_path) as (_b, _c, journal, runtime, _f, controller):
        first, spare = add(controller), add(controller)
        applied(activate(controller, first))
        applied(controller.handle(action(AdminVerb.ACCOUNT_REMOVE, account=spare)))
        runtime.attach(1131, hello(), Channel(journal))
        count = len(journal.replay())
        refused(controller.handle(action(AdminVerb.SIGNIN_START, account=spare)), "ACCOUNT_REFUSED")
        assert len(journal.replay()) == count


# --- journal before effect: the two relayed verbs the parametrised test leaves out ---------


def test_k09_a_failed_durable_code_record_relays_no_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        with owners(tmp_path) as (_b, _c, journal, runtime, _f, controller):
            account = add(controller)
            channel = Channel(journal)
            session = runtime.attach(1131, hello(), channel)
            await runtime.start()
            try:
                start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
                sid = start.session_id
                assert sid is not None
                async with asyncio.timeout(2):
                    assert (await channel.sent.get()).verb is LinkVerb.SIGNIN_START
                runtime.signin_event(session, event(sid, account))
                _fail_writes(monkeypatch)
                refused(controller.handle(code_request(sid)), "PENDING_OR_BROKEN")
                await asyncio.sleep(0.2)
                assert channel.sent.empty()
                assert not runtime._outbox
                view = runtime.signin_view(sid)
                assert view is not None
                assert (view.state, view.needs_paste) == (SignInState.WAITING_USER, True)
            finally:
                await runtime.close()

    asyncio.run(run())


def test_k10_a_failed_durable_cancel_record_leaves_the_sign_in_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        with owners(tmp_path) as (_b, _c, journal, runtime, _f, controller):
            account = add(controller)
            channel = Channel(journal)
            runtime.attach(1131, hello(), channel)
            await runtime.start()
            try:
                start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
                sid = start.session_id
                assert sid is not None
                async with asyncio.timeout(2):
                    assert (await channel.sent.get()).verb is LinkVerb.SIGNIN_START
                _fail_writes(monkeypatch)
                refused(
                    controller.handle(action(AdminVerb.SIGNIN_CANCEL, session=sid)),
                    "PENDING_OR_BROKEN",
                )
                await asyncio.sleep(0.2)
                assert channel.sent.empty()
                view = runtime.signin_view(sid)
                assert view is not None
                assert view.state is SignInState.STARTING
            finally:
                await runtime.close()

    asyncio.run(run())


# --- canaries follow the account context -----------------------------------------------------


async def _probed(
    clock: ManualClock, runtime: BrainRuntime, channel: Channel, session: Session, account: str
) -> None:
    job = probe(clock, account=account)
    done = runtime.submit(job)
    async with asyncio.timeout(2):
        await channel.sent.get()
    assert runtime.receive(session, answer(clock, job)) is not None
    await done


def test_k11_signout_drops_the_signed_out_accounts_canary(tmp_path: Path) -> None:
    async def run() -> None:
        with owners(tmp_path, model_base()) as (_b, clock, journal, runtime, files, controller):
            account = enable_through_admin(controller, files)
            channel = Channel(journal)
            session = connect(runtime, channel, account)
            await runtime.start()
            try:
                await _probed(clock, runtime, channel, session, account)
                assert (P, account, old.MODEL) in runtime._canaries
                applied(controller.handle(action(AdminVerb.ACCOUNT_SIGNOUT, account=account)))
                assert (P, account, old.MODEL) not in runtime._canaries
                assert state_of(runtime, account) is ProviderBookState.SIGN_IN_NEEDED
            finally:
                await runtime.close()

    asyncio.run(run())


def test_k12_a_recorded_switch_drops_every_canary_of_the_provider(tmp_path: Path) -> None:
    async def run() -> None:
        with owners(tmp_path, model_base()) as (_b, clock, journal, runtime, files, controller):
            account = enable_through_admin(controller, files)
            channel = Channel(journal)
            session = connect(runtime, channel, account)
            await runtime.start()
            try:
                await _probed(clock, runtime, channel, session, account)
                assert (P, account, old.MODEL) in runtime._canaries
                spare = add(controller)
                moved(journal, clock, spare, ProviderBookState.OK)
                applied(activate(controller, spare, SwitchReason.BLOCKED))
                assert not {row for row in runtime._canaries if row[0] is P}
            finally:
                await runtime.close()

    asyncio.run(run())


# --- sign-in relay ---------------------------------------------------------------------------


def test_k13_a_reconnected_runner_can_start_a_new_sign_in(tmp_path: Path) -> None:
    with owners(tmp_path) as (_b, _c, journal, runtime, _f, controller):
        account = add(controller)
        session = runtime.attach(1131, hello(), Channel(journal))
        first = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
        assert first.session_id is not None
        runtime.detach(session)
        assert runtime.signin_view(first.session_id) is None
        runtime.attach(1131, hello(), Channel(journal))
        again = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
        assert again.session_id not in {None, first.session_id}


def test_k14_an_undeliverable_sign_in_start_fails_the_session(tmp_path: Path) -> None:
    async def run() -> None:
        with owners(tmp_path) as (_b, _c, journal, runtime, _f, controller):
            account = add(controller)
            runtime.attach(1131, hello(), Channel(journal, fail=True))
            await runtime.start()
            try:
                start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
                sid = start.session_id
                assert sid is not None
                for _ in range(200):
                    view = runtime.signin_view(sid)
                    if view is not None and view.state is SignInState.FAILED:
                        break
                    await asyncio.sleep(0.01)
                view = runtime.signin_view(sid)
                assert view is not None
                assert view.state is SignInState.FAILED
                assert state_of(runtime, account) is ProviderBookState.SIGN_IN_NEEDED
            finally:
                await runtime.close()

    asyncio.run(run())


@pytest.mark.parametrize("phase", [SignInState.STARTING, SignInState.VERIFYING])
def test_k15_a_foreign_url_is_refused_in_every_open_sign_in_state(
    tmp_path: Path, phase: SignInState
) -> None:
    with owners(tmp_path) as (_b, _c, journal, runtime, _f, controller):
        account = add(controller)
        session = runtime.attach(1131, hello(), Channel(journal))
        start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
        sid = start.session_id
        assert sid is not None
        runtime.signin_event(
            session, event(sid, account, state=phase, url=FOREIGN, needs_paste=False)
        )
        events = [e.record.event for e in journal.replay() if type(e.record) is SecurityEventRecord]
        assert events == [SecurityEventKind.SIGNIN_URL_REFUSED]
        view = runtime.signin_view(sid)
        assert view is not None
        assert (view.state, view.url) == (SignInState.FAILED, None)


def test_k16_a_sign_in_event_naming_another_account_is_refused(tmp_path: Path) -> None:
    with owners(tmp_path) as (_b, _c, journal, runtime, _f, controller):
        account, other = add(controller), add(controller)
        session = runtime.attach(1131, hello(), Channel(journal))
        start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
        sid = start.session_id
        assert sid is not None
        with pytest.raises(RuntimeRefusedError, match="SIGNIN_EVENT_REFUSED"):
            runtime.signin_event(session, event(sid, other))
        view = runtime.signin_view(sid)
        assert view is not None
        assert (view.state, view.url) == (SignInState.STARTING, None)


def test_k18_a_code_is_accepted_only_at_the_waiting_paste_prompt(tmp_path: Path) -> None:
    with owners(tmp_path) as (_b, _c, journal, runtime, _f, controller):
        account = add(controller)
        session = runtime.attach(1131, hello(), Channel(journal))
        start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
        sid = start.session_id
        assert sid is not None
        runtime.signin_event(
            session, event(sid, account, state=SignInState.VERIFYING, url=None, needs_paste=True)
        )
        count = len(journal.replay())
        refused(controller.handle(code_request(sid)), "SIGNIN_REFUSED")
        assert len(journal.replay()) == count
