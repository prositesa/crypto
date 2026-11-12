"""Actual Store protection custody; no donated fill, stop, or completion ACK.

The filled positive requires the original QUERY producer to publish an actual
Saved fill and PRIMARY_OBSERVED debt. These controls qualify only the named
initial census and refusal boundaries, and do not claim E12/filled recovery.
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
from typing import TYPE_CHECKING

import pytest

from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.risk.memory_store import InvalidCommit
from trader.store.repos import paper_protection as defining_protection
from trader.store.repos.base import RepositoryConflictError, RepositoryError

if TYPE_CHECKING:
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
            observed = await case.paper.owner.run(case.paper._read_native_protection_census)
            assert type(observed) is defining_protection.NativePaperProtectionCensus
            assert observed.publication_id == case.owner.machine_snapshot().publication_id
            assert observed.checkpoints == ()
            assert observed.pending_primary == ()
            assert observed.unresolved_dispatches == ()
            checked = await case.paper.owner.run(case.paper._recheck_native_protection_census)
            assert checked == observed
            assert await physical_census(case) == before

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "first_module",
    [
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
                    lambda writer: case.paper._read_native_protection_origin(writer, publication, 0)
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
                    case.paper._read_native_protection_census(writer)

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
                    await case.paper.owner.run(case.paper._read_native_protection_census)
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
