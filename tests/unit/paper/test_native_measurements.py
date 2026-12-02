"""Finite original-engine measurements, with router identity supplied by the receipt.

The same owned workload runs on x86. Its numbers are not router evidence until
the official native receipt binds target and architecture. P10's accepted CPU/WS
factors and the existing SafeBox benchmark are reused, never rerun here. No REST
request, model, credential, scheduler service or new performance limit is added.
"""

from __future__ import annotations

import asyncio
import gc
import json
import os
import platform
import resource
import sys
from contextlib import suppress
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned
from tests.unit.shadow import request, study
from tests.unit.sim import NOW, frame, order, profile
from trader.admin.ctl.market_real_wiring import AsyncioWaiter
from trader.marketdata.loopmon import LoopLagMonitor
from trader.shadow.ledger import ShadowLedger
from trader.shadow.runtime import ShadowCaps, ShadowEngine
from trader.shadow.store import AuditShadowSink
from trader.store import core_database_settings
from trader.store.writer_thread import WriterThread
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock, SystemClock
from trader_domain.exchange_models import Side, TimeInForce
from trader_domain.paper_queue import QueuePolicy
from trader_domain.risk_intent import IntentKey
from trader_domain.shadow_thinning import GovernorDecision, governor_decision
from trader_domain.venue_core import CoreTrade, VenueCore
from trader_domain.venue_profile import VenueProfile

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.shadow.runtime import ShadowStudy
    from trader_domain.shadow_thinning import GovernorVerdict
    from trader_domain.venue_core import MarketFrame
    from trader_domain.venues import InstrumentKey

BOOT = """import sys
sys.path.insert(0,sys.argv[1])
from tests.unit.paper.test_native_measurements import measure_owned_child
measure_owned_child(sys.argv[2],int(sys.argv[3]))
"""


def check_deadline(clock: SystemClock, deadline_ns: int) -> None:
    if clock.monotonic_ns() >= deadline_ns:
        raise TimeoutError("original finite measurement deadline expired")


def cpu_ns() -> int:
    """Kernel CPU accounting, not an alternate host-clock implementation."""
    current = resource.getrusage(resource.RUSAGE_SELF)
    return round((current.ru_utime + current.ru_stime) * 1_000_000_000)


def rss_kib() -> int | None:
    """Read only this owned process's current Linux resident set."""
    for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1])
    return None


def scheduling() -> dict[str, object]:
    """A lower priority is applied to THIS child only and never restored globally."""
    result: dict[str, object] = {
        "pid": os.getpid(),
        "uid": os.getuid(),
        "requested_nice": 19,
        "nice_before": os.getpriority(os.PRIO_PROCESS, 0),
        "scheduler_before": os.sched_getscheduler(0),
        "requested_scheduler": "SCHED_IDLE",
    }
    operations: tuple[tuple[str, Callable[[], None]], ...] = (
        ("nice", lambda: os.setpriority(os.PRIO_PROCESS, 0, 19)),
        ("scheduler", lambda: os.sched_setscheduler(0, os.SCHED_IDLE, os.sched_param(0))),
    )
    for name, operation in operations:
        try:
            operation()
        except OSError as error:
            result[name + "_refused_errno"] = error.errno
    result["nice_after"] = os.getpriority(os.PRIO_PROCESS, 0)
    result["scheduler_after"] = os.sched_getscheduler(0)
    result["sched_idle_value"] = os.SCHED_IDLE
    return result


@dataclass(frozen=True)
class PrimitiveMeasurement:
    name: str
    operations: int
    wall_ns: tuple[int, ...]
    cpu_ns: int


