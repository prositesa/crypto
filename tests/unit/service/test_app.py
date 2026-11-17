"""L8 lifetime refusal/cleanup tests; fake ports are explicit unit seams, never native evidence."""

import asyncio
import gc
import grp
import io
import json
import os
import stat
import sys
import weakref
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from threading import Event, get_ident
from types import FrameType, SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import bootstrap_text, valid_bootstrap
from tests.unit.execution.e11_support import Vacant
from tests.unit.execution.test_engine import (
    BOOT,
    TIMING,
    AnsweringWrites,
    NativePlans,
    Orders,
    Uncertainty,
)
from tests.unit.execution.test_native_oms_outcome import native_created_rig
from tests.unit.execution.test_reservations_handoff import (
    HandoffRig,
    HandoffSource,
    clock_config,
    live_world,
)
from tests.unit.marketdata.support import make_policy
from tests.unit.risk.test_engine_evaluate import RELEASE
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_wiring import MarketConfig, MarketRuntime
from trader.admin.vault.scrub import Masker
from trader.config.keys import RUNTIME_HEARTBEAT_INTERVAL_S
from trader.config.settings import Settings, build_settings, load_settings
from trader.execution.engine import ExecEngine
from trader.execution.intake import IntentIntake
from trader.risk.engine import RiskEngine
from trader.store import (
    DatabaseSettings,
    SqliteGrade,
    SqliteGradeRecord,
    Store,
    SynchronousMode,
    core_database_settings,
    market_database_settings,
)
from trader.store.market_schema import MarketSchemaOwner
from trader.store.migrate import MigrationError, SchemaFact
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import app, brain
from trader.sys.service.entry_admission import NativeEntryAdmission
from trader.sys.service.entry_publication import NativeEntryPublication
from trader.sys.service.oms_runtime import (
    AsyncOmsRuntime,
    ExecutionFactory,
    ExecutionInputs,
    OmsRuntime,
)
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.server import PublicMarketHub
from trader_domain.brain_catalog import ProviderId
from trader_domain.clock import (
    Clock,
    ClockOffsetState,
    ClockOffsetUnavailableError,
    ManualClock,
    OffsetEstimate,
    SystemClock,
)
from trader_domain.exec_machine import LocalAction, LocalEvidence, OrderState
from trader_domain.health_wire import CoreHealth
from trader_domain.market_models import StreamHost
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.venue_models import VenueScope
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from trader.marketdata.session import MarketHub
    from trader.store.writer_thread import WriterThread
    from trader_domain.market_ports import MarketRest, Waiter
    from trader_domain.venue_ports import VenueWrites


def settings_at(directory: Path, *, shutdown_s: int = 20) -> Settings:
    paths = {}
    for name in ("data_dir", "backups_dir", "logs_dir", "run_dir"):
        p = directory / name
        p.mkdir(mode=0o700, parents=True)
        paths[name] = str(p)
    bootstrap = directory / "bootstrap.toml"
    bootstrap.write_text(
        bootstrap_text(paths=paths, extra=f"[service]\nshutdown_timeout_s = {shutdown_s}\n"),
        encoding="utf-8",
    )
    return load_settings(bootstrap)


