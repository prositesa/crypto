"""L8 lifetime refusal/cleanup tests; fake ports are explicit unit seams, never native evidence."""

import asyncio
import grp
import io
import json
import os
import stat
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.config.support import bootstrap_text, valid_bootstrap
from tests.unit.marketdata.support import make_policy
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_wiring import MarketConfig, MarketRuntime
from trader.admin.vault.scrub import Masker
from trader.config.keys import RUNTIME_HEARTBEAT_INTERVAL_S
from trader.config.settings import Settings, build_settings, load_settings
from trader.store import DatabaseSettings, SqliteGrade, SqliteGradeRecord, SynchronousMode
from trader.sys.service import app, brain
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
from trader_domain.health_wire import CoreHealth
from trader_domain.market_models import StreamHost

if TYPE_CHECKING:
    from trader.marketdata.session import MarketHub
    from trader_domain.market_ports import MarketRest, Waiter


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
