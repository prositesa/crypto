"""One original HUMAN disable over real ASGI/Unix owners; role IDs are DATA.

These controls neither sign into a provider nor qualify native1001/1002/1003,
the installed endpoint, TLS, the launcher or a complete phase gate.
"""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.test_budget import P
from tests.unit.dash import test_http_reads as reads
from trader.sys.service.brain_admin import BrainAdmin
from trader_dash import app
from trader_dash import core as core_source
from trader_dash.security import PortalSecurity
from trader_domain import brain_adminwire as aw
from trader_domain.brain_records import AdminVerb, BrainAdminRecord
from trader_domain.clock import NS_PER_MS
from trader_domain.portal_devices import token_digest

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import FrameType

    from trader.sys.service.server import PeerIdentity, PeerSocket


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual ordinary-UID Linux DATA")
DISABLE = reads.PATH + "/disable"
PUBLIC_REFUSAL = b'{"code":"PORTAL_REQUEST_REFUSED"}'
HEADERS = (
    (b"origin", b"https://172.31.0.2:8443"),
    (b"sec-fetch-site", b"same-origin"),
    (b"content-type", b"application/json"),
)


@dataclass
class NativeTrace:
    writes: list[aw.AdminWriteV2] = field(default_factory=list)
    replies: list[aw.AdminStateV2 | aw.AdminRefusedV2] = field(default_factory=list)


@contextmanager
def original_admin_trace(value: reads.HTTPData) -> Iterator[NativeTrace]:
    """Observe original decoded Core operations; never return replacement replies."""
    previous = sys.getprofile()
    code = BrainAdmin.handle.__code__
    trace = NativeTrace()

    def observe(frame: FrameType, event: str, result: object) -> None:
        if frame.f_code is not code or frame.f_locals.get("self") is not value.native.admin:
            return
        native = frame.f_locals.get("request")
        if type(native) is aw.AdminWriteV2:
            if event == "call":
                trace.writes.append(native)
            elif event == "return" and isinstance(result, (aw.AdminStateV2, aw.AdminRefusedV2)):
                trace.replies.append(result)

    sys.setprofile(observe)
    try:
        yield trace
    finally:
        sys.setprofile(previous)
    assert sys.getprofile() is previous


def disable_body(value: reads.HTTPData) -> bytes:
    return json.dumps({"if_settings_sha256": value.native.files.current_digest}).encode("ascii")


async def disable(
    value: reads.HTTPData, cookie: str, csrf: str, *, body: bytes | None = None
) -> reads.Result:
    return await reads.exchange(
        value.application,
        DISABLE,
        method="POST",
        cookie=cookie,
        body=disable_body(value) if body is None else body,
        headers=(*HEADERS, (b"x-trader-csrf", csrf.encode("ascii"))),
    )


def test_paired_disable_uses_original_device_human_journal_and_current_noop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            token = cookie.split("=", 1)[1]
            device = value.custody.lookup(token)
            assert device is not None
            before = value.native.journal.replay()
            budget = value.native.runtime.budget.view(P)
            custody = value.custody.revision()
            with original_admin_trace(value) as trace:
                reply = await disable(value, cookie, csrf)
                state = aw.AdminStateV2.model_validate_json(reply.body, strict=True)
                after = value.native.journal.replay()
                again = await disable(value, cookie, csrf)
                current = aw.AdminStateV2.model_validate_json(again.body, strict=True)
            assert reply.status == again.status == 200
            assert state.state == "APPLIED"
            assert current.state == "CURRENT"
            assert len(after) == len(before) + 1
            entry = after[-1]
            assert type(entry.record) is BrainAdminRecord
            assert entry.record.actor == "HUMAN"
            assert entry.record.verb is AdminVerb.PROVIDER_DISABLE
            assert entry.record.device_id == device.token_digest
            assert entry.record.provider_id is P
            assert entry.record.after_sha256 == value.native.files.current_digest
            assert state.journal_hash == entry.record_hash
            assert state.settings_sha256 == current.settings_sha256
            assert value.native.journal.replay() == after
            assert P not in value.native.runtime.settings.enabled
            assert value.native.runtime.budget.view(P) == budget
            assert value.custody.revision() == custody
            assert len(trace.writes) == len(trace.replies) == 2
            assert all(row.device_id == device.token_digest for row in trace.writes)
            assert all(row.verb is AdminVerb.PROVIDER_DISABLE for row in trace.writes)
            assert all(row.provider_id is P and row.changes == () for row in trace.writes)
            assert trace.writes[0].request_id != trace.writes[1].request_id
            assert reply.headers[b"cache-control"] == b"no-store"
            assert b"set-cookie" not in reply.headers
            assert csrf.encode() not in reply.body
            assert token.encode() not in reply.body
            assert value.native.client._cleanup is None
            assert not value.native.client._busy

    asyncio.run(run())


