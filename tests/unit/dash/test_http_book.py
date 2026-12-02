"""Paired browser book selection through the original native SettingsFile owner."""

from __future__ import annotations

import asyncio
import json
import sys
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_http_disable import HEADERS, original_admin_trace
from trader_domain.brain_portal_view import PortalAiBookState
from trader_domain.brain_records import AdminVerb, BrainAdminRecord
from trader_domain.portal_devices import token_digest

if TYPE_CHECKING:
    from pathlib import Path


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual ordinary-UID Linux DATA")
_PATH = "/api/v1/brain/book"


def test_book_write_uses_original_native_settings_digest_and_paired_device(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            before = value.native.journal.replay()
            view = await reads.exchange(value.application, _PATH, cookie=cookie)
            assert view.status == 200
            state = PortalAiBookState.model_validate_json(view.body, strict=True)
            assert state.book == "PREDICT_ONLY"
            assert state.settings_sha256 == value.native.files.current_digest
            body = json.dumps(
                {"book": "PAPER", "if_settings_sha256": state.settings_sha256}
            ).encode("ascii")
            with original_admin_trace(value) as trace:
                refused = await reads.exchange(
                    value.application,
                    _PATH,
                    method="POST",
                    cookie=cookie,
                    body=body,
                    headers=HEADERS,
                )
                assert refused.status == 403
                assert trace.writes == []
                confirmed_headers = (*HEADERS, (b"x-trader-csrf", csrf.encode("ascii")))
                applied = await reads.exchange(
                    value.application,
                    _PATH,
                    method="POST",
                    cookie=cookie,
                    body=body,
                    headers=confirmed_headers,
                )
                assert applied.status == 200
                stale = await reads.exchange(
                    value.application,
                    _PATH,
                    method="POST",
                    cookie=cookie,
                    body=body,
                    headers=confirmed_headers,
                )
                assert stale.status == 409
                assert len(trace.writes) == 2
                written = trace.writes[0]
                assert written.verb is AdminVerb.CYCLE_SET
                assert written.device_id == token_digest(cookie.split("=", 1)[1])
                assert written.provider_id is None
                (change,) = written.changes
                assert (change.key, change.value) == ("ai.book", "PAPER")
            after = value.native.journal.replay()
            assert len(after) == len(before) + 1
            row = after[-1].record
            assert isinstance(row, BrainAdminRecord)
            assert row.actor == "HUMAN"
            fact = value.native.files.current_paper_origin()
            assert fact is not None
            assert fact.settings_record_hash == after[-1].record_hash
            refreshed = await reads.exchange(value.application, _PATH, cookie=cookie)
            assert refreshed.status == 200
            checked = PortalAiBookState.model_validate_json(refreshed.body, strict=True)
            assert checked == PortalAiBookState.model_validate_json(applied.body, strict=True)
            assert checked.book == "PAPER"
            assert checked.settings_sha256 == fact.settings_sha256

    asyncio.run(run())