class FakeStore:
    """No SQLite claim: records only the unit port calls."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.database: DatabaseSettings | None = None
        self.waited: bool | None = None

    def open_writer(self, settings: DatabaseSettings, *, wait_for_dead_holder: bool) -> object:
        self.database, self.waited = settings, wait_for_dead_holder
        self.events.append("store.open")
        return object()

    def open_market_schema(
        self, settings: DatabaseSettings, *, wait_for_dead_holder: bool
    ) -> object:
        # Existing isolated service DATA port, never a native SchemaFact healthy witness.
        if settings.path.name != "market.db" or wait_for_dead_holder is not True:
            raise ValueError("isolated market startup contract refused")
        return None

    def grade(self) -> SqliteGradeRecord:
        return SqliteGradeRecord(
            version="3.50.4",
            grade=SqliteGrade.WARN,
            fixed_release=True,
            planned_writers_per_file=1,
            invariants=(),
            reasons=("unit port",),
            ts_utc_ns=1_800_000_000_000_000_000,
        )

    def close(self) -> None:
        self.events.append("store.close")


class FakeVault:
    def __init__(self, events: list[str], state: str) -> None:
        self.events, self.value = events, state

    def state(self) -> str:
        self.events.append("vault.assess")
        return self.value

    def close(self) -> None:
        self.events.append("vault.close")


class FakeHub:
    def __init__(self, events: list[str], *, fail_start: bool = False) -> None:
        self.events, self.fail_start = events, fail_start

    async def start(self) -> None:
        self.events.append("hub.start")
        if self.fail_start:
            raise OSError("foreign PRIVATE-ERROR must never be logged")

    async def stop(self) -> None:
        self.events.append("hub.stop")

    def diagnostics(self) -> SimpleNamespace:
        return SimpleNamespace(clock_estimate=SimpleNamespace(state=ClockOffsetState.NO_TRADE))


class UnavailableExchangeTime:
    """Explicit UNIT port for a FakeHub that owns no exchange clock; never authority."""

    def estimate(self) -> OffsetEstimate:
        raise ClockOffsetUnavailableError("unit port has no exchange clock owner")

    def corrected_utc_ns(self) -> int:
        raise ClockOffsetUnavailableError("unit port has no exchange clock owner")

    def signing_timestamp_ms(self) -> int:
        raise ClockOffsetUnavailableError("unit port has no exchange clock owner")


class FakeWiring:
    def __init__(self, events: list[str], *, fail_start: bool = False) -> None:
        self.events = events
        self.hub = FakeHub(events, fail_start=fail_start)

    def market_settings(self) -> MarketConfig:
        raise AssertionError("service must use the actual hub's automatic configured watch set")

    @asynccontextmanager
    async def runtime(
        self, clock: Clock, *, coinm_host: StreamHost | None = None
    ) -> AsyncIterator[MarketRuntime]:
        del coinm_host
        self.events.append("runtime.enter")
        try:
            yield MarketRuntime(
                hub=cast("MarketHub", self.hub),
                rest=cast("MarketRest", object()),
                clock=clock,
                waiter=cast("Waiter", object()),
                policy=make_policy(),
                exchange_time=UnavailableExchangeTime(),
            )
        finally:
            await self.hub.stop()
            self.events.append("transports.close")


class FakeServer:
    def __init__(self, events: list[str], health: Callable[[], CoreHealth]) -> None:
        self.events, self.health = events, health

    async def start(self) -> None:
        assert self.health().service_state == "STARTING"
        self.events.append("socket.start")

    async def close(self) -> None:
        self.events.append("socket.close")


def make_ports(
    events: list[str],
    *,
    vault_state: str = "KEY_MISSING",
    fail_start: bool = False,
    clock: Clock | None = None,
) -> app.ServicePorts:
    def server(
        hub: PublicMarketHub,
        health: Callable[[], CoreHealth],
        *,
        path: Path,
        socket_gid: int,
        allowed_uids: frozenset[int],
    ) -> FakeServer:
        assert cast("object", hub) is wiring.hub
        assert path.is_absolute()
        assert socket_gid == os.getegid()
        assert allowed_uids <= {0, 1002, 1003}
        return FakeServer(events, health)

    wiring = FakeWiring(events, fail_start=fail_start)
    return app.ServicePorts(
        clock=ManualClock(1_800_000_000_000_000_000) if clock is None else clock,
        store=FakeStore(events),
        wiring=wiring,
        vault=FakeVault(events, vault_state),
        socket_gid=os.getegid(),
        log=app.JsonLog(io.StringIO()),
        server_factory=server,
    )


@pytest.mark.parametrize("state", ["KEY_MISSING", "KEY_WRONG", "ABSENT"])
def test_locked_vault_keeps_public_hub_and_honest_health_alive(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    state: str,
) -> None:
    settings = settings_at(tmp_path)
    events: list[str] = []
    ports = make_ports(events, vault_state=state)
    stop = asyncio.Event()
    snapshots: list[CoreHealth] = []
    original = app.Heartbeat.write

    def write(owner: app.Heartbeat, health: CoreHealth) -> None:
        original(owner, health)
        snapshots.append(health)
        stop.set()

    monkeypatch.setattr(app.Heartbeat, "write", write)
    assert asyncio.run(app.run_service(settings, ports, stop=stop)) == 0
    assert snapshots[0].vault_state == state
    assert snapshots[0].preflight_state == "UNVERIFIED"
    assert snapshots[0].store_state == "WARN"
    assert snapshots[0].service_state == "RUNNING"
    assert events.index("store.open") < events.index("vault.assess") < events.index("hub.start")
    assert events[-5:] == [
        "socket.close",
        "hub.stop",
        "transports.close",
        "store.close",
        "vault.close",
    ]
    store = cast("FakeStore", ports.store)
    assert store.waited is True
    assert store.database is not None
    assert store.database.synchronous is SynchronousMode.FULL
    assert settings.version_of(RUNTIME_HEARTBEAT_INTERVAL_S) == 0
    assert settings.get(RUNTIME_HEARTBEAT_INTERVAL_S) == 5


def test_hub_start_failure_closes_runtime_store_and_vault(tmp_path: Path) -> None:
    settings = settings_at(tmp_path)
    events: list[str] = []
    with pytest.raises(OSError, match="PRIVATE-ERROR"):
        asyncio.run(app.run_service(settings, make_ports(events, fail_start=True)))
    assert "socket.start" not in events
    assert events[-4:] == ["hub.stop", "transports.close", "store.close", "vault.close"]


def test_heartbeat_is_atomic_owned_and_records_both_clocks(tmp_path: Path) -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    ports = make_ports([], clock=clock)
    health = app.HealthState(ports)
    beat = app.Heartbeat(tmp_path)
    try:
        beat.write(health.read())
        before = (tmp_path / "core.alive").stat().st_ino
        clock.advance_ns(5_000_000_000)
        beat.write(health.read())
        after = (tmp_path / "core.alive").stat()
        record = CoreHealth.model_validate_json((tmp_path / "core.alive").read_bytes())
        assert record.ts_mono_ns == 5_000_000_000
        assert record.ts_utc_ns == 1_800_000_005_000_000_000
        assert before != after.st_ino
        assert stat.S_IMODE(after.st_mode) == 0o600
        assert after.st_nlink == 1
        assert sorted(p.name for p in tmp_path.iterdir()) == ["core.alive"]
    finally:
        beat.close()
    with pytest.raises(ValueError, match="closed"):
        beat.write(health.read())


class Protection:
    def __init__(self, *, non_flat: object, verified: object, fail: bool = False) -> None:
        self.values = (non_flat, verified)
        self.fail = fail

    def non_flat(self) -> bool | None:
        if self.fail:
            raise RuntimeError("PRIVATE-ERROR position read")
        return self.values[0]  # type: ignore[return-value]

    def last_protect_verified_ns(self) -> int | None:
        return self.values[1]  # type: ignore[return-value]


def test_e16_heartbeat_reports_unknown_protection_without_an_account(tmp_path: Path) -> None:
    ports = make_ports([])
    assert ports.protection is None
    beat = app.Heartbeat(tmp_path)
    try:
        beat.write(app.HealthState(ports).read())
        record = CoreHealth.model_validate_json((tmp_path / "core.alive").read_bytes())
    finally:
        beat.close()
    assert (record.non_flat, record.last_protect_verified_ns) == (None, None)
    assert set(CoreHealth.model_fields) >= {"non_flat", "last_protect_verified_ns"}


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            Protection(non_flat=True, verified=1_800_000_000_000_000_000),
            (True, 1_800_000_000_000_000_000),
        ),
        (Protection(non_flat=False, verified=None), (False, None)),
        (Protection(non_flat=1, verified=-5), (None, None)),  # a non-native answer is unknown
        (Protection(non_flat=True, verified=7, fail=True), (None, None)),  # a failing read
    ],
)
def test_e16_heartbeat_carries_the_composed_protection_facts(
    source: Protection, expected: tuple[bool | None, int | None]
) -> None:
    ports = make_ports([])
    ports = app.ServicePorts(
        clock=ports.clock,
        store=ports.store,
        wiring=ports.wiring,
        vault=ports.vault,
        socket_gid=ports.socket_gid,
        log=ports.log,
        server_factory=ports.server_factory,
        protection=source,
    )
    health = app.HealthState(ports).read()
    assert (health.non_flat, health.last_protect_verified_ns) == expected


@pytest.mark.parametrize("attack", ["symlink", "hardlink", "mode"])
def test_heartbeat_refuses_unsafe_existing_target(tmp_path: Path, attack: str) -> None:
    victim = tmp_path / "victim"
    victim.write_bytes(b"untouched")
    victim.chmod(0o600)
    target = tmp_path / "core.alive"
    if attack == "symlink":
        target.symlink_to(victim)
    elif attack == "hardlink":
        os.link(victim, target)
    else:
        target.write_bytes(b"old")
        target.chmod(0o644)
    beat = app.Heartbeat(tmp_path)
    try:
        with pytest.raises(ValueError, match="regular file"):
            beat.write(app.HealthState(make_ports([])).read())
    finally:
        beat.close()
    assert victim.read_bytes() == b"untouched"


def test_heartbeat_refuses_replacement_and_removes_only_own_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    beat = app.Heartbeat(tmp_path)
    sample = app.HealthState(make_ports([])).read()
    beat.write(sample)
    target = tmp_path / "core.alive"
    old = tmp_path / "old"
    target.rename(old)
    target.write_bytes(b"foreign replacement")
    target.chmod(0o600)
    try:
        with pytest.raises(ValueError, match="identity changed"):
            beat.write(sample)
    finally:
        beat.close()
    target.unlink()
    old.rename(target)
    beat = app.Heartbeat(tmp_path)

    def refused(*_args: object, **_kwargs: object) -> None:
        raise OSError("private foreign rename text")

    monkeypatch.setattr(os, "replace", refused)
    try:
        with pytest.raises(OSError, match="foreign rename"):
            beat.write(sample)
    finally:
        beat.close()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["core.alive"]


@pytest.mark.parametrize(
    "args",
    [
        (),
        ("--bootstrap",),
        ("--bootstrap", "x", "--oops", "hidden"),
        ("--bootstrap", "x", "--vault-key-fd", "-1"),
        ("--bootstrap", "x", "--vault-key-fd", "True"),
    ],
)
def test_cli_bad_arguments_are_config_refusals_without_echo(
    args: tuple[str, ...], capsys: pytest.CaptureFixture[str]
) -> None:
    assert app.main(args) == 78
    output = capsys.readouterr().out
    assert json.loads(output)["state"] == "CONFIGURATION_REFUSED"
    assert "hidden" not in output


def test_bad_bootstrap_closes_owned_descriptor(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reader, writer = os.pipe()
    try:
        assert (
            app.main(("--bootstrap", str(tmp_path / "missing"), "--vault-key-fd", str(reader)))
            == 78
        )
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(reader)
        assert "CONFIGURATION_REFUSED" in capsys.readouterr().out
    finally:
        os.close(writer)


def test_runtime_exception_is_75_and_never_prints_foreign_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    settings_at(tmp_path)
    events: list[str] = []
    ports = make_ports(events, fail_start=True, clock=SystemClock())
    monkeypatch.setattr(app, "production_ports", lambda _settings, _descriptor, _log: ports)
    assert app.main(("--bootstrap", str(tmp_path / "bootstrap.toml"))) == 75
    output = capsys.readouterr().out
    assert "TEMPORARY_REFUSAL" in output
    assert "PRIVATE-ERROR" not in output
    assert "vault.close" in events


def test_shutdown_timeout_still_closes_other_owned_resources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_at(tmp_path, shutdown_s=1)
    events: list[str] = []
    ports = make_ports(events)
    stop = asyncio.Event()

    async def blocked(_server: FakeServer) -> None:
        await asyncio.Event().wait()

    def write(_owner: app.Heartbeat, _health: CoreHealth) -> None:
        stop.set()

    monkeypatch.setattr(FakeServer, "close", blocked)
    monkeypatch.setattr(app.Heartbeat, "write", write)
    with pytest.raises(TimeoutError):
        asyncio.run(app.run_service(settings, ports, stop=stop))
    assert events[-4:] == ["hub.stop", "transports.close", "store.close", "vault.close"]


def test_actual_public_factory_receives_same_settings_and_resolves_real_group(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = settings_at(tmp_path)
    actual = BinanceMarketWiring.production
    seen: list[object] = []

    def production(values: Settings) -> BinanceMarketWiring:
        seen.append(values)
        return actual(values)

    def group(name: str) -> SimpleNamespace:
        assert name == "coresock"
        return SimpleNamespace(gr_gid=os.getegid())

    monkeypatch.setattr(BinanceMarketWiring, "production", production)
    # grp is an existing Linux owner, not a bootstrap numeric group override.
    monkeypatch.setattr(grp, "getgrnam", group)
    ports = app.production_ports(settings, app.KeyDescriptor(None), app.JsonLog(io.StringIO()))
    try:
        assert seen == [settings]
        assert ports.socket_gid == os.getegid()
        assert isinstance(ports.wiring, BinanceMarketWiring)
        assert repr(ports.vault) == "<NativeVault>"
    finally:
        ports.store.close()
        ports.vault.close()


@pytest.mark.parametrize(
    "marker", ["synthetic-private-sentinel-123456", "-----BEGIN PRIVATE KEY----- synthetic"]
)
def test_json_logs_use_the_existing_registered_custody_masker(marker: str) -> None:
    stream = io.StringIO()
    log = app.JsonLog(stream)
    masker = Masker()
    masker.add(marker)
    log.bind_masker(masker.mask)
    log.emit("unit", value=marker)
    assert marker not in stream.getvalue()
    assert json.loads(stream.getvalue())["value"] == "***"


def test_heartbeat_directory_permission_change_refuses_before_replacing_record(
    tmp_path: Path,
) -> None:
    beat = app.Heartbeat(tmp_path)
    sample = app.HealthState(make_ports([])).read()
    beat.write(sample)
    original = (tmp_path / "core.alive").read_bytes()
    tmp_path.chmod(0o777)
    try:
        with pytest.raises(ValueError, match="foreign-writable"):
            beat.write(sample)
    finally:
        tmp_path.chmod(0o700)
        beat.close()
    assert (tmp_path / "core.alive").read_bytes() == original


@pytest.mark.parametrize("failure", [None, "factory", "start"])
def test_brain_component_lifetime_failure_isolated_from_actual_l8_ports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str | None
) -> None:
    settings = settings_at(tmp_path)
    events: list[str] = []
    ports = make_ports(events)
    stop = asyncio.Event()
    snapshots: list[CoreHealth] = []
    original = app.Heartbeat.write

    class Component:
        async def start(self) -> None:
            events.append("brain.start")
            if failure == "start":
                raise RuntimeError("foreign-private-detail")

        async def close(self) -> None:
            events.append("brain.close")

    expected_settings = settings

    def factory(settings: Settings, clock: Clock, log: brain.BrainLog) -> Component:
        assert settings is expected_settings
        assert clock is ports.clock
        assert log is ports.log
        events.append("brain.factory")
        if failure == "factory":
            raise RuntimeError("foreign-private-detail")
        return Component()

    def write(beat: app.Heartbeat, health: CoreHealth) -> None:
        original(beat, health)
        snapshots.append(health)
        stop.set()

    output = io.StringIO()
    selected = replace(ports, brain_factory=factory, log=app.JsonLog(output))
    ports = selected
    monkeypatch.setattr(app.Heartbeat, "write", write)
    assert asyncio.run(app.run_service(settings, selected, stop=stop)) == 0
    assert snapshots[0].preflight_state == "UNVERIFIED"
    assert snapshots[0].vault_state == "KEY_MISSING"
    assert "foreign-private-detail" not in output.getvalue()
    assert events.index("socket.start") < events.index("brain.factory")
    if failure != "factory":
        assert events.index("brain.close") < events.index("socket.close")
    if failure is not None:
        assert '"state":"REFUSED"' in output.getvalue()


def test_brain_factory_snapshot_uses_registered_caps_and_explicit_models() -> None:

    policy, models = brain.snapshot(build_settings(valid_bootstrap(), ()))
    assert not policy.enabled
    assert models == {}
    assert policy.budget(ProviderId.AGY_CLI).max_calls_week == 1050
    assert policy.budget(ProviderId.GROK_CLI).max_calls_week == 300
    assert policy.budget(ProviderId.OLLAMA).max_calls_week is None


def test_brain_factory_refuses_missing_native_group_without_journal_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    monkeypatch.setattr(os, "geteuid", lambda: 1001)

    def missing(_name: str) -> object:
        raise KeyError("brainrun")

    monkeypatch.setattr(grp, "getgrnam", missing)
    with pytest.raises(RuntimeError, match="NATIVE_BRAINRUN_GROUP_REQUIRED"):
        brain._native_group()


@pytest.mark.parametrize("method", ["estimate", "corrected_utc_ns", "signing_timestamp_ms"])
def test_fake_runtime_exchange_time_is_explicitly_unavailable(method: str) -> None:
    with pytest.raises(ClockOffsetUnavailableError):
        getattr(UnavailableExchangeTime(), method)()


def test_cancelled_resource_close_retains_actual_store_until_native_callback_and_reap(
    tmp_path: Path,
) -> None:
    config = settings_at(tmp_path / "settings-DATA")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_created_rig(directory) as current:
        entered, release = Event(), Event()
        events: list[str] = []
        ports = replace(
            make_ports(events), store=current.risk.runtime, clock=current.risk.runtime.clock
        )

        def block(_writer: object) -> None:
            entered.set()
            assert release.wait(3)

        async def case() -> None:
            resources = app._ResourceClose(ports)
            owner = AsyncOmsRuntime(config, current.risk.runtime, current.risk.durable)
            resources.execution = owner
            await owner.start()
            blocker = asyncio.get_running_loop().run_in_executor(
                None, current.risk.runtime.core_writer.call, block
            )
            operation = None
            try:
                assert await asyncio.to_thread(entered.wait, 3)
                operation = asyncio.create_task(
                    owner.outcome(
                        current.fill.dispatch.key,
                        current.fill.order,
                        LocalEvidence(
                            LocalAction.NOT_SENT, current.risk.runtime.clock.monotonic_ns()
                        ),
                    )
                )
                for _ in range(5):
                    await asyncio.sleep(0)
                assert not operation.done()
                closing = asyncio.create_task(resources.close())
                await asyncio.sleep(0)
                closing.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await closing
                before_store_close = current.risk.runtime._closed
                before_resource_close = resources.closed
                assert not before_store_close
                assert not before_resource_close
                assert resources._supervision is not None
                assert "vault.close" not in events
                release.set()
                await blocker
                result = await operation
                assert result.order.state is OrderState.REJECTED
                await resources.close()
                assert owner.physical_reaped
                assert resources.closed
                assert current.risk.runtime._closed
                assert events[-1] == "vault.close"
            finally:
                release.set()
                await blocker
                if operation is not None:
                    await asyncio.gather(operation, return_exceptions=True)
                await resources.close()

        asyncio.run(case())


def test_actual_run_service_invokes_native_factory_after_open_and_reaps_before_disposal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Native Store/Risk/Engine ownership; market/venue facts remain declared DATA."""
    config = settings_at(tmp_path)
    world = live_world()
    clock = ManualClock(world.inputs.now_utc_ns)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    engines: list[ExecEngine] = []
    worker_ids: list[int] = []
    main_thread = get_ident()

    def open_inputs(settings: Settings, actual: ExecutionStoreRuntime) -> ExecutionInputs:
        assert settings is config
        assert actual is store
        worker_ids.append(get_ident())
        financial = DurableRiskPublication(
            actual.core_writer,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=clock_config(world),
        )
        risk = RiskEngine(
            financial.repository, HandoffSource(world, financial.repository), release_sha256=RELEASE
        )
        intake = IntentIntake(risk)  # No fabricated approval or restored/default-ready state.
        admission = NativeEntryAdmission(
            actual, risk, NativeEntryPublication(risk, financial, actual.intents)
        )
        fixture = HandoffRig(actual, financial, risk, world)
        intent = world.intents[0]
        scope = VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue)

        def build(native: OmsRuntime) -> ExecEngine:
            engine = ExecEngine(
                clock=clock,
                journal=actual.journal,
                writes=cast("VenueWrites", AnsweringWrites(scope, OutcomeClass.ACCEPTED)),
                rows=WRITE_TABLE,
                admission=admission,
                plans=NativePlans(fixture),
                uncertainty=Uncertainty(),
                orders=Orders(actual.journal, OrderState.CREATED),
                oms=native._oms,
                outcomes=native._publication,
                occupancy=Vacant(),
                intake=intake,
                timing=TIMING,
                boot_id=BOOT,
            )
            engines.append(engine)
            return engine

        return ExecutionInputs(financial, build)

    ports = replace(
        make_ports([], clock=clock), store=store, execution=ExecutionFactory(open_inputs)
    )
    stop = asyncio.Event()
    original = app.Heartbeat.write

    def stop_after_heartbeat(beat: app.Heartbeat, sample: CoreHealth) -> None:
        original(beat, sample)
        stop.set()

    monkeypatch.setattr(app.Heartbeat, "write", stop_after_heartbeat)
    assert asyncio.run(app.run_service(config, ports, stop=stop)) == 0
    assert worker_ids
    assert all(thread != main_thread for thread in worker_ids)
    assert len(engines) == 1
    owner = engines[0]._settlement
    assert type(owner) is AsyncOmsRuntime
    assert owner.physical_reaped
    assert store._closed


