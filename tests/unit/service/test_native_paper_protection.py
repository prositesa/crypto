"""Actual Store protection custody; no donated fill, stop, or completion ACK.

The filled positive requires the original QUERY producer to publish an actual
Saved fill and PRIMARY_OBSERVED debt. These controls qualify only the named
initial census and refusal boundaries, and do not claim E12/filled recovery.
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
from types import FunctionType
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_economic_currentness as currentness
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.execution.protection import Cover
from trader.risk import native_paper
from trader.risk.memory_store import InvalidCommit
from trader.store import Store, core_database_settings
from trader.store.repos import paper_protection as defining_protection
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.sys.service import (
    paper_financial_source,
    paper_protection_records,
    paper_protection_source,
)
from trader.sys.service.paper_service import _providers
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.store.connection import WriterConnection

initial_inputs = system_cases.initial_inputs
__all__ = ["initial_inputs"]


def test_actual_same_writer_protection_census_preserves_initial_history(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            observed = await case.paper.owner.run(
                lambda writer: case.paper._read_native_protection_census(
                    writer,
                    deadline_ns=case.paper.owner.clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
            )
            assert type(observed) is defining_protection.NativePaperProtectionCensus
            assert observed.publication_id == case.owner.machine_snapshot().publication_id
            assert observed.checkpoints == ()
            assert observed.pending_primary == ()
            assert observed.unresolved_dispatches == ()
            checked = await case.paper.owner.run(
                lambda writer: case.paper._recheck_native_protection_census(
                    writer,
                    deadline_ns=case.paper.owner.clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
            )
            assert checked == observed
            assert await physical_census(case) == before

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "first_module",
    [
        "trader.sys.service.paper_plans",
        "trader.sys.service.paper_financial_source",
        "trader.sys.service.paper_protection_source",
        "trader.sys.service.paper_protection_records",
        "trader.sys.service.paper_protection",
    ],
)
def test_protection_defining_declarations_complete_from_actual_cold_import(
    first_module: str,
) -> None:
    """Exercise real import order, not an already-cached in-process declaration."""
    body = (
        "import importlib\n"
        f"importlib.import_module({first_module!r})\n"
        "from trader.risk.native_paper import "
        "_require_native_paper_system_execution, _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION\n"
        "from trader.execution.protection import Cover\n"
        "resolver = _require_native_paper_system_execution("
        "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, '_protection_risk_operation')\n"
        "original = resolver('protection_data_operation')('protection_cover_type')()\n"
        "assert original is Cover\n"
    )
    subprocess.run([sys.executable, "-I", "-c", body], check=True, timeout=30)


def test_actual_protection_origin_refuses_missing_primary_fill_without_writes(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            publication = case.owner.machine_snapshot().publication_id
            with pytest.raises(RepositoryConflictError, match="ACTUAL_FILL_DEBT_REQUIRED"):
                await case.paper.owner.run(
                    lambda writer: case.paper._read_native_protection_origin(
                        writer,
                        publication,
                        0,
                        deadline_ns=case.paper.owner.clock.monotonic_ns()
                        + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                    )
                )
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_capture_refuses_transaction_reader(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)

            def in_transaction(writer: WriterConnection) -> None:
                with (
                    writer.transaction(),
                    pytest.raises(
                        RepositoryConflictError,
                        match="ORIGINAL_COMMITTED_WRITER_REQUIRED",
                    ),
                ):
                    case.paper._read_native_protection_census(
                        writer,
                        deadline_ns=case.paper.owner.clock.monotonic_ns()
                        + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                    )

            await case.paper.owner.run(in_transaction)
            assert await physical_census(case) == before

    asyncio.run(scenario())


@pytest.mark.parametrize("mutation", ["alias", "code"])
def test_actual_store_rejects_protection_helper_donation_before_callback(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            called: list[None] = []

            def donated(*_args: object) -> None:
                called.append(None)
                raise AssertionError("donated protection census callback executed")

            original = defining_protection.read_protection_census
            with monkeypatch.context() as changed:
                if mutation == "alias":
                    changed.setattr(defining_protection, "read_protection_census", donated)
                else:
                    # Original Code and replacement both have no closure cells.
                    # The donor reads an explicit module slot only if invoked.
                    changed.setattr(defining_protection, "_TEST_CALLED", called, raising=False)
                    code = compile(
                        "def donor(*args):\n"
                        "    _TEST_CALLED.append(None)\n"
                        "    raise AssertionError('donor executed')\n",
                        "<protection-census-donor>",
                        "exec",
                    )
                    body = next(
                        value for value in code.co_consts if type(value) is type(original.__code__)
                    )
                    changed.setattr(original, "__code__", body)
                with pytest.raises(RepositoryError, match="ORIGINAL_STORE_OPERATION_CHANGED"):
                    await case.paper.owner.run(
                        lambda writer: case.paper._read_native_protection_census(
                            writer,
                            deadline_ns=case.paper.owner.clock.monotonic_ns()
                            + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                        )
                    )
            assert called == []
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_source_rejects_unissued_checkpoint_before_fields(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            with pytest.raises(InvalidCommit, match="ORIGINAL_CHECKPOINT_CAPTURE_REQUIRED"):
                await case.paper.owner.run(
                    lambda writer: case.financial.require_protection_checkpoint(object(), writer)
                )
            assert await physical_census(case) == before

    asyncio.run(scenario())


@pytest.mark.parametrize("receiver", ["store", "runtime", "records"])
def test_actual_protection_access_refuses_joint_accessor_tuple_and_callee_donation(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    receiver: str,
) -> None:

    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            actor = paper_protection_records.NativePaperProtectionRecords(case.runtime)
            owner = paper_protection_records._cleanup_owned(actor)
            assert (
                await case.paper.owner.run(
                    lambda _writer: case.paper._native_protection_cover_type()
                )
                is Cover
            )
            assert case.runtime._native_protection_source()[0] is case.financial
            assert (
                paper_protection_records._source_method(owner, "protection_cover_kind")[0]
                is case.financial
            )
            called: list[None] = []

            code = compile(
                "def donated(paper):\n"
                "    _PROTECTION_DONOR_CALLS.append(None)\n"
                "    raise AssertionError('joint accessor donor executed')\n",
                "<joint-native-accessor-donor>",
                "exec",
            )
            function_code = next(value for value in code.co_consts if type(value) is type(code))
            # The donor uses the ACTUAL defining native namespace: the old
            # mutable tuple/callee checks would accept this coherent pair.
            donated = FunctionType(function_code, vars(native_paper))
            with monkeypatch.context() as changed:
                changed.setattr(native_paper, "_PROTECTION_DONOR_CALLS", called, raising=False)
                changed.setattr(native_paper, "_native_paper_economic_access", donated)
                changed.setattr(
                    native_paper,
                    "_NATIVE_PAPER_ECONOMIC_ACCESS",
                    (donated, donated.__code__, donated.__globals__),
                )
                changed.setattr(
                    paper_protection_records,
                    "_NATIVE_PAPER_ECONOMIC_ACCESS",
                    (donated, donated.__code__, donated.__globals__),
                    raising=False,
                )
                with pytest.raises(InvalidCommit, match="ORIGINAL_EXECUTION_OPERATIONS_REQUIRED"):  # noqa: PT012 -- Same original receiver selected before any donor callback.
                    if receiver == "store":
                        await case.paper.owner.run(
                            lambda _writer: case.paper._native_protection_cover_type()
                        )
                    elif receiver == "runtime":
                        case.runtime._native_protection_source()
                    else:
                        paper_protection_records._source_method(owner, "protection_cover_kind")
            assert called == []
            assert (
                await case.paper.owner.run(
                    lambda _writer: case.paper._native_protection_cover_type()
                )
                is Cover
            )
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_census_expired_physical_budget_is_refusal_not_empty(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            expired = case.paper.owner.clock.monotonic_ns()
            with pytest.raises(RepositoryConflictError, match="PHYSICAL_READ_DEADLINE_EXPIRED"):
                await case.paper.owner.run(
                    lambda writer: case.paper._read_native_protection_census(
                        writer, deadline_ns=expired
                    )
                )
            assert await physical_census(case) == before

    asyncio.run(scenario())


@pytest.mark.parametrize("replace_slot", [False, True])
def test_actual_native_market_runtime_source_is_defined_before_field_read(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    replace_slot: bool,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            provider = _providers()[2]
            async with case.wiring.paper_runtime(case.clock) as market:
                source = provider.operations["native_source"](provider.declaration, market)
                assert type(source) is BinanceMarketSource
                assert source is market.native_source
                assert source is not case.public_source
                assert source._bundle is case.clock
                assert source._controller is case.owner._market_controller
                called: list[None] = []

                def donated(_holder: object) -> object:
                    called.append(None)
                    return source

                if replace_slot:
                    with monkeypatch.context() as changed:
                        changed.setattr(type(market), "native_source", property(donated))
                        with pytest.raises(ValueError, match="PROVIDER_DEFINITION_CHANGED"):
                            provider.operations["native_source"](provider.declaration, market)
                    assert called == []
                assert provider.operations["native_source"](provider.declaration, market) is source

    asyncio.run(scenario())


def test_actual_protection_missing_origin_retires_source_without_issued_loan(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            provider = _providers()[2]
            async with case.wiring.paper_runtime(case.clock) as market:
                source = provider.operations["native_source"](provider.declaration, market)
                assert type(source) is BinanceMarketSource
                producer = case.runtime.bind_native_protection(
                    clock_bundle=case.clock, market=source
                )
                loans_before = tuple(paper_protection_source._ORIGINS)
                deadline = (
                    case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                )
                with pytest.raises(RepositoryConflictError, match="ACTUAL_FILL_DEBT_REQUIRED"):
                    await producer.protect_primary(
                        case.owner.machine_snapshot().publication_id, 0, deadline_ns=deadline
                    )
                assert tuple(paper_protection_source._ORIGINS) == loans_before
                assert not paper_protection_source.has_pending(case.financial)
                # Quiescent resource closure does not acknowledge the missing fill.
                await producer.close()
            assert await physical_census(case) == before

    asyncio.run(scenario())


@pytest.mark.parametrize("mutation", ["alias", "code"])
def test_actual_store_fences_imported_health_callback_before_invocation(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            original = vars(defining_protection)["_NATIVE_STORE_HEALTH_CONNECTION"]
            assert type(original) is FunctionType
            called: list[None] = []
            original_census = await case.paper.owner.run(
                lambda writer: case.paper._read_native_protection_census(
                    writer,
                    deadline_ns=case.paper.owner.clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
            )
            code = compile(
                "def donated(writer):\n"
                "    _PROTECTION_HEALTH_DONOR_CALLS.append(None)\n"
                "    raise AssertionError('health donor executed')\n",
                "<protection-imported-health-donor>",
                "exec",
            )
            body = next(value for value in code.co_consts if type(value) is type(code))
            donated = FunctionType(body, original.__globals__)
            deadline = (
                case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            )

            def exercise(writer: WriterConnection) -> None:
                # Enter through genuine Writer admission before altering the
                # helper operand; otherwise its earlier health fence would
                # reject Code donation before reaching the subject wrapper.
                with monkeypatch.context() as changed:
                    changed.setitem(original.__globals__, "_PROTECTION_HEALTH_DONOR_CALLS", called)
                    if mutation == "alias":
                        changed.setattr(
                            defining_protection, "_NATIVE_STORE_HEALTH_CONNECTION", donated
                        )
                    else:
                        changed.setattr(original, "__code__", body)
                    with pytest.raises(RepositoryError, match="ORIGINAL_STORE_OPERATION_CHANGED"):
                        case.paper._read_native_protection_census(writer, deadline_ns=deadline)

            await case.paper.owner.run(exercise)
            assert called == []
            restored = await case.paper.owner.run(
                lambda writer: case.paper._read_native_protection_census(
                    writer,
                    deadline_ns=case.paper.owner.clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
            )
            assert restored == original_census
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_data_iteration_obeys_real_clock_on_production_size_rows(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "protection-budget"
    data_dir.mkdir()
    settings = core_database_settings(data_dir).model_copy(
        update={"busy_timeout_ms": FUNCTIONAL_JOURNAL_WAIT_MS}
    )
    clock = SystemClock()
    with Store(clock) as store:
        writer = store.open_writer(settings)
        writer.execute("CREATE TABLE protection_read_fixture(value INTEGER NOT NULL)")
        with writer.transaction():
            writer.execute(
                "WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n "
                "WHERE x<100000) INSERT INTO protection_read_fixture SELECT x FROM n"
            )
        # Fixture DATA, not a fabricated PAPER publication, fill, or authority.
        rows = writer.query(
            "SELECT json_object('value',value) FROM protection_read_fixture ORDER BY value"
        )
        assert len(rows) == 100000
        before = writer._health_snapshot()
        original = TimeoutError("actual protection in-memory read budget")
        started = clock.monotonic_ns()
        deadline = started + 20_000_000
        calls = 0
        decoded = 0

        def check() -> None:
            nonlocal calls
            calls += 1
            if clock.monotonic_ns() >= deadline:
                raise original

        with pytest.raises(TimeoutError) as refused, writer.read_budget(check):  # noqa: PT012 -- The actual complete-record iterator/decoder is the subject.
            for row in defining_protection.read_items(writer, rows):
                assert type(row[0]) is str
                assert loads_strict(row[0].encode("ascii")) == {"value": decoded + 1}
                decoded += 1
        assert refused.value is original
        assert calls > 2
        assert 0 < decoded < len(rows)
        assert clock.monotonic_ns() - started < 1_000_000_000
        assert writer.audit_observer_owned
        assert writer._health_snapshot() == before
        assert writer.query("SELECT count(*) FROM protection_read_fixture") == [(100000,)]
        # A healthy small iteration completes exactly after the refusal retires.
        with writer.read_budget(lambda: None):
            assert tuple(defining_protection.read_items(writer, (1, 2, 3))) == (1, 2, 3)


def test_actual_protection_census_ordering_checks_both_heap_phases_on_real_clock(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "protection-order-budget"
    data_dir.mkdir()
    settings = core_database_settings(data_dir).model_copy(
        update={"busy_timeout_ms": FUNCTIONAL_JOURNAL_WAIT_MS}
    )
    clock = SystemClock()
    with Store(clock) as store:
        writer = store.open_writer(settings)
        writer.execute("CREATE TABLE protection_key_fixture(value TEXT NOT NULL)")
        with writer.transaction():
            writer.execute(
                "WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n "
                "WHERE x<100000) INSERT INTO protection_key_fixture SELECT printf('%08d',x) FROM n"
            )
        rows = writer.query("SELECT value FROM protection_key_fixture ORDER BY value DESC")
        assert len(rows) == 100000
        keys = tuple(str(row[0]) for row in rows)
        before = writer._health_snapshot()
        original = TimeoutError("actual protection ordering deadline")
        started = clock.monotonic_ns()
        deadline = started + 20_000_000
        calls = 0

        def check() -> None:
            nonlocal calls
            calls += 1
            if clock.monotonic_ns() >= deadline:
                raise original

        with pytest.raises(TimeoutError) as refused, writer.read_budget(check):
            tuple(defining_protection.ordered_keys(writer, keys))
        assert refused.value is original
        assert calls > 2
        assert clock.monotonic_ns() - started < 1_000_000_000
        assert writer.audit_observer_owned
        assert writer._health_snapshot() == before
        with writer.read_budget(lambda: None):
            assert tuple(defining_protection.ordered_keys(writer, ("z", "a", "x", "a"))) == (
                "a",
                "a",
                "x",
                "z",
            )
        # Expire after a real build has yielded its first element, so the
        # drain's own checks are independently necessary, too.
        expired = False

        def drain_check() -> None:
            if expired:
                raise original

        with pytest.raises(TimeoutError) as drain_refused, writer.read_budget(drain_check):  # noqa: PT012 -- Expire only after a genuine first heap result.
            ordering = defining_protection.ordered_keys(writer, ("c", "b", "a"))
            assert next(ordering) == "a"
            expired = True
            next(ordering)
        assert drain_refused.value is original
        assert writer.query("SELECT count(*) FROM protection_key_fixture") == [(100000,)]


def test_actual_economic_cleanup_retires_the_protection_witness_after_the_barrier(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SHIM-UNTIL-S10: _retain_protection_operation writes one _ECONOMIC_ORIGINS witness per
    protection operation, and the shared _run_economic cleanup must pop it after the physical
    barrier, or the operation and its Writer/Store graph stay reachable. A real protection TX2
    needs a filled PRIMARY this fixture cannot reach, so the SYSTEM leverage operation runs the
    same original cleanup with the witness written exactly as the protection Source writes it.
    Deleting the pop turns this RED: the test holds the operation, so a weak key alone never
    retires it."""

    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            system_cases._actual_setting_chain(
                active, initial_inputs, observe_cost=False
            ) as actual,
        ):
            await currentness._approved_setting(actual)
            origins = paper_financial_source._ECONOMIC_ORIGINS
            fields = paper_financial_source._ECONOMIC_OPERATION_FIELDS

            def witness(operation: paper_financial_source._EconomicOperation) -> None:
                origins[operation] = tuple(getattr(operation, name) for name in fields)

            observed = await currentness._run_setting(actual, currentness._Hooks(at_start=witness))
            (operation,) = observed.operations
            assert operation.phase.reaped
            _origin, binding = paper_financial_source._economic_bound(active.case.financial)
            assert binding.economic is not None
            assert id(operation) not in binding.economic.issued
            assert operation not in origins

    asyncio.run(scenario())
