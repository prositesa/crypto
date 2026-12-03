"""Actual local-render UID/endpoint denial; never a synthetic authenticated success."""

import asyncio
import os
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.test_local_rendered_inputs import source
from tests.unit.brain.test_wire import STARTED_NS
from trader_domain.brain_outputs import schema_bytes
from trader_domain.brain_wire import BrainInvocationV2
from trader_domain.clock import ManualClock
from trader_harness.supervisor.attest_client import AttestCallClient, ClientHeldError
from trader_harness.supervisor.invocation import context_of


@pytest.mark.parametrize("boundary", ["uid", "endpoint"])
def test_local_render_refuses_before_any_transport_for_wrong_native_boundary(
    boundary: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        request, metadata, _payload = source()
        assert os.geteuid() != metadata.runner_uid
        native = BrainInvocationV2(
            context=metadata,
            request=request,
            output_schema_json=schema_bytes(request.output_schema_id).decode("ascii"),
        )
        endpoint = Path("/run/brain/attestd.sock")
        if boundary == "endpoint":
            endpoint = Path("/run/foreign.sock")
        client = AttestCallClient(
            context_of(native),
            ManualClock(STARTED_NS),
            endpoint=endpoint,
            frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            cancel_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )

        async def connect(*_args: object, **_kwargs: object) -> None:
            pytest.fail("native denial must precede any socket connection")

        monkeypatch.setattr(asyncio, "open_unix_connection", connect)
        with pytest.raises(ClientHeldError, match="local render context unavailable"):
            await client.render_local(request, metadata)

    asyncio.run(run())