@pytest.mark.parametrize("vault_failure", [False, True])
def test_actual_store_close_failure_still_retires_vault_and_preserves_all_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, vault_failure: bool
) -> None:
    """Actual SQLite owner close; vault retirement is an explicit unit port seam."""
    clock = ManualClock(1_800_000_000_000_000_000)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
    )
    events: list[str] = []
    original_close = ExecutionStoreRuntime.close

    def close_store(actual: ExecutionStoreRuntime) -> None:
        assert actual is store
        original_close(actual)
        events.append("store.close")
        raise OSError("injected post-close failure")

    class ClosingVault(FakeVault):
        def close(self) -> None:
            super().close()
            if vault_failure:
                raise ValueError("injected vault-close failure")

    resources = app._ResourceClose(
        replace(
            make_ports(events, clock=clock), store=store, vault=ClosingVault(events, "KEY_MISSING")
        )
    )

    async def case() -> None:
        if vault_failure:
            with pytest.raises(BaseExceptionGroup) as failure:
                await resources.close()
            assert [type(error) for error in failure.value.exceptions] == [OSError, ValueError]
        else:
            with pytest.raises(OSError, match="injected post-close failure"):
                await resources.close()
        assert events == ["store.close", "vault.close"]
        assert store._closed
        assert not resources.closed
        assert resources._supervision is not None
        assert not resources._supervision.cancelled()

    try:
        with monkeypatch.context() as patch:
            patch.setattr(ExecutionStoreRuntime, "close", close_store)
            asyncio.run(case())
    finally:
        original_close(store)


