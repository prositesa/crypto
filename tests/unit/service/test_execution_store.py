"""Actual Store behind the service; other ports are explicit offline unit seams.

No image UID, authenticated HUMAN actor, vault unlock or LIVE authority is proved.
The real factory reads a validated existing H key; malformed Settings are negative
unit inputs. Database migrations/locks/transactions and descriptor cleanup are real.
"""

import asyncio
import grp
import io
import json
import os
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType, SimpleNamespace

import pytest

from tests.security.log_support import core_diagnostic_sinks as core_diagnostic_sinks  # noqa: PLC0414 -- Opt-in fixture.
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row
from tests.unit.service.test_app import make_ports, settings_at
from trader.config import build_settings
from trader.config.errors import ConfigError
from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.config.settings import Settings
from trader.store import DatabaseSettings, core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.migrate import SchemaFact, SchemaKind, migration
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.service import app
from trader_domain.clock import ManualClock
from trader_domain.health_wire import CoreHealth


def configured(directory: Path) -> Settings:
    base = settings_at(directory)
    key = next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms")
    return build_settings(base.bootstrap, (row(key, "777"),))


def actual_ports(
    settings: Settings, events: list[str], stream: io.StringIO, *, fail_start: bool = False
) -> app.ServicePorts:
    ports = make_ports(events, fail_start=fail_start, clock=ManualClock(1_800_000_000_000_000_000))
    budget = settings.values["exec.journal.db_timeout_ms"]
    assert type(budget) is int
    return replace(
        ports,
        store=ExecutionStoreRuntime(ports.clock, journal_timeout_ms=budget),
        log=app.JsonLog(stream),
    )


