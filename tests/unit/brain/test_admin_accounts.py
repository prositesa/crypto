"""B7 account, terms and sign-in admin verbs over the actual journal/file/runtime owners.

Synthetic accounts, plans, URLs and codes only. A direct PROVIDER_STATE append stands
in for the absent canary scheduler (it is test evidence, never a provider call; the Core
canary path of an added account itself runs end to end in one test below), and
Channel is a synthetic runner seam; the kernel-peer link is tests/integration/brain.
"""

import ast
import asyncio
from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_admin import (
    account_operation_files as account_operation_files,  # noqa: PLC0414 -- Explicit original operation-owner DATA fixture.
)
from tests.unit.brain.test_admin import (
    action,
    enable_through_admin,
    operation_controller_data,
    owners,
    published_operation,
    request,
    rows,
)
from tests.unit.brain.test_budget import DAY, P, debit
from tests.unit.brain.test_runtime import (
    TREE,
    Channel,
    activation,
    answer,
    hello,
    probe,
)
from tests.unit.config.support import HUMAN, row, valid_bootstrap
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Opt-in real STATUS metadata/file prerequisite, not native identity.
from trader.agent.brain import accounts
from trader.agent.brain import journal as journal_module
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError, Session
from trader.config.brain_keys import MODEL_KEYS
from trader.config.settings import Settings, build_settings
from trader.sys.service import brain_admin as admin
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import (
    ProviderId,
    TermsRecord,
    TermsStatus,
    VendorPlan,
    terms_of,
)
from trader_domain.brain_records import (
    AdminVerb,
    AiDispatchRecord,
    BrainAdminRecord,
    BrainAdminRecordV2,
    JournalEntry,
    ProviderBookState,
    ProviderStateRecord,
    SecurityEventKind,
    SecurityEventRecord,
    SwitchReason,
    read_entry,
)
from trader_domain.brain_wire import (
    BrainReason,
    CallOutcome,
    LinkFrame,
    LinkVerb,
    ProviderStatusReport,
    SignInCancel,
    SignInEvent,
    SignInStart,
    SignInState,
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


def append_removed_account_metadata_data(
    journal: BrainJournal, clock: ManualClock, account: str
) -> JournalEntry:
    """Actual reducer/Journal tombstone DATA, never a physical removal result.

    This isolates downstream read/negative guards from an independently pending
    physical operation. The producer and its original publication lineage have
    separate tests; no terminal record, cleanup or Root result is invented here.
    """
    original = book(journal)
    row_ = original.account(P, account)
    assert row_ is not None
    assert row_.removed_utc_ns is None
    candidate = BrainAdminRecord(
        at_utc_ns=clock.now_utc_ns(),
        verb=AdminVerb.ACCOUNT_REMOVE,
        actor="HUMAN",
        device_id="synthetic-tombstone-reducer-DATA",
        provider_id=P,
        account_id=account,
        before_sha256=original.digest(),
        after_sha256="0" * 64,
        terms_status=row_.terms_status,
        switch_reason=None,
        code_chars=None,
    )
    candidate = candidate.model_copy(
        update={"after_sha256": original.with_record(candidate).digest()}
    )
    entry = journal.append(BrainAdminRecord.model_validate(candidate.body(), strict=True))
    actual = book(journal).account(P, account)
    assert actual is not None
    assert actual.removed_utc_ns == clock.now_utc_ns()
    return entry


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


def test_switch_waits_24h_needs_an_ok_target_and_defers_to_the_quota_reset(
    tmp_path: Path, account_operation_files: Path
) -> None:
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
        # Supply current upstream DATA only after the original 24-hour clock
        # boundary; the real fixed freshness checks are never extended.
        with operation_controller_data(
            _base, runtime, _files, account_operation_files
        ) as qualified_controller:
            runtime.attach(1131, hello(), Channel(journal))
            refused(
                qualified_controller.handle(action(AdminVerb.ACCOUNT_REMOVE, account=second)),
                "ACCOUNT_REFUSED",
            )
            clock.advance_ns(100 * NS_PER_S)
            assert runtime._activation(P, second)[1] == 2
            with pytest.raises(RuntimeRefusedError, match="ACTIVE_ACCOUNT_REQUIRED"):
                runtime._activation(P, first)
            # Original tombstone reducer DATA isolates the read guard from
            # a pending physical operation; its producer is tested separately.
            removed = append_removed_account_metadata_data(journal, clock, first)
            assert type(removed.record) is BrainAdminRecord
            assert removed.record.account_id == first
            row_ = book(journal).account(P, first)
            assert row_ is not None
            assert row_.removed_utc_ns == clock.now_utc_ns()
            # The history stays forever: the removed account is still in the projection.
            assert [a.account_id for a in book(journal).activations(P)] == [first, second]
            refused(activate(qualified_controller, first, SwitchReason.BLOCKED), "ACCOUNT_REFUSED")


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


def test_quota_and_sign_in_results_never_switch_the_active_account(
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
            spare = add(initial_controller)
            moved(journal, clock, spare, ProviderBookState.OK)
            status_owner, _controller = status_data.bind_owner(
                runtime, _base, files, owned_status_files
            )
            channel = Channel(journal)
            completed = await status_owner.connect(channel, account=account)
            session = completed.session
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


def _assert_human_test_constructor(node: ast.Call) -> None:
    """The canary's new journal caller records a HUMAN TEST, never an activation."""
    assert not node.args
    keywords = {keyword.arg: keyword.value for keyword in node.keywords}
    assert None not in keywords
    verb = keywords["verb"]
    assert isinstance(verb, ast.Attribute)
    assert isinstance(verb.value, ast.Name)
    assert verb.value.id == "AdminVerb"
    assert verb.attr == "TEST"
    for name, value in (("actor", "HUMAN"), ("switch_reason", None), ("code_chars", None)):
        actual = keywords[name]
        assert isinstance(actual, ast.Constant)
        assert actual.value == value


def test_static_only_brain_admin_activate_writes_account_activate() -> None:
    constructors: set[tuple[str, str]] = set()
    activate_writers: set[tuple[str, str]] = set()
    for path in sorted(SRC.rglob("*.py")):
        name = path.relative_to(SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function, node in _functions(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "BrainAdminRecord"
            ):
                constructors.add((name, function))
                if (name, function) == ("trader/sys/service/brain_admin.py", "_test_request"):
                    _assert_human_test_constructor(node)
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
        (service, "_test_request"),
    }
    assert activate_writers == {(service, "_activate")}
    assert AdminVerb.ACCOUNT_ACTIVATE not in admin._SUPPORTED | admin._GENERIC_ACTIONS


# --- sign-in relay (M62) --------------------------------------------------------------------------


def test_signin_code_reaches_the_runner_from_memory_and_the_journal_keeps_its_length(
    tmp_path: Path,
    owned_status_files: Path,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def run() -> None:
        with owners(tmp_path) as (base, _clock, journal, runtime, files, _controller):
            owner_data, controller = status_data.bind_owner(
                runtime, base, files, owned_status_files
            )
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
                await owner_data.report_current(session, sid, account, channel)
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


def test_cancel_and_signout_journal_first_then_relay_and_need_sign_in(
    tmp_path: Path, account_operation_files: Path
) -> None:
    async def run() -> None:
        with owners(tmp_path, account_operations=account_operation_files) as (
            _base,
            _clock,
            journal,
            runtime,
            _files,
            controller,
        ):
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
                reply = controller.handle(action(AdminVerb.ACCOUNT_SIGNOUT, account=account))
                native = published_operation(controller, reply)
                assert verbs(journal)[-1] is AdminVerb.ACCOUNT_SIGNOUT
                async with asyncio.timeout(2):
                    out = await channel.sent.get()
                assert out.verb is LinkVerb.SIGNOUT
                assert out.body == native
                assert native.account_id == account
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
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    verb: AdminVerb,
    account_operation_files: Path,
) -> None:
    with owners(
        tmp_path,
        model_base(),
        account_operations=account_operation_files
        if verb in {AdminVerb.ACCOUNT_SIGNOUT, AdminVerb.ACCOUNT_REMOVE}
        else None,
    ) as (_base, _clock, journal, runtime, files, controller):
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
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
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
        account = add(controller)
        runtime.attach(1131, hello(), Channel(journal))

        def crash(*_args: object) -> None:
            raise _Crash

        monkeypatch.setattr(runtime, "revoke_account_controls", crash)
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


# --- review round: order, terms, plan, model and canary of a non-active account ---------------


@pytest.mark.parametrize("verb", [AdminVerb.SIGNIN_CODE, AdminVerb.SIGNIN_CANCEL])
def test_failed_durable_code_or_cancel_record_relays_nothing_and_keeps_the_sign_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: AdminVerb
) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, _files, controller):
        account = add(controller)
        session = runtime.attach(1131, hello(), Channel(journal))
        start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
        sid = start.session_id
        assert sid is not None
        runtime.signin_event(session, event(sid, account))
        outbox, view = list(runtime._outbox), runtime.signin_view(sid)
        assert view is not None
        assert (view.state, view.needs_paste) == (SignInState.WAITING_USER, True)
        stored = {path: path.read_bytes() for path in (tmp_path / "journal").iterdir()}

        def failed(_fd: int, _data: bytes) -> int:
            raise OSError("synthetic durable write failure")

        monkeypatch.setattr(journal_module, "_write", failed)
        message = (
            code_request(sid)
            if verb is AdminVerb.SIGNIN_CODE
            else action(AdminVerb.SIGNIN_CANCEL, session=sid)
        )
        refused(controller.handle(message), "PENDING_OR_BROKEN")
        # No SignInCode or SignInCancel frame waits, and the open sign-in is untouched.
        assert list(runtime._outbox) == outbox
        assert runtime.signin_view(sid) == view
        assert not runtime.available
        assert {path: path.read_bytes() for path in (tmp_path / "journal").iterdir()} == stored


