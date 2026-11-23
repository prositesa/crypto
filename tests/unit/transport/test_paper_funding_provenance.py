"""Original transport metadata, not a factory or PAPER funding permission.

Every owned instance comes from the existing spied factory. Hostile changes are
restored before the original transport closes; no test sends an HTTP request.
"""

from __future__ import annotations

import asyncio
import socket
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from trader.adapters.base.transport import (
    TransportKind,
    TransportSettings,
    create_transport,
)
from trader.adapters.base.transport import httpx2_transport as defining
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    import pytest

    from trader.adapters.base.transport.protocol import HttpTransport


_STATE = defining._original_paper_funding_transport_state


@asynccontextmanager
async def _owner() -> AsyncIterator[tuple[defining.Httpx2Transport, SystemClock]]:
    clock = SystemClock()
    owner = create_transport(
        TransportKind.HTTPX2,
        TransportSettings(
            allowed_origins=frozenset({"https://example.invalid"}),
            max_response_bytes=4096,
            max_concurrent_requests=1,
        ),
        clock,
    )
    assert isinstance(owner, defining.Httpx2Transport)
    try:
        yield owner, clock
    finally:
        await owner.aclose()


def test_actual_factory_owner_keeps_the_same_clock_and_truthful_close_state_without_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connects: list[bool] = []

    def connect(*_args: object, **_kwargs: object) -> None:
        connects.append(True)
        raise AssertionError("metadata must not connect")

    monkeypatch.setattr(socket.socket, "connect", connect)

    async def scenario() -> None:
        async with _owner() as (owner, clock):
            before = _STATE(owner)
            assert before[0] is clock
            assert before[1] is False
            await owner.aclose()
            after = _STATE(owner)
            assert after[0] is clock
            assert after[1] is True
            assert _STATE(owner) == after
            assert connects == []

    asyncio.run(scenario())