def test_released_caller_and_gc_keep_actual_close_owned_until_writer_finishes(  # noqa: PLR0915 -- Keep actual Writer, lost caller, GC and physical retirement oracles together.
    tmp_path: Path,
) -> None:
    """The real Writer stays blocked; caller and ports provide no retained owner."""
    clock = ManualClock(1_800_000_000_000_000_000)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
    )
    writer = store.core_writer
    entered, release = Event(), Event()
    events: list[str] = []

    def block(_writer: object) -> None:
        entered.set()
        assert release.wait(3)

    async def case() -> None:
        ports = replace(make_ports(events, clock=clock), store=store)
        resources = app._ResourceClose(ports)
        observed = weakref.ref(resources)
        blocker = asyncio.get_running_loop().run_in_executor(None, writer.call, block)
        closing: asyncio.Task[None] | None = None
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            closing = asyncio.create_task(resources.close())
            await asyncio.sleep(0)
            closing.cancel()
            with pytest.raises(asyncio.CancelledError):
                await closing
            del resources, ports, closing
            gc.collect()
            retained = observed()
            assert retained is not None
            before_closed = retained.closed
            before_supervision = retained._supervision
            before_writer = writer._writer
            assert not before_closed
            assert before_supervision is not None
            assert not before_supervision.cancelled()
            assert before_writer is not None
            assert "vault.close" not in events
            task = retained._task
            assert task is not None
            assert not task.done()
            release.set()
            await blocker
            await task
            assert retained.closed
            assert retained._supervision is None
            assert writer._writer is None
            assert all(not thread.is_alive() for thread in writer._executor._threads)
            assert events == ["vault.close"]
            del retained, task
            await asyncio.sleep(0)
            gc.collect()
            assert observed() is None
        finally:
            release.set()
            await blocker
            retained = observed()
            if retained is not None:
                await retained.close()

    try:
        asyncio.run(case())
    finally:
        release.set()
        store.close()