def primitive_measurements(
    clock: SystemClock, deadline_ns: int
) -> tuple[PrimitiveMeasurement, ...]:
    reports: list[PrimitiveMeasurement] = []
    for selected in ("BASE", "STRESS"):
        configured = VenueProfile.model_validate(
            {**dict(profile()), "maker_queue": QueuePolicy(selected, Decimal(1), Decimal("0.001"))},
            strict=True,
        )
        engines: list[VenueCore] = []
        for _ in range(32):
            check_deadline(clock, deadline_ns)
            source_clock = ManualClock(NOW)
            core = VenueCore(
                configured,
                source_clock,
                wallet=Decimal(100000),
                isolated_collateral=Decimal(10000),
                leverage=10,
            )
            core.observe(frame(bids=(("99", "1"),)), book_sequence=1)
            core.accept(order(configured, price="99", tif=TimeInForce.GTC))
            engines.append(core)
        durations: list[int] = []
        trade = CoreTrade(
            1,
            NOW,
            Decimal("98.99"),
            Decimal("0.001"),
            Side.SELL,
            "public:primitive:through:1",
        )
        before_cpu = cpu_ns()
        for core in engines:
            check_deadline(clock, deadline_ns)
            started = clock.monotonic_ns()
            core.observe_trade(trade)
            durations.append(clock.monotonic_ns() - started)
            assert core.quantity == 1
        reports.append(
            PrimitiveMeasurement(
                selected + "_queue_fill", len(durations), tuple(durations), cpu_ns() - before_cpu
            )
        )
        durations = []
        rate = Decimal("0.001")
        before_cpu = cpu_ns()
        for core in engines:
            check_deadline(clock, deadline_ns)
            started = clock.monotonic_ns()
            income = core.funding("public:primitive:funding:1", rate, utc_ns=NOW)
            durations.append(clock.monotonic_ns() - started)
            assert income.amount == Decimal("-0.1")
        reports.append(
            PrimitiveMeasurement(
                selected + "_funding", len(durations), tuple(durations), cpu_ns() - before_cpu
            )
        )
        durations = []
        payload = order(configured, serial=2, side=Side.SELL, reduce_only=True)
        before_cpu = cpu_ns()
        for core in engines:
            check_deadline(clock, deadline_ns)
            started = clock.monotonic_ns()
            core.accept(payload)
            durations.append(clock.monotonic_ns() - started)
            assert core.quantity == 0
        reports.append(
            PrimitiveMeasurement(
                selected + "_market_close", len(durations), tuple(durations), cpu_ns() - before_cpu
            )
        )
        snapshots = tuple(core.export_state() for core in engines)
        restore_clock = ManualClock(NOW)
        durations = []
        before_cpu = cpu_ns()
        for snapshot in snapshots:
            check_deadline(clock, deadline_ns)
            started = clock.monotonic_ns()
            restored = VenueCore.restore_snapshot(
                snapshot,
                restore_clock,
                initial_wallet=Decimal(100000),
                initial_collateral=Decimal(10000),
                initial_leverage=10,
            )
            durations.append(clock.monotonic_ns() - started)
            assert restored.quantity == 0
        reports.append(
            PrimitiveMeasurement(
                selected + "_restore", len(durations), tuple(durations), cpu_ns() - before_cpu
            )
        )
    return tuple(reports)


def capped_studies() -> tuple[ShadowStudy, ...]:
    original = study()
    result: list[ShadowStudy] = []
    for index in range(6):
        runs = []
        for variant in range(5):
            template = original.champion if variant == 0 else original.variants[0]
            identity = IntentKey.model_validate(
                {
                    **dict(template.intent_key),
                    "strategy_version_id": f"brk_vol@v1.{variant + 2}#9f3a1c22",
                    "trigger_ref": f"opp_01JC000000000000000000000{index}",
                },
                strict=True,
            )
            runs.append(
                replace(
                    template,
                    run_ref=f"study:{index}:run:{variant}",
                    lineage_ref=f"lineage:{variant}",
                    intent_key=identity,
                )
            )
        result.append(
            replace(
                original, study_ref=f"study:{index}", champion=runs[0], variants=tuple(runs[1:])
            )
        )
    return tuple(result)


def observed_governor(monitor: LoopLagMonitor) -> GovernorVerdict:
    lag = monitor.stats().p99
    return governor_decision(None if lag is None else Decimal(lag), 50)


