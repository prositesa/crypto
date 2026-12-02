"""The actual PAPER reader exposes observations only during its owned lifetime."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.service.test_app import settings_at
from tests.unit.service.test_paper_clock import parts
from tests.unit.service.test_paper_runtime import _started
from trader.sys.service.paper_clock import NativePaperClockBundle
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.clock_service import ClockRefreshResult, ObservedExchangeTime
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path


def test_actual_paper_observation_preserves_probe_data_and_reader_lifetime(tmp_path: Path) -> None:
    with parts(tmp_path) as (paper, native, transport):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            bundle: NativePaperClockBundle | None = None
            try:
                await _started(runtime)
                bundle = NativePaperClockBundle(parts=native, runtime=runtime)
                reader = bundle.exchange_time
                assert isinstance(reader, ObservedExchangeTime)
                missing = reader.observe()
                assert missing.source is VenueId.BINANCE
                assert missing.point.selected_sample is None
                assert missing.point.estimate.offset_ns is None
                assert transport.requests == 0

                assert await bundle.service.refresh_once() is ClockRefreshResult.INSTALLED
                snapshot = bundle.repository.clock_source().capture().snapshot
                observed = reader.observe()
                assert observed.source is bundle.service.source
                assert observed.point == snapshot.project(
                    host_utc_ns=observed.point.host_utc_ns,
                    monotonic_ns=observed.point.monotonic_ns,
                )
                assert observed.point.selected_sample is not None
                assert transport.requests == 1

                bundle.close()
                with pytest.raises(RuntimeError, match="LIFETIME_CLOSED"):
                    reader.observe()
                assert transport.requests == 1
                assert not transport.closed
                assert observed.point.selected_sample == snapshot.samples[0]
                assert missing.point.selected_sample is None
            finally:
                if bundle is not None:
                    await bundle.quiesce()
                await runtime.close()

        asyncio.run(scenario())