def test_each_admin_effect_starts_only_after_its_record_is_durable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    account_operation_files: Path,
) -> None:
    """The order seen INSIDE the synchronous handler, not when the pump later sends a frame."""
    with owners(tmp_path, model_base(), account_operations=account_operation_files) as (
        _base,
        _clock,
        journal,
        runtime,
        files,
        controller,
    ):
        handling: list[tuple[AdminVerb, int]] = []
        entered: set[tuple[str, AdminVerb]] = set()

        def durable_first(name: str, effect: Callable[..., object]) -> Callable[..., object]:
            def checked(*args: object, **kwargs: object) -> object:
                if handling:
                    verb, before = handling[-1]
                    written = rows(journal)
                    assert len(written) == before + 1, (name, verb)
                    assert written[-1].verb is verb, (name, verb)
                    entered.add((name, verb))
                return effect(*args, **kwargs)

            return checked

        for name in (
            "_relay",
            "_set_state",
            "account_switched",
            "configure",
            "revoke_account_controls",
        ):
            monkeypatch.setattr(runtime, name, durable_first(name, getattr(runtime, name)))

        def handle(message: aw.AdminRequest, verb: AdminVerb) -> aw.AdminReply:
            handling.append((verb, len(rows(journal))))
            try:
                return controller.handle(message)
            finally:
                handling.pop()

        added = handle(
            action(AdminVerb.ACCOUNT_ADD, plan=VendorPlan.CLAUDE_TEAM), AdminVerb.ACCOUNT_ADD
        )
        account = applied(added).account_id
        assert account is not None
        first = action(AdminVerb.ACCOUNT_ACTIVATE, account=account, reason=SwitchReason.OTHER)
        applied(handle(first, AdminVerb.ACCOUNT_ACTIVATE))
        enable = request(files, verb=AdminVerb.PROVIDER_ENABLE, provider=P, changes=())
        assert type(handle(enable, AdminVerb.PROVIDER_ENABLE)) is aw.AdminStateV2
        session = runtime.attach(1131, hello(), Channel(journal))
        start = applied(
            handle(action(AdminVerb.SIGNIN_START, account=account), AdminVerb.SIGNIN_START)
        )
        sid = start.session_id
        assert sid is not None
        runtime.signin_event(session, event(sid, account))
        applied(handle(code_request(sid), AdminVerb.SIGNIN_CODE))
        applied(handle(action(AdminVerb.SIGNIN_CANCEL, session=sid), AdminVerb.SIGNIN_CANCEL))
        signout = action(AdminVerb.ACCOUNT_SIGNOUT, account=account)
        reply = applied(handle(signout, AdminVerb.ACCOUNT_SIGNOUT))
        published_operation(controller, reply)
        assert entered == {
            ("_set_state", AdminVerb.ACCOUNT_ADD),
            ("account_switched", AdminVerb.ACCOUNT_ACTIVATE),
            ("configure", AdminVerb.PROVIDER_ENABLE),
            ("_set_state", AdminVerb.SIGNIN_START),
            ("_relay", AdminVerb.SIGNIN_START),
            ("_relay", AdminVerb.SIGNIN_CODE),
            ("_set_state", AdminVerb.SIGNIN_CANCEL),
            ("_relay", AdminVerb.SIGNIN_CANCEL),
            ("revoke_account_controls", AdminVerb.ACCOUNT_SIGNOUT),
            ("_relay", AdminVerb.ACCOUNT_SIGNOUT),
        }


