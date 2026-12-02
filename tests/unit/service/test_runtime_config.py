"""Original native configuration history is DATA, not current LIVE authority."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.service.test_app import settings_at
from tests.unit.store.test_native_configuration import _seed_data
from trader.admin.native_configuration import ConfigurationHistoryAbsentError
from trader.config.keys import EXEC_GATE_READ_TIMEOUT_MS
from trader.store.connection import WriterConnection
from trader.store.repos.configuration import ConfigurationUnavailableError
from trader.sys.service.runtime_config import (
    NativeRuntimeConfiguration,
)
from trader_domain.risk_intent import RiskBook


def test_missing_original_rows_does_not_manufacture_human_settings(tmp_path: Path) -> None:
    database = tmp_path / "database"
    database.mkdir(mode=0o700)
    settings = settings_at(tmp_path / "configuration")
    with handoff_rig(database) as current:
        before = current.durable.repository.financial_snapshot()
        with pytest.raises(
            ConfigurationHistoryAbsentError, match="CONFIGURATION_ORIGINAL_HISTORY_ABSENT"
        ):
            NativeRuntimeConfiguration(settings, current.runtime, current.durable)
        assert current.durable.repository.financial_snapshot() == before


def test_verified_original_settings_remain_history_without_native_current_observer(
    tmp_path: Path,
) -> None:
    database = tmp_path / "database"
    database.mkdir(mode=0o700)
    settings = settings_at(tmp_path / "configuration")
    document = row(EXEC_GATE_READ_TIMEOUT_MS, "5000")
    with handoff_rig(database) as current:
        owner = current.runtime.core_writer
        owner.call(
            lambda writer: _seed_data(writer, document, current.runtime.clock),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        before = current.durable.repository.financial_snapshot()
        config = NativeRuntimeConfiguration(settings, current.runtime, current.durable)
        assert config.historical_settings.get(EXEC_GATE_READ_TIMEOUT_MS) == 5000
        assert config.historical_settings.versions[EXEC_GATE_READ_TIMEOUT_MS.name] == 1
        assert config.historical_settings is not settings
        config.bind(current.durable.repository)
        root = current.durable.repository._capture_root()
        with pytest.raises(
            ConfigurationUnavailableError, match="CONFIGURATION_CURRENT_GENERATION_UNAVAILABLE"
        ):
            config.read_for(current.durable.repository, root, RiskBook.LIVE)
        assert current.durable.repository.financial_snapshot() == before
        config.close()
        with pytest.raises(
            ConfigurationUnavailableError, match="CONFIGURATION_NATIVE_CURRENT_ROOT_CHANGED"
        ):
            config.read_for(current.durable.repository, root, RiskBook.LIVE)
        assert current.durable.repository.financial_snapshot() == before


def test_configuration_rejects_foreign_financial_store_before_history_use(tmp_path: Path) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir(mode=0o700)
    second.mkdir(mode=0o700)
    settings = settings_at(tmp_path / "configuration")
    with handoff_rig(first) as left, handoff_rig(second) as right:
        with pytest.raises(
            ConfigurationUnavailableError, match="CONFIGURATION_SAME_FINANCIAL_STORE_REQUIRED"
        ):
            NativeRuntimeConfiguration(settings, left.runtime, right.durable)
        assert left.runtime is not right.runtime


def test_configuration_history_cannot_block_the_event_loop(tmp_path: Path) -> None:
    database = tmp_path / "database"
    database.mkdir(mode=0o700)
    settings = settings_at(tmp_path / "configuration")
    with handoff_rig(database) as current:

        async def attempt() -> None:
            with pytest.raises(
                ConfigurationUnavailableError, match="CONFIGURATION_STARTUP_WORKER_REQUIRED"
            ):
                NativeRuntimeConfiguration(settings, current.runtime, current.durable)

        asyncio.run(attempt())


def test_original_full_configuration_has_a_current_generation_at_startup(tmp_path: Path) -> None:
    """A current read is DATA only; the fixture is not authenticated HUMAN ingress."""
    database = tmp_path / "database"
    database.mkdir(mode=0o700)
    settings = settings_at(tmp_path / "configuration")
    document = row(EXEC_GATE_READ_TIMEOUT_MS, "5000")
    with handoff_rig(database) as current:
        current.runtime.core_writer.call(
            lambda writer: _seed_data(writer, document, current.runtime.clock),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        before = current.durable.repository.financial_snapshot()
        config = NativeRuntimeConfiguration(settings, current.runtime, current.durable)
        try:
            config.bind(current.durable.repository)
            root = current.durable.repository._capture_root()
            deadline = current.runtime.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            _method, actual = config.read_for(
                current.durable.repository, root, RiskBook.LIVE, deadline_ns=deadline
            )
            assert actual.get(EXEC_GATE_READ_TIMEOUT_MS) == 5000
            assert actual.versions[EXEC_GATE_READ_TIMEOUT_MS.name] == document.version
            assert current.durable.repository.financial_snapshot() == before
        finally:
            config.close()


def test_clock_root_update_alone_keeps_original_configuration_current(tmp_path: Path) -> None:
    """A changed clock Root is not a configuration mutation or LIVE authorization."""
    database = tmp_path / "database"
    database.mkdir(mode=0o700)
    settings = settings_at(tmp_path / "configuration")
    document = row(EXEC_GATE_READ_TIMEOUT_MS, "5000")
    with handoff_rig(database) as current:
        current.runtime.core_writer.call(
            lambda writer: _seed_data(writer, document, current.runtime.clock),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        config = NativeRuntimeConfiguration(settings, current.runtime, current.durable)
        try:
            repository = current.durable.repository
            config.bind(repository)
            root = repository._capture_root()
            repository.clock_source().invalidate()
            assert repository._capture_root() is not root
            deadline = current.runtime.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            _method, actual = config.read_for(repository, root, RiskBook.LIVE, deadline_ns=deadline)
            assert actual.get(EXEC_GATE_READ_TIMEOUT_MS) == 5000
        finally:
            config.close()


def test_new_original_config_or_expired_horizon_never_returns_stale_settings(
    tmp_path: Path,
) -> None:
    database = tmp_path / "database"
    database.mkdir(mode=0o700)
    settings = settings_at(tmp_path / "configuration")
    with handoff_rig(database) as current:
        owner = current.runtime.core_writer
        document = row(EXEC_GATE_READ_TIMEOUT_MS, "5000")
        owner.call(
            lambda writer: _seed_data(writer, document, current.runtime.clock),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        config = NativeRuntimeConfiguration(settings, current.runtime, current.durable)
        try:
            repository = current.durable.repository
            config.bind(repository)
            root = repository._capture_root()
            now = current.runtime.clock.monotonic_ns()
            deadline = now + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            with pytest.raises(
                ConfigurationUnavailableError, match="CONFIGURATION_CURRENT_GENERATION_UNAVAILABLE"
            ):
                config.read_for(repository, root, RiskBook.LIVE, deadline_ns=now)
            _method, actual = config.read_for(repository, root, RiskBook.LIVE, deadline_ns=deadline)
            assert actual.get(EXEC_GATE_READ_TIMEOUT_MS) == 5000
            changed = row(EXEC_GATE_READ_TIMEOUT_MS, "6000", version=2)
            owner.call(
                lambda writer: _seed_data(writer, changed, current.runtime.clock),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            with pytest.raises(
                ConfigurationUnavailableError, match="CONFIGURATION_CURRENT_GENERATION_UNAVAILABLE"
            ):
                config.read_for(repository, root, RiskBook.LIVE, deadline_ns=deadline)
        finally:
            config.close()


def test_busy_core_writer_keeps_current_configuration_unavailable(tmp_path: Path) -> None:
    database = tmp_path / "database"
    database.mkdir(mode=0o700)
    settings = settings_at(tmp_path / "configuration")
    with handoff_rig(database) as current:
        owner = current.runtime.core_writer
        document = row(EXEC_GATE_READ_TIMEOUT_MS, "5000")
        owner.call(
            lambda writer: _seed_data(writer, document, current.runtime.clock),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        config = NativeRuntimeConfiguration(settings, current.runtime, current.durable)
        entered, release = Event(), Event()

        def hold(_writer: WriterConnection) -> None:
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        try:
            repository = current.durable.repository
            config.bind(repository)
            root = repository._capture_root()
            deadline = current.runtime.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(owner.call, hold)
                try:
                    assert entered.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    with pytest.raises(
                        ConfigurationUnavailableError,
                        match="CONFIGURATION_CURRENT_GENERATION_UNAVAILABLE",
                    ):
                        config.read_for(repository, root, RiskBook.LIVE, deadline_ns=deadline)
                finally:
                    release.set()
                future.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        finally:
            config.close()