def test_stale_precondition_is_original_refusal409_without_retry_or_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            before = value.observation()
            assert value.native.files.current_digest != "0" * 64
            with original_admin_trace(value) as trace:
                reply = await disable(
                    value, cookie, csrf, body=json.dumps({"if_settings_sha256": "0" * 64}).encode()
                )
            assert reply.status == 409
            assert reply.body == PUBLIC_REFUSAL
            assert value.observation() == before
            assert len(trace.writes) == len(trace.replies) == 1
            assert type(trace.replies[0]) is aw.AdminRefusedV2
            assert trace.replies[0].code == "STALE_SETTINGS"
            assert trace.replies[0].request_id == trace.writes[0].request_id
            assert b"STALE_SETTINGS" not in reply.body
            healthy = await reads.exchange(value.application, cookie=cookie)
            assert healthy.status == 200

    asyncio.run(run())


@pytest.mark.parametrize(
    ("fault", "status"),
    [
        ("missing_cookie", 403),
        ("missing_csrf", 403),
        ("wrong_csrf", 403),
        ("revoked", 403),
        ("rotated", 403),
        ("idle", 403),
        ("host", 400),
        ("origin", 403),
        ("fetch", 403),
        ("media", 415),
        ("method", 405),
    ],
)
def test_disable_requires_actual_current_cookie_hash_and_original_write_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str, status: int
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            token = cookie.split("=", 1)[1]
            headers = list(HEADERS)
            if fault == "revoked":
                value.custody.revoke(token_digest(token))
            elif fault == "rotated":
                assert value.custody.rotate_csrf(token) is not None
            elif fault == "idle":
                value.clock.advance_ns(value.custody._policy.device_idle_ms * NS_PER_MS)
            if fault != "missing_csrf":
                headers.append(
                    (b"x-trader-csrf", ("wrong" if fault == "wrong_csrf" else csrf).encode())
                )
            if fault == "host":
                headers.append((b"host", b"foreign.invalid:8443"))
            changes = {"origin": b"origin", "fetch": b"sec-fetch-site", "media": b"content-type"}
            if fault in changes:
                key = changes[fault]
                headers = [(name, b"foreign" if name == key else data) for name, data in headers]
            before = value.observation()
            with original_admin_trace(value) as trace:
                reply = await reads.exchange(
                    value.application,
                    DISABLE,
                    method="GET" if fault == "method" else "POST",
                    cookie=None if fault == "missing_cookie" else cookie,
                    body=disable_body(value),
                    headers=tuple(headers),
                )
            assert reply.status == status
            assert reply.body == PUBLIC_REFUSAL
            assert trace.writes == []
            assert trace.replies == []
            assert value.observation() == before

    asyncio.run(run())


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"{}",
        b'{"if_settings_sha256":null}',
        b'{"if_settings_sha256":123}',
        b'{"if_settings_sha256":"UPPERCASE"}',
        b'{"if_settings_sha256":"bad","if_settings_sha256":"bad"}',
        b'{"if_settings_sha256":"bad","device_id":"caller"}',
        b'{"if_settings_sha256":"bad","changes":[]}',
    ],
)
def test_disable_body_is_one_strict_precondition_without_caller_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: bytes
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            before = value.observation()
            with original_admin_trace(value) as trace:
                reply = await disable(value, cookie, csrf, body=body)
            assert reply.status == 400
            assert reply.body == PUBLIC_REFUSAL
            assert trace.writes == []
            assert value.observation() == before

    asyncio.run(run())