@pytest.mark.parametrize("physical_verb", [AdminVerb.ACCOUNT_SIGNOUT, AdminVerb.ACCOUNT_REMOVE])
def test_every_account_scoped_record_carries_the_terms_chip_shown(
    tmp_path: Path, account_operation_files: Path, physical_verb: AdminVerb
) -> None:
    # Each physical verb has an independent real admission/publication fixture.
    # Publishing one operation cannot grant a second operation or fake completion.
    with owners(tmp_path, account_operations=account_operation_files) as (
        _base,
        _clock,
        journal,
        runtime,
        _files,
        controller,
    ):
        first = add(controller, VendorPlan.CLAUDE_TEAM)
        spare = add(controller, VendorPlan.CLAUDE_PRO)
        applied(activate(controller, first))
        session = runtime.attach(1131, hello(), Channel(journal))
        start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=spare)))
        sid = start.session_id
        assert sid is not None
        runtime.signin_event(session, event(sid, spare))
        applied(controller.handle(code_request(sid)))
        applied(controller.handle(action(AdminVerb.SIGNIN_CANCEL, session=sid)))
        reply = controller.handle(action(physical_verb, account=spare))
        published_operation(controller, reply)
        shown = {r.verb: r.terms_status for r in rows(journal) if r.account_id == spare}
        assert shown == dict.fromkeys(
            (
                AdminVerb.ACCOUNT_ADD,
                AdminVerb.SIGNIN_START,
                AdminVerb.SIGNIN_CODE,
                AdminVerb.SIGNIN_CANCEL,
                physical_verb,
            ),
            TermsStatus.NOT_ALLOWED,
        )
        activated = [r for r in rows(journal) if r.verb is AdminVerb.ACCOUNT_ACTIVATE]
        assert [(r.account_id, r.terms_status) for r in activated] == [(first, TermsStatus.ALLOWED)]


