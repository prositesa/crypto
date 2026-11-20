"""Real Store/Runtime negative custody controls, not G1/S9/approved plan proof.

The shared economic fixture is explicitly legacy declared DATA. No real native
financial source, ACTIVE read or approval is fabricated to obtain a positive.
Actual owned G1/S9/ACTIVE+Engine final-plan integration remains required.
"""

from __future__ import annotations

import asyncio
import copy
import gc
import importlib.util
import sys
import weakref
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.risk import test_native_paper_prepared_entry as prepared_cases
from trader.execution.intake import IntentIntake
from trader.risk.memory_store import InvalidCommit
from trader.store.repos.base import RepositoryError
from trader.sys.service import paper_plans as plans_module
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
)
from trader.sys.service.paper_plans import NativePaperPlans, NativePaperPlanUnavailableError
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from types import ModuleType

    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.execution.engine import ExecEngine
    from trader.risk.engine import RiskEngine
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.exec_plan import PlanFacts
    from trader_domain.risk_inputs import InstrumentRiskSpec
    from trader_domain.risk_verdict import ApprovedOrderIntent
    from trader_domain.venue_models import OrderRequest

native_financial_case = prepared_cases.financial_case
_SCOPE = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)


def _unissued_inputs(
    runtime: NativePaperRuntime, engine: RiskEngine, financial: object
) -> dict[str, object]:
    # These nonowners must never be inspected: the original financial-source
    # registry must refuse first. They are not a clock/market positive fixture.
    return {
        "runtime": runtime,
        "financial": financial,
        "clock_bundle": object(),
        "market": object(),
        "intake": IntentIntake(engine),
        "scope": _SCOPE,
    }


def _attempt(values: dict[str, object], shell: NativePaperPlans | None = None) -> NativePaperPlans:
    instance = object.__new__(NativePaperPlans) if shell is None else shell
    NativePaperPlans.__init__(
        instance,
        runtime=cast("NativePaperRuntime", values["runtime"]),
        financial=cast("NativePaperFinancialSource", values["financial"]),
        clock_bundle=cast("NativePaperClockBundle", values["clock_bundle"]),
        market=cast("BinanceMarketSource", values["market"]),
        intake=cast("IntentIntake", values["intake"]),
        scope=cast("VenueScope", values["scope"]),
    )
    return instance


def test_paper_plans_real_started_owner_requires_genuine_financial_source(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            engine,
            _,
        ):
            before = repository._capture_root()
            with pytest.raises(
                NativePaperPlanUnavailableError, match=r"^PAPER_PLAN_FINANCIAL_SOURCE_REQUIRED$"
            ):
                _attempt(_unissued_inputs(runtime, engine, native_financial_case.source))
            assert repository._capture_root() is before
            assert runtime.require_started_repository() is repository

    asyncio.run(scenario())


def test_paper_plans_exact_financial_class_shell_has_no_issued_source(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            engine,
            _,
        ):
            before = repository._capture_root()
            financial = object.__new__(NativePaperFinancialSource)
            with pytest.raises(
                NativePaperFinancialUnavailableError, match=r"^PAPER_FINANCIAL_UNISSUED_SOURCE$"
            ):
                _attempt(_unissued_inputs(runtime, engine, financial))
            assert repository._capture_root() is before
            assert runtime.require_started_repository() is repository

    asyncio.run(scenario())


def test_paper_plans_copied_runtime_cannot_borrow_actual_store_origin(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            engine,
            _,
        ):
            counterfeit = copy.copy(runtime)
            before = repository._capture_root()
            with pytest.raises(RuntimeError, match="PAPER_RUNTIME_ORIGINAL_STORE_RESULT_REQUIRED"):
                _attempt(_unissued_inputs(counterfeit, engine, native_financial_case.source))
            assert runtime.require_started_repository() is repository
            assert repository._capture_root() is before

    asyncio.run(scenario())


