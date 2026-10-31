"""Native ARM DATA observer; default R12 preview stays unchanged, no acceptance credit."""

from __future__ import annotations

import io
import platform
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Literal, cast

import pytest
from pydantic import BaseModel, ConfigDict

from tests.unit.ctl.risk_support import ScenarioRiskWiring, scenario_intent
from trader.admin.ctl.output import StreamSink
from trader.admin.ctl.risk import OfflineLimitsWiring, StreamConsole, run_risk
from trader.admin.ctl.risk_wiring import R12CheckWiring
from trader_domain.market_quality import LinkPhase, WindowStats
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from trader.adapters.binance.budget import WeightBudget
    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.admin.ctl.risk import CheckRequest
    from trader.admin.ctl.risk_wiring import CheckResult, HubRiskInputs
    from trader.admin.ctl.virtual_account import VirtualAccountRuntime
    from trader.config.settings import Settings
    from trader.marketdata.session import MarketHub
    from trader_domain.clock import Clock

pytestmark = pytest.mark.probes


class Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class StoreCounts(Closed):
    tops_applied: int
    marks_applied: int
    sessions_applied: int
    klines_seen: int
    klines_unhandled: int
    ghost_rows: int
    st_mismatches: int
    nonpositive_quotes: int
    overage_dropped: int
    age_unchecked: int
    id_regressions: int
    duplicate_tops: int
    mark_regressions: int
    malformed_frames: int
    mark_rows_rejected: int
    unknown_events: int
    overflow_resyncs: int
    listing_updates: int
    connection_downs: int
    invalidations: int


class LinkCounts(Closed):
    frames: int
    bytes_received: int
    sequence_gaps: int
    control_replies: int
    canary_frames: int
    book_tops: int
    depth_events: int
    depth_unhandled: int
    mark_frames: int
    klines: int
    sessions: int
    unknown: int
    malformed: int
    sink_errors: int


class Link(Closed):
    ordinal: int
    phase: LinkPhase
    generation: int
    streams: int
    reconnects_1h: int
    attempts_1h: int
    last_frame_mono_ns: int | None
    counters: LinkCounts


class Pipe(Closed):
    ordinal: int
    phase: LinkPhase
    frames: int
    bytes_received: int
    sequence_gaps: int
    reconnects_1h: int
    last_frame_mono_ns: int | None


class Session(Closed):
    ordinal: int
    live: bool
    frames_received: int
    mark_subscriptions: int
    top_subscriptions: int
    depth_subscriptions: int
    other_subscriptions: int


class KeeperCounts(Closed):
    reads_started: int
    reads_done: int
    bootstraps_started: int
    bootstraps_complete: int
    bootstrap_pages: int


class Snapshot(Closed):
    phase: Literal["inputs_ready", "before_preview", "after_preview"]
    as_of_mono_ns: int
    target_present: bool
    mark_present: bool
    top_present: bool
    mark_received_mono_ns: int | None
    top_received_mono_ns: int | None
    store: StoreCounts
    links: tuple[Link, ...]
    health_pipes: tuple[Pipe, ...]
    feeds_dropped: int
    feeds_conflated: int
    sessions: tuple[Session, ...]
    live_sessions: int
    connect_attempts: int
    clock_available: bool
    clock_invalidations: int
    clock_probes: int
    clock_probe_failures: int
    clock_rejected: int
    crash_count: int
    job_restarts: int
    publisher_passes: int
    resumes: int
    invalidation_kind: Literal["LATE_TICK", "CLOCK_STEP", "OTHER"] | None
    invalidation_mono_ns: int | None
    invalidation_wall_delta_ms: int | None
    loop_lag: WindowStats | None
    keeper: KeeperCounts | None
    history_elapsed_ns: int | None


class Report(Closed):
    format: Literal["risk.upstream.arm.diagnostic.v1"] = "risk.upstream.arm.diagnostic.v1"
    diagnostic_only: Literal[True] = True
    default_preview: Literal[True] = True
    market_resource_data: Literal[True] = True
    machine: str
    command_exit: int
    original_expected_exit: Literal[0] = 0
    original_assertion_holds: bool
    snapshots: tuple[Snapshot, ...]
    verdict_codes: tuple[RiskCode, ...]
    verdict_decision: str | None
    hub_closed: bool
    streams_closed: bool


