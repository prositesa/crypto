"""Public HTTP forwarding timings: DATA/DI diagnostic, never cold-risk acceptance."""

from __future__ import annotations

import asyncio
import io
import platform
import re
import subprocess
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Literal

import pytest
from pydantic import BaseModel, ConfigDict

from tests.unit.ctl.risk_support import ScenarioRiskWiring, scenario_intent
from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse, HttpTransport
from trader.admin.ctl.output import StreamSink
from trader.admin.ctl.risk import OfflineLimitsWiring, StreamConsole, run_risk
from trader.admin.ctl.risk_wiring import R12CheckWiring
from trader_domain.candles import Timeframe
from trader_domain.clock import SystemClock
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from trader.adapters.binance.budget import WeightBudget
    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.admin.ctl.risk import CheckRequest
    from trader.admin.ctl.risk_wiring import CheckResources, CheckResult, HubRiskInputs
    from trader.admin.ctl.virtual_account import VirtualAccountRuntime
    from trader.config.settings import Settings
    from trader.marketdata.session import MarketHub
    from trader_domain.clock import Clock

pytestmark = pytest.mark.probes
MAX_TIMINGS = 256


class Kind(StrEnum):
    CLOCK = "CLOCK"
    CATALOG = "CATALOG"
    SCHEDULE = "SCHEDULE"
    HISTORY = "HISTORY"
    DEPTH = "DEPTH"
    MARK = "MARK"
    TOP = "TOP"
    OTHER = "OTHER"


class Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


@dataclass(frozen=True, slots=True)
class Timing:
    ordinal: int
    kind: Kind
    timeframe: Timeframe | None
    began_mono_ns: int
    ended_mono_ns: int
    elapsed_ns: int
    returned: bool
    body_bytes: int | None


def _kind(value: HttpRequest) -> Kind:
    route = value.path.rsplit("/", 1)[-1]
    return {
        "time": Kind.CLOCK,
        "exchangeInfo": Kind.CATALOG,
        "tradingSchedule": Kind.SCHEDULE,
        "klines": Kind.HISTORY,
        "depth": Kind.DEPTH,
        "premiumIndex": Kind.MARK,
        "bookTicker": Kind.TOP,
    }.get(route, Kind.OTHER)


class ForwardHttp:
    def __init__(self, native: HttpTransport, clock: Clock) -> None:
        self.native, self.clock = native, clock
        self.timings: list[Timing] = []
        self.started = 0
        self.overflow = 0

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        ordinal, began = self.started, self.clock.monotonic_ns()
        self.started += 1
        response = None
        try:
            response = await self.native.send(request, deadlines)
            return response
        finally:
            ended = self.clock.monotonic_ns()
            frame = next((v for k, v in request.query if k == "interval"), None)
            if len(self.timings) < MAX_TIMINGS:
                self.timings.append(
                    Timing(
                        ordinal=ordinal,
                        kind=_kind(request),
                        timeframe=Timeframe(frame)
                        if type(frame) is str and frame in {v.value for v in Timeframe}
                        else None,
                        began_mono_ns=began,
                        ended_mono_ns=ended,
                        elapsed_ns=ended - began,
                        returned=response is not None,
                        body_bytes=None if response is None else len(response.body),
                    )
                )
            else:
                self.overflow += 1

    async def aclose(self) -> None:
        await self.native.aclose()


class Phase(Closed):
    name: Literal["inputs_ready", "before_preview", "after_preview"]
    mono_ns: int
    mark_present: bool
    top_present: bool
    resumes: int
    invalidations: int
    invalidation_mono_ns: int | None
    late_tick_wall_ms: int | None
    bootstrap_started: int | None
    bootstrap_complete: int | None
    bootstrap_pages_completed: int | None


class Report(Closed):
    format: Literal["risk.http.arm.diagnostic.v1"] = "risk.http.arm.diagnostic.v1"
    diagnostic_only: Literal[True] = True
    forwarding_di: Literal[True] = True
    default_preview: Literal[True] = True
    machine: str
    command_exit: int
    original_expected_exit: Literal[0] = 0
    original_assertion_holds: bool
    phases: tuple[Phase, ...]
    timings: tuple[Timing, ...]
    started: int
    overflow: int
    verdict_codes: tuple[RiskCode, ...]
    hub_closed: bool
    streams_closed: bool


