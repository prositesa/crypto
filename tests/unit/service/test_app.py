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
from dataclasses import fields, replace
from pathlib import Path
from threading import Event, get_ident
from types import FrameType, SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import bootstrap_text, row, valid_bootstrap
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
from trader.adapters.base.transport import PatternScrubber
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_wiring import MarketConfig, MarketRuntime
from trader.config.keys import PHASE_5_JOURNAL_KEYS, RUNTIME_HEARTBEAT_INTERVAL_S
from trader.config.settings import Settings, build_settings, load_settings
from trader.execution.engine import ExecEngine
from trader.execution.intake import IntentIntake
from trader.marketdata.session import MarketHub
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
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.oms_runtime import (
    AsyncOmsRuntime,
    ExecutionFactory,
    ExecutionInputs,
    OmsRuntime,
)
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.runtime_inputs import RuntimeInputsUnavailableError
from trader.sys.service.safety_runtime import SafetyRuntime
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
from trader_domain.risk_state import RiskState
from trader_domain.venue_models import VenueScope
from trader_domain.venues import venue_of

if TYPE_CHECKING:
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
        ("--bootstrap", "x", "--vault-key-fd", "3"),
        ("--vault-key-fd", "3", "--bootstrap", "x"),
        ("--bootstrap", "x", "--bootstrap", "y"),
    ],
)
def test_cli_bad_arguments_are_config_refusals_without_echo(
    args: tuple[str, ...], capsys: pytest.CaptureFixture[str]
) -> None:
    assert app.main(args) == 78
    output = capsys.readouterr().out
    assert json.loads(output)["state"] == "CONFIGURATION_REFUSED"
    assert "hidden" not in output


def test_core_argv_accepts_the_bootstrap_alone() -> None:
    """P6R-08 (SI9 single key custody): Core takes ``--bootstrap PATH`` and nothing else."""
    assert app.parse_arguments(("--bootstrap", "/etc/trader/bootstrap.toml")) == app.Arguments(
        Path("/etc/trader/bootstrap.toml")
    )
    assert [field.name for field in fields(app.Arguments)] == ["bootstrap"]
    for words in (
        ("--bootstrap", "x", "--vault-key-fd", "3"),
        ("--vault-key-fd", "3", "--bootstrap", "x"),
        ("--vault-key-fd", "3"),
    ):
        with pytest.raises(ValueError, match="invalid service arguments"):
            app.parse_arguments(words)


def test_a_key_descriptor_is_refused_before_composition_and_never_touched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    settings_at(tmp_path)

    def forbidden(*_args: object, **_kwargs: object) -> app.ServicePorts:
        raise AssertionError("a key descriptor argument reached the composition")

    monkeypatch.setattr(app, "production_ports", forbidden)
    reader, writer = os.pipe()
    try:
        bootstrap = str(tmp_path / "bootstrap.toml")
        assert app.main(("--bootstrap", bootstrap, "--vault-key-fd", str(reader))) == 78
        assert "CONFIGURATION_REFUSED" in capsys.readouterr().out
        os.fstat(reader)  # Core neither read nor closed a descriptor it does not own
    finally:
        os.close(reader)
        os.close(writer)


def test_runtime_exception_is_75_and_never_prints_foreign_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    settings_at(tmp_path)
    events: list[str] = []
    ports = make_ports(events, fail_start=True, clock=SystemClock())
    monkeypatch.setattr(app, "production_ports", lambda _settings, _log: ports)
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
    ports = app.production_ports(settings, app.JsonLog(io.StringIO()))
    try:
        assert seen == [settings]
        assert ports.socket_gid == os.getegid()
        assert type(ports.wiring) is ProductionExecutionBootstrap
        assert isinstance(ports.wiring._public, BinanceMarketWiring)
        assert ports.bootstrap is ports.wiring
        assert type(ports.vault) is app.KeylessVault
        assert ports.vault.state() == app.KEYLESS_VAULT_STATE == "ABSENT"
    finally:
        ports.store.close()
        ports.vault.close()


