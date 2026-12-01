"""Original Claude sign-in observation through the paired HTTP and native Core owners."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import test_admin_accounts as accounts
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import Channel, hello
from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_app import resource_runtime
from tests.unit.dash.test_http_claude import write
from tests.unit.dash.test_http_disable import PUBLIC_REFUSAL
from tests.unit.dash.test_http_market_stream import Browser, _retired
from tests.unit.service import brain_status_fixture as status_data
from trader_dash import app, core
from trader_dash.security import AdmissionRefusedError
from trader_domain import brain_adminwire as aw
from trader_domain.brain_records import DisabledReason, ProviderBookState, ProviderStateRecord
from trader_domain.brain_status import ProviderDisplay
from trader_domain.brain_wire import BrainReason, CallOutcome, LinkVerb, SignInState

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.sys.service.server import PeerIdentity, PeerSocket
    from trader_domain.clock import ManualClock

pytestmark = reads.pytestmark
_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


async def read_event(browser: Browser, sequence: int, state: SignInState) -> dict[str, object]:
    frame = await browser.details.get()
    assert frame.startswith(b"event: signin\ndata: ")
    assert frame.endswith(b"\n\n")
    event: object = json.loads(frame.removeprefix(b"event: signin\ndata: "))
    assert type(event) is dict
    assert event["sequence"] == sequence
    signin = event["signin"]
    assert type(signin) is dict
    assert signin["state"] == state
    assert accounts.CODE.encode() not in frame
    return event


def test_live_claude_events_and_scalar_code_cancel_share_original_paired_portal(  # noqa: PLR0915 -- One actual stream across scalar writes and retirement.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Follow one real stream through writes and retirement.
        async with reads.http_data(tmp_path, monkeypatch) as owner:
            runtime = resource_runtime(owner)
            value = replace(owner, application=app._framework(runtime))
            native = value.native
            runner = native.runtime.attach(1131, hello(), Channel(native.journal))
            browser = Browser()
            task = None
            try:
                cookie, csrf = await value.pair()
                account = native.account
                started = await write(value, cookie, csrf, f"/accounts/{account}/signin")
                assert started.status == 200
                session: object = json.loads(started.body)["session_id"]
                assert type(session) is str
                route = f"{reads.PATH}?account_id={account}&session_id={session}&stream=signin"
                unpaired = await reads.exchange(value.application, route)
                assert unpaired.status == 403
                malformed = await reads.exchange(
                    value.application, route + "&stream=signin", cookie=cookie
                )
                assert malformed.status == 400
                other = session[:-1] + ("1" if session.endswith("0") else "0")
                async with asyncio.timeout(_WAIT):
                    wrong_session = await reads.exchange(
                        value.application,
                        route.replace(session, other),
                        cookie=cookie,
                        delivery=reads.ASGIHooks(receive=Browser().receive),
                    )
                assert wrong_session.status == 503
                assert accounts.ALLOWED_URL.encode() not in wrong_session.body
                task = asyncio.create_task(
                    reads.exchange(
                        value.application,
                        route.replace("stream=signin", "%73tream=%73ignin"),
                        cookie=cookie,
                        delivery=reads.ASGIHooks(receive=browser.receive, send=browser.send),
                    )
                )
                async with asyncio.timeout(_WAIT):
                    first = await read_event(browser, 0, SignInState.STARTING)
                    assert first["account_id"] == account
                    assert first["session_id"] == session
                    assert first["code_submissions"] == 0
                    assert task in runtime._stream_operations
                    assert runtime._operation is None
                    native.runtime.signin_event(runner, accounts.event(session, account))
                    prompt = await read_event(browser, 1, SignInState.WAITING_USER)
                    assert prompt["request_id"] == first["request_id"]
                    assert prompt["terminal"] is False
                    assert prompt["code_submissions"] == 0
                    assert accounts.ALLOWED_URL.encode() in browser.messages[-1]["body"]

                    code = json.dumps({"code": accounts.CODE}).encode("ascii")
                    submitted = await write(value, cookie, csrf, f"/signin/{session}/code", code)
                    assert submitted.status == 200
                    submitted_event = await read_event(browser, 2, SignInState.CODE_SUBMITTED)
                    assert submitted_event["code_submissions"] == 0
                    # The old runner challenge can still be in flight after the local queue ACK.
                    native.runtime.signin_event(runner, accounts.event(session, account))
                    old_prompt = await read_event(browser, 3, SignInState.WAITING_USER)
                    assert old_prompt["code_submissions"] == 0
                    native.runtime.signin_event(
                        runner,
                        accounts.event(
                            session,
                            account,
                            state=SignInState.CODE_SUBMITTED,
                            url=None,
                            needs_paste=False,
                        ),
                    )
                    confirmed = await read_event(browser, 4, SignInState.CODE_SUBMITTED)
                    assert confirmed["code_submissions"] == 1
                    native.runtime.signin_event(runner, accounts.event(session, account))
                    retry = await read_event(browser, 5, SignInState.WAITING_USER)
                    assert retry["terminal"] is False
                    assert retry["code_submissions"] == 1
                    cancelled = await write(value, cookie, csrf, f"/signin/{session}/cancel")
                    assert cancelled.status == 200
                    ended = await read_event(browser, 6, SignInState.CANCELLED)
                    assert ended["terminal"] is True
                    assert ended["code_submissions"] == 1
                    latest = browser.messages[-1]
                    assert latest["more_body"] is False
                    assert accounts.ALLOWED_URL.encode() not in latest["body"]
                    response = await task
                assert response.status == 200
                assert response.headers[b"content-type"] == b"text/event-stream"
                assert response.headers[b"cache-control"] == b"no-store"
                assert native.client._signin_channel is None
                assert not runtime._stream_operations
            finally:
                browser.disconnected.set()
                if task is not None:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                try:
                    await runtime.close()
                finally:
                    await native.runtime.close()

    asyncio.run(run())


def test_claude_read_opt_in_returns_provider_wide_quota_without_rewriting_v1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            native = value.native
            now = native.runtime.clock.now_utc_ns()
            native.journal.append(
                ProviderStateRecord(
                    provider_id=P,
                    account_id=None,
                    at_utc_ns=now,
                    previous=None,
                    state=ProviderBookState.QUOTA,
                    until_utc_ns=None,
                    disabled_reason=None,
                    cause=BrainReason.QUOTA_EXHAUSTED,
                    consecutive_faults=0,
                )
            )
            target = f"{reads.PATH}?account_id={native.account}"
            legacy = await reads.exchange(value.application, target, cookie=cookie)
            scoped = await reads.exchange(
                value.application, target + "&projection=private-portal%2Fv2", cookie=cookie
            )
            assert legacy.status == 200
            assert scoped.status == 200
            assert scoped.headers[b"cache-control"] == b"no-store"
            view = json.loads(legacy.body)
            envelope = json.loads(scoped.body)
            assert set(envelope) == {"projection", "view", "provider_state"}
            assert envelope["projection"] == "private-portal/v2"
            assert envelope["view"] == view
            assert "provider_state" not in view
            assert envelope["provider_state"]["state"] == ProviderBookState.QUOTA
            assert envelope["provider_state"]["until_utc_ns"] is None

    asyncio.run(run())


@asynccontextmanager
async def _scoped_stream(
    tmp_path: Path, patch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[reads.HTTPData, app._Runtime, str, str, str]]:
    async with reads.http_data(tmp_path, patch) as owner:
        portal = resource_runtime(owner)
        value = replace(owner, application=app._framework(portal))
        native = value.native
        native.runtime.attach(1131, hello(), Channel(native.journal))
        try:
            cookie, csrf = await value.pair()
            account = native.account
            start = await write(value, cookie, csrf, f"/accounts/{account}/signin")
            assert start.status == 200
            session: object = json.loads(start.body)["session_id"]
            assert type(session) is str
            route = f"{reads.PATH}?account_id={account}&session_id={session}&stream=signin"
            yield value, portal, cookie, csrf, route
        finally:
            try:
                await portal.close()
            finally:
                await native.runtime.close()


async def _add_account(value: reads.HTTPData, cookie: str, csrf: str) -> None:
    reply = await write(value, cookie, csrf, "/accounts", b'{"plan":"CLAUDE_PRO"}')
    assert reply.status == 200
    assert json.loads(reply.body)["state"] == "APPLIED"


def _assert_stream_retired(value: reads.HTTPData, portal: app._Runtime) -> None:
    assert not value.native.service._writers
    assert value.native.client._signin_channel is None
    assert not portal._stream_operations


@pytest.mark.parametrize("retirement", ["disconnect", "revoke", "cancel", "core-close"])
def test_private_signin_stream_physically_retires_on_real_lifetime_boundaries(  # noqa: PLR0915 -- One live owner through the chosen disposal boundary.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, retirement: str
) -> None:
    async def run() -> None:
        async with _scoped_stream(tmp_path, monkeypatch) as (value, portal, cookie, csrf, route):
            current_cookie, current_csrf = cookie, csrf
            service = value.native.service
            retire_waits = service._retire_signin_waits
            settled: list[tuple[bool, bool]] = []

            async def observe_waits(
                disconnect: asyncio.Task[bytes], changed: asyncio.Task[bool] | None
            ) -> None:
                await retire_waits(disconnect, changed)
                settled.append((disconnect.done(), changed is not None and changed.done()))

            monkeypatch.setattr(service, "_retire_signin_waits", observe_waits)
            browser = Browser()
            task = asyncio.create_task(
                reads.exchange(
                    value.application,
                    route,
                    cookie=cookie,
                    delivery=reads.ASGIHooks(receive=browser.receive, send=browser.send),
                )
            )
            try:
                async with asyncio.timeout(_WAIT):
                    await read_event(browser, 0, SignInState.STARTING)
                    assert value.native.client._signin_channel is not None
                    assert task in portal._stream_operations
                    await _add_account(value, cookie, csrf)
                    sent = len(browser.messages)
                    if retirement == "disconnect":
                        browser.disconnected.set()
                        assert (await task).status == 200
                    elif retirement == "revoke":
                        record = value.custody.records()[0]
                        assert value.custody.revoke(record.token_digest)
                        with pytest.raises(AdmissionRefusedError):
                            await task
                    elif retirement == "cancel":
                        task.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await task
                    else:
                        await service.close()
                        with pytest.raises(core.PortalCoreRefusedError):
                            await task
                    await _retired(value)
                    assert (True, True) in settled
                    _assert_stream_retired(value, portal)
                    assert len(browser.messages) == sent
                    if retirement == "revoke":
                        denied = await reads.exchange(value.application, route, cookie=cookie)
                        assert denied.status == 403
                        current_cookie, current_csrf = await value.pair()
                    if retirement != "core-close":
                        await _add_account(value, current_cookie, current_csrf)
            finally:
                browser.disconnected.set()
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["peer", "scope", "sequence", "terminal-trailing-data"])
def test_first_private_signin_event_refuses_bad_native_boundary_before_sse_headers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def run() -> None:
        async with _scoped_stream(tmp_path, monkeypatch) as (value, _portal, cookie, csrf, route):
            service = value.native.service
            send_native = service._signin_send
            native_peer = core._peer
            sent: list[str] = []

            def wrong_peer(
                writer: asyncio.StreamWriter, endpoint: core._Endpoint
            ) -> tuple[object, ...]:
                # Change the expected UID only after the actual endpoint has opened.
                # The original peer query still obtains the actual kernel credentials.
                with monkeypatch.context() as peer_patch:
                    peer_patch.setattr(core, "_CORE_UID", core._CORE_UID + 1)
                    return native_peer(writer, endpoint)

            async def wrong_event(
                writer: asyncio.StreamWriter,
                native: PeerSocket,
                identity: PeerIdentity,
                event: aw.AdminSignInEventV2 | aw.AdminRefusedV2,
            ) -> bool:
                assert isinstance(event, aw.AdminSignInEventV2)
                if fault == "scope":
                    other = event.session_id[:-1] + ("1" if event.session_id.endswith("0") else "0")
                    event = event.model_copy(
                        update={"session_id": other, "signin": None, "terminal": True}
                    )
                elif fault == "sequence":
                    event = event.model_copy(update={"sequence": event.sequence + 1})
                else:
                    event = event.model_copy(update={"signin": None, "terminal": True})
                delivered = await send_native(writer, native, identity, event)
                if delivered and fault == "terminal-trailing-data":
                    writer.write(b"X")
                    await writer.drain()
                sent.append(fault)
                return delivered

            async with asyncio.timeout(_WAIT):
                with monkeypatch.context() as patch:
                    patch.setattr(service, "_signin_send", wrong_event)
                    if fault == "peer":
                        patch.setattr(core, "_peer", wrong_peer)
                    refused = await reads.exchange(
                        value.application,
                        route,
                        cookie=cookie,
                        delivery=reads.ASGIHooks(receive=Browser().receive),
                    )
                assert refused.status == 503
                assert refused.body == PUBLIC_REFUSAL
                assert refused.headers[b"content-type"] == b"application/json"
                await _retired(value)
                assert sent == ([] if fault == "peer" else [fault])
                assert value.native.client._signin_channel is None
                assert not service._writers
                await _add_account(value, cookie, csrf)

    asyncio.run(run())


def test_paired_private_v2_reports_original_auth_method_result_as_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        status_root = status_data.provision_owned_status_files(tmp_path, monkeypatch)
        async with reads.http_data(tmp_path, monkeypatch) as value:
            native = value.native
            status_owner, _controller = status_data.bind_owner(
                native.runtime, accounts.model_base(), native.files, status_root
            )
            channel = Channel(native.journal)
            # portal_case borrows the original ManualClock constructed by native.owners.
            clock = cast("ManualClock", native.runtime.clock)
            try:
                cookie, csrf = await value.pair()
                connected = await status_owner.connect(channel, account=native.account)
                await native.runtime.start()
                job = connected.probe(clock)
                pending = native.runtime.submit(job)
                async with asyncio.timeout(_WAIT):
                    dispatched = await channel.sent.get()
                    assert dispatched.verb is LinkVerb.PROBE_CANARY
                    assert dispatched.body == job.request
                    result = connected.answer(
                        clock,
                        job,
                        outcome=CallOutcome.ABSTAIN,
                        reason=BrainReason.AUTH_METHOD_REFUSED,
                        output_json=None,
                        output_sha256=None,
                    )
                    receipt = native.runtime.receive(connected.session, result)
                    assert receipt is not None
                    assert receipt is await pending
                assert receipt.result.reason is BrainReason.AUTH_METHOD_REFUSED
                state = native.runtime.book.state_record(P, native.account)
                assert state is not None
                assert state.state is ProviderBookState.DISABLED
                assert state.disabled_reason is DisabledReason.AUTH_METHOD
                assert state.cause is BrainReason.AUTH_METHOD_REFUSED
                assert any(entry.record == state for entry in native.journal.replay())
                before = value.observation()
                reply = await reads.exchange(
                    value.application,
                    f"{reads.PATH}?account_id={native.account}&projection=private-portal%2Fv2",
                    cookie=cookie,
                )
                assert reply.status == 200
                assert reply.headers[b"cache-control"] == b"no-store"
                envelope = json.loads(reply.body)
                account = next(
                    row
                    for row in envelope["view"]["accounts"]
                    if row["account_id"] == native.account
                )
                assert account["last_state"] == {
                    "state": state.state,
                    "display": ProviderDisplay.UNAVAILABLE,
                    "at_utc_ns": state.at_utc_ns,
                    "cause": state.cause,
                    "until_utc_ns": state.until_utc_ns,
                    "disabled_reason": state.disabled_reason,
                }
                assert value.observation() == before
                assert csrf.encode() not in reply.body
                assert accounts.CODE.encode() not in reply.body
                assert accounts.ALLOWED_URL.encode() not in reply.body
            finally:
                await native.runtime.close()

    asyncio.run(run())