def test_a_code_for_a_removed_account_is_refused_before_the_journal(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, controller):
        first, spare = add(controller), add(controller)
        applied(activate(controller, first))
        session = runtime.attach(1131, hello(), Channel(journal))
        start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=spare)))
        sid = start.session_id
        assert sid is not None
        runtime.signin_event(session, event(sid, spare))
        append_removed_account_metadata_data(journal, clock, spare)
        count, outbox = len(journal.replay()), list(runtime._outbox)
        refused(controller.handle(code_request(sid)), "ACCOUNT_REFUSED")
        assert len(journal.replay()) == count
        assert list(runtime._outbox) == outbox


def test_enable_shows_the_register_chip_of_the_plan_at_enable_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path, model_base()) as (_base, _clock, journal, runtime, files, controller):
        account = add(controller, VendorPlan.CLAUDE_TEAM)
        assert rows(journal)[-1].terms_status is TermsStatus.ALLOWED
        applied(activate(controller, account))
        original = terms_of

        def revised(provider: ProviderId, plan: VendorPlan) -> TermsRecord | None:
            found = original(provider, plan)
            return None if found is None else replace(found, status=TermsStatus.UNCLEAR)

        # The register changed between the add and the enable (a later register version).
        monkeypatch.setattr(admin, "terms_of", revised)
        enable = request(files, verb=AdminVerb.PROVIDER_ENABLE, provider=P, changes=())
        assert type(controller.handle(enable)) is aw.AdminStateV2
        record = rows(journal)[-1]
        assert (record.verb, record.account_id, record.terms_status) == (
            AdminVerb.PROVIDER_ENABLE,
            account,
            TermsStatus.UNCLEAR,
        )
        disable = request(files, verb=AdminVerb.PROVIDER_DISABLE, provider=P, changes=())
        assert type(controller.handle(disable)) is aw.AdminStateV2
        # A plan the register no longer lists cannot be enabled.
        monkeypatch.setattr(admin, "terms_of", lambda _provider, _plan: None)
        before = journal.replay()
        again = request(files, verb=AdminVerb.PROVIDER_ENABLE, provider=P, changes=())
        refused(controller.handle(again), "TERMS_RECORD_REQUIRED")
        assert journal.replay() == before
        assert P not in runtime.settings.enabled


