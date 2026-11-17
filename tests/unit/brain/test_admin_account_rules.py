"""B7 C13 switch rules, admin prechecks, canaries and sign-in relay edges (review round).

Each test pins one rule a review mutant broke while the earlier B7 tests stayed green.
Synthetic accounts, plans, URLs and codes only; ``state`` appends one native PROVIDER_STATE
transition (an account's, or the provider-wide row) as test evidence, never a provider call.
"""

import asyncio
from pathlib import Path

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_admin import (
    account_operation_files as account_operation_files,  # noqa: PLC0414 -- Explicit actual operation-owner DATA fixture.
)
from tests.unit.brain.test_admin import (
    action,
    owners,
    published_operation,
    request,
    rows,
)
from tests.unit.brain.test_admin_accounts import (
    activate,
    add,
    append_removed_account_metadata_data,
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
from tests.unit.brain.test_runtime import Channel, answer, hello, probe
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit actual STATUS fixture prerequisite.
)
from trader.agent.brain import accounts
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError, Session
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import TermsStatus, VendorPlan
from trader_domain.brain_records import (
    AdminVerb,
    BrainAdminRecordV2,
    DisabledReason,
    ProviderBookState,
    ProviderStateRecord,
    SecurityEventKind,
    SecurityEventRecord,
    SwitchReason,
)
from trader_domain.brain_wire import BrainReason, SignInState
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
    """One native transition of ``account`` (None: the provider-wide row), previous chained."""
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


def ids(journal: BrainJournal, now: int) -> tuple[str | None, str | None]:
    current, waiting = book(journal).current(P, now), book(journal).waiting(P, now)
    return (
        None if current is None else current.account_id,
        None if waiting is None else waiting.account_id,
    )


# --- the C13 projection -----------------------------------------------------------------------


