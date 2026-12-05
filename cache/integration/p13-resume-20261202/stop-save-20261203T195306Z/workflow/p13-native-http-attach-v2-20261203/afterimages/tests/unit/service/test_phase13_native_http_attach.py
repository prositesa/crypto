"""Original bootstrap/HTTP observation wiring; no completed market or PAPER admission."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import settings_at
from trader.adapters.base.transport import create_transport
from trader.adapters.paper.transport_spy import TransportSpy
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import execution_bootstrap as bootstrap_module
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

    from trader.adapters.base.transport import (
        HttpTransport,
        Scrubber,
        StreamSettings,
        TransportKind,
        TransportSettings,
    )
    from trader.adapters.paper.transport_spy import ObservedHttpTransport
    from trader_domain.clock import Clock
    from trader_domain.stream_seam import StreamTransport


def _try_add_observer(http: HttpTransport) -> None:
    """The real transport refuses a second active observation; no request is sent."""
    other = TransportSpy(max_requests=1).observe_native(cast("ObservedHttpTransport", http))
    other.close()


@pytest.mark.parametrize(
    ("enabled", "close_fails"),
    [(False, False), (True, False), (True, True)],
    ids=["default", "observed", "retained-close-failure"],
)
def test_actual_factory_attaches_before_first_worker_and_retires_only_after_owned_close(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    enabled: bool,
    close_fails: bool,
) -> None:
    settings = settings_at(tmp_path)
    clock = SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings, store)
    spy = TransportSpy(max_requests=1) if enabled else None
    created: list[HttpTransport] = []
    original_closes: list[Callable[[], Awaitable[None]]] = []
    events: list[str] = []
    close_failure = OSError("declared original HTTP close failure")
    original_factory = create_transport

    def http_factory(
        kind: TransportKind,
        transport_settings: TransportSettings,
        original_clock: Clock,
        scrubber: Scrubber | None = None,
    ) -> HttpTransport:
        assert original_clock is clock
        http = original_factory(kind, transport_settings, original_clock, scrubber)
        created.append(http)
        original_close = http.aclose
        original_closes.append(original_close)

        async def close() -> None:
            events.append("http.close")
            if enabled:
                with pytest.raises(RuntimeError, match="observation is already active"):
                    _try_add_observer(http)
            if close_fails:
                raise close_failure
            await original_close()
            events.append("http.closed")
            if enabled:
                # This is still inside the original aclose call. Observation must remain
                # installed until the resource owner has actually returned from it.
                with pytest.raises(RuntimeError, match="observation is already active"):
                    _try_add_observer(http)

        monkeypatch.setattr(http, "aclose", close)
        return http

    def before_first_worker(
        _settings: StreamSettings,
        original_clock: Clock,
        _scrubber: Scrubber | None = None,
    ) -> StreamTransport:
        assert original_clock is clock
        assert len(created) == 1
        capture = owner.native_http_observation()
        assert (capture is not None) is enabled
        if enabled:
            # Uses the public observation port of the SAME actual factory transport.
            with pytest.raises(RuntimeError, match="observation is already active"):
                _try_add_observer(created[0])
        events.append("before.first.worker")
        raise RuntimeError("declared cutoff before first stream worker")

    monkeypatch.setattr(bootstrap_module, "create_transport", http_factory)
    monkeypatch.setattr(bootstrap_module, "create_stream_transport", before_first_worker)

    async def scenario() -> None:
        assert owner.native_http_observation() is None
        try:
            context = (
                owner.runtime(clock)
                if spy is None
                else owner.runtime(clock, transport_spy=spy)
            )
            if close_fails:
                with pytest.raises(BaseExceptionGroup) as failure:
                    async with context:
                        pytest.fail("the declared worker cutoff cannot yield a market")
                errors = failure.value.subgroup(lambda error: error is close_failure)
                assert errors is not None
                assert events == ["before.first.worker", "http.close"]
            else:
                with pytest.raises(
                    RuntimeError, match="declared cutoff before first stream worker"
                ):
                    async with context:
                        pytest.fail("the declared worker cutoff cannot yield a market")
                assert events == ["before.first.worker", "http.close", "http.closed"]
            capture = owner.native_http_observation()
            assert (capture is not None) is enabled
            if enabled and close_fails:
                with pytest.raises(RuntimeError, match="observation is already active"):
                    _try_add_observer(created[0])
            elif enabled:
                _try_add_observer(created[0])
            assert owner.inputs is None
            assert owner.paper_service_for_admin() is None
            if spy is not None:
                assert spy.requests == ()
                assert all(row.completed_operations == 0 for row in spy.coverage)
        finally:
            # The fixture owns these exact resources. Retire them even after the
            # deliberately failed public close; do not mark the failed runtime disposed.
            for original_close in original_closes:
                await original_close()
            capture = owner.native_http_observation()
            if capture is not None:
                capture.close()
            await owner.reap()

    async def bounded() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await scenario()

    try:
        asyncio.run(bounded())
    finally:
        store.close()