def assert_writer_released(settings: Settings, ports: app.ServicePorts) -> None:
    with pytest.raises(WriterClosedError, match="EXECUTION_STORE_NOT_OPEN"):
        ports.store.grade()
    reopened = ExecutionStoreRuntime(ports.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        fact = reopened.open_writer(
            core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        assert fact.database_name == "core.db"
        assert fact.version == migration(SchemaKind.CORE).version
        assert fact.checksum == migration(SchemaKind.CORE).checksum
    finally:
        reopened.close()


@pytest.mark.usefixtures("core_diagnostic_sinks")
def test_production_factory_binds_actual_runtime_with_validated_registered_wait_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = configured(tmp_path)

    def group(name: str) -> SimpleNamespace:
        assert name == "coresock"
        return SimpleNamespace(gr_gid=os.getegid())

    monkeypatch.setattr(grp, "getgrnam", group)
    ports = app.production_ports(settings, app.KeyDescriptor(None), app.JsonLog(io.StringIO()))
    try:
        assert type(ports.store) is ExecutionStoreRuntime
        assert ports.store.journal_timeout_ms == 777
        assert ports.store.clock is ports.clock
        with pytest.raises(WriterClosedError):
            ports.store.core_schema_fact()
    finally:
        ports.store.close()
        ports.vault.close()


@pytest.mark.parametrize("bad", ["missing", True, "500", 0])
def test_missing_or_unchecked_configuration_is_refused_before_external_owners(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad: object
) -> None:
    base = configured(tmp_path)
    values = dict(base.values)
    if bad == "missing":
        values.pop("exec.journal.db_timeout_ms")
    else:
        values["exec.journal.db_timeout_ms"] = bad
    malformed = Settings(base.bootstrap, MappingProxyType(values), base.versions)

    def forbidden(_name: str) -> SimpleNamespace:
        raise AssertionError("group owner must not run before configuration refusal")

    monkeypatch.setattr(grp, "getgrnam", forbidden)
    with pytest.raises(
        (ConfigError, ValueError), match=r"exec.journal.db_timeout_ms|execution journal"
    ):
        app.production_ports(malformed, app.KeyDescriptor(None), app.JsonLog(io.StringIO()))
    assert not (base.bootstrap.data_path() / "core.db").exists()


def test_main_missing_journal_configuration_is_78_and_closes_owned_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = configured(tmp_path)
    values = dict(base.values)
    values.pop("exec.journal.db_timeout_ms")
    malformed = Settings(base.bootstrap, MappingProxyType(values), base.versions)
    monkeypatch.setattr(app, "_load_configuration", lambda _arguments: malformed)
    reader, writer = os.pipe()
    try:
        assert app.main(("--bootstrap", "synthetic", "--vault-key-fd", str(reader))) == 78
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(reader)
        assert json.loads(capsys.readouterr().out)["state"] == "CONFIGURATION_REFUSED"
    finally:
        os.close(writer)


def test_service_native_startup_logs_observed_schema_and_closes_writer_on_early_stop(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = configured(tmp_path)
    events: list[str] = []
    stream = io.StringIO()
    ports = actual_ports(settings, events, stream)
    stop = asyncio.Event()
    stop.set()
    observed: list[SchemaFact] = []
    actual_open = ExecutionStoreRuntime.open_writer

    def capture(
        owner: ExecutionStoreRuntime, database: DatabaseSettings, *, wait_for_dead_holder: bool
    ) -> SchemaFact:
        fact = actual_open(owner, database, wait_for_dead_holder=wait_for_dead_holder)
        observed.append(fact)
        return fact

    with monkeypatch.context() as patch:
        patch.setattr(ExecutionStoreRuntime, "open_writer", capture)
        assert asyncio.run(app.run_service(settings, ports, stop=stop)) == 0
    assert len(observed) == 1
    assert observed[0].database_name == "core.db"
    assert observed[0].version == migration(SchemaKind.CORE).version
    assert observed[0].checksum == migration(SchemaKind.CORE).checksum
    logs = [json.loads(line) for line in stream.getvalue().splitlines()]
    preflight = next(item for item in logs if item["event"] == "preflight")
    assert preflight["schema"] == f"core.db:v{migration(SchemaKind.CORE).version}:***"
    assert migration(SchemaKind.CORE).checksum not in stream.getvalue()
    assert preflight["sqlite_version"]
    assert preflight["sqlite_grade"] in {"PASS", "WARN"}
    assert "runtime.enter" not in events
    assert "vault.close" in events
    assert not (settings.bootstrap.data_path() / "paper.db").exists()
    assert_writer_released(settings, ports)


def test_service_normal_heartbeat_lifecycle_uses_real_store_without_claiming_preflight_ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = configured(tmp_path)
    events: list[str] = []
    ports = actual_ports(settings, events, io.StringIO())
    stop = asyncio.Event()
    observed: list[CoreHealth] = []
    actual = app.Heartbeat.write

    def write(owner: app.Heartbeat, health: CoreHealth) -> None:
        actual(owner, health)
        observed.append(health)
        stop.set()

    monkeypatch.setattr(app.Heartbeat, "write", write)
    assert asyncio.run(app.run_service(settings, ports, stop=stop)) == 0
    assert observed[0].store_state in {"PASS", "WARN"}
    assert observed[0].preflight_state == "UNVERIFIED"
    assert observed[0].vault_state == "KEY_MISSING"
    assert events[-4:] == ["socket.close", "hub.stop", "transports.close", "vault.close"]
    assert_writer_released(settings, ports)


def test_service_hub_failure_closes_real_writer_and_other_owned_resources(tmp_path: Path) -> None:
    settings = configured(tmp_path)
    events: list[str] = []
    ports = actual_ports(settings, events, io.StringIO(), fail_start=True)
    # The offline market seam fails after the actual FULL schema/startup audit.
    with pytest.raises(OSError, match="PRIVATE-ERROR"):
        asyncio.run(app.run_service(settings, ports))
    assert "vault.close" in events
    assert "socket.start" not in events
    assert_writer_released(settings, ports)


def test_service_startup_audit_failure_never_starts_market_and_releases_actual_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = configured(tmp_path)
    events: list[str] = []
    ports = actual_ports(settings, events, io.StringIO())

    def failed(*_args: object, **_kwargs: object) -> None:
        raise OSError("synthetic durable startup audit failure")

    with monkeypatch.context() as patch:
        patch.setattr(AuditLog, "append", failed)
        with pytest.raises(OSError, match="synthetic durable startup audit failure"):
            asyncio.run(app.run_service(settings, ports))
    assert "runtime.enter" not in events
    assert "vault.close" in events
    assert_writer_released(settings, ports)
