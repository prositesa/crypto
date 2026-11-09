"""Defining originals for the native settings producer, not operational acceptance.

The genuine owner/setting FULL cases accompany the shared-source handback. These
controls exercise actual defining modules in fresh native interpreters; they do
not construct a fake Runtime, approval, Store or settings-send permission.
"""

from __future__ import annotations

import asyncio
import inspect
import os
import sys
import weakref
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.support import run_async
from tests.unit.risk.support import make_intent
from tests.unit.scaffold.test_hypothesis import run_bounded
from tests.unit.service import test_native_paper_economic_operation as economic_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.risk import engine as risk_module
from trader.risk.memory_store import EvaluationRequest, InvalidCommit
from trader.sys.service import paper_order_records as record_module
from trader.sys.service import paper_plans as plan_module

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader_domain.exec_journal import DispatchRecord

initial_inputs = economic_cases.initial_inputs
__all__ = ["initial_inputs"]

FUNCTIONAL_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


def test_actual_system_port_refuses_unissued_and_changed_callbacks_before_binding(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real native owners, no P4/send grant: scope is port origin and donor-zero."""

    async def scenario() -> None:
        async with economic_cases._actual_owners(initial_inputs, monkeypatch) as actual:
            port = actual.records.system_ledger()
            kind = type(port)
            assert actual.records.system_ledger() is port
            assert record_module._system_ledger_owner(port) is actual.records
            machine = record_module._snapshot(actual.records)
            copied = object.__new__(kind)
            object.__setattr__(copied, "actor", weakref.ref(actual.records))
            with pytest.raises(InvalidCommit, match=r"^PAPER_SYSTEM_UNISSUED_LEDGER$"):
                record_module._system_ledger_owner(copied)
            assert record_module._snapshot(actual.records) is machine
            calls: list[str] = []

            def property_donor(_self: object) -> object:
                calls.append("property")
                return weakref.ref(actual.records)

            with monkeypatch.context() as patch:
                patch.setattr(kind, "actor", property(property_donor))
                with pytest.raises(InvalidCommit):
                    record_module._system_ledger_owner(port)
                assert calls == []
            assert record_module._system_ledger_owner(port) is actual.records

            async def code_donor(_self: object, _record: object, *, deadline_ns: int) -> None:
                del deadline_ns
                globals()["_SYSTEM_PORT_TEST_CALLS"].append("code")
                raise AssertionError("donated SYSTEM port Code executed")

            original = vars(kind)["reserve_async"]
            kinds = inspect.CO_GENERATOR | inspect.CO_COROUTINE | inspect.CO_ASYNC_GENERATOR
            assert original.__code__.co_freevars == code_donor.__code__.co_freevars
            assert original.__code__.co_flags & kinds == code_donor.__code__.co_flags & kinds
            with monkeypatch.context() as patch:
                patch.setattr(record_module, "_SYSTEM_PORT_TEST_CALLS", calls, raising=False)
                patch.setattr(original, "__code__", code_donor.__code__)
                with pytest.raises(InvalidCommit):
                    # No DispatchRecord is offered: the changed callback must be
                    # rejected at binding before any argument/row is consulted.
                    await port.reserve_async(cast("DispatchRecord", None), deadline_ns=0)
                assert calls == []
            assert record_module._system_ledger_owner(port) is actual.records
            assert record_module._snapshot(actual.records) is machine
            assert calls == []

    run_async(scenario())


_DEFINING_CONTROL = r"""
import importlib
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "src"))
producer, mutation = sys.argv[2:]
module_name, public_name = {
    "envelope": ("trader_domain.exec_plan", "_envelope"),
    "h5": ("trader_domain.risk_evaluate", "check_setting_change"),
    "writer": ("trader.execution.settings_writes", "SettingsWriter"),
}[producer]
module = importlib.import_module(module_name)
original = vars(module)[public_name]
calls = 0
def donor(*args, **kwargs):
    global calls
    calls += 1
    raise AssertionError("donated operation executed")

if mutation == "before-import":
    setattr(module, public_name, donor)
settings = importlib.import_module("trader.sys.service.paper_settings")
if mutation == "after-import":
    setattr(module, public_name, donor)
try:
    try:
        settings._definitions()
    except ValueError as error:
        assert str(error).startswith("PAPER_SETTINGS_ORIGINAL_"), str(error)
    else:
        raise AssertionError("replaced defining operation was accepted")
    assert calls == 0
finally:
    setattr(module, public_name, original)