def test_a_version1_add_stays_readable_and_shows_its_add_time_chip(tmp_path: Path) -> None:
    with owners(tmp_path, model_base()) as (_base, clock, journal, _runtime, files, controller):
        legacy = accounts.account_id_of(P, journal.tip)
        journal.append(
            BrainAdminRecord(
                at_utc_ns=clock.now_utc_ns(),
                verb=AdminVerb.ACCOUNT_ADD,
                actor="HUMAN",
                device_id="synthetic-portal-device",
                provider_id=P,
                account_id=legacy,
                before_sha256=book(journal).digest(),
                after_sha256="b" * 64,
                terms_status=TermsStatus.UNCLEAR,
                switch_reason=None,
                code_chars=None,
            )
        )
        found = book(journal).account(P, legacy)
        assert found is not None
        assert (found.plan, found.terms_status) == (None, TermsStatus.UNCLEAR)
        applied(activate(controller, legacy))
        assert rows(journal)[-1].terms_status is TermsStatus.UNCLEAR
        enable = request(files, verb=AdminVerb.PROVIDER_ENABLE, provider=P, changes=())
        assert type(controller.handle(enable)) is aw.AdminStateV2
        assert rows(journal)[-1].terms_status is TermsStatus.UNCLEAR


def test_roles_set_cannot_unset_the_forecaster_model_of_an_enabled_provider(
    tmp_path: Path,
) -> None:
    with owners(tmp_path, model_base()) as (_base, _clock, journal, runtime, files, controller):
        enable_through_admin(controller, files)
        unset = (aw.SettingChangeV2(key=MODEL_KEYS[(P, "forecaster")].name, value=None),)
        before = journal.replay()
        refused(
            controller.handle(request(files, verb=AdminVerb.ROLES_SET, provider=P, changes=unset)),
            "MODEL_REQUIRED",
        )
        assert journal.replay() == before
        assert runtime._models[(P, "forecaster")] == old.MODEL
        disable = request(files, verb=AdminVerb.PROVIDER_DISABLE, provider=P, changes=())
        assert type(controller.handle(disable)) is aw.AdminStateV2
        # Once the provider is disabled, the same unset applies.
        cleared = controller.handle(
            request(files, verb=AdminVerb.ROLES_SET, provider=P, changes=unset)
        )
        assert type(cleared) is aw.AdminStateV2, cleared
        assert (P, "forecaster") not in runtime._models


def report(runtime: BrainRuntime, account: str) -> ProviderStatusReport:
    """The runner's L1 status probe of ``account`` (synthetic; never a provider call)."""
    return ProviderStatusReport(
        provider_id=P,
        account_id=account,
        installed=True,
        cli_version="2.1.292",
        tree_sha256=TREE,
        version_ok=True,
        signed_in=True,
        auth_method="oauth",
        reason=None,
        observed_utc_ns=runtime.clock.now_utc_ns(),
    )