@pytest.mark.parametrize("change", ["revoke", "rotate", "expire"])
def test_actual_connection_return_rechecks_device_before_first_native_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            token = cookie.split("=", 1)[1]
            before = value.native.journal.replay()
            code = asyncio.open_unix_connection.__code__
            admin_code = BrainAdmin.handle.__code__
            previous = sys.getprofile()
            observed: list[str] = []
            writes: list[aw.AdminWriteV2] = []

            def at_connection_return(frame: FrameType, event: str, result: object) -> None:
                native = frame.f_locals.get("request")
                if (
                    frame.f_code is admin_code
                    and event == "call"
                    and type(native) is aw.AdminWriteV2
                ):
                    writes.append(native)
                if event != "return" or frame.f_code is not code or type(result) is not tuple:
                    return
                if observed:
                    return
                observed.append("ORIGINAL_CONNECT_RETURN")
                if change == "revoke":
                    value.custody.revoke(token_digest(token))
                elif change == "rotate":
                    assert value.custody.rotate_csrf(token) is not None
                else:
                    value.clock.advance_ns(value.custody._policy.device_idle_ms * NS_PER_MS)

            sys.setprofile(at_connection_return)
            try:
                reply = await disable(value, cookie, csrf)
            finally:
                sys.setprofile(previous)
            assert observed == ["ORIGINAL_CONNECT_RETURN"]
            assert writes == []
            assert reply.status == 403
            assert value.native.journal.replay() == before
            assert P in value.native.runtime.settings.enabled
            assert value.native.client._cleanup is None
            assert not value.native.client._busy
            assert sys.getprofile() is previous

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["disconnect", "cancel"])
def test_lost_reply_after_actual_human_effect_never_retries_or_refunds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            before = value.native.journal.replay()
            budget = value.native.runtime.budget.view(P)
            code = BrainAdmin.handle.__code__
            previous = sys.getprofile()
            observed: list[str] = []
            writes: list[aw.AdminWriteV2] = []

            def after_effect(frame: FrameType, event: str, result: object) -> None:
                native = frame.f_locals.get("request")
                if frame.f_code is code and event == "call" and type(native) is aw.AdminWriteV2:
                    writes.append(native)
                if (
                    event != "return"
                    or frame.f_code is not code
                    or type(result) is not aw.AdminStateV2
                ):
                    return
                if result.state != "APPLIED" or observed:
                    return
                observed.append("ACTUAL_HUMAN_APPLIED")
                if fault == "cancel":
                    task = value.native.client._operation
                    assert task is not None
                    task.cancel()
                else:
                    caller = frame.f_back
                    assert caller is not None
                    writer = caller.f_locals["writer"]
                    assert isinstance(writer, asyncio.StreamWriter)
                    writer.close()

            sys.setprofile(after_effect)
            try:
                if fault == "cancel":
                    with pytest.raises(asyncio.CancelledError):
                        await disable(value, cookie, csrf)
                else:
                    reply = await disable(value, cookie, csrf)
                    assert reply.status == 503
                    assert reply.body == PUBLIC_REFUSAL
            finally:
                sys.setprofile(previous)
            after = value.native.journal.replay()
            assert observed == ["ACTUAL_HUMAN_APPLIED"]
            assert len(writes) == 1
            assert len(after) == len(before) + 1
            assert type(after[-1].record) is BrainAdminRecord
            assert after[-1].record.verb is AdminVerb.PROVIDER_DISABLE
            assert P not in value.native.runtime.settings.enabled
            assert value.native.runtime.budget.view(P) == budget
            assert value.native.client._cleanup is None
            assert not value.native.client._busy
            assert sys.getprofile() is previous

    asyncio.run(run())


