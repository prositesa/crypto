"""Production app -> PAPER order -> same physical Store reopen, on modeled peers."""

from __future__ import annotations

import asyncio
import grp
import io
import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

from tests.support import paper_brain_policy as brain_fixture
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service import test_default_paper_bootstrap as bootstrap_cases
from tests.unit.service import test_default_paper_full_path as paper_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service.test_app import FakeVault, settings_at
from trader.agent.brain.health import BrainJournalHealth
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime
from trader.config.keys import AI_AAL_RECOVER_HOLD_S, AI_HEALTH_EVIDENCE_MAX_AGE_S
from trader.config.secret_scan import looks_like_secret
from trader.execution.settings_writes import SettingsVerdict
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import admin_composition, app, brain_admin
from trader.sys.service.brain import BrainService
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.server import BrainServer
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock, SystemClock
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    import pytest

    from trader.config.settings import Settings
    from trader.sys.service.brain import BrainLog
    from trader_domain.clock import Clock


def _journal_directory_identity(journal: BrainJournal) -> tuple[int, int]:
    fd = journal._dir_fd
    assert fd is not None
    info = os.fstat(fd)
    return info.st_dev, info.st_ino


def test_actual_app_paper_ioc_and_same_store_reopen_with_original_brain_health(  # noqa: PLR0915 -- One real app, PAPER and reopened Store lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pre-existing modeled Runner history, actual app/Brain/PAPER owners, no paid call."""
    settings = settings_at(tmp_path)
    monkeypatch.setattr(
        admin_composition, "EMERGENCY_DIRECTORY", settings.bootstrap.data_path() / "emergency"
    )
    monkeypatch.setattr(grp, "getgrnam", lambda _name: SimpleNamespace(gr_gid=os.getegid()))
    monkeypatch.setattr(type(settings.bootstrap), "tool_socket_path", lambda _config: None)
    log = app.JsonLog(io.StringIO())
    ports = app.production_ports(settings, log)
    assert isinstance(ports.bootstrap, ProductionExecutionBootstrap)
    assert isinstance(ports.clock, SystemClock)
    assert isinstance(ports.store, ExecutionStoreRuntime)
    owner, store, clock = ports.bootstrap, ports.store, ports.clock

    async def scenario() -> None:  # noqa: PLR0915 -- Preserve one history, app and same-Store lifecycle.
        with brain_fixture._fixture_files(settings.bootstrap.data_path()) as (root, artifact):
            policy, models = brain_admin.snapshot(settings)
            models[brain_fixture._P, "forecaster"] = brain_fixture._MODEL
            spec = replace(CLAUDE_SPEC, version_pin=brain_fixture._VERSION, tree_sha256=artifact)
            hold_ns = settings.get(AI_AAL_RECOVER_HOLD_S) * NS_PER_S
            history_clock = ManualClock(clock.now_utc_ns() - hold_ns)
            with (
                monkeypatch.context() as patch,
                BrainJournal.open(
                    root / "journal", history_clock, state_digest=provider_state_digest
                ) as historic_journal,
            ):
                context_root = status_data.provision_owned_status_files(root, patch)
                historic = BrainRuntime(
                    historic_journal,
                    history_clock,
                    policy,
                    {brain_fixture._P: spec},
                    models,
                    prompt_guard=looks_like_secret,
                    charter_hash=None,
                )
                async with status_data.owned_runtime(
                    historic, context_root, root
                ) as historical_owner:
                    runner = brain_fixture._EchoBackend(historic, history_clock)
                    account = await brain_fixture._account(historical_owner, runner, artifact)
                    await historic.start()
                    await brain_fixture._canary(runner, account)
                    history_clock.advance_ns(hold_ns)
                    health = BrainJournalHealth(
                        historic_journal,
                        history_clock,
                        evidence_max_age_ns=settings.get(AI_HEALTH_EVIDENCE_MAX_AGE_S) * NS_PER_S,
                        recover_hold_ns=hold_ns,
                    )
                    assert health.facts().ai_available is True
                    assert health.facts().malformed_ai_response is False
                assert historic._closed
                assert historic._closing_task is not None
                assert historic._closing_task.done()
                historic_dir = _journal_directory_identity(historic_journal)
                historic_tip = historic_journal.tip
            assert historic_journal._closed
            assert historic_journal._dir_fd is None
            assert historic_journal._file_fd is None
            # The modeled predecessor is physically closed. Reopen exactly its
            # journal under the actual service clock; no health fact is injected.
            with BrainJournal.open(
                root / "journal", clock, state_digest=provider_state_digest
            ) as journal:
                assert _journal_directory_identity(journal) == historic_dir
                assert journal.tip == historic_tip
                brain_runtime = BrainRuntime(
                    journal,
                    clock,
                    policy,
                    {brain_fixture._P: spec},
                    models,
                    prompt_guard=looks_like_secret,
                    charter_hash=None,
                )
                # Production brain.sock has its own 0710 parent (/run/trader-brain), not
                # run_dir (0700): BrainServer._parent refuses any other parent mode.
                brain_endpoint = Path(settings.bootstrap.paths.run_dir).parent / "trader-brain"
                brain_endpoint.mkdir(mode=0o710)
                brain_endpoint.chmod(0o710)
                brain = BrainService(
                    brain_runtime,
                    BrainServer(
                        brain_runtime,
                        path=brain_endpoint / "brain.sock",
                        socket_gid=os.getegid(),
                    ),
                    journal,
                    log,
                )

                expected_settings, expected_clock, expected_log = settings, clock, log

                def brain_factory(settings: Settings, clock: Clock, log: BrainLog) -> BrainService:
                    assert settings is expected_settings
                    assert clock is expected_clock
                    assert log is expected_log
                    return brain

                selected = replace(
                    ports, vault=FakeVault([], "KEY_MISSING"), brain_factory=brain_factory
                )
                with loopback_rig() as rig, peer.LoopbackStreams() as streams:
                    rig.clock = clock
                    peer.serve_rest(rig)
                    initial = (rig, streams, settings, store)
                    exchange = actor_cases._declared_native_exchange(rig.futures.server_time_ms())
                    done, stop = asyncio.Event(), asyncio.Event()
                    records: list[tuple[str, object]] = []
                    emit = log.emit

                    def observe(event: str, **fields: str | int | None) -> None:
                        emit(event, **fields)
                        records.append((event, fields.get("state")))
                        if event == "execution" and fields.get("state") == "UNCOMPOSED":
                            done.set()

                    monkeypatch.setattr(log, "emit", observe)
                    with (
                        paper_cases._one_listed_contract(rig),
                        bootstrap_cases._declared_peer_inputs(owner, rig, streams, monkeypatch),
                        paper_cases._startup_primary_peer(owner, initial, exchange=exchange),
                    ):
                        task = asyncio.create_task(app.run_service(settings, selected, stop=stop))
                        waiter = asyncio.create_task(done.wait())
                        try:
                            finished, _ = await asyncio.wait(
                                (task, waiter),
                                timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
                                return_when=asyncio.FIRST_COMPLETED,
                            )
                            if task in finished:
                                task.result()
                            assert waiter in finished
                            assert ("paper", "INITIALIZED") in records
                            assert owner.inputs is None
                            assert brain.runtime.clock is clock
                            assert brain.runtime.journal is journal
                            assert ("brain", "LINK_LISTENING") in records, records
                            assert owner._ai_health.facts().ai_available is True
                            assert owner._ai_health.facts().malformed_ai_response is False
                            service = owner.paper_service_for_admin()
                            assert service is not None
                            runtime = service.runtime
                            assert runtime is not None
                            document = plain_object(on_book(entry_case(), RiskBook.PAPER)[0])
                            document["created_utc_ns"] = clock.now_utc_ns()
                            document["sizing"] = {"basis": "RISK_FRACTION", "value": "0.0003"}
                            document["time_in_force"] = "IOC"
                            intent = TradeIntent.model_validate_json(
                                canonical_bytes(document), strict=True
                            )
                            settings_deadline = (
                                clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                            )
                            setting = await owner.prepare_paper_settings(
                                intent, deadline_ns=settings_deadline
                            )
                            assert setting.verdict is SettingsVerdict.READY
                            assert setting.code is None
                            assert WriteOperation.LEVERAGE in setting.writes
                            deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                            report = await owner.submit_paper(intent, deadline_ns=deadline)
                            assert report.intent_id == intent.intent_id
                            assert report.code is None
                            assert report.order_state is not None
                            assert report.order_state.value == "ACKED"
                            terminal = await paper_cases._actual_ioc_terminal(
                                clock, service, intent, report, deadline
                            )
                            paper = runtime._paper
                            assert paper is not None
                            history = await paper.native_flat_history()
                            assert history.financial is not None
                            paper_cases._assert_actual_ioc_terminal_saved(history, terminal)
                            machine = runtime.require_started_repository().machine_snapshot()
                            assert machine.orders
                            assert machine.dispatches
                        finally:
                            stop.set()
                            await task
                            waiter.cancel()
                            await asyncio.gather(waiter, return_exceptions=True)
                    await paper_cases._restart_same_files(
                        initial, monkeypatch, history, machine, exchange=exchange
                    )

    run_async(scenario())