settings._definitions()
assert calls == 0
print("PAPER_SETTINGS_DEFINING_ORIGINAL_AND_RESTORED_OK")
"""

_ISSUED_COMPLETION_CONTROL = r"""
import importlib
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "src"))
producer, moment, mutation = sys.argv[2:]
module_name, getter_name, role_name, completion_name = {
    "envelope": ("trader_domain.exec_plan", "_native_paper_setting_envelope",
                 "_NATIVE_PAPER_SETTING_ENVELOPE_ROLE",
                 "_NATIVE_PAPER_SETTING_ENVELOPE_COMPLETION"),
    "h5": ("trader_domain.risk_evaluate", "_native_paper_setting_check",
           "_NATIVE_PAPER_SETTING_CHECK_ROLE", "_NATIVE_PAPER_SETTING_CHECK_COMPLETION"),
    "writer": ("trader.execution.settings_writes", "_native_paper_settings_writer",
               "_NATIVE_PAPER_SETTINGS_WRITER_ROLE", "_NATIVE_PAPER_SETTINGS_WRITER_COMPLETION"),
}[producer]
module = importlib.import_module(module_name)
originals = {name: vars(module)[name] for name in (getter_name, role_name, completion_name)}
calls = 0
def donor():
    global calls
    calls += 1
    raise AssertionError("counterfeit matching getter executed")
def replace():
    if mutation == "matching-pair":
        setattr(module, getter_name, donor)
        setattr(module, role_name, (donor, donor.__code__, donor.__globals__, None, ()))
    else:
        setattr(module, completion_name, object())
if moment == "before-import":
    replace()
settings = importlib.import_module("trader.sys.service.paper_settings")
if moment == "after-import":
    replace()
try:
    try:
        settings._definitions()
    except ValueError as error:
        assert str(error) in {
            "PAPER_SETTINGS_UNISSUED_DEFINING_COMPLETION",
            "PAPER_SETTINGS_DEFINING_COMPLETION_CHANGED",
        }, str(error)
    else:
        raise AssertionError("counterfeit defining origin accepted")
    assert calls == 0
finally:
    for name, value in originals.items():
        setattr(module, name, value)
settings._definitions()
assert calls == 0
print("PAPER_SETTINGS_ISSUED_COMPLETION_AND_RESTORED_OK")
"""


_READ_PARENT_COMPLETION_CONTROL = r"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]) / "src"))
producer, moment, mutation = sys.argv[2:]
module_name, getter_name, role_name, completion_name, require_name = {
    "read": ("trader.risk.engine", "_native_paper_setting_read_definition",
             "_NATIVE_PAPER_SETTING_READ_ROLE", "_NATIVE_PAPER_SETTING_READ_COMPLETION",
             "_require_native_paper_setting_read"),
    "parent": ("trader.sys.service.paper_plans", "_setting_parent_operations_current",
               "_SETTING_PARENT_CHECK_ROLE", "_NATIVE_PAPER_SETTING_PARENT_COMPLETION",
               "_require_native_paper_setting_parent"),
}[producer]
module = importlib.import_module(module_name)
originals = {name: vars(module)[name] for name in (getter_name, role_name, completion_name)}
require = vars(module)[require_name]
calls = 0

def donor(*args):
    global calls
    calls += 1
    raise AssertionError("donated native read/parent function executed")

def replace():
    if mutation == "unissued-completion":
        setattr(module, completion_name, object())
    else:
        setattr(module, getter_name, donor)
        if mutation == "matching-pair":
            value = (donor, donor.__code__, donor.__globals__)
            if producer == "read":
                value = (*value, donor.__closure__, ())
            setattr(module, role_name, value)

if moment == "before-import":
    replace()
importlib.import_module("trader.sys.service.paper_settings")
if moment == "after-import":
    replace()
try:
    try:
        require(vars(module)[completion_name])
    except ValueError as error:
        assert str(error) in {
            "PAPER_SETTINGS_UNISSUED_DEFINING_COMPLETION",
            "PAPER_SETTINGS_DEFINING_COMPLETION_CHANGED",
        }, str(error)
    else:
        raise AssertionError("counterfeit read/parent origin accepted")
    assert calls == 0
finally:
    for name, value in originals.items():
        setattr(module, name, value)
assert require(vars(module)[completion_name]) is originals[getter_name]
assert calls == 0
print("PAPER_SETTINGS_READ_PARENT_ORIGIN_RESTORED_OK")
"""


@pytest.mark.parametrize("producer", ["read", "parent"])
@pytest.mark.parametrize("moment", ["before-import", "after-import"])
@pytest.mark.parametrize("mutation", ["getter", "matching-pair", "unissued-completion"])
def test_native_read_parent_completions_refuse_before_callbacks(
    producer: str, moment: str, mutation: str
) -> None:
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-W",
            "error",
            "-c",
            _READ_PARENT_COMPLETION_CONTROL,
            str(root),
            producer,
            moment,
            mutation,
        ],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["PAPER_SETTINGS_READ_PARENT_ORIGIN_RESTORED_OK"]