def test_send_primary_survives_current_write_refusal_after_real_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            before = value.native.journal.replay()
            primary = LookupError("synthetic disable send DATA")

            async def failed_send(_message: object) -> None:
                value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                raise primary

            with pytest.raises(LookupError, match="synthetic disable send DATA") as caught:
                await reads.exchange(
                    value.application,
                    DISABLE,
                    method="POST",
                    cookie=cookie,
                    body=disable_body(value),
                    headers=(*HEADERS, (b"x-trader-csrf", csrf.encode())),
                    delivery=failed_send,
                )
            assert caught.value is primary
            assert "PORTAL_ADMISSION_REVOKED_DURING_EFFECT" in primary.__notes__
            assert len(value.native.journal.replay()) == len(before) + 1
            assert P not in value.native.runtime.settings.enabled
            assert value.native.client._cleanup is None

    asyncio.run(run())


@pytest.mark.parametrize("target", ["_ordinary", "_cookie", "_call", "paired_write", "wire"])
def test_changed_write_source_has_zero_foreign_calls_and_no_native_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            calls: list[str] = []

            def foreign(*_args: object, **_kwargs: object) -> None:
                calls.append("FOREIGN_DATA")

            before = value.observation()
            with monkeypatch.context() as mutation:
                if target == "wire":
                    mutation.setattr(aw, "encode_request", foreign)
                else:
                    mutation.setattr(PortalSecurity, target, foreign)
                reply = await disable(value, cookie, csrf)
            assert reply.status == 503
            assert calls == []
            assert value.observation() == before
            healthy = await reads.exchange(value.application, cookie=cookie)
            assert healthy.status == 200

    asyncio.run(run())


