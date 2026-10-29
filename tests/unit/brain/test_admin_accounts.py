"""B7 account, terms and sign-in admin verbs over the actual journal/file/runtime owners.

Synthetic accounts, plans, URLs and codes only. A direct PROVIDER_STATE append stands
in for the absent canary producer (it is test evidence, never a provider call), and
Channel is a synthetic runner seam; the kernel-peer link is tests/integration/brain.
"""

import ast
import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_admin import action, enable_through_admin, owners, request, rows
from tests.unit.brain.test_budget import DAY, P, debit
from tests.unit.brain.test_runtime import Channel, activation, answer, connect, hello, probe
from tests.unit.config.support import HUMAN, row, valid_bootstrap
from trader.agent.brain import accounts
from trader.agent.brain import journal as journal_module
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError, Session
from trader.config.brain_keys import MODEL_KEYS
from trader.config.settings import Settings, build_settings
from trader.sys.service import brain_admin as admin
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId, TermsStatus, VendorPlan
from trader_domain.brain_records import (
    AdminVerb,
    AiDispatchRecord,
    BrainAdminRecordV2,
    ProviderBookState,
    ProviderStateRecord,
    SecurityEventKind,
    SecurityEventRecord,
    SwitchReason,
)
from trader_domain.brain_wire import (
    BrainReason,
    CallOutcome,
    LinkFrame,
    LinkVerb,
    SignInCancel,
    SignInEvent,
    SignInStart,
    SignInState,
    SignOut,
)
from trader_domain.clock import NS_PER_S, ManualClock

CODE = "Synthetic-PasteCode-7Q2xK9"
ALLOWED_URL = "https://claude.ai/oauth/authorize?synthetic=1"
SRC = Path(__file__).resolve().parents[3] / "src"


def model_base() -> Settings:
    model = row(MODEL_KEYS[(P, "forecaster")], '"' + old.MODEL + '"', actor=HUMAN)
    return build_settings(valid_bootstrap(), (model,))


def applied(reply: aw.AdminReply) -> aw.AdminActionStateV2:
    assert type(reply) is aw.AdminActionStateV2, reply
    return reply


def refused(reply: aw.AdminReply, code: str) -> None:
    assert type(reply) is aw.AdminRefusedV2, reply
    assert reply.code == code


def add(
    controller: admin.BrainAdmin,
    plan: VendorPlan = VendorPlan.CLAUDE_TEAM,
    provider: ProviderId = P,
) -> str:
    reply = applied(controller.handle(action(AdminVerb.ACCOUNT_ADD, provider=provider, plan=plan)))
    assert reply.account_id is not None
    return reply.account_id


def activate(
    controller: admin.BrainAdmin, account: str, reason: SwitchReason = SwitchReason.OTHER
) -> aw.AdminReply:
    return controller.handle(action(AdminVerb.ACCOUNT_ACTIVATE, account=account, reason=reason))


def moved(
    journal: BrainJournal,
    clock: ManualClock,
    account: str,
    state: ProviderBookState,
    *,
    until: int | None = None,
) -> None:
    """Synthetic canary/quota evidence: one native transition, never a provider call."""
    previous = None
    for entry in journal.replay():
        record = entry.record
        if isinstance(record, ProviderStateRecord) and record.account_id == account:
            previous = record.state
    journal.append(
        ProviderStateRecord(
            at_utc_ns=clock.now_utc_ns(),
            provider_id=P,
            account_id=account,
            previous=previous,
            state=state,
            until_utc_ns=until,
            disabled_reason=None,
            cause=BrainReason.QUOTA_EXHAUSTED if state is ProviderBookState.QUOTA else None,
            consecutive_faults=0,
        )
    )


def verbs(journal: BrainJournal) -> list[AdminVerb]:
    return [record.verb for record in rows(journal)]


def book(journal: BrainJournal) -> accounts.AccountBook:
    return accounts.AccountBook.of(journal)


def code_request(session: str, code: str = CODE) -> aw.AdminSignInCodeV2:
    return aw.AdminSignInCodeV2(
        v=2,
        request_id="synthetic-code",
        verb="brain.signin.code",
        device_id="synthetic-portal-device",
        provider_id=P,
        session_id=session,
        code=code,
    )