def _snapshot(
    scenario: ScenarioRiskWiring,
    symbol: str,
    phase: Literal["inputs_ready", "before_preview", "after_preview"],
) -> Snapshot:
    hub, inputs, streams = scenario.hub, scenario.projections, scenario.streams
    assert hub is not None
    assert inputs is not None
    assert streams is not None
    health, diagnostics = hub.health(), hub.diagnostics()
    current = hub.view.symbol(symbol)
    invalidation = hub._store.last_invalidation  # Read-only native diagnostic.
    finding = (
        None
        if invalidation is None
        else re.fullmatch(
            r"LOOP_STARVED_OR_RESUMED (LATE_TICK|CLOCK_STEP): wall ([0-9]+) ms", invalidation.reason
        )
    )
    keeper = hub._candle_keeper  # Read-only native diagnostic.
    history = None if keeper is None else keeper.last_report
    sessions = []
    for index, session in enumerate(streams.sessions):
        subscriptions = tuple(session.peer.subscriptions)
        mark = sum("markPrice" in value for value in subscriptions)
        top = sum("bookTicker" in value for value in subscriptions)
        depth = sum("depth" in value for value in subscriptions)
        sessions.append(
            Session(
                ordinal=index,
                live=session in streams.live_sessions,
                frames_received=session.frames_received,
                mark_subscriptions=mark,
                top_subscriptions=top,
                depth_subscriptions=depth,
                other_subscriptions=len(subscriptions) - mark - top - depth,
            )
        )
    return Snapshot(
        phase=phase,
        as_of_mono_ns=health.as_of_mono_ns,
        target_present=current is not None,
        mark_present=current is not None and current.mark is not None,
        top_present=current is not None and current.top is not None,
        mark_received_mono_ns=None if current is None else current.mark_received_mono_ns,
        top_received_mono_ns=None if current is None else current.top_received_mono_ns,
        store=StoreCounts.model_validate(
            {name: getattr(health.counters, name) for name in StoreCounts.model_fields}
        ),
        links=tuple(
            Link(
                ordinal=index,
                phase=link.phase,
                generation=link.generation,
                streams=link.streams,
                reconnects_1h=link.reconnects_1h,
                attempts_1h=link.attempts_1h,
                last_frame_mono_ns=link.last_frame_mono_ns,
                counters=LinkCounts.model_validate(
                    {name: getattr(link.counters, name) for name in LinkCounts.model_fields}
                ),
            )
            for index, link in enumerate(diagnostics.links)
        ),
        health_pipes=tuple(
            Pipe(
                ordinal=index,
                phase=pipe.state,
                frames=pipe.frames,
                bytes_received=pipe.bytes_received,
                sequence_gaps=pipe.sequence_gaps,
                reconnects_1h=pipe.reconnects_1h,
                last_frame_mono_ns=pipe.last_frame_mono_ns,
            )
            for index, pipe in enumerate(health.connections)
        ),
        feeds_dropped=health.feeds.dropped,
        feeds_conflated=health.feeds.conflated,
        sessions=tuple(sessions),
        live_sessions=len(streams.live_sessions),
        connect_attempts=streams.connect_attempts,
        clock_available=inputs.owned_clock.now_utc_ns() is not None,
        clock_invalidations=diagnostics.clock.invalidations,
        clock_probes=diagnostics.clock.probes,
        clock_probe_failures=diagnostics.clock.probe_failures,
        clock_rejected=diagnostics.clock.probes_rejected,
        crash_count=diagnostics.crash_count,
        job_restarts=sum(diagnostics.job_restarts.values()),
        publisher_passes=diagnostics.publisher_passes,
        resumes=diagnostics.resumes,
        invalidation_kind=None
        if invalidation is None
        else cast(
            'Literal["LATE_TICK", "CLOCK_STEP", "OTHER"]',
            "OTHER" if finding is None else finding[1],
        ),
        invalidation_mono_ns=None if invalidation is None else invalidation.at_mono_ns,
        invalidation_wall_delta_ms=None if finding is None else int(finding[2]),
        loop_lag=health.loop_lag,
        keeper=None
        if diagnostics.keeper is None
        else KeeperCounts.model_validate(
            {name: getattr(diagnostics.keeper, name) for name in KeeperCounts.model_fields}
        ),
        history_elapsed_ns=None if history is None else history.elapsed_ns,
    )


class Observer(R12CheckWiring, OfflineLimitsWiring):
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.original = ScenarioRiskWiring()
        self.snapshots: list[Snapshot] = []
        self.result: CheckResult | None = None
        super().__init__(self.original.resources, self.inputs)

    def inputs(self, runtime: VirtualAccountRuntime, hub: MarketHub, clock: Clock) -> HubRiskInputs:
        value = self.original.inputs(runtime, hub, clock)
        self.snapshots.append(_snapshot(self.original, self.symbol, "inputs_ready"))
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
        self.snapshots.append(_snapshot(self.original, self.symbol, "before_preview"))
        try:
            self.result = await super()._preview(request, settings, runtime, pool, source, inputs)
            return self.result
        finally:
            self.snapshots.append(_snapshot(self.original, self.symbol, "after_preview"))

    def report(self, code: int) -> Report:
        hub, streams = self.original.hub, self.original.streams
        return Report(
            machine=platform.machine(),
            command_exit=code,
            original_assertion_holds=code == 0,
            snapshots=tuple(self.snapshots),
            verdict_codes=() if self.result is None else self.result.verdict.reason_codes,
            verdict_decision=None if self.result is None else self.result.verdict.decision.value,
            hub_closed=hub is not None and hub.live_tasks == 0 and not hub.running,
            streams_closed=streams is not None and streams.closed,
        )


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


def test_native_arm_risk_stream_input_observer(capsys: pytest.CaptureFixture[str]) -> None:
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
    assert [s.phase for s in report.snapshots] == [
        "inputs_ready",
        "before_preview",
        "after_preview",
    ]
    assert all(
        a.as_of_mono_ns <= b.as_of_mono_ns
        for a, b in zip(report.snapshots, report.snapshots[1:], strict=False)
    )
    for snapshot in report.snapshots:
        assert snapshot.live_sessions == sum(s.live for s in snapshot.sessions)
        assert all(value >= 0 for value in snapshot.store.model_dump().values())
        assert all(
            value >= 0 for link in snapshot.links for value in link.counters.model_dump().values()
        )
        assert snapshot.resumes >= 0
        assert (snapshot.invalidation_kind is None) == (snapshot.invalidation_mono_ns is None)
        assert snapshot.history_elapsed_ns is None or snapshot.history_elapsed_ns >= 0
        assert snapshot.feeds_dropped >= 0
        assert snapshot.feeds_conflated >= 0
        assert all(s.frames_received >= 0 for s in snapshot.sessions)
        assert snapshot.mark_present == (snapshot.mark_received_mono_ns is not None)
        assert snapshot.top_present == (snapshot.top_received_mono_ns is not None)
    assert report.original_expected_exit == 0
    assert report.original_assertion_holds == (report.command_exit == 0)


if __name__ == "__main__":
    assert sys.argv[1:] == ["--observe"]
    _run()
