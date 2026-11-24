"""Read-only Trade HTTP through the genuine Hub and protected native Core IPC."""

from __future__ import annotations

import asyncio
import json
import sys
from typing import TYPE_CHECKING
from urllib.parse import urlencode

import pytest

from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_http_market_stream import market_http
from tests.unit.marketdata import hubrig
from trader_domain import health_wire as wire

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual Linux protected Unix IPC")
_SYMBOLS = "/api/v1/market/symbols"
_DETAIL = "/api/v1/market/snapshot"


def test_actual_native_trade_pages_and_detail_preserve_external_bounds_and_no_write_effects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with market_http(tmp_path, monkeypatch, rig) as (value, application, _runtime):
            cookie, _ = await value.pair()
            before = value.observation()
            rows: list[str] = []
            after: str | None = None
            revision: int | None = None
            while True:
                query = {"limit": "1"}
                if after is not None:
                    query.update(after=after, revision=str(revision))
                result = await reads.exchange(
                    application, _SYMBOLS + "?" + urlencode(query), cookie=cookie
                )
                assert result.status == 200
                assert result.headers[b"cache-control"] == b"no-store"
                assert b"set-cookie" not in result.headers
                assert wire.MAX_FRAME_BYTES == 262144
                assert len(result.body) <= wire.MAX_FRAME_BYTES
                reply = wire.TradeUniverseReply.model_validate_json(result.body, strict=True)
                page = reply.page
                assert reply.request_id == "http"
                if revision is not None:
                    assert page.revision == revision
                revision = page.revision
                assert len(page.rows) <= 1
                rows.extend(row.record.symbol for row in page.rows)
                if page.next_after is None:
                    break
                assert page.next_after == rows[-1]
                assert page.next_after != after
                after = page.next_after
            assert len(rows) > 1
            assert rows == sorted(set(rows))
            selected = rows[0]
            detail_result = await reads.exchange(
                application, _DETAIL + "?" + urlencode({"symbol": selected}), cookie=cookie
            )
            assert detail_result.status == 200
            detail = wire.TradeDetailReply.model_validate_json(detail_result.body, strict=True)
            assert detail.symbol == selected
            assert detail.detail is not None
            assert detail.detail.record.symbol == selected
            assert len(detail.detail.closed_candles) <= 120
            assert len(detail.detail.recent_trades) <= 50
            assert value.observation() == before

    hubrig.run_hub(rig, scenario)


def test_actual_listing_revision_has_one_specific_conflict_and_quote_updates_do_not_change_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with market_http(tmp_path, monkeypatch, rig) as (value, application, _runtime):
            cookie, _ = await value.pair()
            initial = await reads.exchange(application, _SYMBOLS + "?limit=1", cookie=cookie)
            assert initial.status == 200
            page = wire.TradeUniverseReply.model_validate_json(initial.body, strict=True).page
            assert page.next_after is not None
            await rig.hold(1)
            query = {"after": page.next_after, "revision": str(page.revision), "limit": "1"}
            current = await reads.exchange(
                application, _SYMBOLS + "?" + urlencode(query), cookie=cookie
            )
            assert current.status == 200
            query["revision"] = str(page.revision + 1)
            moved = await reads.exchange(
                application, _SYMBOLS + "?" + urlencode(query), cookie=cookie
            )
            assert moved.status == 409
            assert json.loads(moved.body) == {"code": "MARKET_PAGE_CHANGED"}
            assert moved.headers[b"cache-control"] == b"no-store"
            assert b"set-cookie" not in moved.headers

    hubrig.run_hub(rig, scenario)


@pytest.mark.parametrize(
    "target",
    [
        _SYMBOLS + "?limit=65",
        _SYMBOLS + "?limit=0",
        _SYMBOLS + "?limit=1&limit=2",
        _SYMBOLS + "?after=BTCUSDT",
        _SYMBOLS + "?unknown=1",
        _DETAIL,
        _DETAIL + "?symbol=",
        _DETAIL + "?symbol=BTCUSDT&symbol=ETHUSDT",
        _DETAIL + "?symbol=BTCUSDT&details=true",
    ],
)
def test_trade_external_query_rejects_before_native_io_and_still_requires_a_current_device(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def scenario() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            missing = await reads.exchange(value.application, target)
            assert missing.status == 403
            cookie, _ = await value.pair()
            before = value.observation()
            result = await reads.exchange(value.application, target, cookie=cookie)
            assert result.status == 400
            assert value.observation() == before
            assert not value.native.client._busy

    asyncio.run(scenario())
