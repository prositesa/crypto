"""Genuine economic owner/worker custody; actual SUBMIT FULL awaits SYSTEM settings.

These initial controls construct original GR1/S9/ACTIVE owners and a real native
market graph. Unknown operating DATA never grants P4, no approval is fabricated,
and constructor/metadata success is not an economic FULL or venue ACK result.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import threading
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.support import run_async
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.paper.venue import PaperVenue
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.virtual_account import policy_terms_from_settings, risk_release_sha256
from trader.execution.engine import ExecEngine
from trader.execution.intake import IntentIntake
from trader.risk.engine import RiskEngine
from trader.risk.inputs import RepositoryClock, RiskCollector
from trader.risk.memory_store import InvalidCommit
from trader.sys.power.boot import read_boot_id
from trader.sys.service import paper_entry as entry_module
from trader.sys.service import paper_plans as plan_module
from trader.sys.service.paper_contract_prices import NativePaperContractPrices
from trader.sys.service.paper_entry import NativePaperEntryAdmission
from trader.sys.service.paper_entry_publication import NativePaperEntryPublication
from trader.sys.service.paper_order_records import NativePaperOrderRecords
from trader.sys.service.paper_plans import NativePaperPlans
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import LimitSetStatus, RiskLimitSet
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from tests.unit.service.test_native_paper_initial_state import InitialCase, InitialInputs
    from trader.store.connection import WriterConnection

initial_inputs = read_cases.initial_inputs
__all__ = ["initial_inputs"]
FUNCTIONAL_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
VENUE_FIELDS = (
    "settings",
    "market",
    "wire",
    "store",
    "intents",
    "waiter",
    "financial_store",
    "_lock",
)


class _UnknownOperating:
    """Explicit unavailable test DATA; this constructor harness cannot approve ENTRY."""

    def operating(self) -> None:
        return None

    def global_quality(self) -> None:
        return None


@dataclass
class _Composition:
    case: InitialCase
    plans: NativePaperPlans
    admission: NativePaperEntryAdmission
    records: NativePaperOrderRecords
    engine: ExecEngine
    prices: NativePaperContractPrices


@asynccontextmanager
async def _actual_owners(
    initial: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[_Composition]:
    async with read_cases._active_case(initial, monkeypatch) as active:
        case = active.case
        async with case.wiring.paper_runtime(case.clock) as market:
            source = market.hub._store._source_operations._sink
            assert type(source) is BinanceMarketSource
            settings = case.runtime._settings
            collector = RiskCollector(
                case.owner,
                venues={},
                operating=_UnknownOperating(),
                clock=RepositoryClock(case.owner),
                terms=policy_terms_from_settings(settings),
                offline_limits=RiskLimitSet.from_values(
                    settings.values, status=LimitSetStatus.REGISTRY_DEFAULT
                ),
                stage_a=source.collect_stage_a,
            )
            risk = RiskEngine(case.owner, collector, release_sha256=risk_release_sha256())
            intake = IntentIntake(risk)
            plans = NativePaperPlans(
                runtime=case.runtime,
                financial=case.financial,
                clock_bundle=case.clock,
                market=source,
                intake=intake,
                scope=VenueScope(
                    book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
                ),
            )
            publication = NativePaperEntryPublication(runtime=case.runtime, risk=risk, plans=plans)
            admission = NativePaperEntryAdmission(
                runtime=case.runtime, risk=risk, publication=publication
            )
            records = NativePaperOrderRecords(case.runtime, admission)
            unavailable = actor_cases._NoVenueAcknowledgement()
            venue = plans._owned().venue
            engine = ExecEngine(
                clock=case.paper.owner.clock,
                journal=records,
                writes=venue,
                rows=WRITE_TABLE,
                admission=admission,
                plans=plans,
                uncertainty=actor_cases._ActualUncertainty(case.clock),
                orders=records,
                oms=unavailable,
                outcomes=unavailable,
                occupancy=actor_cases._ActualPaperOccupancy(records),
                intake=intake,
                timing=actor_cases._registered_timing(active),
                boot_id=read_boot_id(),
                settlement=records,
            )
            engine.bind_order_machine(records)
            records.bind_engine(engine)
            prices = NativePaperContractPrices(source, clock_bundle=case.clock)
            try:
                case.financial.bind_entry(records, plans, prices)
                yield _Composition(case, plans, admission, records, engine, prices)
            finally:
                await case.financial.quiesce_economic()
                prices.close()
                if admission not in entry_module._CLOSED:
                    admission.close()


def test_actual_native_entry_owners_bind_without_issuing_an_operation(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_owners(initial_inputs, monkeypatch) as actual:
            owner = actual.plans._owned()
            assert type(owner.venue) is PaperVenue
            captured = owner.binding.venue_inputs[id(owner.venue)]
            assert len(captured) == len(VENUE_FIELDS)
            assert plan_module._venue_inputs(owner.binding, owner.venue)
            assert all(
                original is object.__getattribute__(owner.venue, "__dict__")[name]
                for name, original in zip(VENUE_FIELDS, captured, strict=True)
            )
            economic = owner.binding.economic
            assert economic is not None
            assert economic.records is actual.records
            assert economic.plans is actual.plans
            assert economic.prices is actual.prices
            assert not economic.operations
            assert not economic.issued
            assert not economic.failures
            assert not actual.case.owner._capture_root().receipts
            assert actual.case.owner.machine_snapshot().dispatches == ()

    run_async(scenario())


@pytest.mark.parametrize("field_name", VENUE_FIELDS)
def test_native_plan_owns_every_original_bootstrap_reference(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, field_name: str
) -> None:
    async def scenario() -> None:
        async with _actual_owners(initial_inputs, monkeypatch) as actual:
            owner = actual.plans._owned()
            namespace = object.__getattribute__(owner.venue, "__dict__")
            with monkeypatch.context() as changed:
                changed.setitem(namespace, field_name, object())
                with pytest.raises(
                    plan_module.NativePaperPlanUnavailableError,
                    match=r"^PAPER_PLAN_OWNERS_CHANGED$",
                ):
                    actual.plans._owned()
            assert actual.plans._owned() is owner
            assert plan_module._venue_inputs(owner.binding, owner.venue)

    run_async(scenario())


def test_native_plan_refuses_venue_field_descriptor_before_getter(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_owners(initial_inputs, monkeypatch) as actual:
            owner = actual.plans._owned()
            called: list[bool] = []
            settings = object.__getattribute__(owner.venue, "__dict__")["settings"]

            def donated(_venue: PaperVenue) -> object:
                called.append(True)
                return settings

            with monkeypatch.context() as changed:
                changed.setattr(PaperVenue, "settings", property(donated), raising=False)
                with pytest.raises(
                    InvalidCommit, match=r"^PAPER_PREPARATION_ORIGINAL_CLASS_REQUIRED$"
                ):
                    plan_module._venue_inputs(owner.binding, owner.venue)
            assert called == []
            assert actual.plans._owned() is owner

    run_async(scenario())


def test_actual_admission_owner_check_runs_on_original_writer_without_loop(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_owners(initial_inputs, monkeypatch) as actual:
            expected = entry_module._owner(actual.admission)
            original = entry_module._PAPER_VENUE_HANDOFF_ORIGINAL[0]

            def observe(writer: WriterConnection) -> object:
                assert not writer.transaction_active
                assert actual.case.paper.owner.audit_connection_is_owned(writer)
                with pytest.raises(RuntimeError, match="no running event loop"):
                    asyncio.get_running_loop()
                return original(actual.admission)

            observed = await actual.case.paper.owner.run(observe)
            assert observed is expected
            assert entry_module._owner(actual.admission) is expected

    run_async(scenario())


def test_actual_queued_writer_observes_admission_close_before_owner_return(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_owners(initial_inputs, monkeypatch) as actual:
            entered, release = asyncio.Event(), threading.Event()
            loop = asyncio.get_running_loop()
            original = entry_module._PAPER_VENUE_HANDOFF_ORIGINAL[0]
            before = await physical_census(actual.case)

            def hold(writer: WriterConnection) -> None:
                assert actual.case.paper.owner.audit_connection_is_owned(writer)
                loop.call_soon_threadsafe(entered.set)
                assert release.wait(FUNCTIONAL_SECONDS)

            blocker = asyncio.create_task(actual.case.paper.owner.run(hold))
            queued: asyncio.Task[object] | None = None
            try:
                async with asyncio.timeout(FUNCTIONAL_SECONDS):
                    await entered.wait()
                queued = asyncio.create_task(
                    actual.case.paper.owner.run(lambda _writer: original(actual.admission))
                )
                await asyncio.sleep(0)
                assert not queued.done()
                with actual.case.paper.owner._audit_metadata_lock:
                    assert actual.case.paper.owner._write_jobs >= 2
                actual.admission.close()
            finally:
                release.set()
                await blocker
            assert queued is not None
            with pytest.raises(
                InvalidCommit, match=r"^PAPER_ADMISSION_UNISSUED_OR_CLOSED_HANDOFF_OWNER$"
            ):
                await queued
            assert await physical_census(actual.case) == before

    run_async(scenario())


@pytest.mark.parametrize("component", ["getter", "roles", "holder", "write_function", "write_code"])
def test_defining_dispatch_metadata_refuses_replacement_before_consumer_import(
    component: str,
) -> None:
    """Defining provenance in an isolated process, no Runtime/approval/FULL grant."""
    root = Path(__file__).resolve().parents[3]
    script = r"""
