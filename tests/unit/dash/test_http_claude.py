"""Paired Claude controls over the original ASGI, native Core, and journal owners."""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import test_admin_accounts as accounts
from tests.unit.brain.test_admin import rows
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import Channel, hello
from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_http_disable import HEADERS, PUBLIC_REFUSAL
from trader_dash import core
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import VendorPlan
from trader_domain.brain_records import AdminVerb
from trader_domain.brain_wire import LinkVerb, SignInState
from trader_domain.portal_devices import token_digest

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from trader.sys.service.server import PeerIdentity, PeerSocket

pytestmark = reads.pytestmark


async def write(
    value: reads.HTTPData,
    cookie: str,
    csrf: str,
    path: str,
    body: bytes = b"{}",
    *,
    method: str = "POST",
) -> reads.Result:
    return await reads.exchange(
        value.application,
        reads.PATH + path,
        method=method,
        cookie=cookie,
        body=body,
        headers=(*HEADERS, (b"x-trader-csrf", csrf.encode("ascii"))),
    )


def test_account_add_is_a_native_human_write_and_unavailable_controls_stay_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            plan = b'{"plan":"CLAUDE_PRO"}'
            native = value.native
            before = native.journal.tip
            wrong_plan = await write(value, cookie, csrf, "/accounts", b'{"plan":"CHATGPT_PLUS"}')
            assert wrong_plan.status == 400
            assert native.journal.tip == before
            added = await write(value, cookie, csrf, "/accounts", plan)
            assert added.status == 200
            assert added.headers[b"cache-control"] == b"no-store"
            body = json.loads(added.body)
            account: object = body["account_id"]
            assert type(account) is str
            assert account != native.account
            assert (body["provider_id"], body["action"], body["state"]) == (
                P,
                AdminVerb.ACCOUNT_ADD,
                "APPLIED",
            )
            record = rows(native.journal)[-1]
            assert (record.actor, record.device_id, record.account_id) == (
                "HUMAN",
                token_digest(cookie.split("=", 1)[1]),
                account,
            )
            assert getattr(record, "plan", None) is VendorPlan.CLAUDE_PRO
            snapshot = await reads.exchange(
                value.application, f"{reads.PATH}?account_id={account}", cookie=cookie
            )
            assert snapshot.status == 200
            view = json.loads(snapshot.body)
            assert view["dispatch_capability"] == "UNVERIFIED"
            terms = view["accounts"][0]["terms"]
            assert terms["source"]
            assert terms["checked_utc"]
            assert type(terms["warn"]) is bool
            assert terms["status"] is not None

            active = native.account
            settings = json.dumps({"if_settings_sha256": native.files.current_digest}).encode()
            enabled = await write(value, cookie, csrf, "/enable", settings)
            assert enabled.status == 200
            assert json.loads(enabled.body)["state"] == "CURRENT"

            unchanged = native.journal.tip
            refused = await write(
                value, cookie, csrf, f"/accounts/{active}/activate", b'{"switch_reason":"OTHER"}'
            )
            assert refused.status == 409
            assert refused.body == PUBLIC_REFUSAL
            for path, method, supplied in (
                ("/test", "POST", settings),
                (f"/accounts/{account}/signin", "POST", b"{}"),
                (f"/accounts/{account}/signout", "POST", b"{}"),
                (f"/accounts/{account}", "DELETE", b"{}"),
            ):
                reply = await write(value, cookie, csrf, path, supplied, method=method)
                assert reply.status == 409
                assert json.loads(reply.body) == {"error": "UNAVAILABLE"}
            assert native.journal.tip == unchanged

    asyncio.run(run())