def test_an_added_account_passes_a_core_canary_then_a_blocked_switch_applies(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    """Add, sign in, Core canary, then the switch: no synthetic PROVIDER_STATE append."""

    async def run() -> None:
        with owners(tmp_path, model_base()) as (base, clock, journal, runtime, files, _controller):
            owner_data, controller = status_data.bind_owner(
                runtime, base, files, owned_status_files
            )
            first = enable_through_admin(controller, files)
            spare = add(controller)
            channel = Channel(journal)
            session = runtime.attach(1131, hello(), channel)
            await runtime.start()
            try:
                start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=spare)))
                sid = start.session_id
                assert sid is not None
                async with asyncio.timeout(2):
                    assert (await channel.sent.get()).verb is LinkVerb.SIGNIN_START
                runtime.signin_event(session, event(sid, spare))
                applied(controller.handle(code_request(sid)))
                async with asyncio.timeout(2):
                    assert (await channel.sent.get()).verb is LinkVerb.SIGNIN_CODE
                done_ok = event(sid, spare, state=SignInState.DONE_OK, url=None, needs_paste=False)
                await owner_data.report_current(session, sid, spare, channel)
                runtime.signin_event(session, done_ok)
                assert state_of(runtime, spare) is ProviderBookState.CHECKING
                refused(activate(controller, spare, SwitchReason.BLOCKED), "ACCOUNT_REFUSED")
                runtime.status(session, report(runtime, spare))
                job = probe(clock, 0, spare)
                done = runtime.submit(job)
                async with asyncio.timeout(2):
                    assert (await channel.sent.get()).verb is LinkVerb.PROBE_CANARY
                added = book(journal).account(P, spare)
                assert added is not None
                debit_ = [e.record for e in journal.replay() if type(e.record) is AiDispatchRecord]
                assert [(d.account_id, d.context_ref, d.context_generation) for d in debit_] == [
                    (spare, "core:" + added.added_hash[:59], 0)
                ]
                assert runtime.receive(session, answer(clock, job)) is not None
                await done
                assert state_of(runtime, spare) is ProviderBookState.OK
                # Verified, not activated: its canary admits no DECISION call.
                assert (P, spare, old.MODEL) not in runtime._canaries
                current = book(journal).current(P, clock.now_utc_ns())
                assert current is not None
                assert current.account_id == first
                switched = applied(activate(controller, spare, SwitchReason.BLOCKED))
                assert (switched.state, switched.account_id) == ("APPLIED", spare)
                current = book(journal).current(P, clock.now_utc_ns())
                assert current is not None
                assert current.account_id == spare
            finally:
                await runtime.close()

    asyncio.run(run())


def test_a_canary_of_a_removed_or_unknown_account_is_refused(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, controller):
        first, spare = add(controller), add(controller)
        applied(activate(controller, first))
        assert runtime._probe_context(P, first)[1] == 1
        assert runtime._probe_context(P, spare)[1] == 0
        append_removed_account_metadata_data(journal, clock, spare)
        for account in (spare, accounts.account_id_of(P, "f" * 64)):
            with pytest.raises(RuntimeRefusedError, match="ACTIVE_ACCOUNT_REQUIRED"):
                runtime._probe_context(P, account)


def test_abortable_book_preserves_default_projection_digest_and_all_account_fields(
    tmp_path: Path,
) -> None:
    with owners(tmp_path, model_base()) as (
        _base,
        clock,
        journal,
        _runtime,
        settings_file,
        controller,
    ):
        current = enable_through_admin(controller, settings_file)
        default = accounts.AccountBook.of(journal)
        called: list[None] = []

        def abort_only() -> None:
            called.append(None)

        actual = accounts.AccountBook.of(journal, abort=abort_only)
        assert actual.digest(abort=abort_only) == default.digest()
        assert actual.accounts(P) == default.accounts(P)
        assert actual.activations(P) == default.activations(P)
        assert actual.current(P, clock.now_utc_ns()) == default.current(P, clock.now_utc_ns())
        assert actual.account(P, current) == default.account(P, current)
        assert called
        false_callback = cast("Callable[[], None]", lambda: False)
        assert (
            accounts.AccountBook.of(journal, abort=false_callback).digest(abort=false_callback)
            == default.digest()
        )


@pytest.mark.parametrize("error_type", [ValueError, RuntimeRefusedError])
def test_abortable_book_propagates_same_error_at_verified_row_frontier(
    error_type: type[ValueError], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path, model_base()) as (
        _base,
        _clock,
        journal,
        _runtime,
        settings_file,
        controller,
    ):
        enable_through_admin(controller, settings_file)
        before = tuple(entry.line() for entry in journal.replay())
        actual_rows = accounts._aborting_rows
        observed: list[object] = []
        expired = False
        refusal = error_type("declared book budget abort")

        def after_actual_row[T](entries: Iterable[T], abort: Callable[[], None]) -> Iterator[T]:
            nonlocal expired
            for native in actual_rows(entries, abort):
                observed.append(native)
                expired = True
                yield native

        def abort_only() -> None:
            if expired:
                raise refusal

        monkeypatch.setattr(accounts, "_aborting_rows", after_actual_row)
        with pytest.raises(error_type, match="declared book budget abort") as caught:
            accounts.AccountBook.of(journal, abort=abort_only)
        assert caught.value is refusal
        assert observed == [journal.replay()[0]]
        assert len(before) > len(observed)
        assert tuple(entry.line() for entry in journal.replay()) == before