def test_finite_two_role_data_restores_original_parent_tuple_in_nested_owners(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        original = app._SOURCES
        first, second = tmp_path / "first", tmp_path / "second"
        first.mkdir(mode=0o700)
        second.mkdir(mode=0o700)
        async with reads.http_data(first, monkeypatch):
            parent = app._SOURCES
            async with reads.http_data(second, monkeypatch):
                app._sources()
                rows = [
                    row.name
                    for row, canonical in zip(app._SOURCES, original, strict=True)
                    if row is not canonical
                ]
                assert rows == ["read", "disable", "health"]
            assert app._SOURCES is parent
            app._sources()
        assert app._SOURCES is original
        assert core_source._PORTAL_UID == 1002
        app._sources()

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["empty", "replaced"])
def test_original_write_scope_closure_cell_cannot_adopt_a_foreign_body(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            closure = PortalSecurity.paired_write.__closure__
            assert closure is not None
            assert len(closure) == 1
            cell = closure[0]
            original = cell.cell_contents
            calls: list[str] = []

            def foreign(*_args: object, **_kwargs: object) -> None:
                calls.append("FOREIGN_SCOPE_DATA")

            before = value.observation()
            try:
                if fault == "empty":
                    del cell.cell_contents
                else:
                    cell.cell_contents = foreign
                reply = await disable(value, cookie, csrf)
            finally:
                cell.cell_contents = original
            assert reply.status == 503
            assert reply.body == PUBLIC_REFUSAL
            assert calls == []
            assert value.observation() == before
            app._sources()

    asyncio.run(run())


@pytest.mark.parametrize("outcome", ["applied", "refused"])
def test_reply_origin_changed_during_real_cleanup_never_serializes_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            before = value.native.journal.replay()
            budget = value.native.runtime.budget.view(P)
            close_code = core_source._close_exchange.__code__
            admin_code = BrainAdmin.handle.__code__
            previous = sys.getprofile()
            observed: list[str] = []
            writes: list[aw.AdminWriteV2] = []
            original_refused = aw.AdminRefusedV2

            class ForeignReply:
                pass

            with monkeypatch.context() as mutation:

                def during_cleanup(frame: FrameType, event: str, _result: object) -> None:
                    native = frame.f_locals.get("request")
                    if (
                        frame.f_code is admin_code
                        and event == "call"
                        and type(native) is aw.AdminWriteV2
                    ):
                        writes.append(native)
                    if event == "call" and frame.f_code is close_code and not observed:
                        observed.append("ORIGINAL_CLEANUP_TASK")
                        mutation.setattr(aw, "AdminRefusedV2", ForeignReply)

                body = (
                    disable_body(value)
                    if outcome == "applied"
                    else json.dumps({"if_settings_sha256": "0" * 64}).encode()
                )
                sys.setprofile(during_cleanup)
                try:
                    reply = await disable(value, cookie, csrf, body=body)
                finally:
                    sys.setprofile(previous)
            assert aw.AdminRefusedV2 is original_refused
            assert observed == ["ORIGINAL_CLEANUP_TASK"]
            assert len(writes) == 1
            assert reply.status == 503
            assert reply.body == PUBLIC_REFUSAL
            assert len(value.native.journal.replay()) == len(before) + (
                1 if outcome == "applied" else 0
            )
            assert value.native.runtime.budget.view(P) == budget
            assert value.native.client._cleanup is None
            restored = await disable(value, cookie, csrf)
            native_reply = aw.AdminStateV2.model_validate_json(restored.body, strict=True)
            assert restored.status == 200
            assert native_reply.state == ("CURRENT" if outcome == "applied" else "APPLIED")
            assert len(value.native.journal.replay()) == len(before) + 1
            assert sys.getprofile() is previous

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["correlation", "version", "family", "extra", "truncated"])
def test_native_reply_family_correlation_and_eof_are_required_before_http_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            query = value.native.query()
            view = await value.native.client.read(query)
            before = value.observation()
            frames: list[aw.AdminWriteV2] = []

            async def altered_reply(
                frame: bytes,
                _identity: PeerIdentity,
                _native: PeerSocket,
                writer: asyncio.StreamWriter,
            ) -> bool:
                """Negative server DATA only; never invoke a replacement HUMAN effect."""
                message = aw.decode_request(frame)
                assert type(message) is aw.AdminWriteV2
                frames.append(message)
                if fault == "family":
                    response: aw.AdminReply = aw.AdminPortalStateV2(
                        v=2,
                        request_id=message.request_id,
                        verb="brain.reply",
                        projection="private-portal/v1",
                        query=query,
                        view=view,
                    )
                elif fault == "version":
                    response = aw.AdminRefused(
                        v=1,
                        request_id=message.request_id,
                        verb="brain.refused",
                        code="STALE_SETTINGS",
                    )
                else:
                    response = aw.AdminRefusedV2(
                        v=2,
                        request_id="wrong" if fault == "correlation" else message.request_id,
                        verb="brain.refused",
                        code="STALE_SETTINGS",
                    )
                encoded = aw.encode_reply(response)
                if fault == "extra":
                    encoded += b"X"
                elif fault == "truncated":
                    encoded = encoded[:-1]
                writer.write(encoded)
                await writer.drain()
                return True

            with monkeypatch.context() as mutation:
                mutation.setattr(value.native.service, "_admin_frame", altered_reply)
                reply = await disable(value, cookie, csrf)
            assert reply.status == 503
            assert reply.body == PUBLIC_REFUSAL
            assert len(frames) == 1
            assert value.observation() == before
            assert value.native.client._cleanup is None
            assert not value.native.client._busy

    asyncio.run(run())
