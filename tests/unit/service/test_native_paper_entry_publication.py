"""Real-owner ENTRY refusal custody; no operational G1/S9/ACTIVE/actor positive."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk import test_native_paper_prepared_entry as prepared_cases
from tests.unit.scaffold.test_hypothesis import run_bounded
from trader.risk import paper_prepared as prepared_module
from trader.risk.memory_store import EvaluationRequest, InvalidCommit
from trader.risk.paper_prepared import (
    _check_native_paper_entry,
    _claim_native_paper_entry,
    _EntryLoan,
)
from trader.sys.service import paper_entry_publication as publication_module
from trader.sys.service import paper_plans as plans_module
from trader.sys.service.paper_entry_publication import NativePaperEntryPublication
from trader.sys.service.paper_plans import NativePaperPlans, NativePaperPlanUnavailableError

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

    from trader.execution.engine import ExecEngine
    from trader_domain.exec_journal import DispatchRecord

native_financial_case = prepared_cases.financial_case


def test_entry_publication_requires_a_completed_original_plan_owner(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            risk,
            _intent,
        ):
            before = repository._capture_root()
            with pytest.raises(NativePaperPlanUnavailableError, match="PAPER_PLAN"):
                NativePaperEntryPublication(
                    runtime=runtime, risk=risk, plans=object.__new__(NativePaperPlans)
                )
            assert repository._capture_root() is before
            assert not repository._works

    asyncio.run(scenario())


def test_entry_receiver_refuses_unissued_publication_before_engine_or_record_access(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            _runtime,
            repository,
            risk,
            intent,
        ):
            answer = await risk.evaluate(intent)
            assert answer.approval is None
            receipt = repository.lookup(EvaluationRequest(intent))
            before = repository._capture_root()
            async with risk.prepare_paper_entry(intent) as prepared:
                shell = object.__new__(NativePaperEntryPublication)
                with pytest.raises(InvalidCommit, match="UNISSUED_PUBLICATION"):
                    await shell.commit_async(
                        prepared,
                        cast("ExecEngine", object()),
                        cast("DispatchRecord", object()),
                        deadline_ns=0,
                    )
            assert repository.lookup(EvaluationRequest(intent)) == receipt
            assert repository._capture_root() is before
            assert not repository._works

    asyncio.run(scenario())


def test_actual_prepared_refusal_cannot_supply_an_unissued_final_stage(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            _runtime,
            repository,
            risk,
            intent,
        ):
            answer = await risk.evaluate(intent)
            assert answer.approval is None
            before = repository._capture_root()
            async with risk.prepare_paper_entry(intent) as prepared:
                with pytest.raises(NativePaperPlanUnavailableError, match="UNISSUED_FINAL_STAGE"):
                    _claim_native_paper_entry(prepared, object())
            assert repository._capture_root() is before
            assert not repository._works

    asyncio.run(scenario())


def test_actual_native_owner_rejects_unissued_entry_loan_before_writer_work(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            _runtime,
            repository,
            _risk,
            _intent,
        ):
            before, digest = repository._capture_root(), repository._digest
            shell = object.__new__(_EntryLoan)
            with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED_LOAN"):
                _check_native_paper_entry(shell, caller=False)
            with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED_LOAN"):
                await repository.commit_entry_async(shell)
            assert repository._capture_root() is before
            assert repository._digest == digest
            assert not repository._works
            assert not repository._closed

    asyncio.run(scenario())


_MISSING = object()
_TYPE_SET = type.__setattr__
_TYPE_DEL = type.__delattr__


def _holder_definition(
    kind: str,
) -> tuple[ModuleType, str, str, Callable[[], type[object]]]:
    # Metadata/definition controls only; none of these class references is an
    # issued prepared lease, stage, publication owner or physical receipt.
    definitions: dict[str, tuple[ModuleType, str, str, Callable[[], type[object]]]] = {
        "originals": (
            prepared_module,
            "_EntryPlanOriginals",
            "values",
            prepared_module._entry_plan_originals_type,
        ),
        "data": (
            prepared_module,
            "_EntryPlanData",
            "repository",
            prepared_module._entry_plan_data_type,
        ),
        "owner": (
            publication_module,
            "_PublicationOwner",
            "runtime",
            publication_module._publication_owner_type,
        ),
        "metadata": (
            prepared_module,
            "_EntryPlanMetadata",
            "surface",
            prepared_module._entry_plan_metadata_type,
        ),
        "loan": (prepared_module, "_EntryLoan", "capture", prepared_module._entry_loan_type),
        "stage": (plans_module, "_NativePaperEntryStage", "owner", plans_module._entry_stage_type),
    }
    return definitions[kind]


@pytest.mark.parametrize("kind", ["originals", "data", "owner", "metadata", "loan", "stage"])
def test_nested_entry_definition_refuses_descriptor_before_getter(kind: str) -> None:
    module, name, field, guard = _holder_definition(kind)
    cls = getattr(module, name)
    original = vars(cls)[field]
    calls: list[str] = []

    def donor(_self: object) -> None:
        calls.append("getter")

    _TYPE_SET(cls, field, property(donor))
    try:
        with pytest.raises(InvalidCommit, match="ORIGINAL_CLASS_REQUIRED"):
            getattr(object.__new__(guard()), field)
        assert calls == []
    finally:
        _TYPE_SET(cls, field, original)
    assert guard() is cls


# Replacing and then deleting a heap type's __new__ leaves CPython's tp_new on the slot
# dispatcher, so every later construction with arguments raises TypeError object.__new__()
# (92 later errors in PRE-SETCLU-f966c259-B). The hostile control therefore runs in its own
# bounded fresh interpreter with the same refusal, no-donor-call and restoration assertions.
_CONSTRUCTOR_CONTROL = r"""
import importlib
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "src"))
kind = sys.argv[2]
memory_store = importlib.import_module("trader.risk.memory_store")
prepared = importlib.import_module("trader.risk.paper_prepared")
publication = importlib.import_module("trader.sys.service.paper_entry_publication")
plans = importlib.import_module("trader.sys.service.paper_plans")
definitions = {
    "originals": (prepared, "_EntryPlanOriginals", prepared._entry_plan_originals_type),
    "data": (prepared, "_EntryPlanData", prepared._entry_plan_data_type),
    "owner": (publication, "_PublicationOwner", publication._publication_owner_type),
    "metadata": (prepared, "_EntryPlanMetadata", prepared._entry_plan_metadata_type),
    "loan": (prepared, "_EntryLoan", prepared._entry_loan_type),
    "stage": (plans, "_NativePaperEntryStage", plans._entry_stage_type),
}
module, name, guard = definitions[kind]
cls = getattr(module, name)
missing = object()
original = vars(cls).get("__new__", missing)
calls = []
def donor(kind, *args, **kwargs):
    calls.append("constructor")
    return object.__new__(kind)
