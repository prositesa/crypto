"""Original Claude sign-in observation through the paired HTTP and native Core owners."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import test_admin_accounts as accounts
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import Channel, hello
from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_app import resource_runtime
from tests.unit.dash.test_http_claude import write
from tests.unit.dash.test_http_market_stream import Browser
from trader_dash import app
from trader_domain.brain_records import ProviderBookState, ProviderStateRecord
from trader_domain.brain_wire import BrainReason, SignInState

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

pytestmark = reads.pytestmark
_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


async def read_event(browser: Browser, sequence: int, state: SignInState) -> dict[str, object]:
    frame = await browser.details.get()
    assert frame.startswith(b"event: signin\ndata: ")
    assert frame.endswith(b"\n\n")
    event: object = json.loads(frame.removeprefix(b"event: signin\ndata: "))
    assert type(event) is dict
    assert event["sequence"] == sequence
    assert event["signin"]["state"] == state
    assert accounts.CODE.encode() not in frame
    return event


def test_live_claude_events_and_scalar_code_cancel_share_original_paired_portal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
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
                malformed = await reads.exchange(value.application, route + "&stream=signin", cookie=cookie)
                assert malformed.status == 400
                task = asyncio.create_task(
                    reads.exchange(
                        value.application,
                        route,
                        cookie=cookie,
                        delivery=reads.ASGIHooks(receive=browser.receive, send=browser.send),
                    )
                )
                async with asyncio.timeout(_WAIT):
                    first = await read_event(browser, 0, SignInState.STARTING)
                    assert first["account_id"] == account
                    assert first["session_id"] == session
                    assert task in runtime._stream_operations
                    assert runtime._operation is None
                    native.runtime.signin_event(runner, accounts.event(session, account))
                    prompt = await read_event(browser, 1, SignInState.WAITING_USER)
                    assert prompt["request_id"] == first["request_id"]
                    assert prompt["terminal"] is False
                    assert accounts.ALLOWED_URL.encode() in browser.messages[-1]["body"]

                    code = json.dumps({"code": accounts.CODE}).encode("ascii")
                    submitted = await write(value, cookie, csrf, f"/signin/{session}/code", code)
                    assert submitted.status == 200
                    await read_event(browser, 2, SignInState.CODE_SUBMITTED)
                    native.runtime.signin_event(runner, accounts.event(session, account))
                    retry = await read_event(browser, 3, SignInState.WAITING_USER)
                    assert retry["terminal"] is False
                    cancelled = await write(value, cookie, csrf, f"/signin/{session}/cancel")
                    assert cancelled.status == 200
                    ended = await read_event(browser, 4, SignInState.CANCELLED)
                    assert ended["terminal"] is True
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
