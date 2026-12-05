"""The actual native PAPER clock facade exports its original owned snapshot.

These original controller/Store controls use the existing declared public-time
transport and real SystemClock. RAW feed acceptance belongs to the native source
composition; this test supplies no substitute frame, estimator or receipt.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.service.test_app import settings_at
from tests.unit.service.test_paper_clock import parts
from tests.unit.service.test_paper_runtime import _started
from trader.sys.service.paper_clock import NativePaperClockBundle
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.clock import OffsetReason
from trader_domain.clock_service import ClockOffsetSnapshotReader, ClockRefreshResult

if TYPE_CHECKING:
    from pathlib import Path


def test_native_facade_exports_original_snapshot_without_refresh_or_clock_reconstruction(
    tmp_path: Path,
) -> None:
    with parts(tmp_path) as (paper, native, transport):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            bundle: NativePaperClockBundle | None = None
            try:
                repository = await _started(runtime)
                bundle = NativePaperClockBundle(parts=native, runtime=runtime)
                service = bundle.service
                assert isinstance(service, ClockOffsetSnapshotReader)
                initial = service.offset_snapshot()
                assert initial == repository.clock_source().capture().snapshot
                assert not initial.samples
                assert transport.requests == 0
                assert await service.refresh_once() is ClockRefreshResult.INSTALLED
                observed = service.offset_snapshot()
                assert observed == repository.clock_source().capture().snapshot
                assert len(observed.samples) == 1
                assert transport.requests == 1
                sample = observed.samples[0]
                future = observed.project(
                    host_utc_ns=sample.anchor_utc_ns,
                    monotonic_ns=sample.anchor_mono_ns - 1,
                )
                assert not future.estimate.usable_for_signing
                assert OffsetReason.CLOCK_STEPPED in future.estimate.reasons
                assert service.offset_snapshot() == observed
                assert transport.requests == 1
                service.invalidate()
                invalidated = service.offset_snapshot()
                assert invalidated == repository.clock_source().capture().snapshot
                assert invalidated.invalidated
                assert not invalidated.samples
                assert observed.samples
                assert transport.requests == 1
                assert not transport.closed
            finally:
                try:
                    if bundle is not None:
                        await bundle.quiesce()
                finally:
                    await runtime.close()

        asyncio.run(scenario())


def test_retained_snapshot_facade_is_revoked_with_original_bundle_lifetime(tmp_path: Path) -> None:
    with parts(tmp_path) as (paper, native, transport):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            bundle: NativePaperClockBundle | None = None
            try:
                await _started(runtime)
                bundle = NativePaperClockBundle(parts=native, runtime=runtime)
                service = bundle.service
                assert isinstance(service, ClockOffsetSnapshotReader)
                assert not service.offset_snapshot().samples
                bundle.close()
                with pytest.raises(RuntimeError, match="PAPER_CLOCK_LIFETIME_CLOSED"):
                    service.offset_snapshot()
                assert transport.requests == 0
                assert not transport.closed
                await bundle.quiesce()
                assert bundle.release_ready
            finally:
                try:
                    if bundle is not None:
                        await bundle.quiesce()
                finally:
                    await runtime.close()

        asyncio.run(scenario())