def test_json_logs_scrub_a_private_key_header_and_bind_no_custody_masker() -> None:
    marker = "-----BEGIN PRIVATE KEY----- synthetic"
    stream = io.StringIO()
    log = app.JsonLog(stream)
    assert not hasattr(log, "bind_masker")
    log.emit("unit", value=marker)
    assert marker not in stream.getvalue()
    assert "synthetic" not in json.loads(stream.getvalue())["value"]


def test_the_keyless_vault_reports_one_fixed_state_and_holds_nothing() -> None:
    vault = app.KeylessVault()
    assert vault.state() == vault.state() == "ABSENT"
    vault.close()
    assert vault.state() == "ABSENT"
    assert repr(vault) == "<KeylessVault>"
    assert not hasattr(app, "KeyDescriptor")
    assert not hasattr(app, "NativeVault")


def test_native_health_reports_the_same_keyless_vault_state_as_the_preflight() -> None:
    """With the native bootstrap the Store grade stays UNKNOWN; the keyless vault does not."""
    native = cast("ProductionExecutionBootstrap", object())
    ports = replace(make_ports([]), vault=app.KeylessVault(), bootstrap=native)
    health = app.HealthState(ports).read()
    assert health.vault_state == app.KEYLESS_VAULT_STATE == "ABSENT"
    assert health.store_state == "UNKNOWN"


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


def test_actual_service_factory_binds_native_primary_data_before_exposure_and_retires_it(  # noqa: PLR0915 -- Whole service startup/physical-retirement witness; no readiness claim.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.execution.test_engine import BOUNDS  # noqa: PLC0415
    from trader.adapters.base.sbox_client import SignedVenueClient  # noqa: PLC0415 -- Actual closed native client, no fake peer/admission.
    from trader.adapters.binance.trade_face import BinanceTradeFace  # noqa: PLC0415
    from trader.store.repos.order_machine import OrderMachineError, registered_machine  # noqa: PLC0415
    from trader.sys.power.boot import read_boot_id  # noqa: PLC0415
    from trader.sys.service.order_records import NativeOrderRecords  # noqa: PLC0415
    from trader.sys.service.production_ports import StoreDispatchContexts  # noqa: PLC0415

    config = settings_at(tmp_path)
    world = live_world()
    clock = ManualClock(world.inputs.now_utc_ns)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    sources: list[NativeOrderRecords] = []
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
            clock_config=replace(clock_config(world), clock=actual.clock),
        )
        risk = RiskEngine(
            financial.repository, HandoffSource(world, financial.repository), release_sha256=RELEASE
        )
        admission = NativeEntryAdmission(
            actual, risk, NativeEntryPublication(risk, financial, actual.intents)
        )
        intent = world.intents[0]
        scope = VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue)
        boot = read_boot_id()
        face = BinanceTradeFace(
            scope,
            clock,
            rows=WRITE_TABLE,
            gate=SignedVenueClient(clock, profile_source=None, live_lock=None),
            registry=None,
            contexts=StoreDispatchContexts(actual.journal, boot_id=boot, bounds=BOUNDS),
            rates=None,
        )
        source = NativeOrderRecords(settings, actual, financial, face, boot_id=boot)
        sources.append(source)
        fixture = HandoffRig(actual, financial, risk, world)

        def build(native: OmsRuntime) -> ExecEngine:
            engine = ExecEngine(
                clock=clock,
                journal=native._journal,
                writes=face,
                rows=WRITE_TABLE,
                admission=admission,
                plans=NativePlans(fixture),
                uncertainty=Uncertainty(),
                orders=source,
                oms=native._oms,
                outcomes=native._publication,
                occupancy=Vacant(),
                intake=IntentIntake(risk),
                timing=TIMING,
                boot_id=boot,
            )
            engines.append(engine)
            return engine

        return ExecutionInputs(financial, build)

    ports = replace(
        make_ports([], clock=clock), store=store, execution=ExecutionFactory(open_inputs)
    )
    stop = asyncio.Event()
    original = app.Heartbeat.write

    def stop_after_actual_heartbeat(beat: app.Heartbeat, sample: CoreHealth) -> None:
        original(beat, sample)
        assert len(sources) == len(engines) == 1
        assert engines[0]._orders is sources[0]
        assert engines[0]._machine_port is sources[0]
        from trader.execution.oms import OMS  # noqa: PLC0415
        from trader.store.journal_db import DbJournal  # noqa: PLC0415

        assert type(engines[0]._journal) is DbJournal
        assert type(engines[0]._oms) is OMS
        assert engines[0]._journal._machine_owner() is sources[0]._machine
        assert engines[0]._oms._machine_owner() is sources[0]._machine
        assert not engines[0]._submitted
        stop.set()

    monkeypatch.setattr(app.Heartbeat, "write", stop_after_actual_heartbeat)
    assert asyncio.run(app.run_service(config, ports, stop=stop)) == 0
    assert worker_ids
    assert all(thread != main_thread for thread in worker_ids)
    assert len(sources) == len(engines) == 1
    runtime = engines[0]._settlement
    assert type(runtime) is AsyncOmsRuntime
    assert runtime.physical_reaped
    assert runtime.disposal_ready
    assert store._closed
    with pytest.raises(OrderMachineError, match="ORDER_MACHINE_NATIVE_OWNER_RETIRED"):
        registered_machine(sources[0]._writer)
    # Actual App/API wiring is exercised, but the registry/rates/profile/live
    # admission deliberately remain missing and never become default-ready.
    assert not engines[0]._submitted