def test_paper_plans_runtime_descriptor_refused_before_binding(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            engine,
            _,
        ):
            calls: list[str] = []
            original = vars(NativePaperRuntime)["require_configuration_store"]

            def donor(_owner: object) -> object:
                calls.append("runtime")
                raise AssertionError("runtime descriptor executed")

            type.__setattr__(NativePaperRuntime, "require_configuration_store", property(donor))
            try:
                with pytest.raises(
                    InvalidCommit, match=r"^PAPER_PREPARATION_ORIGINAL_CLASS_REQUIRED$"
                ):
                    _attempt(_unissued_inputs(runtime, engine, native_financial_case.source))
                assert calls == []
            finally:
                type.__setattr__(NativePaperRuntime, "require_configuration_store", original)
            assert runtime.require_started_repository() is repository

    asyncio.run(scenario())


def test_the_plan_reads_its_three_originals_out_of_the_whole_read_census(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    """Measured DIAG-PATHNEXT-4e79f56d-B: the first approved PAPER entry to reach TX1 planning
    failed "too many values to unpack (expected 3, got 6)" in NativePaperPlans.inputs; the read
    census has held six originals since 419a7396a3. The plan takes its three by name from the
    whole checked census. Mutant: unpack the whole census into three names -> RED."""

    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            _runtime,
            repository,
            _engine,
            _,
        ):
            census = plans_module._read_operations(repository)
            read, capture, root = plans_module._plan_read_operations(repository)
            assert len(census) == 6
            assert (read.__name__, capture.__name__, root.__name__) == (
                "read",
                "capture_source_async",
                "_capture_root",
            )
            assert (read, capture, root) == census[:3]

    asyncio.run(scenario())


def test_paper_plans_source_canonical_guard_precedes_changed_descriptor(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            engine,
            _,
        ):
            calls: list[str] = []
            original = vars(NativePaperFinancialSource)["restore_initial_state"]
            financial = object.__new__(NativePaperFinancialSource)

            def donor(_owner: object) -> object:
                calls.append("source")
                raise AssertionError("source descriptor executed")

            type.__setattr__(NativePaperFinancialSource, "restore_initial_state", property(donor))
            try:
                with pytest.raises(
                    RepositoryError, match=r"^PAPER_NATIVE_FLAT_CANONICAL_SOURCE_REQUIRED$"
                ):
                    _attempt(_unissued_inputs(runtime, engine, financial))
                assert calls == []
            finally:
                type.__setattr__(NativePaperFinancialSource, "restore_initial_state", original)
            assert runtime.require_started_repository() is repository

    asyncio.run(scenario())


async def _invoke_unissued(shell: NativePaperPlans, operation: str, donor: object) -> None:
    if operation == "inputs":
        await shell.inputs(
            cast("ApprovedOrderIntent", donor), cast("DispatchKey", donor), deadline_ns=1
        )
    elif operation == "retain":
        shell.retain_dispatch(
            cast("ExecEngine", donor),
            cast("ApprovedOrderIntent", donor),
            cast("InstrumentRiskSpec", donor),
            cast("PlanFacts", donor),
            cast("OrderRequest", donor),
            cast("DispatchRecord", donor),
        )
    else:
        shell.take_dispatch_origin(
            cast("ExecEngine", donor),
            cast("ApprovedOrderIntent", donor),
            cast("DispatchRecord", donor),
        )


@pytest.mark.parametrize("operation", ["inputs", "retain", "take"])
def test_paper_plans_unissued_shell_never_inspects_donated_values(operation: str) -> None:
    async def scenario() -> None:
        shell = object.__new__(NativePaperPlans)
        donor = object()
        with pytest.raises(
            NativePaperPlanUnavailableError, match=r"^PAPER_PLAN_COMPLETED_ORIGIN_REQUIRED$"
        ):
            await _invoke_unissued(shell, operation, donor)

    asyncio.run(scenario())