@pytest.mark.parametrize("error_type", [ValueError, RuntimeRefusedError])
def test_duplicate_remove_chain_budget_abort_is_never_converted_to_none_or_eligibility(
    error_type: type[ValueError], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.brain.test_account_operation_journal import (  # noqa: PLC0415 -- Existing helper cycle; actual public journal data.
        _human_remove,
        _known_not_started_remove_prefix,
    )

    with owners(tmp_path) as (_base, clock, journal, _runtime, _settings, _controller):
        _known_not_started_remove_prefix(journal, clock)
        clock.advance_ns(1)
        journal.append(_human_remove(journal, clock))
        before = tuple(entry.line() for entry in journal.replay())
        actual_retry = accounts._retry_native_prefix
        actual_read = read_entry
        inside_retry = expired = False
        decoded: list[int] = []
        refusal = error_type("declared retry budget abort")

        def retry_with_barrier(
            entries: tuple[JournalEntry, ...], abort: Callable[[], None]
        ) -> tuple[JournalEntry, ...] | None:
            nonlocal inside_retry
            inside_retry = True
            try:
                return actual_retry(entries, abort)
            finally:
                inside_retry = False

        def after_actual_decode(line: bytes, *, position: int = 0) -> JournalEntry:
            nonlocal expired
            native = actual_read(line, position=position)
            if inside_retry:
                decoded.append(position)
                expired = True
            return native

        def abort_only() -> None:
            if expired:
                raise refusal

        monkeypatch.setattr(accounts, "_retry_native_prefix", retry_with_barrier)
        monkeypatch.setattr(accounts, "read_entry", after_actual_decode)
        with pytest.raises(error_type, match="declared retry budget abort") as caught:
            accounts.AccountBook.of(journal, abort=abort_only)
        assert caught.value is refusal
        assert decoded == [0]
        assert tuple(entry.line() for entry in journal.replay()) == before


@pytest.mark.parametrize("damage", ["unknown", "wrong-claim", "wrong-predecessor"])
def test_abort_callback_return_never_relaxes_existing_duplicate_remove_refusal(
    damage: str, tmp_path: Path
) -> None:
    from tests.unit.brain.test_account_operation_journal import (  # noqa: PLC0415 -- Actual existing negative prefix cases.
        _known_not_started_remove_prefix,
    )

    with owners(tmp_path) as (_base, clock, journal, _runtime, _settings, _controller):
        _known_not_started_remove_prefix(journal, clock, damage)
        before = tuple(entry.line() for entry in journal.replay())
        # Construct the same plain HUMAN data without bypassing any ledger rule.
        latest_remove = next(
            entry.record
            for entry in reversed(journal.replay())
            if isinstance(entry.record, BrainAdminRecord)
            and entry.record.verb is AdminVerb.ACCOUNT_REMOVE
        )
        journal.append(BrainAdminRecord.model_validate(latest_remove.body(), strict=True))
        false_callback = cast("Callable[[], None]", lambda: False)
        with pytest.raises(journal_module.JournalBrokenError):
            accounts.AccountBook.of(journal, abort=false_callback)
        assert tuple(entry.line() for entry in journal.replay())[: len(before)] == before


def test_abortable_account_digest_exits_after_actual_first_row_without_partial_digest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path, model_base()) as (
        _base,
        _clock,
        journal,
        _runtime,
        settings_file,
        controller,
    ):
        enable_through_admin(controller, settings_file)
        book = accounts.AccountBook.of(journal)
        original = book.digest()
        refusal = ValueError("declared digest row abort")
        actual_rows = accounts._checked_rows
        rows_seen: list[object] = []
        expired = False

        def read_rows(rows: Iterable[object], abort: Callable[[], None] | None) -> Iterator[object]:
            nonlocal expired
            for item in actual_rows(rows, abort):
                rows_seen.append(item)
                yield item
                expired = True

        def abort_only() -> None:
            if expired:
                raise refusal

        monkeypatch.setattr(accounts, "_checked_rows", read_rows)
        with pytest.raises(ValueError, match="declared digest row abort") as caught:
            book.digest(abort=abort_only)
        assert caught.value is refusal
        assert rows_seen
        assert book.digest() == original