def test_provider_wide_quota_defers_a_switch_to_the_latest_published_reset(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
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
        assert ids(journal, clock.now_utc_ns()) == (first, second)
        clock.advance_ns(300 * S)
        assert ids(journal, clock.now_utc_ns()) == (second, None)


def test_a_published_reset_holds_even_when_the_old_account_leaves_quota_early(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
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
        assert ids(journal, clock.now_utc_ns()) == (first, second)
        clock.advance_ns(80 * S)
        assert ids(journal, clock.now_utc_ns()) == (second, None)


def test_a_switch_in_effect_stays_current_while_a_later_one_waits(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, controller):
        a, b, c = add(controller), add(controller), add(controller)
        applied(activate(controller, a))
        clock.advance_ns(DAY)
        state(journal, clock, b, ProviderBookState.OK)
        state(journal, clock, c, ProviderBookState.OK)
        state(journal, clock, a, ProviderBookState.QUOTA, until=clock.now_utc_ns() + 100 * S)
        assert applied(activate(controller, b)).state == "DEFERRED"
        clock.advance_ns(DAY)
        assert ids(journal, clock.now_utc_ns()) == (b, None)
        state(journal, clock, b, ProviderBookState.QUOTA)
        later = applied(activate(controller, c))
        assert (later.state, later.effective_utc_ns) == ("DEFERRED", None)
        assert ids(journal, clock.now_utc_ns()) == (b, c)
        assert runtime._activation(P, b)[1] == 2


def test_a_remove_record_carries_distinct_before_and_after_account_hashes(
    tmp_path: Path,
    account_operation_files: Path,
) -> None:
    with owners(tmp_path, account_operations=account_operation_files) as (
        _base,
        _clock,
        journal,
        runtime,
        _files,
        controller,
    ):
        first, spare = add(controller), add(controller)
        applied(activate(controller, first))
        runtime.attach(1131, hello(), Channel(journal))
        before = book(journal).digest()
        reply = applied(controller.handle(action(AdminVerb.ACCOUNT_REMOVE, account=spare)))
        published_operation(controller, reply)
        record = rows(journal)[-1]
        assert record.verb is AdminVerb.ACCOUNT_REMOVE
        assert record.before_sha256 == before
        assert record.after_sha256 != record.before_sha256
        assert record.after_sha256 == reply.accounts_sha256 == book(journal).digest()


def test_the_accounts_digest_covers_the_plan_of_each_account(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, _controller):
        empty = book(journal)
        account = accounts.account_id_of(P, journal.tip)

        def added(plan: VendorPlan) -> str:
            record = BrainAdminRecordV2(
                at_utc_ns=clock.now_utc_ns(),
                verb=AdminVerb.ACCOUNT_ADD,
                actor="HUMAN",
                device_id="synthetic-portal-device",
                provider_id=P,
                account_id=account,
                before_sha256=empty.digest(),
                after_sha256="b" * 64,
                terms_status=TermsStatus.ALLOWED,
                switch_reason=None,
                code_chars=None,
                plan=plan,
            )
            return empty.with_record(record).digest()

        # Same account, same chip: only the plan differs.
        assert added(VendorPlan.CLAUDE_TEAM) != added(VendorPlan.CLAUDE_ENTERPRISE)


# --- BrainAdmin prechecks: refused before any record ------------------------------------------


def test_the_account_in_effect_cannot_be_removed(
    tmp_path: Path, account_operation_files: Path
) -> None:
    with owners(tmp_path, account_operations=account_operation_files) as (
        _base,
        _clock,
        journal,
        runtime,
        _files,
        controller,
    ):
        first = add(controller)
        applied(activate(controller, first))
        runtime.attach(1131, hello(), Channel(journal))
        count = len(journal.replay())
        remove = action(AdminVerb.ACCOUNT_REMOVE, account=first)
        refused(controller.handle(remove), "ACCOUNT_REFUSED")
        assert len(journal.replay()) == count


def test_a_switch_within_24h_of_a_waiting_switch_is_too_soon(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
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


def test_a_first_activation_of_a_disabled_account_is_refused(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
        first = add(controller)
        state(journal, clock, first, ProviderBookState.DISABLED, disabled=DisabledReason.BLOCKED)
        count = len(journal.replay())
        refused(activate(controller, first), "ACCOUNT_REFUSED")
        assert len(journal.replay()) == count


def test_a_switch_target_in_quota_is_refused(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
        first, second = add(controller), add(controller)
        applied(activate(controller, first))
        clock.advance_ns(DAY)
        state(journal, clock, second, ProviderBookState.OK)
        state(journal, clock, second, ProviderBookState.QUOTA, until=clock.now_utc_ns() + 100 * S)
        count = len(journal.replay())
        refused(activate(controller, second, SwitchReason.BLOCKED), "ACCOUNT_REFUSED")
        assert len(journal.replay()) == count


def test_signout_without_a_runner_is_refused_before_the_journal(
    tmp_path: Path, account_operation_files: Path
) -> None:
    with owners(tmp_path, account_operations=account_operation_files) as (
        _base,
        _clock,
        journal,
        runtime,
        _files,
        controller,
    ):
        account = add(controller)
        count = len(journal.replay())
        signout = action(AdminVerb.ACCOUNT_SIGNOUT, account=account)
        refused(controller.handle(signout), "RUNNER_UNAVAILABLE")
        assert len(journal.replay()) == count
        assert state_of(runtime, account) is ProviderBookState.NEW


def test_enable_shows_the_terms_of_the_account_in_effect_not_a_waiting_one(
    tmp_path: Path,
) -> None:
    with owners(tmp_path, model_base()) as (_base, clock, journal, _runtime, files, controller):
        first = add(controller, VendorPlan.CLAUDE_TEAM)
        second = add(controller, VendorPlan.CLAUDE_PRO)
        applied(activate(controller, first))
        clock.advance_ns(DAY)
        state(journal, clock, second, ProviderBookState.OK)
        state(journal, clock, first, ProviderBookState.QUOTA)
        assert applied(activate(controller, second)).state == "DEFERRED"
        enable = request(files, verb=AdminVerb.PROVIDER_ENABLE, provider=P, changes=())
        reply = controller.handle(enable)
        assert type(reply) is aw.AdminStateV2, reply
        record = rows(journal)[-1]
        assert (record.verb, record.account_id, record.terms_status) == (
            AdminVerb.PROVIDER_ENABLE,
            first,
            TermsStatus.ALLOWED,
        )


def test_a_removed_account_cannot_be_activated_even_when_blocked(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
        first, second = add(controller), add(controller)
        applied(activate(controller, first))
        state(journal, clock, second, ProviderBookState.OK)
        append_removed_account_metadata_data(journal, clock, second)
        count = len(journal.replay())
        refused(activate(controller, second, SwitchReason.BLOCKED), "ACCOUNT_REFUSED")
        assert len(journal.replay()) == count


def test_a_removed_account_cannot_start_a_sign_in(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, controller):
        first, spare = add(controller), add(controller)
        applied(activate(controller, first))
        append_removed_account_metadata_data(journal, clock, spare)
        runtime.attach(1131, hello(), Channel(journal))
        count = len(journal.replay())
        start = action(AdminVerb.SIGNIN_START, account=spare)
        refused(controller.handle(start), "ACCOUNT_REFUSED")
        assert len(journal.replay()) == count


# --- canaries follow the account context --------------------------------------------------------


async def probed(
    clock: ManualClock, runtime: BrainRuntime, channel: Channel, session: Session, account: str
) -> None:
    job = probe(clock, account=account)
    done = runtime.submit(job)
    async with asyncio.timeout(2):
        await channel.sent.get()
    assert runtime.receive(session, answer(clock, job)) is not None
    await done


def test_signout_drops_the_signed_out_accounts_canary(
    tmp_path: Path, account_operation_files: Path
) -> None:
    """Intent revokes the canary; an authenticated physical terminal stays separate."""

    async def run() -> None:
        with owners(tmp_path, model_base(), account_operations=account_operation_files) as (
            _base,
            clock,
            journal,
            runtime,
            _files,
            controller,
        ):
            account = add(controller)
            contexts = controller._contexts
            assert contexts is not None
            status_owner = status_data.StatusOwnerData(
                runtime, account_operation_files, contexts, controller
            )
            channel = Channel(journal)
            completed = await status_owner.connect(channel, account=account)
            session = completed.session
            await runtime.start()
            try:
                await probed(clock, runtime, channel, session, account)
                assert (P, account, old.MODEL) in runtime._canaries
                reply = controller.handle(action(AdminVerb.ACCOUNT_SIGNOUT, account=account))
                published_operation(controller, reply)
                assert (P, account, old.MODEL) not in runtime._canaries
                # Publication alone cannot certify the official CLI signed out.
                assert state_of(runtime, account) is ProviderBookState.OK
            finally:
                await runtime.close()

    asyncio.run(run())


def test_a_recorded_switch_drops_every_canary_of_the_provider(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        with owners(tmp_path, model_base()) as (
            _base,
            clock,
            journal,
            runtime,
            files,
            initial_controller,
        ):
            account = add(initial_controller)
            status_owner, controller = status_data.bind_owner(
                runtime, _base, files, owned_status_files
            )
            channel = Channel(journal)
            completed = await status_owner.connect(channel, account=account)
            session = completed.session
            await runtime.start()
            try:
                await probed(clock, runtime, channel, session, account)
                assert (P, account, old.MODEL) in runtime._canaries
                spare = add(controller)
                moved(journal, clock, spare, ProviderBookState.OK)
                applied(activate(controller, spare, SwitchReason.BLOCKED))
                assert not {row for row in runtime._canaries if row[0] is P}
            finally:
                await runtime.close()

    asyncio.run(run())


# --- the sign-in relay ---------------------------------------------------------------------------


def test_a_reconnected_runner_can_start_a_new_sign_in(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, _files, controller):
        account = add(controller)
        session = runtime.attach(1131, hello(), Channel(journal))
        first = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
        assert first.session_id is not None
        runtime.detach(session)
        assert runtime.signin_view(first.session_id) is None
        runtime.attach(1131, hello(), Channel(journal))
        again = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
        assert again.session_id not in {None, first.session_id}


def test_an_undeliverable_sign_in_start_fails_the_session(tmp_path: Path) -> None:
    async def run() -> None:
        with owners(tmp_path) as (_base, _clock, journal, runtime, _files, controller):
            account = add(controller)
            runtime.attach(1131, hello(), Channel(journal, fail=True))
            await runtime.start()
            try:
                start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
                sid = start.session_id
                assert sid is not None
                for _ in range(200):  # bounded 10 ms polls of the Core-owned view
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
def test_a_foreign_url_is_refused_in_every_open_sign_in_state(
    tmp_path: Path, phase: SignInState
) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, _files, controller):
        account = add(controller)
        session = runtime.attach(1131, hello(), Channel(journal))
        start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
        sid = start.session_id
        assert sid is not None
        if phase is SignInState.VERIFYING:
            # VERIFYING has a closed status protocol: URL-bearing input never
            # reaches the URL filter. First establish its valid, URL-free state.
            runtime.signin_event(
                session,
                event(sid, account, state=phase, url=None, needs_paste=False),
            )
            before = tuple(entry.line() for entry in journal.replay())
            outbox = list(runtime._outbox)
            with pytest.raises(RuntimeRefusedError, match="STATUS_SESSION_REFUSED"):
                runtime.signin_event(
                    session, event(sid, account, state=phase, url=FOREIGN, needs_paste=False)
                )
            assert tuple(entry.line() for entry in journal.replay()) == before
            assert list(runtime._outbox) == outbox
            view = runtime.signin_view(sid)
            assert view is not None
            assert (view.state, view.url, view.needs_paste) == (phase, None, False)
            return
        runtime.signin_event(
            session, event(sid, account, state=phase, url=FOREIGN, needs_paste=False)
        )
        events = [e.record.event for e in journal.replay() if type(e.record) is SecurityEventRecord]
        assert events == [SecurityEventKind.SIGNIN_URL_REFUSED]
        view = runtime.signin_view(sid)
        assert view is not None
        assert (view.state, view.url) == (SignInState.FAILED, None)


def test_a_sign_in_event_naming_another_account_is_refused(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, _files, controller):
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


def test_a_code_is_accepted_only_at_the_waiting_paste_prompt(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, _files, controller):
        account = add(controller)
        session = runtime.attach(1131, hello(), Channel(journal))
        start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
        sid = start.session_id
        assert sid is not None
        verifying = event(sid, account, state=SignInState.VERIFYING, url=None, needs_paste=False)
        runtime.signin_event(session, verifying)
        count = len(journal.replay())
        refused(controller.handle(code_request(sid)), "SIGNIN_REFUSED")
        assert len(journal.replay()) == count
