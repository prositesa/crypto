"""The actual Brain identity reader flows into the original bootstrap owner."""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing short Unix socket fixture.
from tests.unit.ctl.market_source_support import native_world
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.service.test_app import FakeServer, make_ports
from tests.unit.service.test_binance_capabilities import _native_parts, _publish_data
from tests.unit.service.test_brain_account_production import (
    _factory_inputs,
)
from tests.unit.service.test_brain_account_production import (
    files as files,  # noqa: PLC0414 -- Existing actual context fixture.
)
from tests.unit.service.test_brain_account_production import (
    status_files as status_files,  # noqa: PLC0414 -- Existing status owner fixture.
)
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import app, brain
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.runtime_inputs import RuntimeInputs, RuntimeInputsUnavailableError
from trader.sys.service.sbox_channel import NativeImageRegistry
from trader_domain.brain_ensemble import DEFAULT_ROUTING

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.usefixtures("files", "status_files")
def test_started_actual_brain_binds_its_existing_identity_to_bootstrap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, clock, _measured = _factory_inputs(tmp_path, monkeypatch)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    world = native_world()
    ports = replace(
        make_ports([], clock=clock),
        store=store,
        bootstrap=bootstrap,
        brain_factory=brain.production_brain,
    )
    core = FakeServer([], lambda: app.HealthState(ports).read())

    async def scenario() -> None:
        async with AsyncExitStack() as owned:
            try:
                result = await app._start_brain(
                    settings, ports, owned, world.hub, world.bundle.exchange_time, core
                )
                assert type(result) is brain.BrainService
                reader = result.context_identity_reader
                assert reader is not None
                publisher = result.runtime._login_contexts
                assert type(publisher) is AccountContextPublisher
                assert reader is publisher._identity
                assert bootstrap._context_identity_reader is publisher._identity
                before = result.runtime.journal.tip
                routes = bootstrap.management_review_routes()
                assert routes == result.runtime.management_review_routes(routing=DEFAULT_ROUTING)
                assert result.runtime.journal.tip == before
                with pytest.raises(
                    RuntimeInputsUnavailableError, match="NATIVE_ACCOUNT_IDENTITY_BINDING_REFUSED"
                ):
                    bootstrap.bind_context_identity_reader(publisher._identity)
            finally:
                try:
                    await owned.aclose()
                finally:
                    await bootstrap.reap()

    try:
        asyncio.run(scenario())
    finally:
        store.close()


def test_missing_brain_binds_unknown_once_and_does_not_swallow_binding_error(
    tmp_path: Path,
) -> None:
    from tests.unit.service.test_app import settings_at  # noqa: PLC0415 -- Existing settings fixture.
    from trader_domain.clock import SystemClock  # noqa: PLC0415

    settings, clock = settings_at(tmp_path), SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    world = native_world()
    ports = replace(make_ports([], clock=clock), store=store, bootstrap=bootstrap)
    core = FakeServer([], lambda: app.HealthState(ports).read())

    async def scenario() -> None:
        async with AsyncExitStack() as owned:
            try:
                assert (
                    await app._start_brain(
                        settings, ports, owned, world.hub, world.bundle.exchange_time, core
                    )
                    is None
                )
                assert bootstrap._context_identity_reader is None
                assert bootstrap.management_review_routes() is None
                with pytest.raises(
                    RuntimeInputsUnavailableError, match="NATIVE_ACCOUNT_IDENTITY_BINDING_REFUSED"
                ):
                    await app._start_brain(
                        settings, ports, owned, world.hub, world.bundle.exchange_time, core
                    )
            finally:
                try:
                    await owned.aclose()
                finally:
                    await bootstrap.reap()

    try:
        asyncio.run(scenario())
    finally:
        store.close()


@pytest.mark.parametrize("order", ["before", "after", "absent"])
def test_actual_restored_inputs_keep_one_identity_or_explicit_unknown(
    tmp_path: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    order: str,
) -> None:
    directory = tmp_path_factory.mktemp("identity-native")
    with handoff_rig(directory) as current:
        _publish_data(monkeypatch)

        async def scenario() -> None:
            async with _native_parts(tmp_path / "market", current) as (capabilities, _clock):
                metadata = capabilities._registry
                assert type(metadata.source) is NativeImageRegistry
                settings = metadata.source._settings
                owner = ProductionExecutionBootstrap(settings, current.runtime)
                reader = None if order == "absent" else brain._CoreContextIdentityReader()
                try:
                    if order in {"before", "absent"}:
                        owner.bind_context_identity_reader(reader)
                        owner.bind_management_brain(None)
                    inputs = await asyncio.to_thread(
                        owner._restore_inputs,
                        capabilities._bundle,
                        capabilities._source,
                        capabilities._hub,
                    )
                    assert type(inputs) is RuntimeInputs
                    owner.inputs = inputs
                    if order == "after":
                        owner.bind_context_identity_reader(reader)
                        owner.bind_management_brain(None)
                    with pytest.raises(
                        RuntimeInputsUnavailableError,
                        match="NATIVE_ACCOUNT_IDENTITY_BINDING_REFUSED",
                    ):
                        owner.bind_context_identity_reader(reader)
                    assert owner._context_identity_reader is reader
                    assert inputs._context_identity_reader is reader
                    assert owner.management_review_routes() is None
                    assert inputs._management_brain is None
                finally:
                    await owner.reap()

        asyncio.run(scenario())