@pytest.mark.skipif(os.name != "posix", reason="native Linux UID broker required")
@pytest.mark.parametrize("scenario", ["fresh_missing", "live_missing", "live_pending_cancel"])
def test_native_default_public_reads_survive_missing_execution_without_effect_authority(  # noqa: C901, PLR0915 -- One actual default service/public peer/retirement lifetime.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
) -> None:
    """Real default bootstrap/Store/Hub/IPC; public transport and locked vault are DATA.

    The fixed retained broker proves Root0 positivePID on an abstract test endpoint
    invoking the SAME original _accept. This does not prove authorized filesystem
    custody, active slot, LIVE/PAPER execution or an installed IMAGE factory.
    """
    from uuid import uuid4  # noqa: PLC0415 -- Test-only broker boundary.

    from scripts.linux_uid_peer_fixture import start_sender  # noqa: PLC0415

    from trader.adapters.base.transport import (  # noqa: PLC0415
        Deadlines,
        HttpRequest,
        HttpResponse,
        HttpTransport,
        StreamSettings,
        TransportKind,
        TransportSettings,
    )
    from trader.sys.service import admin_composition, execution_bootstrap  # noqa: PLC0415
    from trader.sys.service.server import CoreServer, PeerSocket, peer_identity  # noqa: PLC0415
    from trader_domain import admin_wire, health_wire  # noqa: PLC0415
    from trader_domain.stream_seam import (  # noqa: PLC0415
        StreamDeadlines,
        StreamRefusedError,
        StreamSession,
        StreamTarget,
        StreamTransport,
    )

    assert os.geteuid() == 1000  # Original ordinary Gate fixture; not Root pytest.
    base = settings_at(tmp_path)
    journal_key = next(k for k in PHASE_5_JOURNAL_KEYS if k.name == "exec.journal.db_timeout_ms")
    settings = build_settings(base.bootstrap, (row(journal_key, str(FUNCTIONAL_JOURNAL_WAIT_MS)),))
    # This UID1000 Core/public-read case has no installed UID1001 TOOL parent.
    # E18 tests own that separate endpoint; keep its production custody guards intact.
    monkeypatch.setattr(type(settings.bootstrap), "tool_socket_path", lambda _config: None)
    with_native_financial = scenario != "fresh_missing"
    cancel_pending = scenario == "live_pending_cancel"
    safety_entered, safety_release = Event(), Event()
    events: list[str] = []
    monkeypatch.setattr(
        admin_composition, "EMERGENCY_DIRECTORY", settings.bootstrap.data_path() / "emergency"
    )

    class PublicUnavailable:
        closed = False
        calls = 0

        async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
            assert request.method.value == "GET"
            assert deadlines is not None
            self.calls += 1
            return HttpResponse(
                status=503, reason="DATA", http_version="1.1", headers=(), body=b"{}", elapsed_ms=0
            )

        async def aclose(self) -> None:
            self.closed = True

    class NoPublicStream:
        closed = False

        async def connect(self, target: StreamTarget, deadlines: StreamDeadlines) -> StreamSession:
            assert target is not None
            assert deadlines is not None
            raise StreamRefusedError("PUBLIC_DATA_UNAVAILABLE")

        async def aclose(self) -> None:
            self.closed = True

    http, streams = PublicUnavailable(), NoPublicStream()

    def http_factory(
        kind: TransportKind,
        config: TransportSettings,
        clock: Clock,
        scrubber: PatternScrubber,
    ) -> HttpTransport:
        assert kind is TransportKind.HTTPX2
        assert config is not None
        assert scrubber is not None
        assert type(clock) is SystemClock
        return http

    def stream_factory(
        config: StreamSettings,
        clock: Clock,
        scrubber: PatternScrubber,
    ) -> StreamTransport:
        assert config is not None
        assert scrubber is not None
        assert type(clock) is SystemClock
        return streams

    monkeypatch.setattr(execution_bootstrap, "create_transport", http_factory)
    monkeypatch.setattr(execution_bootstrap, "create_stream_transport", stream_factory)
    monkeypatch.setattr(grp, "getgrnam", lambda _name: SimpleNamespace(gr_gid=os.getegid()))
    ports = app.production_ports(settings, app.JsonLog(io.StringIO()))
    # The keyless vault port is replaced only to observe its assessment and close in the events.
    ports = replace(ports, vault=FakeVault(events, "KEY_MISSING"), brain_factory=None)
    assert type(ports.store) is ExecutionStoreRuntime
    assert type(ports.bootstrap) is ProductionExecutionBootstrap
    assert type(ports.server_factory) is admin_composition.AdminServerFactory
    bootstrap, factory, store = ports.bootstrap, ports.server_factory, ports.store
    if with_native_financial:
        world = live_world()
        # New UNRESTORED DATA genesis uses the SAME real Clock, never a fixture
        # future timestamp, restored flag, observed account or donated estimate.
        initial_state = RiskState.start(
            book=RiskBook.LIVE,
            scope=world.state.scope,
            equity=world.state.ledger.equity,
            durable=True,
            now_ns=ports.clock.now_utc_ns(),
        )
        seed_store = ExecutionStoreRuntime(
            ports.clock,
            journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        try:
            seed_store.open_writer(
                core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
            )
            seed_owner = seed_store.core_writer
            publication = seed_owner.call(
                lambda _writer: DurableRiskPublication(
                    seed_owner,
                    states=(initial_state,),
                    ledgers=(empty_ledger(RiskBook.LIVE),),
                    clock_config=replace(clock_config(world), clock=ports.clock),
                ),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            assert (
                seed_owner.call(
                    lambda _writer: publication.repository.financial_snapshot(),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                is not None
            )
            if cancel_pending:
                safety_directory = settings.bootstrap.data_path() / "emergency"
                safety_directory.mkdir(mode=0o700)
                SafetyRuntime.provision_fresh(settings, seed_store, safety_directory).close()
        finally:
            seed_store.close()
    if cancel_pending:
        from trader.sys.service.safety_boot import prepare_existing  # noqa: PLC0415 -- Schedule the ORIGINAL actual native preparation.

        def held_safety(current: Settings, runtime: ExecutionStoreRuntime, path: Path) -> None:
            safety_entered.set()
            assert safety_release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            prepare_existing(current, runtime, path)

        monkeypatch.setattr(admin_composition, "prepare_existing", held_safety)
    original_start, original_send = CoreServer.start, CoreServer._send
    original_answer = CoreServer._answer_admin
    original_create = ExecutionFactory.create
    original_require_safety = admin_composition.AdminServerFactory.require_execution_safety
    created: list[ExecutionFactory] = []
    replies: dict[str, bytes] = {}
    peers: dict[str, tuple[int, int]] = {}

    async def case() -> None:  # noqa: C901, PLR0912, PLR0915 -- One actual service and three explicit native-root/Safety/stop schedules.
        started, replied, stop = asyncio.Event(), asyncio.Event(), asyncio.Event()
        execution_created, safety_requested = asyncio.Event(), asyncio.Event()
        actual: list[CoreServer] = []

        def create(
            factory: ExecutionFactory, current: Settings, runtime: ExecutionStoreRuntime
        ) -> AsyncOmsRuntime:
            assert factory is bootstrap.factory
            created.append(factory)
            execution_created.set()
            return original_create(factory, current, runtime)

        async def require_safety(
            current: admin_composition.AdminServerFactory, owner: ProductionExecutionBootstrap
        ) -> SafetyRuntime:
            assert current is factory
            assert owner is bootstrap
            safety_requested.set()
            return await original_require_safety(current, owner)

        async def start(server: CoreServer) -> None:
            await original_start(server)
            assert server._hub is bootstrap._hub
            actual.append(server)
            started.set()

        async def send(
            server: CoreServer, writer: asyncio.StreamWriter, reply: health_wire.CoreReply
        ) -> None:
            native = peer_identity(cast("PeerSocket", writer.get_extra_info("socket")))
            assert native.uid == 0
            assert native.pid > 0
            assert reply.request_id is not None
            await original_send(server, writer, reply)
            peers[reply.request_id] = (native.pid, native.uid)
            replies[reply.request_id] = health_wire.encode_reply(reply)
            replied.set()

        async def answer(
            server: CoreServer,
            writer: asyncio.StreamWriter,
            uid: int,
            request: admin_wire.AdminRequest,
        ) -> None:
            native = peer_identity(cast("PeerSocket", writer.get_extra_info("socket")))
            assert native.uid == uid == 0
            assert native.pid > 0
            await original_answer(server, writer, uid, request)
            peers[request.request_id] = (native.pid, native.uid)
            replied.set()

        original_handle = admin_composition._AdminLifetime.handle

        async def handle(
            lifetime: admin_composition._AdminLifetime, uid: int, request: admin_wire.AdminRequest
        ) -> admin_wire.AdminReply:
            reply = await original_handle(lifetime, uid, request)
            replies[request.request_id] = admin_wire.encode_reply(reply)
            return reply

        monkeypatch.setattr(ExecutionFactory, "create", create)
        monkeypatch.setattr(
            admin_composition.AdminServerFactory, "require_execution_safety", require_safety
        )
        monkeypatch.setattr(CoreServer, "start", start)
        monkeypatch.setattr(CoreServer, "_send", send)
        monkeypatch.setattr(CoreServer, "_answer_admin", answer)
        monkeypatch.setattr(admin_composition._AdminLifetime, "handle", handle)
        service = asyncio.create_task(app.run_service(settings, ports, stop=stop))
        listener = None
        try:
            await asyncio.wait_for(started.wait(), timeout=30)
            assert len(actual) == 1
            server = actual[0]
            assert type(server._hub) is MarketHub
            if with_native_financial:
                assert bootstrap.inputs is not None
                assert bootstrap.metadata_publication() is bootstrap.inputs.financial
                assert bootstrap._native_bundle is bootstrap.inputs.bundle
            else:
                assert bootstrap.inputs is None
                assert bootstrap.metadata_publication() is None
                assert bootstrap._native_bundle is None
            lifetime = factory._lifetime
            assert type(lifetime) is admin_composition._AdminLifetime
            if cancel_pending:
                assert await asyncio.to_thread(
                    safety_entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                )
                assert not lifetime._startup.done()
                assert lifetime._safety is None
            else:
                await asyncio.shield(lifetime._startup)
                assert lifetime._safety is None
            if with_native_financial:
                await asyncio.wait_for(
                    safety_requested.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                )
                # This specifically distinguishes the required Safety barrier
                # from the independent later missing-registry refusal. Original
                # pre-remedy app called create even when Safety was absent.
                assert created == []
            else:
                await asyncio.wait_for(
                    execution_created.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                )
                assert created == [bootstrap.factory]
                assert not safety_requested.is_set()
            if not cancel_pending:
                with pytest.raises(
                    RuntimeInputsUnavailableError, match="NATIVE_SAFETY_OWNER_UNAVAILABLE"
                ):
                    await factory.require_execution_safety(bootstrap)
            assert server._health().service_state == "STARTING"
            path = settings.bootstrap.ipc_socket_path()
            assert path is not None
            assert path.is_socket()
            # Actual filesystem UID1000 is refused before any request frame.
            reader, writer = await asyncio.open_unix_connection(path)
            try:
                assert await asyncio.wait_for(reader.read(1), timeout=5) == b""
            finally:
                writer.close()
                await writer.wait_closed()
            address = "\0si5-peer-" + uuid4().hex
            listener = await asyncio.start_unix_server(server._accept, path=address)
            frames = (
                (
                    "native-health",
                    health_wire.encode_request(
                        health_wire.HealthRequest(v=1, request_id="native-health", verb="health")
                    ),
                ),
                (
                    "native-market",
                    health_wire.encode_request(
                        health_wire.SnapshotRequest(
                            v=1,
                            request_id="native-market",
                            verb="market.snapshot",
                            symbols=("BTCUSDT",),
                        )
                    ),
                ),
                (
                    "native-risk",
                    admin_wire.encode_request(
                        admin_wire.RiskStatusRequest(
                            v=1,
                            request_id="native-risk",
                            verb="risk.status",
                        )
                    ),
                ),
                (
                    "native-effect",
                    admin_wire.encode_request(
                        admin_wire.LiveStopRequest(
                            v=1, request_id="native-effect", verb="live.stop"
                        )
                    ),
                ),
            )
            for request_id, frame in frames:
                replied.clear()
                sender = await asyncio.to_thread(
                    start_sender, 0, address, frame, (), 0, finish_write=True
                )
                try:
                    pid = await asyncio.to_thread(sender.ready)
                    await asyncio.wait_for(replied.wait(), timeout=5)
                    assert peers[request_id] == (pid, 0)
                finally:
                    await asyncio.to_thread(sender.close)
            health_reply = health_wire.decode_reply(replies["native-health"])
            assert isinstance(health_reply, health_wire.HealthReply)
            assert health_reply.health.service_state == "STARTING"
            assert isinstance(
                health_wire.decode_reply(replies["native-market"]), health_wire.SnapshotReply
            )
            risk = admin_wire.decode_reply(replies["native-risk"])
            if with_native_financial:
                assert isinstance(risk, admin_wire.ReadReply)
                assert risk.rows
                assert all(dict(row)["book"] == "LIVE" for row in risk.rows)
                assert all(dict(row)["durable"] is True for row in risk.rows)
                assert all(dict(row)["status"] == "UNRESTORED" for row in risk.rows)
            else:
                assert isinstance(risk, admin_wire.RefusedReply)
                assert risk.code is admin_wire.RefusalCode.UNAVAILABLE
            effect = admin_wire.decode_reply(replies["native-effect"])
            assert isinstance(effect, admin_wire.RefusedReply)
            assert effect.code is admin_wire.RefusalCode.UNAVAILABLE
            assert not service.done()
            assert not bootstrap.closed_now()
            if cancel_pending:
                service.cancel()
                for _ in range(32):
                    await asyncio.sleep(  # guard-ok: 32 turns; cleanup held
                        0
                    )
                assert not service.done()
                assert not http.closed
                assert not streams.closed
                assert "vault.close" not in events
                assert created == []
        finally:
            if listener is not None:
                listener.close()
                await listener.wait_closed()
            safety_release.set()
            stop.set()
            if cancel_pending:
                with pytest.raises(asyncio.CancelledError):
                    await service
            else:
                await service
        assert http.closed
        assert streams.closed
        assert bootstrap.disposal_ready
        assert "vault.close" in events
        assert factory._lifetime is not None
        assert all(job.physical_reaped for job in factory._lifetime._jobs)
        with pytest.raises(RuntimeError):
            _ = store.core_writer

    asyncio.run(case())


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
