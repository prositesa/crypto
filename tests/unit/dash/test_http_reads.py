"""Real original ASGI/custody/Core mechanics; HTTP peer/role leaves are DATA.

No production PairUnix start is bypassed. The code issuer is the original owned
fixture operation, not an authenticated operator. The native Core Unix/peer/FD
exchange remains real; ordinary-UID tests do not qualify1002/1003 or TLS/defaults.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.test_budget import P
from tests.unit.dash import test_core as native_core
from tests.unit.dash import test_devices as device_data
from tests.unit.dash import test_security as native_security
from trader_dash import app
from trader_dash import core as core_module
from trader_dash import security as security_module
from trader_dash.core import PortalCoreClient
from trader_dash.security import MAX_BODY_BYTES, PAIR_PATH, AdmissionRefusedError
from trader_domain.brain_portal_view import BrainPortalView
from trader_domain.clock import NS_PER_MS
from trader_domain.portal_devices import token_digest

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from pathlib import Path
    from types import FrameType

    from fastapi import FastAPI
    from starlette.types import Message, Receive, Send

    from trader.sys.service.server import PeerIdentity, PeerSocket
    from trader_dash.devices import DeviceCustody
    from trader_dash.security import PortalSecurity
    from trader_domain.clock import ManualClock

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual ordinary-UID Linux DATA")
PATH = "/api/v1/brains/" + P.value
app._sources()
_HTTP_ORIGINAL_SOURCES = app._SOURCES
_HTTP_NATIVE_GETEUID = os.geteuid if sys.platform == "linux" else None


def _http_role_sources() -> tuple[app._Operation, ...]:
    """Adapt only original read/disable/health roles; not native authority proof."""
    assert _HTTP_NATIVE_GETEUID is not None
    assert os.geteuid is _HTTP_NATIVE_GETEUID
    role_data = core_module._PORTAL_UID
    assert type(role_data) is int
    assert role_data == _HTTP_NATIVE_GETEUID()
    assert core_module._CORE_UID is role_data
    operations = [
        row
        for row in _HTTP_ORIGINAL_SOURCES
        if row.owner is PortalCoreClient and row.name in ("read", "disable", "health")
    ]
    assert [row.name for row in operations] == ["read", "disable", "health"]
    adapted: dict[str, app._Operation] = {}
    for original in operations:
        role_bindings = [value for key, value in original.bindings if key == "_PORTAL_UID"]
        assert len(role_bindings) == 1
        assert type(role_bindings[0]) is int
        assert role_bindings[0] == 1002
        adapted[original.name] = replace(
            original,
            bindings=tuple(
                (binding[0], role_data) if binding[0] == "_PORTAL_UID" else binding
                for binding in original.bindings
            ),
        )
    return tuple(
        adapted[row.name] if any(row is owned for owned in operations) else row
        for row in _HTTP_ORIGINAL_SOURCES
    )


def _http_prior_sources() -> tuple[app._Operation, ...]:
    app._sources()
    prior = app._SOURCES
    if prior is _HTTP_ORIGINAL_SOURCES:
        return prior
    expected = _http_role_sources()
    assert len(prior) == len(expected)
    for actual, original, adapted in zip(prior, _HTTP_ORIGINAL_SOURCES, expected, strict=True):
        if adapted is original:
            assert actual is original
            continue
        assert type(actual) is app._Operation
        assert actual.owner is original.owner
        assert actual.name is original.name
        assert actual.raw is original.raw
        assert actual.function is original.function
        assert actual.code is original.code
        assert len(actual.bindings) == len(adapted.bindings)
        assert all(
            key == expected_key and value is expected_value
            for (key, value), (expected_key, expected_value) in zip(
                actual.bindings, adapted.bindings, strict=True
            )
        )
    return prior


@dataclass
class Result:
    messages: list[Message] = field(repr=False)

    @property
    def status(self) -> int:
        value: object = next(
            row["status"] for row in self.messages if row["type"] == "http.response.start"
        )
        assert type(value) is int
        return value

    @property
    def headers(self) -> dict[bytes, bytes]:
        return dict(
            next(row["headers"] for row in self.messages if row["type"] == "http.response.start")
        )

    @property
    def body(self) -> bytes:
        return b"".join(
            row.get("body", b"") for row in self.messages if row["type"] == "http.response.body"
        )


@dataclass
class ASGIHooks:
    """Only test transport suspension/observation, never authentication facts."""

    receive: Receive | None = None
    send: Send | None = None


async def exchange(
    application: FastAPI,
    target: str = PATH,
    *,
    method: str = "GET",
    cookie: str | None = None,
    body: bytes = b"",
    headers: tuple[tuple[bytes, bytes], ...] = (),
    delivery: Send | ASGIHooks | None = None,
) -> Result:
    path, _separator, query_text = target.partition("?")
    query = query_text.encode("ascii")
    raw_headers = [(b"host", b"172.31.0.2:8443"), *headers]
    if cookie is not None:
        raw_headers.append((b"cookie", cookie.encode("ascii")))
    sent: list[Message] = []
    consumed = False

    async def receive() -> Message:
        nonlocal consumed
        if isinstance(delivery, ASGIHooks) and delivery.receive is not None:
            return await delivery.receive()
        if consumed:
            return {"type": "http.disconnect"}
        consumed = True
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message: Message) -> None:
        if isinstance(delivery, ASGIHooks):
            if delivery.send is not None:
                await delivery.send(message)
        elif delivery is not None:
            await delivery(message)
        sent.append(message)

    await application(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method,
            "scheme": "https",
            "path": path,
            "raw_path": path.encode("ascii"),
            "root_path": "",
            "query_string": query,
            "headers": raw_headers,
            "client": ("192.168.0.100", 53000),
            "server": ("172.31.0.2", 8443),
        },
        receive,
        send,
    )
    return Result(sent)


@dataclass
class HTTPData:
    application: FastAPI
    native: native_core.PortalData
    custody: DeviceCustody
    security: PortalSecurity
    clock: ManualClock
    entropy: device_data.RandomData
    root: Path

    async def pair(self) -> tuple[str, str]:
        issued = self.custody.issue_pairing()  # Original issuance DATA, no deploy peer claim.
        reply = await exchange(
            self.application,
            PAIR_PATH,
            method="POST",
            body=json.dumps({"code": issued.code}).encode("utf-8"),
            headers=(
                (b"origin", b"https://172.31.0.2:8443"),
                (b"sec-fetch-site", b"same-origin"),
                (b"content-type", b"application/json"),
            ),
        )
        assert reply.status == 200
        assert reply.headers[b"set-cookie"].endswith(b"; HttpOnly; Secure; SameSite=Strict; Path=/")
        assert reply.headers[b"cache-control"] == b"no-store"
        cookie = reply.headers[b"set-cookie"].decode("ascii").split(";", 1)[0]
        content = json.loads(reply.body)
        assert list(content) == ["csrf"]
        csrf: object = content["csrf"]
        assert type(csrf) is str
        return cookie, csrf

    def observation(self) -> tuple[object, ...]:
        return (
            device_data._dc_files(self.root),
            self.custody.revision(),
            self.custody.records(),
            self.entropy.counter,
            self.native.journal.tip,
            self.native.files.generation,
            tuple(self.native.runtime._outbox),
            self.native.runtime.budget.view(P),
            self.native.client._cleanup,
            self.native.client._busy,
        )


@asynccontextmanager
async def http_data(tmp_path: Path, patch: pytest.MonkeyPatch) -> AsyncIterator[HTTPData]:
    prior = _http_prior_sources()
    primary: BaseException | None = None
    try:
        async with native_core.portal_case(tmp_path, patch) as core:
            try:
                with patch.context() as source_data:
                    source_data.setattr(app, "_SOURCES", _http_role_sources())
                    with native_security.owners(tmp_path) as (custody, security, clock, entropy):
                        try:
                            application = app.compose_http_app(security, core.client)
                            yield HTTPData(
                                application,
                                core,
                                custody,
                                security,
                                clock,
                                entropy,
                                tmp_path / "native-custody-DATA",
                            )
                        except BaseException as error:
                            primary = error
                            raise
            except BaseException as error:
                if primary is None:
                    primary = error
                raise
            finally:
                assert app._SOURCES is prior
    except BaseException as error:
        if primary is None:
            primary = error
            raise
        if error is primary:
            raise
        primary.add_note("HTTP_ROLE_DATA_CONTEXT_CLEANUP_FAILED")
        raise primary from None
    finally:
        try:
            app._sources()
        except BaseException:
            if primary is None:
                raise
            primary.add_note("HTTP_ROLE_DATA_SOURCE_RESTORATION_FAILED")
            raise primary from None


def test_original_paired_http_read_reaches_native_core_without_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            original = await value.native.client.read(value.native.query())
            before = value.observation()
            reply = await exchange(value.application, cookie=cookie)
            after = value.observation()
            view = BrainPortalView.model_validate_json(reply.body, strict=True)
            assert reply.status == 200
            assert reply.headers[b"cache-control"] == b"no-store"
            assert reply.headers[b"x-frame-options"] == b"DENY"
            assert not any(key.startswith(b"access-control-") for key in reply.headers)
            assert b"strict-transport-security" not in reply.headers
            assert b"set-cookie" not in reply.headers
            assert view == original
            assert view.models.available_models == "UNKNOWN"
            assert view.dispatch_capability == "UNVERIFIED"
            assert csrf.encode() not in reply.body
            assert before == after

    asyncio.run(run())


@pytest.mark.parametrize("attack", ["missing", "malformed", "duplicate", "revoked", "idle"])
def test_missing_revoked_expired_or_duplicate_cookie_refuses_before_core(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, attack: str
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            await exchange(value.application, cookie=cookie)
            candidate: str | None = cookie
            if attack == "missing":
                candidate = None
            elif attack == "malformed":
                candidate = "__Host-trader_dev=bad-DATA"
            elif attack == "duplicate":
                candidate = cookie + "; " + cookie
            elif attack == "revoked":
                value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
            else:
                value.clock.advance_ns(value.custody._policy.device_idle_ms * NS_PER_MS)
            before = value.observation()
            with core_reads(value.native.client) as calls:
                reply = await exchange(value.application, cookie=candidate)
            after = value.observation()
            assert reply.status == 403
            assert calls == []
            assert before == after
            assert b"accounts" not in reply.body
            assert len(value.security.events()) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    ("headers", "method", "expected"),
    [
        (((b"host", b"foreign-DATA"),), "GET", 400),
        (((b"sec-fetch-site", b"cross-site"),), "GET", 403),
        ((), "HEAD", 405),
        ((), "POST", 405),
    ],
)
def test_original_host_and_method_refusals_precede_private_effects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    headers: tuple[tuple[bytes, bytes], ...],
    method: str,
    expected: int,
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            before = value.observation()
            reply = await exchange(value.application, cookie=cookie, method=method, headers=headers)
            after = value.observation()
            assert reply.status == expected
            assert before == after
            assert reply.headers[b"cache-control"] == b"no-store"

    asyncio.run(run())


@pytest.mark.parametrize(
    "query",
    [
        b"unknown=x",
        b"page_size=1&page_size=2",
        b"page_size=true",
        b"provider_id=CODEX_CLI",
        b"page_size=9999999",
    ],
)
def test_closed_query_refuses_without_empty_success_or_state_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, query: bytes
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            before = value.observation()
            reply = await exchange(
                value.application, PATH + "?" + query.decode("ascii"), cookie=cookie
            )
            after = value.observation()
            healthy = await exchange(value.application, cookie=cookie)
            assert reply.status == 400
            assert before == after
            assert healthy.status == 200

    asyncio.run(run())


@pytest.mark.parametrize("target", ["security", "client"])
def test_original_operation_substitution_has_zero_foreign_calls_then_restores_healthy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            first = await exchange(value.application, cookie=cookie)
            calls: list[str] = []

            def changed(*_args: object) -> None:
                calls.append("FOREIGN_DATA")

            owner = value.security if target == "security" else value.native.client
            name = "_read_current" if target == "security" else "read"
            before = value.observation()
            with monkeypatch.context() as mutation:
                mutation.setitem(vars(owner), name, changed)
                reply = await exchange(value.application, cookie=cookie)
                after = value.observation()
            restored = await exchange(value.application, cookie=cookie)
            assert reply.status == 503
            assert calls == []
            assert before == after
            assert restored.status == 200
            assert restored.body == first.body

    asyncio.run(run())


def test_actual_revoke_at_response_start_blocks_private_body_send(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            await exchange(value.application, cookie=cookie)
            sent: list[Message] = []

            async def actual_send(message: Message) -> None:
                sent.append(message)
                if message["type"] == "http.response.start":
                    value.custody.revoke(token_digest(cookie.split("=", 1)[1]))

            with pytest.raises(AdmissionRefusedError):
                await exchange(value.application, cookie=cookie, delivery=actual_send)
            observed = (
                tuple(row["type"] for row in sent),
                value.native.client._cleanup,
                value.native.client._busy,
            )
            new_cookie, _new_csrf = await value.pair()
            healthy = await exchange(value.application, cookie=new_cookie)
            # A sent status cannot be retracted. No private BODY was sent.
            assert observed == (("http.response.start",), None, False)
            assert healthy.status == 200

    asyncio.run(run())


def test_send_primary_survives_actual_revocation_postcheck_and_restores_genuine_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            primary = LookupError("synthetic send DATA")

            async def failed_send(_message: Message) -> None:
                value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                raise primary

            with pytest.raises(LookupError, match="synthetic send DATA") as caught:
                await exchange(value.application, cookie=cookie, delivery=failed_send)
            cleanup = (value.native.client._cleanup, value.native.client._busy)
            new_cookie, _new_csrf = await value.pair()
            healthy = await exchange(value.application, cookie=new_cookie)
            assert caught.value is primary
            assert "PORTAL_READ_POSTCHECK_REFUSED" in primary.__notes__
            assert cleanup == (None, False)
            assert healthy.status == 200

    asyncio.run(run())


@pytest.mark.parametrize("attack", ["origin", "media", "oversize", "replay"])
def test_initial_pair_http_keeps_original_bootstrap_and_one_use_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, attack: str
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            issued = value.custody.issue_pairing()
            body = json.dumps({"code": issued.code}).encode("utf-8")
            origin = b"https://172.31.0.2:8443" if attack != "origin" else b"https://foreign-DATA"
            media = b"application/json" if attack != "media" else b"text/plain"
            if attack == "oversize":
                body = b"x" * (MAX_BODY_BYTES + 1)
            headers = ((b"origin", origin), (b"content-type", media))
            if attack == "replay":
                accepted = await exchange(
                    value.application, PAIR_PATH, method="POST", body=body, headers=headers
                )
                assert accepted.status == 200
            before = value.observation()
            reply = await exchange(
                value.application, PAIR_PATH, method="POST", body=body, headers=headers
            )
            after = value.observation()
            assert reply.status in (400, 403, 415)
            assert b"set-cookie" not in reply.headers
            assert issued.code.encode() not in reply.body
            assert before == after

    asyncio.run(run())


@contextmanager
def core_reads(client: PortalCoreClient) -> Iterator[list[str]]:
    previous = sys.getprofile()
    code = PortalCoreClient.read.__code__
    calls: list[str] = []

    def observe(frame: FrameType, event: str, _arg: object) -> None:
        if event == "call" and frame.f_code is code and frame.f_locals.get("self") is client:
            calls.append("ORIGINAL_CORE_READ_DATA")

    sys.setprofile(observe)
    try:
        yield calls
    finally:
        sys.setprofile(previous)
    assert sys.getprofile() is previous


def test_actual_revoke_on_original_core_completion_blocks_private_http_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            await exchange(value.application, cookie=cookie)
            previous = sys.getprofile()
            code = PortalCoreClient.read.__code__
            observed: list[str] = []

            def at_completion(frame: FrameType, event: str, result: object) -> None:
                if (
                    event == "return"
                    and frame.f_code is code
                    and frame.f_locals.get("self") is value.native.client
                    and type(result) is BrainPortalView
                    and not observed
                ):
                    observed.append("ORIGINAL_COMPLETED_CORE_READ_DATA")
                    value.custody.revoke(token_digest(cookie.split("=", 1)[1]))

            sys.setprofile(at_completion)
            try:
                reply = await exchange(value.application, cookie=cookie)
            finally:
                sys.setprofile(previous)
            cleanup = (value.native.client._cleanup, value.native.client._busy)
            new_cookie, _new_csrf = await value.pair()
            healthy = await exchange(value.application, cookie=new_cookie)
            assert observed == ["ORIGINAL_COMPLETED_CORE_READ_DATA"]
            assert reply.status == 403
            assert b"accounts" not in reply.body
            assert cleanup == (None, False)
            assert healthy.status == 200

    asyncio.run(run())


def test_actual_outstanding_read_keeps_metadata_refusals_before_busy_hold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            entered, release = asyncio.Event(), asyncio.Event()
            original = value.native.service._admin_frame

            async def pause(
                frame: bytes,
                identity: PeerIdentity,
                peer: PeerSocket,
                writer: asyncio.StreamWriter,
            ) -> bool:
                entered.set()
                await release.wait()
                return await original(frame, identity, peer, writer)

            with monkeypatch.context() as leaf:
                leaf.setattr(value.native.service, "_admin_frame", pause)
                reading = asyncio.create_task(exchange(value.application, cookie=cookie))
                try:
                    async with asyncio.timeout(5):
                        await entered.wait()
                    before = value.observation()
                    with core_reads(value.native.client) as calls:
                        malformed = await exchange(
                            value.application, cookie=cookie, headers=((b"host", b"foreign-DATA"),)
                        )
                        unpaired = await exchange(value.application)
                        busy = await exchange(value.application, cookie=cookie)
                    after = value.observation()
                finally:
                    release.set()
                    results = await asyncio.gather(reading, return_exceptions=True)
            healthy = await exchange(value.application, cookie=cookie)
            assert malformed.status == 400
            assert unpaired.status == 403
            assert busy.status == 503
            assert calls == []
            assert before == after
            assert len(results) == 1
            assert isinstance(results[0], Result)
            assert results[0].status == 200
            assert healthy.status == 200

    asyncio.run(run())


_PAIR_HEADERS = (
    (b"origin", b"https://172.31.0.2:8443"),
    (b"sec-fetch-site", b"same-origin"),
    (b"content-type", b"application/json"),
)


async def pair_body(value: HTTPData, body: bytes) -> Result:
    return await exchange(
        value.application, PAIR_PATH, method="POST", body=body, headers=_PAIR_HEADERS
    )


@pytest.mark.parametrize("target", ["_metadata", "_read_body"])
def test_initial_pair_direct_delegates_refuse_before_foreign_call_and_restore_same_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            issued = value.custody.issue_pairing()
            body = json.dumps({"code": issued.code}).encode("utf-8")
            calls: list[str] = []
            original = getattr(value.security, target)

            def changed(*args: object) -> object:
                calls.append("FOREIGN_INITIAL_DELEGATE_DATA")
                return original(*args)

            before = value.observation()
            with monkeypatch.context() as mutation:
                mutation.setitem(vars(value.security), target, changed)
                reply = await pair_body(value, body)
                after = value.observation()
            restored = await pair_body(value, body)
            assert reply.status == 503
            assert b"set-cookie" not in reply.headers
            assert b"csrf" not in reply.body
            assert calls == []
            assert before == after
            assert restored.status == 200
            assert b"set-cookie" in restored.headers

    asyncio.run(run())


def test_genuine_code_cannot_be_substituted_for_malformed_body_by_instance_parser(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            issued = value.custody.issue_pairing()
            calls: list[str] = []

            def changed(*_args: object) -> dict[str, object]:
                calls.append("FOREIGN_CODE_PARSER_DATA")
                return {"code": issued.code}

            before = value.observation()
            with monkeypatch.context() as mutation:
                mutation.setitem(vars(value.security), "_read_body", changed)
                reply = await pair_body(value, issued.code.encode("ascii"))
                after = value.observation()
            restored = await pair_body(value, json.dumps({"code": issued.code}).encode("utf-8"))
            assert reply.status == 503
            assert calls == []
            assert before == after
            assert b"set-cookie" not in reply.headers
            assert restored.status == 200

    asyncio.run(run())


def _raw_code_body(raw: bytes, _keys: frozenset[str]) -> dict[str, object]:
    return {"code": raw.decode("ascii")}


def test_declared_json_body_code_refuses_before_call_and_before_native_pair_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            issued = value.custody.issue_pairing()
            function = security_module._body
            code, changed = function.__code__, _raw_code_body.__code__
            namespace = function.__globals__
            previous = sys.getprofile()
            calls: list[str] = []

            def observe(frame: FrameType, event: str, _arg: object) -> None:
                if event == "call" and frame.f_code is changed and frame.f_globals is namespace:
                    calls.append("FOREIGN_JSON_CODE_DATA")

            before = value.observation()
            function.__code__ = changed
            sys.setprofile(observe)
            try:
                reply = await pair_body(value, issued.code.encode("ascii"))
                after = value.observation()
            finally:
                sys.setprofile(previous)
                function.__code__ = code
            restored = await pair_body(value, json.dumps({"code": issued.code}).encode("utf-8"))
            assert function is security_module._body
            assert function.__code__ is code
            assert sys.getprofile() is previous
            assert reply.status == 503
            assert calls == []
            assert before == after
            assert b"set-cookie" not in reply.headers
            assert restored.status == 200

    asyncio.run(run())


def test_declared_json_hook_namespace_refuses_before_foreign_call_and_restores_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            issued = value.custody.issue_pairing()
            body = json.dumps({"code": issued.code}).encode("utf-8")
            original = security_module._pairs
            calls: list[str] = []

            def changed(rows: list[tuple[str, object]]) -> dict[str, object]:
                calls.append("FOREIGN_JSON_HOOK_DATA")
                return original(rows)

            before = value.observation()
            with monkeypatch.context() as mutation:
                mutation.setattr(security_module, "_pairs", changed)
                reply = await pair_body(value, body)
                after = value.observation()
            restored = await pair_body(value, body)
            assert reply.status == 503
            assert calls == []
            assert before == after
            assert b"set-cookie" not in reply.headers
            assert restored.status == 200

    asyncio.run(run())
