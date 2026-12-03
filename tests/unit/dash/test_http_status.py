"""Paired original HTTP/Core/API/financial Store chain; UID expectations are DATA.

The same custody, client and ASGI owner are retained after the initial fixture
listener retires. No production factory lifetime, S11 or LIVE permission is proved.
"""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_core_accounts import client_quiescent, reached
from tests.unit.dash.test_core_status import StatusCase, status_case
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.service.test_admin_live_status import _changes
from trader_domain.portal_devices import token_digest

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.execution.test_reservations_handoff import HandoffRig

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original paired Linux/Core IPC")


@asynccontextmanager
async def status_http(
    tmp_path: Path, patch: pytest.MonkeyPatch, rig: HandoffRig, *, absent: bool = False
) -> AsyncIterator[tuple[reads.HTTPData, StatusCase]]:
    async with reads.http_data(tmp_path, patch) as value:
        await value.native.service.close()
        async with status_case(
            tmp_path, patch, rig, transport=(value.native.path, value.native.client), absent=absent
        ) as native:
            yield value, native


@pytest.mark.parametrize("kind", ["live", "risk"])
@pytest.mark.parametrize("origin", [None, b"https://foreign-DATA"])
def test_paired_get_retains_original_status_without_store_effects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    kind: Literal["live", "risk"],
    origin: bytes | None,
) -> None:
    with handoff_rig(tmp_path / "financial") as rig:

        async def case() -> None:
            async with status_http(tmp_path, monkeypatch, rig) as (value, native):
                cookie, _csrf = await value.pair()
                before = _changes(rig.runtime.core_writer)
                # Original READ ignores Origin; cookie/method/Sec-Fetch admission remains real.
                reply = await reads.exchange(
                    value.application,
                    "/api/v2/system/" + kind,
                    cookie=cookie,
                    headers=() if origin is None else ((b"origin", origin),),
                )
                assert reply.status == 200
                payload = json.loads(reply.body)
                assert payload["projection"] == "private-system-status/v1"
                assert payload["data"]["v"] == 1
                assert payload["data"]["verb"] == kind + ".status"
                assert len(native.api.calls) == 1
                assert native.api.calls[0][1].request_id == payload["data"]["request_id"]
                assert payload["data"]["as_of_utc_ns"] == rig.runtime.clock.now_utc_ns()
                assert reply.headers[b"cache-control"] == b"no-store"
                assert reply.headers[b"x-frame-options"] == b"DENY"
                assert not any(name.startswith(b"access-control-") for name in reply.headers)
                assert b"set-cookie" not in reply.headers
                assert b"readiness" not in reply.body
                assert b"lva" not in reply.body
                assert _changes(rig.runtime.core_writer) == before
                client_quiescent(value.native.client)

        asyncio.run(case())


@pytest.mark.parametrize(
    ("target", "method", "body", "headers", "expected"),
    [
        ("/api/v2/system/live?actor=HUMAN", "GET", b"", (), 400),
        ("/api/v2/system/risk?book=PAPER", "GET", b"", (), 400),
        ("/api/v2/system/live", "GET", b"x", (), 400),
        ("/api/v2/system/risk", "GET", b"", ((b"content-length", b"1"),), 400),
        ("/api/v2/system/live", "GET", b"", ((b"transfer-encoding", b"chunked"),), 400),
        ("/api/v2/system/live", "POST", b"", (), 405),
        ("/api/v2/system/risk", "HEAD", b"", (), 405),
        ("/api/v2/system/live", "GET", b"", ((b"host", b"foreign-DATA"),), 400),
        ("/api/v2/system/risk", "GET", b"", ((b"sec-fetch-site", b"cross-site"),), 403),
    ],
)
def test_metadata_and_zero_body_refusals_precede_original_core_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
    method: str,
    body: bytes,
    headers: tuple[tuple[bytes, bytes], ...],
    expected: int,
) -> None:
    with handoff_rig(tmp_path / "financial") as rig:

        async def case() -> None:
            async with status_http(tmp_path, monkeypatch, rig) as (value, native):
                cookie, _csrf = await value.pair()
                before = _changes(rig.runtime.core_writer)
                reply = await reads.exchange(
                    value.application,
                    target,
                    cookie=cookie,
                    method=method,
                    body=body,
                    headers=headers,
                )
                assert reply.status == expected
                assert native.api.calls == []
                assert _changes(rig.runtime.core_writer) == before
                client_quiescent(value.native.client)

        asyncio.run(case())


def test_missing_or_revoked_pair_never_reaches_status_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path / "financial") as rig:

        async def case() -> None:
            async with status_http(tmp_path, monkeypatch, rig) as (value, native):
                missing = await reads.exchange(value.application, "/api/v2/system/live")
                assert missing.status == 403
                cookie, _csrf = await value.pair()
                value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                revoked = await reads.exchange(
                    value.application, "/api/v2/system/risk", cookie=cookie
                )
                assert revoked.status == 403
                assert native.api.calls == []

        asyncio.run(case())


def test_pair_revocation_after_genuine_api_await_withholds_original_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path / "financial") as rig:

        async def case() -> None:
            async with status_http(tmp_path, monkeypatch, rig) as (value, native):
                cookie, _csrf = await value.pair()
                native.api.block = True
                pending = asyncio.create_task(
                    reads.exchange(value.application, "/api/v2/system/risk", cookie=cookie)
                )
                await reached(native.api.entered)
                value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                native.api.release.set()
                reply = await pending
                assert reply.status == 403
                assert b"private-system-status" not in reply.body
                assert len(native.api.calls) == 1
                client_quiescent(value.native.client)

        asyncio.run(case())


def test_absent_original_source_remains_503_not_empty_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path / "financial") as rig:

        async def case() -> None:
            async with status_http(tmp_path, monkeypatch, rig, absent=True) as (value, native):
                cookie, _csrf = await value.pair()
                reply = await reads.exchange(
                    value.application, "/api/v2/system/live", cookie=cookie
                )
                assert reply.status == 503
                data = json.loads(reply.body)["data"]
                assert data["code"] == "UNAVAILABLE"
                assert "rows" not in data
                assert native.api.calls == []

        asyncio.run(case())


def test_invalid_native_response_shape_is_503_not_an_http_query_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path / "financial") as rig:

        async def case() -> None:
            async with status_http(tmp_path, monkeypatch, rig) as (value, native):
                cookie, _csrf = await value.pair()
                before = _changes(rig.runtime.core_writer)
                native.api.omit_last_field = True
                reply = await reads.exchange(
                    value.application, "/api/v2/system/risk", cookie=cookie
                )
                assert reply.status == 503
                assert b"private-system-status" not in reply.body
                assert len(native.api.calls) == 1
                assert _changes(rig.runtime.core_writer) == before
                client_quiescent(value.native.client)

        asyncio.run(case())