def event(session: str, account: str, **changes: object) -> SignInEvent:
    fields: dict[str, object] = {
        "session_id": session,
        "provider_id": P,
        "account_id": account,
        "state": SignInState.WAITING_USER,
        "url": ALLOWED_URL,
        "user_code": None,
        "needs_paste": True,
        "expires_utc_ns": None,
        "reason": None,
    }
    fields.update(changes)
    return SignInEvent.model_validate(fields, strict=True)


class OrderedChannel(Channel):
    """Each relayed admin frame must find its BRAIN_ADMIN record already durable."""

    async def send(self, frame: LinkFrame) -> None:
        expected = {
            LinkVerb.SIGNIN_START: AdminVerb.SIGNIN_START,
            LinkVerb.SIGNIN_CODE: AdminVerb.SIGNIN_CODE,
            LinkVerb.SIGNIN_CANCEL: AdminVerb.SIGNIN_CANCEL,
            LinkVerb.SIGNOUT: AdminVerb.ACCOUNT_SIGNOUT,
        }.get(frame.verb)
        if expected is not None:
            assert expected in verbs(self.journal)
        await super().send(frame)


def state_of(runtime: BrainRuntime, account: str) -> ProviderBookState | None:
    runtime.book.rebuild()
    current = runtime.book.state_record(P, account)
    return None if current is None else current.state


# --- account.add and provider.enable (M75) -----------------------------------------------------


def test_add_mints_content_account_records_terms_shown_then_new_state(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, _files, controller):
        tip = journal.tip
        reply = applied(
            controller.handle(action(AdminVerb.ACCOUNT_ADD, plan=VendorPlan.CLAUDE_PRO))
        )
        assert reply.account_id == accounts.account_id_of(P, tip)
        entries = journal.replay()
        record = entries[-2].record
        # The vendor plan of each account lives in the brain journal (record version2).
        assert type(record) is BrainAdminRecordV2
        assert (record.verb, record.plan) == (AdminVerb.ACCOUNT_ADD, VendorPlan.CLAUDE_PRO)
        assert record.terms_status is TermsStatus.NOT_ALLOWED
        assert record.account_id == reply.account_id
        added = book(journal).account(P, reply.account_id)
        assert added is not None
        assert (added.plan, added.terms_status, added.added_hash) == (
            VendorPlan.CLAUDE_PRO,
            TermsStatus.NOT_ALLOWED,
            entries[-2].record_hash,
        )
        assert entries[-2].record_hash == reply.journal_hash
        assert record.before_sha256 != record.after_sha256
        assert record.after_sha256 == reply.accounts_sha256 == book(journal).digest()
        last = entries[-1].record
        assert type(last) is ProviderStateRecord
        assert (last.account_id, last.previous, last.state) == (
            reply.account_id,
            None,
            ProviderBookState.NEW,
        )
        assert state_of(runtime, reply.account_id) is ProviderBookState.NEW
        assert not (tmp_path / "settings.json").exists()
        assert add(controller) != reply.account_id


@pytest.mark.parametrize(
    ("provider", "plan"),
    [(P, VendorPlan.GEMINI_FREE), (ProviderId.ANTHROPIC_API, VendorPlan.API_KEY)],
)
def test_add_without_a_register_row_or_for_an_api_adapter_is_refused_before_journal(
    tmp_path: Path, provider: ProviderId, plan: VendorPlan
) -> None:
    with owners(tmp_path) as (_base, _clock, journal, _runtime, _files, controller):
        refused(
            controller.handle(action(AdminVerb.ACCOUNT_ADD, provider=provider, plan=plan)),
            "TERMS_RECORD_REQUIRED",
        )
        assert journal.replay() == ()


@pytest.mark.parametrize("history", ["none", "legacy_activation"])
def test_provider_without_a_terms_record_cannot_be_enabled(tmp_path: Path, history: str) -> None:
    with owners(tmp_path, model_base()) as (_base, clock, journal, runtime, files, controller):
        if history == "legacy_activation":
            # An activation that no brain.account.add ever introduced carries no terms row.
            activation(journal, clock)
        before = journal.replay()
        reply = controller.handle(
            request(files, verb=AdminVerb.PROVIDER_ENABLE, provider=P, changes=())
        )
        refused(reply, "TERMS_RECORD_REQUIRED")
        assert journal.replay() == before
        assert P not in runtime.settings.enabled
        assert not (tmp_path / "settings.json").exists()


