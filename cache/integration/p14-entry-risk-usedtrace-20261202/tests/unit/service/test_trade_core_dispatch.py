"""Trade unit dispatcher controls and genuine unprivileged peer refusal.

The semantic scenarios use real local streams below Core's native peer admission.
Only the rejection control uses CoreServer.start/_serve under the normal UID1000
test role. Production allowed-UID, actual Hub and Portal acceptance remain separate.
"""

from __future__ import annotations

import asyncio
import os
import sys
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import trade_core_native_controls as controls
from trader.sys.service import server

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual Linux AF_UNIX resources")


@pytest.mark.parametrize("scenario", controls.SCENARIOS, ids=lambda value: value.__name__)
def test_actual_public_dispatcher_trade_semantics(
    tmp_path: Path, scenario: controls.Scenario
) -> None:
    async def run() -> None:
        await scenario(tmp_path)

    asyncio.run(run())


def test_actual_uid1000_listener_refuses_before_any_public_read(tmp_path: Path) -> None:
    assert os.geteuid() == 1000

    async def scenario() -> None:
        inputs = controls.DisplayInputs()
        actual = server.CoreServer(
            inputs,
            controls._core_health,
            path=tmp_path / "core.sock",
            socket_gid=os.getgid(),
        )
        await actual.start()
        try:
            reader, writer = await asyncio.open_unix_connection(actual.path)
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    assert await reader.read() == b""
                assert inputs.public_reads == 0
                assert inputs.page_calls == []
                assert inputs.detail_calls == []
                assert inputs.held == {}
                assert inputs.broker.subscriptions == 0
            finally:
                writer.close()
                await writer.wait_closed()
        finally:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await actual.close()
        assert actual.active_clients == 0

    asyncio.run(scenario())