@pytest.mark.parametrize("already_current", [False, True])
def test_owned_status_connect_reuses_current_activation_and_preserves_duplicate_refusal(
    tmp_path: Path, owned_status_files: Path, already_current: bool
) -> None:
    async def run() -> None:
        with owners(tmp_path, model_base()) as (base, clock, journal, runtime, files, initial):
            account = enable_through_admin(initial, files) if already_current else None
            before = accounts.AccountBook.of(journal).activations(P)
            enables_before = verbs(journal).count(AdminVerb.PROVIDER_ENABLE)
            generation_before = files.generation
            digest_before = files.current_digest
            owner, controller = status_data.bind_owner(runtime, base, files, owned_status_files)
            try:
                completed = await owner.connect(Channel(journal), account=account)
                assert P in runtime.settings.enabled
                assert verbs(journal).count(AdminVerb.PROVIDER_ENABLE) == (
                    enables_before + int(not already_current)
                )
                assert files.generation == generation_before + int(not already_current)
                assert (files.current_digest == digest_before) is already_current
                book = accounts.AccountBook.of(journal)
                current = book.current(P, clock.now_utc_ns())
                assert current is not None
                assert current.account_id == completed.account
                assert len(book.activations(P)) == 1
                if already_current:
                    assert completed.account == account
                    assert book.activations(P) == before
                else:
                    assert before == ()
                tip = journal.tip
                refused(activate(controller, completed.account), "ACCOUNT_REFUSED")
                assert journal.tip == tip
                assert accounts.AccountBook.of(journal).activations(P) == book.activations(P)
            finally:
                await runtime.close()

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["disabled_runtime", "stale_digest"])
def test_owned_status_connect_refuses_actual_runtime_drift_and_stale_enable(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    async def run() -> None:
        with owners(tmp_path, model_base()) as (base, _clock, journal, runtime, files, initial):
            account = enable_through_admin(initial, files)
            owner, controller = status_data.bind_owner(runtime, base, files, owned_status_files)
            digest = files.current_digest
            generation = files.generation
            tip = journal.tip
            starts = verbs(journal).count(AdminVerb.SIGNIN_START)
            original_handle = controller.handle
            observed: list[aw.AdminReply] = []
            signin_attempts: list[AdminVerb] = []
            if failure == "disabled_runtime":
                runtime.configure(*admin.snapshot(base))
                assert P not in runtime.settings.enabled
                assert files.current_digest == digest

            def concurrent_owner_write(command: aw.AdminRequest) -> aw.AdminReply:
                if isinstance(command, aw.AdminActionV2) and command.verb is AdminVerb.SIGNIN_START:
                    signin_attempts.append(command.verb)
                if (
                    isinstance(command, aw.AdminWriteV2)
                    and command.verb is AdminVerb.PROVIDER_ENABLE
                ):
                    if failure == "stale_digest":
                        disabled = original_handle(
                            request(files, verb=AdminVerb.PROVIDER_DISABLE, provider=P, changes=())
                        )
                        assert type(disabled) is aw.AdminStateV2
                        assert disabled.state == "APPLIED"
                    reply = original_handle(command)
                    observed.append(reply)
                    return reply
                return original_handle(command)

            monkeypatch.setattr(controller, "handle", concurrent_owner_write)
            try:
                with pytest.raises(AssertionError):
                    await owner.connect(Channel(journal), account=account)
                assert signin_attempts == []
                assert len(observed) == 1
                reply = observed[0]
                assert P not in runtime.settings.enabled
                assert verbs(journal).count(AdminVerb.SIGNIN_START) == starts
                if failure == "disabled_runtime":
                    assert type(reply) is aw.AdminStateV2
                    assert reply.state == "CURRENT"
                    assert files.current_digest == digest
                    assert files.generation == generation
                    assert journal.tip == tip
                else:
                    assert type(reply) is aw.AdminRefusedV2
                    assert reply.code == "STALE_SETTINGS"
                    assert files.current_digest != digest
                    assert files.generation == generation + 1
                    assert verbs(journal).count(AdminVerb.PROVIDER_DISABLE) == 1
            finally:
                await runtime.close()

    asyncio.run(run())