def test_paper_plans_failed_original_constructor_cannot_retry_or_retain_shell(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            engine,
            _,
        ):
            shell = object.__new__(NativePaperPlans)
            reference = weakref.ref(shell)
            values = _unissued_inputs(runtime, engine, native_financial_case.source)
            with pytest.raises(
                NativePaperPlanUnavailableError, match=r"^PAPER_PLAN_FINANCIAL_SOURCE_REQUIRED$"
            ):
                _attempt(values, shell)
            with pytest.raises(
                NativePaperPlanUnavailableError, match=r"^PAPER_PLAN_CONSTRUCTION_ONCE$"
            ):
                _attempt(values, shell)
            del shell
            gc.collect()
            assert reference() is None
            assert runtime.require_started_repository() is repository

    asyncio.run(scenario())


_FIRST_IMPORT_NAME = "trader.sys.service._paper_plans_first_import_control"
_FIRST_IMPORT_ABSENT = object()


def _construct_isolated_original_source(values: dict[str, object]) -> None:
    # Execute this exact product file under a temporary test-only module name.
    # Existing Runtime/Store/source defining modules and their origin registries
    # stay original. No donor method is installed in the product being loaded.
    spec = importlib.util.spec_from_file_location(_FIRST_IMPORT_NAME, plans_module.__file__)
    if spec is None or spec.loader is None:
        raise RuntimeError("FIRST_IMPORT_TEST_SOURCE_REQUIRED")
    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get(_FIRST_IMPORT_NAME, _FIRST_IMPORT_ABSENT)
    sys.modules[_FIRST_IMPORT_NAME] = module
    try:
        spec.loader.exec_module(module)
        kind = cast("type[NativePaperPlans]", vars(module)["NativePaperPlans"])
        kind(
            runtime=cast("NativePaperRuntime", values["runtime"]),
            financial=cast("NativePaperFinancialSource", values["financial"]),
            clock_bundle=cast("NativePaperClockBundle", values["clock_bundle"]),
            market=cast("BinanceMarketSource", values["market"]),
            intake=cast("IntentIntake", values["intake"]),
            scope=cast("VenueScope", values["scope"]),
        )
    finally:
        if previous is _FIRST_IMPORT_ABSENT:
            del sys.modules[_FIRST_IMPORT_NAME]
        else:
            sys.modules[_FIRST_IMPORT_NAME] = cast("ModuleType", previous)


def test_paper_plans_defining_runtime_metadata_refuses_preimport_getter_donor(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            engine,
            _,
        ):
            before = repository._capture_root()
            calls: list[str] = []
            original = vars(NativePaperRuntime)["require_configuration_store"]
            previous = sys.modules.get(_FIRST_IMPORT_NAME, _FIRST_IMPORT_ABSENT)
            values = _unissued_inputs(runtime, engine, native_financial_case.source)

            def donor(_owner: object) -> object:
                calls.append("preimport-runtime")
                raise AssertionError("preimport Runtime donor executed")

            type.__setattr__(NativePaperRuntime, "require_configuration_store", donor)
            try:
                with pytest.raises(
                    InvalidCommit, match=r"^PAPER_PREPARATION_ORIGINAL_CLASS_REQUIRED$"
                ):
                    _construct_isolated_original_source(values)
                assert calls == []
                assert repository._capture_root() is before
                assert sys.modules.get(_FIRST_IMPORT_NAME, _FIRST_IMPORT_ABSENT) is previous
            finally:
                type.__setattr__(NativePaperRuntime, "require_configuration_store", original)
            # The SAME actual observed Runtime remains lawful after restoration;
            # the original declared financial fixture still cannot mint a plan.
            assert runtime.require_started_repository() is repository
            with pytest.raises(RuntimeError, match=r"^PAPER_PLAN_FINANCIAL_SOURCE_REQUIRED$"):
                _construct_isolated_original_source(values)
            assert calls == []
            assert repository._capture_root() is before
            assert sys.modules.get(_FIRST_IMPORT_NAME, _FIRST_IMPORT_ABSENT) is previous

    asyncio.run(scenario())