type.__setattr__(cls, "__new__", staticmethod(donor))
try:
    try:
        guard()()
    except memory_store.InvalidCommit as failure:
        assert re.search("ORIGINAL_CLASS_REQUIRED", str(failure)), str(failure)
    else:
        raise AssertionError("donated constructor accepted")
    assert calls == []
finally:
    if original is missing:
        type.__delattr__(cls, "__new__")
    else:
        type.__setattr__(cls, "__new__", original)
assert guard() is cls
print("ENTRY_DEFINITION_CONSTRUCTOR_REFUSED_OK")
"""


@pytest.mark.parametrize("kind", ["originals", "data", "owner", "metadata", "loan", "stage"])
def test_nested_entry_definition_refuses_constructor_before_call(kind: str) -> None:
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [sys.executable, "-I", "-W", "error", "-c", _CONSTRUCTOR_CONTROL, str(root), kind],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["ENTRY_DEFINITION_CONSTRUCTOR_REFUSED_OK"]
    assert result.stderr == ""


@pytest.mark.parametrize("kind", ["originals", "data", "owner", "metadata", "loan", "stage"])
def test_nested_entry_definition_refuses_replaced_class_binding(kind: str) -> None:
    module, name, _field, guard = _holder_definition(kind)
    original = getattr(module, name)
    calls: list[str] = []

    class Donor:
        def __init__(self) -> None:
            calls.append("constructor")

    setattr(module, name, Donor)
    try:
        with pytest.raises(
            (InvalidCommit, NativePaperPlanUnavailableError), match="DEFINITION_REQUIRED"
        ):
            guard()()
        assert calls == []
    finally:
        setattr(module, name, original)
    assert guard() is original


def test_actual_completed_entry_metadata_checks_class_before_weak_registry_hash() -> None:
    metadata = prepared_module._entry_plan_metadata()
    cls = type(metadata)
    original = vars(cls).get("__hash__", _MISSING)
    calls: list[str] = []

    def donor(_self: object) -> int:
        calls.append("hash")
        return 1

    _TYPE_SET(cls, "__hash__", donor)
    try:
        with pytest.raises(InvalidCommit, match="ORIGINAL_CLASS_REQUIRED"):
            prepared_module._ENTRY_PLAN_METADATA_CHECK(metadata)
        assert calls == []
    finally:
        if original is _MISSING:
            _TYPE_DEL(cls, "__hash__")
        else:
            _TYPE_SET(cls, "__hash__", original)
    assert prepared_module._entry_plan_metadata() is metadata
    prepared_module._ENTRY_PLAN_METADATA_CHECK(metadata)


def test_original_prepared_capture_refuses_foreign_object_before_supplied_getters() -> None:
    # This exercises the exact defining boundary now used FIRST by the receiver;
    # it is not a fabricated completed publication/approved ENTRY positive.
    calls: list[str] = []

    class Donor:
        def check_current(self) -> None:
            calls.append("method")

        @property
        def answer(self) -> None:
            calls.append("getter")

    with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED"):
        prepared_module._prepared_capture(cast("prepared_module.NativePaperPreparedEntry", Donor()))
    assert calls == []