def test_enable_journals_the_terms_shown_before_the_settings_effect(tmp_path: Path) -> None:
    with owners(tmp_path, model_base()) as (_base, _clock, journal, runtime, files, controller):
        settings_before = files.digest
        account = enable_through_admin(controller, files, VendorPlan.CLAUDE_MAX)
        record = rows(journal)[-1]
        assert record.verb is AdminVerb.PROVIDER_ENABLE
        assert record.terms_status is TermsStatus.NOT_ALLOWED
        assert record.account_id == account
        assert record.before_sha256 == settings_before
        assert record.after_sha256 == files.digest
        assert files.record_hash == journal.replay()[-1].record_hash
        assert P in runtime.settings.enabled
        values = {r.key: r.value for r in files.values}
        assert values["provider.claude_cli.enabled"] is True
        disabled = controller.handle(
            request(files, verb=AdminVerb.PROVIDER_DISABLE, provider=P, changes=())
        )
        assert type(disabled) is aw.AdminStateV2
        assert P not in runtime.settings.enabled


def test_enable_without_a_forecaster_model_or_for_a_never_true_provider_is_refused(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, files, controller):
        account = add(controller)
        applied(activate(controller, account))
        before = journal.replay()
        refused(
            controller.handle(
                request(files, verb=AdminVerb.PROVIDER_ENABLE, provider=P, changes=())
            ),
            "MODEL_REQUIRED",
        )
        refused(
            controller.handle(
                request(
                    files, verb=AdminVerb.PROVIDER_ENABLE, provider=ProviderId.KIMI_CLI, changes=()
                )
            ),
            "SETTINGS_REFUSED",
        )
        assert journal.replay() == before
        assert not runtime.settings.enabled


# --- account.activate: C13 (M32, M33) ------------------------------------------------------------


def test_switch_waits_24h_needs_an_ok_target_and_defers_to_the_quota_reset(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, controller):
        first, second = add(controller), add(controller)
        reply = applied(activate(controller, first))
        assert (reply.state, reply.effective_utc_ns) == ("APPLIED", clock.now_utc_ns())
        refused(activate(controller, first), "ACCOUNT_REFUSED")
        refused(activate(controller, second), "SWITCH_TOO_SOON")
        clock.advance_ns(DAY)
        refused(activate(controller, second), "ACCOUNT_REFUSED")  # NEW is not OK
        moved(journal, clock, second, ProviderBookState.OK)
        until = clock.now_utc_ns() + 100 * NS_PER_S
        moved(journal, clock, first, ProviderBookState.QUOTA, until=until)
        count = len(rows(journal))
        deferred = applied(activate(controller, second, SwitchReason.PLAN_CHANGE))
        assert (deferred.state, deferred.effective_utc_ns) == ("DEFERRED", until)
        assert len(rows(journal)) == count + 1
        assert rows(journal)[-1].switch_reason is SwitchReason.PLAN_CHANGE
        now = clock.now_utc_ns()
        current, waiting = book(journal).current(P, now), book(journal).waiting(P, now)
        assert current is not None
        assert waiting is not None
        assert (current.account_id, waiting.account_id) == (first, second)
        assert runtime._activation(P, first)[1] == 1
        with pytest.raises(RuntimeRefusedError, match="ACTIVE_ACCOUNT_REQUIRED"):
            runtime._activation(P, second)
        refused(
            controller.handle(action(AdminVerb.ACCOUNT_REMOVE, account=second)), "ACCOUNT_REFUSED"
        )
        clock.advance_ns(100 * NS_PER_S)
        assert runtime._activation(P, second)[1] == 2
        with pytest.raises(RuntimeRefusedError, match="ACTIVE_ACCOUNT_REQUIRED"):
            runtime._activation(P, first)
        removed = applied(controller.handle(action(AdminVerb.ACCOUNT_REMOVE, account=first)))
        assert removed.account_id == first
        row_ = book(journal).account(P, first)
        assert row_ is not None
        assert row_.removed_utc_ns == clock.now_utc_ns()
        # The history stays forever: the removed account is still in the projection.
        assert [a.account_id for a in book(journal).activations(P)] == [first, second]
        refused(activate(controller, first, SwitchReason.BLOCKED), "ACCOUNT_REFUSED")