def test_failed_actual_close_keeps_loop_owned_debt_after_caller_release_and_gc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Observed failure stays retained; supervision neither retries nor claims closed."""
    clock = ManualClock(1_800_000_000_000_000_000)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
    )
    writer = store.core_writer
    events: list[str] = []
    original = ExecutionStoreRuntime.close

    def close_then_fail(actual: ExecutionStoreRuntime) -> None:
        assert actual is store
        original(actual)
        events.append("store.close")
        raise OSError("public post-close failure")

    async def case() -> None:
        ports = replace(make_ports(events, clock=clock), store=store)
        resources = app._ResourceClose(ports)
        observed = weakref.ref(resources)
        with pytest.raises(OSError, match="public post-close failure"):
            await resources.close()
        del resources, ports
        gc.collect()
        retained = observed()
        assert retained is not None
        assert not retained.closed
        assert retained._task is not None
        assert retained._task.done()
        assert type(retained._task.exception()) is OSError
        assert retained._supervision is not None
        assert not retained._supervision.cancelled()
        assert isinstance(retained._supervision, asyncio.TimerHandle)
        assert writer._writer is None
        assert all(not thread.is_alive() for thread in writer._executor._threads)
        del retained
        for _ in range(3):
            await asyncio.sleep(0)
            gc.collect()
        assert observed() is not None
        assert events == ["store.close", "vault.close"]
        retained = observed()
        assert retained is not None
        assert not retained.closed

    try:
        with monkeypatch.context() as patch:
            patch.setattr(ExecutionStoreRuntime, "close", close_then_fail)
            asyncio.run(case())
    finally:
        original(store)


def test_actual_s1_opens_and_observes_market_metadata_before_server_and_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual Store/S1 metadata order; market/server/vault unit seams supply no native authority."""
    config = settings_at(tmp_path)
    clock = ManualClock(1_800_000_000_000_000_000)
    actual = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    events: list[str] = []
    observed: list[SchemaFact] = []
    owners: list[MarketSchemaOwner] = []
    stop = asyncio.Event()
    original_heartbeat = app.Heartbeat.write

    def server(
        hub: PublicMarketHub,
        health: Callable[[], CoreHealth],
        *,
        path: Path,
        socket_gid: int,
        allowed_uids: frozenset[int],
    ) -> FakeServer:
        del hub, path, socket_gid, allowed_uids
        fact = actual.market_schema_fact()
        assert type(fact) is SchemaFact
        assert fact.database_name == "market.db"
        assert fact.version == 5
        assert health().service_state == "STARTING"
        owner = actual._market
        assert type(owner) is MarketSchemaOwner
        observed.append(fact)
        owners.append(owner)
        return FakeServer(events, health)

    def stop_after_native_heartbeat(heartbeat: app.Heartbeat, sample: CoreHealth) -> None:
        original_heartbeat(heartbeat, sample)
        stop.set()

    monkeypatch.setattr(app.Heartbeat, "write", stop_after_native_heartbeat)
    ports = replace(make_ports(events, clock=clock), store=actual, server_factory=server)
    assert asyncio.run(app.run_service(config, ports, stop=stop)) == 0
    assert len(observed) == len(owners) == 1
    assert owners[0].closed
    assert all(not thread.is_alive() for thread in owners[0]._executor._threads)
    assert actual._closed
    assert actual._market is None