class Observer(R12CheckWiring, OfflineLimitsWiring):
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.original = ScenarioRiskWiring()
        self.phases: list[Phase] = []
        self.forward: ForwardHttp | None = None
        self.result: CheckResult | None = None
        super().__init__(self.resources, self.inputs)

    @asynccontextmanager
    async def resources(self) -> AsyncIterator[CheckResources]:
        async with self.original.resources() as native:
            self.forward = ForwardHttp(native.http, native.clock)
            yield replace(native, http=self.forward)

    def snapshot(self, name: Literal["inputs_ready", "before_preview", "after_preview"]) -> None:
        hub = self.original.hub
        assert hub is not None
        value = hub.view.symbol(self.symbol)
        diagnostics = hub.diagnostics()
        invalidation = hub._store.last_invalidation
        finding = (
            None
            if invalidation is None
            else re.fullmatch(
                r"LOOP_STARVED_OR_RESUMED LATE_TICK: wall ([0-9]+) ms", invalidation.reason
            )
        )
        self.phases.append(
            Phase(
                name=name,
                mono_ns=diagnostics.as_of_mono_ns,
                mark_present=value is not None and value.mark is not None,
                top_present=value is not None and value.top is not None,
                resumes=diagnostics.resumes,
                invalidations=hub.health().counters.invalidations,
                invalidation_mono_ns=None if invalidation is None else invalidation.at_mono_ns,
                late_tick_wall_ms=None if finding is None else int(finding[1]),
                bootstrap_started=None
                if diagnostics.keeper is None
                else diagnostics.keeper.bootstraps_started,
                bootstrap_complete=None
                if diagnostics.keeper is None
                else diagnostics.keeper.bootstraps_complete,
                bootstrap_pages_completed=None
                if diagnostics.keeper is None
                else diagnostics.keeper.bootstrap_pages,
            )
        )

    def inputs(self, runtime: VirtualAccountRuntime, hub: MarketHub, clock: Clock) -> HubRiskInputs:
        value = self.original.inputs(runtime, hub, clock)
        self.snapshot("inputs_ready")
        return value

    async def _preview(
        self,
        request: CheckRequest,
        settings: Settings,
        runtime: VirtualAccountRuntime,
        pool: WeightBudget,
        source: BinanceMarketSource,
        inputs: HubRiskInputs,
    ) -> CheckResult:
        assert request.intent.symbol == self.symbol
        assert request.wait_s == 10
        assert str(request.equity) == "10000"
        self.snapshot("before_preview")
        try:
            self.result = await super()._preview(request, settings, runtime, pool, source, inputs)
            return self.result
        finally:
            self.snapshot("after_preview")

    def report(self, code: int) -> Report:
        forward, hub, streams = self.forward, self.original.hub, self.original.streams
        assert forward is not None
        return Report(
            machine=platform.machine(),
            command_exit=code,
            original_assertion_holds=code == 0,
            phases=tuple(self.phases),
            timings=tuple(sorted(forward.timings, key=lambda row: row.ordinal)),
            started=forward.started,
            overflow=forward.overflow,
            verdict_codes=() if self.result is None else self.result.verdict.reason_codes,
            hub_closed=hub is not None and hub.live_tasks == 0 and not hub.running,
            streams_closed=streams is not None and streams.closed,
        )


class ControlHttp:
    """DATA-only port control, outside the measured cold child."""

    def __init__(self, fail: bool) -> None:
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.failure = RuntimeError("DATA") if fail else None
        self.response = HttpResponse(
            status=200, reason="DATA", http_version="1.1", headers=(), body=b"{}", elapsed_ms=0
        )
        self.seen: tuple[HttpRequest, Deadlines] | None = None
        self.closed = False

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        self.seen = request, deadlines
        self.entered.set()
        await self.release.wait()
        if self.failure is not None:
            raise self.failure
        return self.response

    async def aclose(self) -> None:
        self.closed = True


async def _forwarding_control() -> None:
    value = HttpRequest(origin="https://public.example.invalid", path="/fapi/v1/time")
    deadlines = Deadlines(connect_ms=1000, write_ms=1000, read_ms=1000, total_ms=1000)
    for mode in ("response", "exception", "cancel"):
        native = ControlHttp(mode == "exception")
        forward = ForwardHttp(native, SystemClock())
        task = asyncio.create_task(forward.send(value, deadlines))
        await native.entered.wait()
        if mode == "cancel":
            task.cancel()
        else:
            native.release.set()
        outcome = (await asyncio.gather(task, return_exceptions=True))[0]
        assert native.seen is not None
        assert native.seen[0] is value
        assert native.seen[1] is deadlines
        if mode == "response":
            assert outcome is native.response
        elif mode == "exception":
            assert outcome is native.failure
        else:
            assert task.cancelled()
            assert isinstance(outcome, asyncio.CancelledError)
        assert forward.started == len(forward.timings) == 1
        assert forward.timings[0].returned == (mode == "response")
        await forward.aclose()
        assert native.closed


def _run() -> None:
    assert sys.gettrace() is None
    assert sys.getprofile() is None
    with TemporaryDirectory() as directory:
        path = Path(directory) / "intent.json"
        intent = scenario_intent()
        path.write_text(intent.model_dump_json(), encoding="utf-8")
        wiring = Observer(intent.symbol)
        console = StreamConsole(out=StreamSink(io.StringIO()), err=StreamSink(io.StringIO()))
        code = run_risk(
            console, wiring, ["check", "--intent", str(path), "--wait-s", "10", "--equity", "10000"]
        )
    sys.stdout.write(wiring.report(code).model_dump_json() + "\n")


def test_native_arm_risk_http_timing_observer(capsys: pytest.CaptureFixture[str]) -> None:
    source = Path(__file__).resolve()
    code = (
        f"import runpy,sys;sys.path.insert(0,{str(source.parents[2])!r});"
        f"sys.argv=[{str(source)!r},'--observe'];"
        f"runpy.run_path({str(source)!r},run_name='__main__')"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code], capture_output=True, timeout=60, check=False
    )
    assert result.returncode == 0
    assert len(result.stdout) <= 65536
    report = Report.model_validate_json(result.stdout)
    with capsys.disabled():
        sys.stdout.write(report.model_dump_json() + "\n")
    assert report.machine == "aarch64"
    assert report.hub_closed
    assert report.streams_closed
    assert report.original_assertion_holds == (report.command_exit == 0)
    assert report.overflow == 0
    assert report.started == len(report.timings)
    assert [row.ordinal for row in report.timings] == list(range(report.started))
    assert all(
        row.elapsed_ns == row.ended_mono_ns - row.began_mono_ns >= 0 for row in report.timings
    )
    assert all(row.returned == (row.body_bytes is not None) for row in report.timings)
    assert [row.name for row in report.phases] == [
        "inputs_ready",
        "before_preview",
        "after_preview",
    ]
    asyncio.run(_forwarding_control())


if __name__ == "__main__":
    assert sys.argv[1:] == ["--observe"]
    _run()