@pytest.mark.parametrize("producer", ["envelope", "h5", "writer"])
@pytest.mark.parametrize("mutation", ["before-import", "after-import"])
def test_defining_originals_refuse_replacement_before_binding(producer: str, mutation: str) -> None:
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-W",
            "error",
            "-c",
            _DEFINING_CONTROL,
            str(root),
            producer,
            mutation,
        ],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["PAPER_SETTINGS_DEFINING_ORIGINAL_AND_RESTORED_OK"]


@pytest.mark.parametrize("producer", ["envelope", "h5", "writer"])
@pytest.mark.parametrize("moment", ["before-import", "after-import"])
@pytest.mark.parametrize("mutation", ["matching-pair", "unissued-completion"])
def test_issued_defining_completions_refuse_matching_counterfeits(
    producer: str, moment: str, mutation: str
) -> None:
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-W",
            "error",
            "-c",
            _ISSUED_COMPLETION_CONTROL,
            str(root),
            producer,
            moment,
            mutation,
        ],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["PAPER_SETTINGS_ISSUED_COMPLETION_AND_RESTORED_OK"]


def test_actual_setting_input_read_has_no_decision_or_physical_effect(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unknown operating DATA permits no P4; this witnesses only a coherent DATA read."""

    async def scenario() -> None:
        async with economic_cases._actual_owners(initial_inputs, monkeypatch) as actual:
            owner = plan_module._PLAN_OWNED(actual.plans)
            intent = make_intent()
            before = await physical_census(actual.case)
            assert owner.repository.lookup(EvaluationRequest(intent)) is None
            reader = risk_module._native_paper_setting_read_definition(owner.risk)
            task = asyncio.current_task()
            result = await reader(
                owner.risk,
                intent,
                deadline_ns=owner.source.clock.monotonic_ns() + FUNCTIONAL_NS,
            )
            assert asyncio.current_task() is task
            assert type(result) is risk_module.PaperSettingInputs
            snapshot = owner.repository.read(intent.book)
            assert snapshot is not None
            assert result.expected == snapshot.stamp
            assert result.inputs.book is intent.book
            assert owner.repository.lookup(EvaluationRequest(intent)) is None
            assert await physical_census(actual.case) == before

    run_async(scenario())


@pytest.mark.parametrize("mutation", ["alias", "code", "property"])
def test_actual_setting_input_read_refuses_donors_and_restores(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    """The actual native owner is used; no fake receipt, Root, Engine or Source."""

    async def scenario() -> None:
        async with economic_cases._actual_owners(initial_inputs, monkeypatch) as actual:
            owner = plan_module._PLAN_OWNED(actual.plans)
            intent = make_intent()
            before = await physical_census(actual.case)
            definition = risk_module._native_paper_setting_read_definition
            reader = definition(owner.risk)
            calls: list[str] = []

            def donor(*_args: object, **_kwargs: object) -> object:
                calls.append("called")
                raise AssertionError("donated settings read executed")

            async def code_donor(*_args: object, **_kwargs: object) -> object:
                globals()["_SETTING_READ_TEST_CALLS"].append("called")
                raise AssertionError("donated settings read Code executed")

            with monkeypatch.context() as patch:
                if mutation == "alias":
                    patch.setattr(risk_module, "_native_paper_setting_read_definition", donor)
                    with pytest.raises(
                        InvalidCommit, match=r"^PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED$"
                    ):
                        await reader(
                            owner.risk,
                            intent,
                            deadline_ns=owner.source.clock.monotonic_ns() + FUNCTIONAL_NS,
                        )
                else:
                    if mutation == "code":
                        patch.setattr(risk_module, "_SETTING_READ_TEST_CALLS", calls, raising=False)
                        kind_flags = (
                            inspect.CO_GENERATOR | inspect.CO_COROUTINE | inspect.CO_ASYNC_GENERATOR
                        )
                        assert reader.__code__.co_freevars == code_donor.__code__.co_freevars
                        assert (
                            reader.__code__.co_flags & kind_flags
                            == code_donor.__code__.co_flags & kind_flags
                        )
                        patch.setattr(reader, "__code__", code_donor.__code__)
                    else:
                        patch.setattr(
                            risk_module.RiskEngine, "read_paper_setting_inputs", property(donor)
                        )
                    with pytest.raises(
                        InvalidCommit, match=r"^PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED$"
                    ):
                        definition(owner.risk)
                assert calls == []
            reader = definition(owner.risk)
            restored = await reader(
                owner.risk,
                intent,
                deadline_ns=owner.source.clock.monotonic_ns() + FUNCTIONAL_NS,
            )
            assert type(restored) is risk_module.PaperSettingInputs
            assert calls == []
            assert owner.repository.lookup(EvaluationRequest(intent)) is None
            assert await physical_census(actual.case) == before

    run_async(scenario())