def _observe_s1_market_failure(
    actual: ExecutionStoreRuntime,
    cores: "list[WriterThread]",
    markets: list[MarketSchemaOwner],
    primaries: list[MigrationError],
) -> Callable[[FrameType, str, object], None]:
    """Observe only original declaring frames; never supply a fake fact or source result."""
    core_source = ExecutionStoreRuntime.open_writer.__code__
    open_market_source = ExecutionStoreRuntime.open_market_schema.__code__
    close_source = MarketSchemaOwner.close.__code__

    def observe(frame: FrameType, event: str, _argument: object) -> None:
        if (
            event == "return"
            and frame.f_code is core_source
            and frame.f_locals.get("self") is actual
            and actual._core is not None
        ):
            cores.append(actual._core)
        if event == "call" and frame.f_code is close_source:
            owner = frame.f_locals.get("self")
            if type(owner) is MarketSchemaOwner:
                markets.append(owner)
                caller = frame.f_back
                for _ in range(3):
                    if caller is None:
                        break
                    if (
                        caller.f_code is open_market_source
                        and caller.f_locals.get("self") is actual
                    ):
                        primary = caller.f_locals.get("primary")
                        if type(primary) is MigrationError:
                            primaries.append(primary)
                        break
                    caller = caller.f_back

    return observe