def test_claude_scoped_signin_and_single_use_challenge_code_remain_private(  # noqa: PLR0915 -- One owned sign-in session through cancellation and cleanup.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- One original sign-in session through cleanup.
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            native = value.native
            runtime = native.runtime
            runner = runtime.attach(1131, hello(), Channel(native.journal))
            try:
                account = native.account
                started = await write(value, cookie, csrf, f"/accounts/{account}/signin")
                assert started.status == 200
                sid: object = json.loads(started.body)["session_id"]
                assert type(sid) is str
                runtime.signin_event(runner, accounts.event(sid, account))
                selector = f"{reads.PATH}?account_id={account}&session_id={sid}"
                private = await reads.exchange(value.application, selector, cookie=cookie)
                assert private.status == 200
                assert private.headers[b"cache-control"] == b"no-store"
                assert private.headers[b"content-type"] == b"application/json"
                assert json.loads(private.body)["signin"]["state"] == SignInState.WAITING_USER
                assert json.loads(private.body)["signin"]["url"] == accounts.ALLOWED_URL
                denied = await reads.exchange(value.application, selector)
                assert denied.status == 403
                assert denied.body == PUBLIC_REFUSAL

                current_csrf = value.custody.rotate_csrf(cookie.split("=", 1)[1])
                assert current_csrf is not None
                before = native.journal.tip
                code_path = f"/signin/{sid}/code"
                # The code route has its native code bound, independent of the ordinary body cap.
                body = b" " * 1024 + json.dumps({"code": accounts.CODE}).encode()
                rejected = await write(value, cookie, csrf, code_path, body)
                assert rejected.status == 403
                assert rejected.body == PUBLIC_REFUSAL
                assert native.journal.tip == before
                for invalid_body in (
                    b'{"code":"plausible-synthetic","code":"duplicate-synthetic"}',
                    b'{"code":"bad synthetic value"}',
                    b'{"code":"plausible-synthetic","account_id":"unexpected"}',
                ):
                    invalid = await write(value, cookie, current_csrf, code_path, invalid_body)
                    assert invalid.status == 400
                    assert invalid.body == PUBLIC_REFUSAL
                    assert native.journal.tip == before
                submitted = await write(value, cookie, current_csrf, code_path, body)
                assert submitted.status == 200
                assert json.loads(submitted.body)["action"] == AdminVerb.SIGNIN_CODE
                record = rows(native.journal)[-1]
                assert record.code_chars == len(accounts.CODE)
                assert record.device_id == token_digest(cookie.split("=", 1)[1])
                assert accounts.CODE.encode() not in submitted.body
                assert accounts.CODE not in repr(record)
                relay = [
                    frame.body
                    for _owner, frame in runtime._outbox
                    if frame.verb is LinkVerb.SIGNIN_CODE
                ]
                assert len(relay) == 1
                assert getattr(relay[0], "code", None) == accounts.CODE

                cancelled = await write(value, cookie, current_csrf, f"/signin/{sid}/cancel")
                assert cancelled.status == 200
                final = await reads.exchange(value.application, selector, cookie=cookie)
                assert final.status == 200
                safe = json.loads(final.body)["signin"]
                assert safe["state"] == SignInState.CANCELLED
                assert safe["url"] is safe["user_code"] is None
                assert not safe["needs_paste"]
                assert accounts.CODE not in caplog.text
            finally:
                await runtime.close()

    asyncio.run(run())


def test_claude_native_valid_reply_without_eof_is_refused_and_retires_the_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            native = value.native
            original_frame = native.service._admin_frame
            original_reply = core._write_reply
            release = asyncio.Event()
            server_retired = asyncio.Event()
            validated = asyncio.Event()
            before = rows(native.journal)

            async def hold_open(
                frame: bytes,
                identity: PeerIdentity,
                peer: PeerSocket,
                writer: asyncio.StreamWriter,
                *,
                reader: asyncio.StreamReader | None = None,
            ) -> bool:
                try:
                    assert await original_frame(frame, identity, peer, writer, reader=reader)
                    await release.wait()
                    return True
                finally:
                    server_retired.set()

            def observe_reply(
                message: aw.AdminWriteV2 | aw.AdminActionV2 | aw.AdminSignInCodeV2,
                reply: aw.AdminReply,
            ) -> core._WriteReply:
                result = original_reply(message, reply)
                assert type(result) is aw.AdminActionStateV2
                validated.set()
                return result

            with monkeypatch.context() as fault:
                fault.setattr(native.service, "_admin_frame", hold_open)
                fault.setattr(core, "_write_reply", observe_reply)
                # The deadline is the subject. Require the valid response to arrive first.
                fault.setattr(core, "_TIMEOUT_S", 1.0)
                try:
                    refused = await write(
                        value, cookie, csrf, "/accounts", b'{"plan":"CLAUDE_PRO"}'
                    )
                    assert validated.is_set()
                    assert not release.is_set()
                    assert refused.status == 503
                    assert refused.body == PUBLIC_REFUSAL
                    assert native.client._cleanup is None
                    assert not native.client._busy
                    after = rows(native.journal)
                    assert after[:-1] == before
                    assert after[-1].verb is AdminVerb.ACCOUNT_ADD
                finally:
                    release.set()
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await server_retired.wait()

            fresh = await reads.exchange(value.application, reads.PATH, cookie=cookie)
            assert fresh.status == 200

    asyncio.run(run())