async def populate_shadow(
    runtime: ShadowEngine,
    requested: tuple[ShadowStudy, ...],
    source_clock: ManualClock,
    monitor: LoopLagMonitor,
    deadline_ns: int,
) -> tuple[tuple[ShadowStudy, ...], int]:
    active = [
        original
        for original in requested
        if await runtime.start(
            original, source_clock, observed_governor(monitor), deadline_ns=deadline_ns
        )
    ]
    governor = observed_governor(monitor)
    if governor.decision is not GovernorDecision.RUN:
        return tuple(active), 0
    if active:
        await runtime.observe(
            requested[0].champion.profile.key,
            frame(),
            1,
            source_clock,
            governor,
            deadline_ns=deadline_ns,
        )
    accepted_orders = 0
    for original in active:
        for run in (original.champion, *original.variants):
            governor = observed_governor(monitor)
            if governor.decision is not GovernorDecision.RUN:
                return tuple(active), accepted_orders
            identity, payload = request(run)
            accepted = await runtime.order(
                run.run_ref, identity, payload, source_clock, governor, deadline_ns=deadline_ns
            )
            assert accepted is not None
            assert runtime.snapshot(run.run_ref).quantity == 1
            accepted_orders += 1
    return tuple(active), accepted_orders


async def measured_updates(
    runtime: ShadowEngine,
    source_clock: ManualClock,
    monitor: LoopLagMonitor,
    clock: SystemClock,
    key: InstrumentKey,
    deadline_ns: int,
) -> tuple[int, int, GovernorVerdict]:
    calls = 0
    original_observe = VenueCore.observe

    def observe(core: VenueCore, event: MarketFrame, *, book_sequence: int | None = None) -> None:
        nonlocal calls
        calls += 1
        original_observe(core, event, book_sequence=book_sequence)

    final = observed_governor(monitor)
    performed = 0
    waiter = AsyncioWaiter(clock)
    with patch.object(VenueCore, "observe", observe):
        for sequence in range(2, 130):
            check_deadline(clock, deadline_ns)
            final = observed_governor(monitor)
            if final.decision is not GovernorDecision.RUN:
                break
            await runtime.observe(
                key,
                frame(sequence=sequence),
                sequence,
                source_clock,
                final,
                deadline_ns=deadline_ns,
            )
            performed += 1
            await waiter.wait_until(clock.monotonic_ns())
    return performed, calls, observed_governor(monitor)