def test_blocked_switch_applies_at_once_even_in_quota_and_inside_24h(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
        first, second = add(controller), add(controller)
        applied(activate(controller, first))
        moved(journal, clock, second, ProviderBookState.OK)
        moved(journal, clock, first, ProviderBookState.QUOTA)
        reply = applied(activate(controller, second, SwitchReason.BLOCKED))
        assert (reply.state, reply.effective_utc_ns) == ("APPLIED", clock.now_utc_ns())
        current = book(journal).current(P, clock.now_utc_ns())
        assert current is not None
        assert current.account_id == second


def test_unknown_reset_waits_for_the_old_account_and_a_later_switch_supersedes(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, controller):
        first, second, third = add(controller), add(controller), add(controller)
        applied(activate(controller, first))
        clock.advance_ns(DAY)
        moved(journal, clock, second, ProviderBookState.OK)
        moved(journal, clock, third, ProviderBookState.OK)
        moved(journal, clock, first, ProviderBookState.QUOTA)
        waiting = applied(activate(controller, second))
        assert (waiting.state, waiting.effective_utc_ns) == ("DEFERRED", None)
        clock.advance_ns(DAY)
        current = book(journal).current(P, clock.now_utc_ns())
        assert current is not None
        assert current.account_id == first
        later = applied(activate(controller, third))
        assert later.state == "DEFERRED"
        clock.advance_ns(NS_PER_S)
        moved(journal, clock, first, ProviderBookState.OK)
        now = clock.now_utc_ns()
        current = book(journal).current(P, now)
        assert current is not None
        assert current.account_id == third
        assert book(journal).waiting(P, now) is None
        history = book(journal).activations(P)
        assert [a.effective_utc_ns for a in history] == [
            history[0].recorded_utc_ns,
            None,
            now,
        ]


def test_switch_never_resets_or_duplicates_the_provider_ledger(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, controller):
        first, second = add(controller), add(controller)
        applied(activate(controller, first))
        journal.append(debit(clock, account_id=first))
        before = runtime.budget.view(P)
        clock.advance_ns(NS_PER_S)
        moved(journal, clock, second, ProviderBookState.OK)
        applied(activate(controller, second, SwitchReason.BLOCKED))
        clock.advance_ns(NS_PER_S)
        after = runtime.budget.view(P)
        assert (before.hour, before.day, before.week) == (1, 1, 1)
        assert (after.hour, after.five_hours, after.day, after.week) == (1, 1, 1, 1)


def test_quota_and_sign_in_results_never_switch_the_active_account(tmp_path: Path) -> None:
    async def run() -> None:
        with owners(tmp_path, model_base()) as (_base, clock, journal, runtime, files, controller):
            account = enable_through_admin(controller, files)
            spare = add(controller)
            moved(journal, clock, spare, ProviderBookState.OK)
            channel = Channel(journal)
            session = connect(runtime, channel, account)
            await runtime.start()
            try:
                for index, reason in enumerate(
                    (BrainReason.QUOTA_EXHAUSTED, BrainReason.NOT_SIGNED_IN)
                ):
                    clock.advance_ns(DAY)
                    job = probe(clock, index, account)
                    done = runtime.submit(job)
                    async with asyncio.timeout(2):
                        await channel.sent.get()
                    reset = clock.now_utc_ns() + 60 * NS_PER_S
                    runtime.receive(
                        session,
                        answer(
                            clock,
                            job,
                            outcome=CallOutcome.ABSTAIN,
                            reason=reason,
                            output_json=None,
                            output_sha256=None,
                            quota_until_utc_ns=reset
                            if reason is BrainReason.QUOTA_EXHAUSTED
                            else None,
                        ),
                    )
                    await done
                    current = book(journal).current(P, clock.now_utc_ns())
                    assert current is not None
                    assert current.account_id == account
                    assert verbs(journal).count(AdminVerb.ACCOUNT_ACTIVATE) == 1
                    if reason is BrainReason.QUOTA_EXHAUSTED:
                        await parked_until_reset(runtime, channel, clock, account, reset)
                assert state_of(runtime, account) is ProviderBookState.SIGN_IN_NEEDED
            finally:
                await runtime.close()

    asyncio.run(run())


async def parked_until_reset(
    runtime: BrainRuntime, channel: Channel, clock: ManualClock, account: str, reset: int
) -> None:
    """QUOTA parks the account: no retry, no new call (the fake runner counts 0 calls)."""
    runtime.book.rebuild()
    state = runtime.book.state_record(P, account)
    assert state is not None
    assert (state.state, state.until_utc_ns) == (ProviderBookState.QUOTA, reset)
    dispatched = len([e for e in runtime.journal.replay() if type(e.record) is AiDispatchRecord])
    with pytest.raises(RuntimeRefusedError, match="QUOTA_EXHAUSTED"):
        await asyncio.wait_for(runtime.submit(probe(clock, 7, account)), 2)
    assert channel.sent.empty()
    after = [e for e in runtime.journal.replay() if type(e.record) is AiDispatchRecord]
    assert len(after) == dispatched


def _functions(tree: ast.AST) -> Iterator[tuple[str, ast.AST]]:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for inner in ast.walk(node):
                yield node.name, inner


def test_static_only_brain_admin_activate_writes_account_activate() -> None:
    constructors: set[tuple[str, str]] = set()
    activate_writers: set[tuple[str, str]] = set()
    switch_references: set[str] = set()
    for path in sorted(SRC.rglob("*.py")):
        name = path.relative_to(SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "ACCOUNT_ACTIVATE":
                switch_references.add(name)
        for function, node in _functions(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "BrainAdminRecord"
            ):
                constructors.add((name, function))
                for keyword in node.keywords:
                    if (
                        keyword.arg == "verb"
                        and isinstance(keyword.value, ast.Attribute)
                        and keyword.value.attr == "ACCOUNT_ACTIVATE"
                    ):
                        activate_writers.add((name, function))
    service = "trader/sys/service/brain_admin.py"
    assert constructors == {
        (service, "_write_request"),
        (service, "_action"),
        (service, "_activate"),
        (service, "_signin_code"),
    }
    assert activate_writers == {(service, "_activate")}
    # Readers only: the record validator, the wire tables, the projection, the dispatch.
    assert switch_references == {
        "trader_domain/brain_records.py",
        "trader_domain/brain_adminwire.py",
        "trader/agent/brain/accounts.py",
        service,
    }
    assert AdminVerb.ACCOUNT_ACTIVATE not in admin._SUPPORTED | admin._GENERIC_ACTIONS
    runtime_source = (SRC / "trader/agent/brain/runtime.py").read_text(encoding="utf-8")
    for forbidden in ("BrainAdminRecord", "SwitchReason", "ACCOUNT_ACTIVATE"):
        assert forbidden not in runtime_source
    # Version2 is brain.account.add only (its record validator); one writer, one reader.
    version2 = {
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*.py")
        if "BrainAdminRecordV2" in path.read_text(encoding="utf-8")
    }
    assert version2 == {
        "trader_domain/brain_records.py",
        "trader/agent/brain/accounts.py",
        service,
    }


# --- sign-in relay (M62) --------------------------------------------------------------------------


def test_signin_code_reaches_the_runner_from_memory_and_the_journal_keeps_its_length(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    async def run() -> None:
        with owners(tmp_path) as (_base, _clock, journal, runtime, _files, controller):
            account = add(controller)
            refused(
                controller.handle(action(AdminVerb.SIGNIN_START, account=account)),
                "RUNNER_UNAVAILABLE",
            )
            channel = OrderedChannel(journal)
            session = runtime.attach(1131, hello(), channel)
            await runtime.start()
            try:
                tip = journal.tip
                start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
                sid = start.session_id
                assert sid == accounts.signin_session_id_of(P, account, tip)
                assert state_of(runtime, account) is ProviderBookState.SIGNING_IN
                async with asyncio.timeout(2):
                    sent = await channel.sent.get()
                assert sent.verb is LinkVerb.SIGNIN_START
                assert sent.body == SignInStart(session_id=sid, account_id=account)
                assert sid is not None
                premature_codes_are_refused(controller, runtime, session, sid, account)
                runtime.signin_event(session, event(sid, account))
                view = runtime.signin_view(sid)
                assert view is not None
                assert (view.state, view.url, view.needs_paste) == (
                    SignInState.WAITING_USER,
                    ALLOWED_URL,
                    True,
                )
                reply = applied(controller.handle(code_request(sid)))
                record = rows(journal)[-1]
                assert record.verb is AdminVerb.SIGNIN_CODE
                assert record.code_chars == len(CODE)
                assert reply.journal_hash == journal.replay()[-1].record_hash
                async with asyncio.timeout(2):
                    relayed = await channel.sent.get()
                assert relayed.verb is LinkVerb.SIGNIN_CODE
                assert getattr(relayed.body, "code", None) == CODE
                assert not runtime._outbox
                view = runtime.signin_view(sid)
                assert view is not None
                assert view.state is SignInState.CODE_SUBMITTED
                assert CODE not in repr(view) + repr(record) + repr(code_request(sid))
                runtime.signin_event(
                    session,
                    event(sid, account, state=SignInState.DONE_OK, url=None, needs_paste=False),
                )
                assert state_of(runtime, account) is ProviderBookState.CHECKING
                refused(controller.handle(code_request(sid)), "SIGNIN_REFUSED")
            finally:
                await runtime.close()

    asyncio.run(run())
    stored = b"".join(path.read_bytes() for path in tmp_path.rglob("*") if path.is_file())
    assert CODE.encode() not in stored
    captured = capfd.readouterr()
    assert CODE not in captured.out + captured.err + caplog.text


def premature_codes_are_refused(
    controller: admin.BrainAdmin,
    runtime: BrainRuntime,
    session: Session,
    sid: str,
    account: str,
) -> None:
    """A second start, a code before the paste prompt, or for a device code: no record."""
    journal = runtime.journal
    count = len(journal.replay())
    refused(controller.handle(action(AdminVerb.SIGNIN_START, account=account)), "SIGNIN_REFUSED")
    refused(controller.handle(code_request(sid)), "SIGNIN_REFUSED")
    runtime.signin_event(session, event(sid, account, user_code="ABCD-1234", needs_paste=False))
    refused(controller.handle(code_request(sid)), "SIGNIN_REFUSED")
    assert len(journal.replay()) == count


@pytest.mark.parametrize(
    "url",
    [
        "https://claude.ai.evil.example/login",
        "https://claude.ai@evil.example/login",
        "https://evil.example/claude.ai",
    ],
)
def test_signin_url_outside_the_spec_hosts_is_a_security_event_and_never_shown(
    tmp_path: Path, url: str
) -> None:
    async def run() -> None:
        with owners(tmp_path) as (_base, _clock, journal, runtime, _files, controller):
            account = add(controller)
            channel = Channel(journal)
            session = runtime.attach(1131, hello(), channel)
            await runtime.start()
            try:
                sid = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
                assert sid.session_id is not None
                async with asyncio.timeout(2):
                    await channel.sent.get()
                runtime.signin_event(session, event(sid.session_id, account, url=url))
                events = [
                    e.record for e in journal.replay() if type(e.record) is SecurityEventRecord
                ]
                assert [(e.event, e.peer_uid, e.provider_id) for e in events] == [
                    (SecurityEventKind.SIGNIN_URL_REFUSED, 1131, P)
                ]
                view = runtime.signin_view(sid.session_id)
                assert view is not None
                assert (view.state, view.url) == (SignInState.FAILED, None)
                assert state_of(runtime, account) is ProviderBookState.SIGN_IN_NEEDED
                async with asyncio.timeout(2):
                    cancel = await channel.sent.get()
                assert cancel.body == SignInCancel(session_id=sid.session_id)
                refused(controller.handle(code_request(sid.session_id)), "SIGNIN_REFUSED")
                with pytest.raises(RuntimeRefusedError, match="SIGNIN_EVENT_REFUSED"):
                    runtime.signin_event(session, event(sid.session_id, account))
            finally:
                await runtime.close()

    asyncio.run(run())


def test_cancel_and_signout_journal_first_then_relay_and_need_sign_in(tmp_path: Path) -> None:
    async def run() -> None:
        with owners(tmp_path) as (_base, _clock, journal, runtime, _files, controller):
            account = add(controller)
            channel = OrderedChannel(journal)
            runtime.attach(1131, hello(), channel)
            await runtime.start()
            try:
                start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
                assert start.session_id is not None
                async with asyncio.timeout(2):
                    await channel.sent.get()
                cancel = applied(
                    controller.handle(action(AdminVerb.SIGNIN_CANCEL, session=start.session_id))
                )
                assert cancel.account_id == account
                assert verbs(journal)[-1] is AdminVerb.SIGNIN_CANCEL
                async with asyncio.timeout(2):
                    relayed = await channel.sent.get()
                assert relayed.body == SignInCancel(session_id=start.session_id)
                assert state_of(runtime, account) is ProviderBookState.SIGN_IN_NEEDED
                view = runtime.signin_view(start.session_id)
                assert view is not None
                assert view.state is SignInState.CANCELLED
                refused(
                    controller.handle(action(AdminVerb.SIGNIN_CANCEL, session=start.session_id)),
                    "SIGNIN_REFUSED",
                )
                applied(controller.handle(action(AdminVerb.ACCOUNT_SIGNOUT, account=account)))
                assert verbs(journal)[-1] is AdminVerb.ACCOUNT_SIGNOUT
                async with asyncio.timeout(2):
                    out = await channel.sent.get()
                assert out.body == SignOut(account_id=account)
            finally:
                await runtime.close()

    asyncio.run(run())


# --- journal before effect -------------------------------------------------------------------


@pytest.mark.parametrize(
    "verb",
    [
        AdminVerb.ACCOUNT_ADD,
        AdminVerb.ACCOUNT_ACTIVATE,
        AdminVerb.ACCOUNT_REMOVE,
        AdminVerb.ACCOUNT_SIGNOUT,
        AdminVerb.SIGNIN_START,
        AdminVerb.PROVIDER_ENABLE,
    ],
)
def test_failed_durable_record_leaves_no_account_state_relay_or_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: AdminVerb
) -> None:
    with owners(tmp_path, model_base()) as (_base, _clock, journal, runtime, files, controller):
        account = add(controller)
        spare = add(controller)
        if verb is AdminVerb.PROVIDER_ENABLE:
            applied(activate(controller, account))
        runtime.attach(1131, hello(), Channel(journal))
        stored = {path: path.read_bytes() for path in (tmp_path / "journal").iterdir()}
        settings = files.values

        def failed(_fd: int, _data: bytes) -> int:
            raise OSError("synthetic durable write failure")

        monkeypatch.setattr(journal_module, "_write", failed)
        messages: dict[AdminVerb, aw.AdminRequest] = {
            AdminVerb.ACCOUNT_ADD: action(AdminVerb.ACCOUNT_ADD, plan=VendorPlan.CLAUDE_TEAM),
            AdminVerb.ACCOUNT_ACTIVATE: action(
                AdminVerb.ACCOUNT_ACTIVATE, account=account, reason=SwitchReason.OTHER
            ),
            AdminVerb.ACCOUNT_REMOVE: action(AdminVerb.ACCOUNT_REMOVE, account=spare),
            AdminVerb.ACCOUNT_SIGNOUT: action(AdminVerb.ACCOUNT_SIGNOUT, account=account),
            AdminVerb.SIGNIN_START: action(AdminVerb.SIGNIN_START, account=account),
            AdminVerb.PROVIDER_ENABLE: request(
                files, verb=AdminVerb.PROVIDER_ENABLE, provider=P, changes=()
            ),
        }
        refused(controller.handle(messages[verb]), "PENDING_OR_BROKEN")
        assert not runtime._outbox
        assert not runtime._signins
        assert files.values == settings
        assert P not in runtime.settings.enabled
        assert not runtime.available
        assert {path: path.read_bytes() for path in (tmp_path / "journal").iterdir()} == stored


class _Crash(BaseException):
    """A process death between the durable record and its effect (not an Exception)."""


def test_crash_between_record_and_effect_leaves_the_record_without_any_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, _files, controller):
        account = add(controller)
        runtime.attach(1131, hello(), Channel(journal))

        def crash(*_args: object) -> None:
            raise _Crash

        monkeypatch.setattr(runtime, "signout", crash)
        with pytest.raises(_Crash):
            controller.handle(action(AdminVerb.ACCOUNT_SIGNOUT, account=account))
        assert verbs(journal)[-1] is AdminVerb.ACCOUNT_SIGNOUT
        assert not runtime._outbox
        assert state_of(runtime, account) is ProviderBookState.NEW


# --- static M78 -------------------------------------------------------------------------------


def test_no_admin_verb_or_writable_setting_reaches_trading_limits_vault_live_or_resume() -> None:
    forbidden = ("live", "limit", "resume", "vault", "order", "trade", "risk", "promo", "kill")
    for verb in AdminVerb:
        assert not any(word in verb.value for word in forbidden), verb
    for scope in (admin._scope(1), admin._scope(2)):
        for name in scope:
            assert name.split(".")[0] in {"ai", "budget", "episode", "ensemble", "provider"}, name
            assert not any(word in name for word in forbidden), name
    assert set(aw.ACTION_VERBS) | {AdminVerb.SIGNIN_CODE} | admin._SUPPORTED <= set(AdminVerb)