import sys
sys.path[:0] = ROOT_PATHS
from trader.execution import dispatch as defining
called = []
original_getter = defining._dispatch_binding_originals
original_roles = defining._DISPATCH_BINDING_ROLES
original_holder = defining._DISPATCH_BINDING_ORIGINALS
original_write = defining._write
original_write_code = original_write.__code__
def donated(*args, **kwargs):
    called.append(True)
    return original_roles
if COMPONENT == "getter":
    defining._dispatch_binding_originals = donated
elif COMPONENT == "roles":
    defining._DISPATCH_BINDING_ROLES = (("_bind", donated, donated.__code__, donated.__globals__),)
elif COMPONENT == "holder":
    defining._DISPATCH_BINDING_ORIGINALS = object.__new__(type(original_holder))
elif COMPONENT == "write_function":
    defining._write = donated
else:
    original_write.__code__ = donated.__code__
from trader.sys.service import paper_financial_source as consumer
try:
    consumer._economic_dispatch_originals()
except ValueError as error:
    assert str(error) == "DISPATCH_ORIGINAL_DEFINING_ROLES_REQUIRED", type(error).__name__
else:
    raise AssertionError("replaced defining provenance was accepted")
assert called == []
defining._dispatch_binding_originals = original_getter
defining._DISPATCH_BINDING_ROLES = original_roles
defining._DISPATCH_BINDING_ORIGINALS = original_holder
defining._write = original_write
original_write.__code__ = original_write_code
# Restore the consumer's imported hostile holder alias, never an issued actor.
consumer._DISPATCH_BINDING_ORIGINALS = original_holder
consumer._dispatch_write = original_write
restored = consumer._economic_dispatch_originals()
assert restored["_bind"] is defining._bind
assert restored["send_window"] is defining.send_window
assert restored["_write"] is defining._write
assert called == []
"""
    prefix = "ROOT_PATHS = " + repr([str(root / "src"), str(root)]) + "\n"
    prefix += "COMPONENT = " + json.dumps(component) + "\n"
    completed = subprocess.run(  # guard-ok: cold metadata only; no Runtime start
        [sys.executable, "-I", "-c", prefix + script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=FUNCTIONAL_SECONDS,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr


@pytest.mark.parametrize(
    ("field_name", "code"),
    [
        ("_paper", "PAPER_RUNTIME_LIFETIME_CHANGED"),
        ("_store", "PAPER_RUNTIME_ORIGINAL_STORE_RESULT_REQUIRED"),
    ],
)
def test_actual_writer_owner_refuses_changed_runtime_or_store_and_restores(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, field_name: str, code: str
) -> None:
    async def scenario() -> None:
        async with _actual_owners(initial_inputs, monkeypatch) as actual:
            original = entry_module._PAPER_VENUE_HANDOFF_ORIGINAL[0]
            expected = entry_module._owner(actual.admission)
            namespace = object.__getattribute__(actual.case.runtime, "__dict__")
            with monkeypatch.context() as changed:
                changed.setitem(namespace, field_name, object())
                with pytest.raises(RuntimeError, match="^" + code + "$"):
                    await actual.case.paper.owner.run(lambda _writer: original(actual.admission))
            restored = await actual.case.paper.owner.run(lambda _writer: original(actual.admission))
            assert restored is expected

    run_async(scenario())