async def shadow_measurement(
    directory: Path, clock: SystemClock, deadline_ns: int
) -> dict[str, object]:
    waiter = AsyncioWaiter(clock)
    monitor = LoopLagMonitor(clock, waiter, window_ns=FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
    stop = asyncio.Event()
    ticker = asyncio.create_task(monitor.run(stop))
    owner = None
    runtime = None
    requested = capped_studies()
    try:
        while monitor.ticks == 0:
            check_deadline(clock, deadline_ns)
            await waiter.wait_until(min(deadline_ns, clock.monotonic_ns() + monitor.period_ns))
        check_deadline(clock, deadline_ns)
        initial = observed_governor(monitor)
        owner = WriterThread(
            core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
        )
        sink = AuditShadowSink(owner, actor="SYSTEM", max_payload_bytes=1_000_000)
        runtime = ShadowEngine(
            ShadowLedger("native-cap-measurement", sink),
            ShadowCaps(4, 6, "explicit-approved-cap-workload"),
            lifetime_clock=clock,
        )
        source_clock = ManualClock(NOW)
        active, accepted_orders = await populate_shadow(
            runtime, requested, source_clock, monitor, deadline_ns
        )
        start_cpu, start_wall, resident_before = cpu_ns(), clock.monotonic_ns(), rss_kib()
        performed, core_calls, final = (
            await measured_updates(
                runtime,
                source_clock,
                monitor,
                clock,
                requested[0].champion.profile.key,
                deadline_ns,
            )
            if len(active) == 6 and accepted_orders == 30
            else (0, 0, initial)
        )
        result: dict[str, object] = {
            "caps": {
                "max_variants": 4,
                "max_studies": 6,
                "source": "explicit approved PLAN values passed to original ShadowCaps",
            },
            "requested_studies": 6,
            "requested_runs_per_study": 5,
            "started_studies": len(active),
            "active_runs": sum(1 + len(s.variants) for s in active),
            "accepted_orders_at_caps": accepted_orders,
            "requested_updates": 128,
            "performed_updates": performed,
            "core_observe_calls": core_calls,
            "workload_disposition": (
                "COMPLETE_AT_EXPLICIT_CAPS" if performed == 128 else "PARTIAL_OR_PAUSED"
            ),
            "cpu_ns": cpu_ns() - start_cpu,
            "wall_ns": clock.monotonic_ns() - start_wall,
            "rss_before_kib": resident_before,
            "rss_at_caps_kib": rss_kib(),
            "loop_samples": monitor.stats().n,
            "loop_p99_ms": monitor.stats().p99,
            "loop_pause_threshold_ms": 50,
            "initial_governor": initial.decision.value,
            "final_governor": final.decision.value,
            "input": "public synthetic constant-price STRESS frame, no network or provider",
        }
        return result
    finally:
        try:
            if runtime is not None:
                await runtime.close(ManualClock(NOW), deadline_ns=deadline_ns)
        finally:
            if owner is not None:
                owner.close()
            stop.set()
            ticker.cancel()
            with suppress(asyncio.CancelledError):
                await ticker


def measure_owned_child(directory: str, deadline_ns: int) -> None:
    clock = SystemClock()
    check_deadline(clock, deadline_ns)
    before = scheduling()
    primitives = primitive_measurements(clock, deadline_ns)
    gc.collect()
    shadow = asyncio.run(shadow_measurement(Path(directory), clock, deadline_ns))
    unmeasured = [
        "deployed_lab_uid",
        "registered_runtime_cap_source",
        "cold_reused_public_REST_witness",
        "current_qualified_SafeBox_hop",
    ]
    if shadow["workload_disposition"] != "COMPLETE_AT_EXPLICIT_CAPS":
        unmeasured.append("full_cap_shadow_cpu_original_governor_paused_or_partial")
    result = {
        "schema": "P13_FINITE_MEASUREMENTS_V1",
        "architecture": platform.machine(),
        "platform": sys.platform,
        "runner_marker": os.environ.get("LINUX_GATE_TARGET"),
        "deadline_ns": deadline_ns,
        "scheduling": before,
        "load_average": os.getloadavg(),
        "cpu_count": os.cpu_count(),
        "primitives": [asdict(row) for row in primitives],
        "primitive_timing_scope": (
            "wall wraps named Core call; batch CPU also includes deadline reads and assertions"
        ),
        "shadow": shadow,
        "unmeasured": unmeasured,
        "scope": "owned process only; native target/source identity belongs to official receipt",
    }
    encoded = json.dumps(result, sort_keys=True, allow_nan=False) + "\n"
    check_deadline(clock, deadline_ns)
    sys.stdout.write(encoded)


def test_original_primitive_and_explicit_shadow_cap_measurements(
    tmp_path: Path, record_testsuite_property: Callable[[str, object], None]
) -> None:
    clock = SystemClock()
    deadline_ns = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    compile(BOOT, "<owned-p13-measurement-child>", "exec")
    root = Path(__file__).resolve().parents[3]
    remaining = (deadline_ns - clock.monotonic_ns()) / NS_PER_S
    done = run_owned(
        [sys.executable, "-I", "-c", BOOT, str(root), str(tmp_path), str(deadline_ns)],
        cwd=root,
        timeout_s=remaining,
    )
    record_testsuite_property("P13_FINITE_MEASUREMENTS_V1", done.stdout.strip())
    sys.stdout.write(done.stdout)
    assert done.returncode == 0, done.stdout + done.stderr
    check_deadline(clock, deadline_ns)
    result = json.loads(done.stdout)
    assert result["schema"] == "P13_FINITE_MEASUREMENTS_V1"
    assert result["deadline_ns"] == deadline_ns
    assert result["platform"] == "linux"
    assert len(result["primitives"]) == 8
    for row in result["primitives"]:
        assert row["operations"] == 32
        assert len(row["wall_ns"]) == 32
        assert all(value >= 0 for value in row["wall_ns"])
        assert row["cpu_ns"] >= 0
    assert result["shadow"]["caps"]["max_variants"] == 4
    assert result["shadow"]["caps"]["max_studies"] == 6
    assert 0 <= result["shadow"]["started_studies"] <= 6
    assert result["shadow"]["active_runs"] == 5 * result["shadow"]["started_studies"]
    assert 0 <= result["shadow"]["accepted_orders_at_caps"] <= result["shadow"]["active_runs"]
    assert result["shadow"]["requested_updates"] == 128
    assert 0 <= result["shadow"]["performed_updates"] <= 128
    policy = result["scheduling"]
    if "nice_refused_errno" not in policy:
        assert policy["nice_after"] == 19
    if "scheduler_refused_errno" not in policy:
        assert policy["scheduler_after"] == policy["sched_idle_value"]
