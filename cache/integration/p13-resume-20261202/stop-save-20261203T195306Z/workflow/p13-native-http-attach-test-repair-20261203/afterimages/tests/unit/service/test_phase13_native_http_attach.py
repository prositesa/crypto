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


class _AttachCase:
    """Original factory resources and their unchanged close/observation checks."""

    def __init__(
        self,
        owner: ProductionExecutionBootstrap,
        clock: SystemClock,
        enabled: bool,
        close_fails: bool,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        self.owner, self.clock = owner, clock
        self.enabled, self.close_fails = enabled, close_fails
        self.monkeypatch = monkeypatch
        self.spy = TransportSpy(max_requests=1) if enabled else None
        self.created: list[HttpTransport] = []
        self.original_closes: list[Callable[[], Awaitable[None]]] = []
        self.events: list[str] = []
        self.close_failure = OSError("declared original HTTP close failure")
        self.original_factory = create_transport

    def install(self) -> None:
        self.monkeypatch.setattr(bootstrap_module, "create_transport", self.http_factory)
        self.monkeypatch.setattr(
            bootstrap_module, "create_stream_transport", self.before_first_worker
        )

    def http_factory(
        self,
        kind: TransportKind,
        transport_settings: TransportSettings,
        original_clock: Clock,
        scrubber: Scrubber | None = None,
    ) -> HttpTransport:
        assert original_clock is self.clock
        http = self.original_factory(kind, transport_settings, original_clock, scrubber)
        self.created.append(http)
        original_close = http.aclose
        self.original_closes.append(original_close)

        async def close() -> None:
            self.events.append("http.close")
            if self.enabled:
                with pytest.raises(RuntimeError, match="observation is already active"):
                    _try_add_observer(http)
            if self.close_fails:
                raise self.close_failure
            await original_close()
            self.events.append("http.closed")
            if self.enabled:
                # The original close has not returned to its owner yet.
                with pytest.raises(RuntimeError, match="observation is already active"):
                    _try_add_observer(http)

        self.monkeypatch.setattr(http, "aclose", close)
        return http

    def before_first_worker(
        self,
        _settings: StreamSettings,
        original_clock: Clock,
        _scrubber: Scrubber | None = None,
    ) -> StreamTransport:
        assert original_clock is self.clock
        assert len(self.created) == 1
        capture = self.owner.native_http_observation()
        assert (capture is not None) is self.enabled
        if self.enabled:
            with pytest.raises(RuntimeError, match="observation is already active"):
                _try_add_observer(self.created[0])
        self.events.append("before.first.worker")
        raise RuntimeError("declared cutoff before first stream worker")

    async def observe_cutoff(self) -> None:
        spy = self.spy
        context = (
            self.owner.runtime(self.clock)
            if spy is None
            else self.owner.runtime(self.clock, transport_spy=spy)
        )
        if self.close_fails:
            with pytest.raises(BaseExceptionGroup) as failure:
                async with context:
                    pytest.fail("the declared worker cutoff cannot yield a market")
            errors = failure.value.subgroup(lambda error: error is self.close_failure)
            assert errors is not None
            assert self.events == ["before.first.worker", "http.close"]
        else:
            with pytest.raises(RuntimeError, match="declared cutoff before first stream worker"):
                async with context:
                    pytest.fail("the declared worker cutoff cannot yield a market")
            assert self.events == ["before.first.worker", "http.close", "http.closed"]

    def assert_after_cutoff(self) -> None:
        capture = self.owner.native_http_observation()
        assert (capture is not None) is self.enabled
        if self.enabled and self.close_fails:
            with pytest.raises(RuntimeError, match="observation is already active"):
                _try_add_observer(self.created[0])
        elif self.enabled:
            _try_add_observer(self.created[0])
        assert self.owner.inputs is None
        assert self.owner.paper_service_for_admin() is None
        if self.spy is not None:
            assert self.spy.requests == ()
            assert all(row.completed_operations == 0 for row in self.spy.coverage)

    async def cleanup(self) -> None:
        # Retire these original resources without marking a failed runtime disposed.
        for original_close in self.original_closes:
            await original_close()
        capture = self.owner.native_http_observation()
        if capture is not None:
            capture.close()
        await self.owner.reap()

    async def scenario(self) -> None:
        assert self.owner.native_http_observation() is None
        try:
            await self.observe_cutoff()
            self.assert_after_cutoff()
        finally:
            await self.cleanup()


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
    actual = _AttachCase(owner, clock, enabled, close_fails, monkeypatch)
    actual.install()

    async def bounded() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await actual.scenario()

    try:
        asyncio.run(bounded())
    finally:
        store.close()