def _make_original_legacy_market(config: Settings, clock: ManualClock) -> DatabaseSettings:
    normal = market_database_settings(config.bootstrap.data_path())
    full = normal.model_copy(update={"synchronous": SynchronousMode.FULL})
    with Store(clock) as original:
        writer = original.open_writer(full)
        writer.execute("CREATE TABLE retained_fact(value TEXT) STRICT")
        writer.execute("INSERT INTO retained_fact(value) VALUES('retained')")
    return normal


@pytest.mark.parametrize("cleanup_failure", [False, True])
def test_actual_s1_legacy_market_refusal_preserves_primary_and_retires_core_before_no_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cleanup_failure: bool
) -> None:
    config = settings_at(tmp_path)
    clock = ManualClock(1_800_000_000_000_000_000)
    normal = _make_original_legacy_market(config, clock)
    actual = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    events: list[str] = []
    ports = replace(make_ports(events, clock=clock), store=actual)
    original_market_close = MarketSchemaOwner.close
    previous = sys.getprofile()
    primaries: list[MigrationError] = []
    cores: list[WriterThread] = []
    markets: list[MarketSchemaOwner] = []
    attempts: list[MarketSchemaOwner] = []
    secondary = OSError("injected after actual failed-market retirement")

    def close_after_actual_retirement(owner: MarketSchemaOwner) -> None:
        original_market_close(owner)
        attempts.append(owner)
        if cleanup_failure:
            raise secondary

    sys.setprofile(_observe_s1_market_failure(actual, cores, markets, primaries))
    try:
        with monkeypatch.context() as patch:
            patch.setattr(MarketSchemaOwner, "close", close_after_actual_retirement)
            with pytest.raises(MigrationError, match="UNVERSIONED_NONEMPTY") as caught:
                asyncio.run(app.run_service(config, ports))
    finally:
        sys.setprofile(previous)
    assert len(primaries) == 1
    assert caught.value is primaries[0]
    assert len(cores) == len(markets) == len(attempts) == 1
    assert all(not thread.is_alive() for thread in cores[0]._executor._threads)
    assert markets[0].closed
    assert all(not thread.is_alive() for thread in markets[0]._executor._threads)
    assert "server.start" not in events
    assert "hub.start" not in events
    assert "vault.close" in events
    stream = cast("io.StringIO", ports.log._stream)
    assert not any(
        json.loads(line).get("state") == "RUNNING" for line in stream.getvalue().splitlines()
    )
    if cleanup_failure:
        assert caught.value.__cause__ is secondary
        assert actual._market_retirement_failure is secondary
        assert actual._close_failure is secondary
    else:
        assert actual._market is None
    with Store(clock) as old:
        reader = old.open_reader(normal)
        assert reader.query("SELECT value FROM retained_fact") == [("retained",)]
        assert reader.query("SELECT name FROM sqlite_schema WHERE name='schema_migrations'") == []
