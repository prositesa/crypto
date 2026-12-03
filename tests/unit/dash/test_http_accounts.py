"""Original paired HTTP, Core Unix IPC and audited account reads; role IDs are DATA.

The account source is the actual Core Writer. The existing ordinary-UID portal
fixture owns custody and HTTP; its initial Core listener is retired before a
new original CoreServer binds the concrete account dispatcher at the same path.
This does not qualify production UIDs, TLS, image inclusion or factory adoption.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import TYPE_CHECKING
from urllib.parse import urlencode

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_http_reads as reads
from tests.unit.service import test_server as public_data
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 -- Pytest registration.
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 -- Pytest registration.
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Pytest registration.
from tests.unit.store.test_portal_account_reads import balance, query
from trader.admin.api import portal_accounts as account_api
from trader.admin.api import portal_recovery as recovery_api
from trader.store.repos.portal_accounts import PortalAccountRepository
from trader.store.repos.portal_recovery import PortalRecoveryRepository
from trader.sys.service import server
from trader_dash.portal_account_http import (
    ACCOUNT_READ_ROUTES,
    MAX_ACCOUNT_QUERY_BYTES,
    account_cursor_token,
    account_http_query,
    account_http_response,
)
from trader_domain import admin_wire
from trader_domain.admin_wire import PortalRefusalCode, PortalVerb
from trader_domain.clock import NS_PER_MS
from trader_domain.portal_account_wire import (
    AccountAuditCut,
    AccountReadCursor,
    AccountReadRefusedV2,
)
from trader_domain.portal_devices import token_digest
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.store.writer_thread import WriterThread

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="original Linux HTTP/Core mechanics"
)
_PATH = "/api/v2/account/balances"


@asynccontextmanager
async def account_http(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
    owner: WriterThread,
    *,
    include_recovery: bool = False,
) -> AsyncIterator[reads.HTTPData]:
    async with reads.http_data(tmp_path, patch) as value:
        await value.native.service.close()
        api = account_api.PortalAccountReadApi(
            PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        )
        dispatcher = server.PortalAccountDispatcher(
            api, request_wait_ns=FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        )
        recovery = (
            recovery_api.PortalRecoveryDispatcher(
                recovery_api.PortalRecoveryReadApi(
                    PortalRecoveryRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
                ),
                request_wait_ns=FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
            )
            if include_recovery
            else None
        )
        uid = os.geteuid()
        with patch.context() as roles:
            # Expected read-role constants only; real kernel credentials are never replaced.
            roles.setattr(admin_wire, "PORTAL_PEERS", admin_wire.PORTAL_PEERS | {uid})
            original = admin_wire.PORTAL_VERB_SPECS[PortalVerb.ACCOUNT_INCOME]
            specs = {
                **admin_wire.PORTAL_VERB_SPECS,
                PortalVerb.ACCOUNT_INCOME: replace(original, peers=original.peers | {uid}),
            }
            roles.setattr(admin_wire, "PORTAL_VERB_SPECS", specs)
            if include_recovery:
                recovery_spec = admin_wire.PORTAL_VERB_SPECS[PortalVerb.RECOVERY_OBSERVATIONS]
                specs[PortalVerb.RECOVERY_OBSERVATIONS] = replace(
                    recovery_spec, peers=recovery_spec.peers | {uid}
                )
                roles.setattr(recovery_api, "PORTAL_VERB_SPECS", specs)
            roles.setattr(account_api, "PORTAL_VERB_SPECS", specs)
            service = server.CoreServer(
                public_data.FakePublicHub(),
                public_data.health,
                path=value.native.path,
                socket_gid=os.getgid(),
                allowed_uids=server.CORE_PEER_UIDS,
                portal_accounts=dispatcher,
                portal_recovery=recovery,
            )
            service.bind_brain_admin(value.native.admin)
            await service.start()
            try:
                yield value
            finally:
                try:
                    await service.close()
                finally:
                    dispatcher.close()
                    if recovery is not None:
                        recovery.close()


def test_only_four_get_paths_and_original_native_scope_are_projected() -> None:
    expected = {
        "/api/v2/account/balances",
        "/api/v2/account/income",
        "/api/v2/account/fills",
        "/api/v2/account/orders",
    }
    assert expected == ACCOUNT_READ_ROUTES
    actual = account_http_query(
        "/api/v2/account/income",
        b"venue_id=BINANCE&from_ms=0&to_ms=100&limit=64",
        request_id="http-actual",
    )
    assert actual == query(
        "account.income", venue=VenueId.BINANCE, start=0, end=100, request_id="http-actual"
    )


@pytest.mark.parametrize(
    "raw",
    [
        b"book=PAPER",
        b"actor=HUMAN",
        b"request_id=caller",
        b"venue_id=ALL",
        b"venue_id=BINANCE&venue_id=OKX",
        b"limit=1&limit=1",
        b"limit=65",
        b"limit=1.0",
        b"limit=01",
        b"limit=-1",
        b"limit=true",
        b"from_ms=0",
        b"cursor=%GG",
        b"cursor=not-base64!",
        b"cursor=%FF",
        b"cursor=",
    ],
)
def test_external_selectors_cannot_widen_scope_or_silently_change_the_query(raw: bytes) -> None:
    with pytest.raises(ValueError, match=r"^PORTAL_ACCOUNT_QUERY_REFUSED$"):
        account_http_query(_PATH, raw, request_id="http-test")


def test_cursor_is_only_the_original_query_bound_native_cursor() -> None:
    original = query(limit=1)
    cursor = AccountReadCursor(
        cut=AccountAuditCut(sequence=3, row_hash="a" * 64),
        query_sha256=original.query_sha256(),
        after_audit_seq=2,
        after_key=("original-native-snapshot",),
    )
    token = account_cursor_token(cursor)
    assert token is not None
    decoded = account_http_query(
        _PATH, urlencode({"limit": 1, "cursor": token}).encode("ascii"), request_id="http-next"
    )
    assert decoded.cursor == cursor
    with pytest.raises(ValueError, match=r"^PORTAL_ACCOUNT_QUERY_REFUSED$"):
        account_http_query(
            _PATH, urlencode({"limit": 2, "cursor": token}).encode("ascii"), request_id="changed"
        )
    with pytest.raises(ValueError, match=r"^PORTAL_ACCOUNT_QUERY_REFUSED$"):
        account_http_query(_PATH, b"x" * (MAX_ACCOUNT_QUERY_BYTES + 1), request_id="large")


@pytest.mark.parametrize(
    ("code", "detail", "status"),
    [
        (PortalRefusalCode.UNAVAILABLE, "SOURCE_UNAVAILABLE", 503),
        (PortalRefusalCode.UNAVAILABLE, "CURSOR_CHANGED", 409),
        (PortalRefusalCode.PEER_REFUSED, "PEER_REFUSED", 403),
        (PortalRefusalCode.LIMIT, "LIMIT", 413),
        (PortalRefusalCode.BAD_REQUEST, "BAD_REQUEST", 400),
    ],
)
def test_native_refusals_stay_refusals(code: PortalRefusalCode, detail: str, status: int) -> None:
    request = query()
    refused = AccountReadRefusedV2.model_validate(
        {
            "v": 2,
            "request_id": request.request_id,
            "verb": "refused",
            "code": code,
            "detail": detail,
        }
    )
    actual, body = account_http_response(request, refused)
    assert actual == status
    envelope = json.loads(body)
    assert envelope["projection"] == "private-account/v2"
    assert envelope["data"]["verb"] == "refused"
    assert "rows" not in envelope["data"]
    assert envelope["next_cursor"] is None


def test_actual_paired_http_reaches_original_store_and_retains_cursor_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread
) -> None:
    balance(owner, "5.123456789012345678")
    balance(owner, "6", asset="USDC")

    async def run() -> None:
        async with account_http(tmp_path, monkeypatch, owner) as value:
            cookie, _csrf = await value.pair()
            target = _PATH + "?venue_id=BINANCE&limit=1"
            first = await reads.exchange(value.application, target, cookie=cookie)
            assert first.status == 200
            assert first.headers[b"cache-control"] == b"no-store"
            payload = json.loads(first.body)
            assert payload["data"]["query"]["book"] == "LIVE"
            assert payload["data"]["rows"][0]["margin_asset"] == "USDC"
            assert payload["data"]["rows"][0]["wallet_balance"] == "6"
            assert payload["data"]["rows"][0]["available_balance"] is None
            token = payload["next_cursor"]
            assert type(token) is str
            balance(owner, "999", asset="USDC")
            following = target + "&" + urlencode({"cursor": token})
            second = await reads.exchange(value.application, following, cookie=cookie)
            assert second.status == 200
            remaining = json.loads(second.body)
            assert remaining["data"]["cut"] == payload["data"]["cut"]
            assert remaining["data"]["rows"][0]["wallet_balance"] == "5.123456789012345678"
            assert remaining["next_cursor"] is None
            value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
            revoked = await reads.exchange(value.application, _PATH, cookie=cookie)
            assert revoked.status == 403
            assert b"wallet_balance" not in revoked.body

    asyncio.run(run())


def test_original_paired_admission_and_zero_body_apply_to_account_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread
) -> None:
    balance(owner, "5")

    async def run() -> None:
        async with account_http(tmp_path, monkeypatch, owner) as value:
            missing = await reads.exchange(value.application, _PATH)
            assert missing.status == 403
            cookie, _csrf = await value.pair()
            post = await reads.exchange(value.application, _PATH, method="POST", cookie=cookie)
            assert post.status == 405
            body = await reads.exchange(value.application, _PATH, body=b"{}", cookie=cookie)
            assert body.status == 400
            assert all(b"wallet_balance" not in reply.body for reply in (missing, post, body))

    asyncio.run(run())
