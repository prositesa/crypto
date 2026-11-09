"""Real-owner S9 refusal controls; no fabricated completed-order positive.

The existing native GR1 fixture owns its genuine Source/Runtime/Clock/Writer.
The observation model is calculation DATA.  These cases do not issue a recovery
cut, supply a reconciled BookFacts positive, or stand in for the still-required
completed PRIMARY/effects/new-graph recovery case.
"""

import asyncio
import os
import sys
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded
from tests.unit.service.test_native_paper_initial_state import (
    InitialInputs,
    actual_initial_case,
    initial_inputs,
    physical_census,
)
from trader.risk.inputs import RepositoryClock
from trader.risk.native_paper import NativePaperMachineSnapshot, NativePaperWork
from trader.store.repos.paper import _NATIVE_FLAT_HISTORY
from trader.sys.service.paper_financial_source import NativePaperFinancialUnavailableError
from trader.sys.service.paper_recovery import (
    NativePaperRecoveryCut,
    NativePaperRecoveryObservation,
    NativePaperRecoveryUnavailableError,
    recovery_book_facts,
)
from trader_domain.risk_intent import RiskBook

__all__ = ["initial_inputs"]


_COLD_RECOVERY_ORIGIN = r"""
import sys
from trader.recon import recovery

mode = sys.argv[1]
original = recovery.restore_book
old_tuple = recovery._NATIVE_PAPER_RESTORE_ORIGINALS
old_holder = recovery._NATIVE_PAPER_RECOVERY_MATH_COMPLETION
old_kind = recovery._PAPER_RECOVERY_MATH_KIND
count = [0]
_recovery_donated_count = count
recovery._recovery_donated_count = count

def donor(*args, **kwargs):
    _recovery_donated_count[0] += 1
    raise AssertionError("donated recovery math executed")

target = recovery.day_start_equity
old_code = target.__code__
old_slot = vars(recovery.BookFacts)["equity_now"]
try:
    if mode == "tuple_and_restore":
        recovery.restore_book = donor
        recovery._NATIVE_PAPER_RESTORE_ORIGINALS = (
            recovery.BookFacts, donor, tuple(vars(recovery.BookFacts).items()),
            donor.__code__, tuple((name, donor.__globals__[name])
                for name in donor.__code__.co_names if name in donor.__globals__),
        )
    elif mode == "helper_code":
        target.__code__ = donor.__code__
    elif mode == "facts_property":
        recovery.BookFacts.equity_now = property(lambda self: donor())
    elif mode == "kind_export":
        class ForeignKind:
            check = staticmethod(donor)
        recovery._PAPER_RECOVERY_MATH_KIND = ForeignKind
    elif mode == "copied_holder":
        recovery._NATIVE_PAPER_RECOVERY_MATH_COMPLETION = object.__new__(old_kind)
    else:
        raise AssertionError(mode)
    from trader.sys.service import paper_recovery as consumer
    try:
        consumer._original_recovery_math()
    except (ValueError, consumer.NativePaperRecoveryUnavailableError) as error:
        expected = {
            "kind_export": "PAPER_RECOVERY_MATH_ORIGINAL_COMPLETION_REQUIRED",
            "copied_holder": "PAPER_RECOVERY_MATH_UNISSUED_COMPLETION",
        }.get(mode, "PAPER_RECOVERY_MATH_DEFINING_ORIGINALS_CHANGED")
        assert str(error) == expected, str(error)
    else:
        raise AssertionError("donated native recovery origin accepted")
    assert count == [0]
finally:
    recovery.restore_book = original
    recovery._NATIVE_PAPER_RESTORE_ORIGINALS = old_tuple
    recovery._NATIVE_PAPER_RECOVERY_MATH_COMPLETION = old_holder
    recovery._PAPER_RECOVERY_MATH_KIND = old_kind
    target.__code__ = old_code
    recovery.BookFacts.equity_now = old_slot
    del recovery._recovery_donated_count

if mode in {"kind_export", "copied_holder"}:
    # The poisoned consumer keeps its poisoned import; it must not rebase it.
    # A fresh consumer of the restored actual defining module is healthy.
    import importlib
    consumer = importlib.reload(consumer)
facts, restore = consumer._original_recovery_math()
assert facts is recovery.BookFacts
assert restore is original
assert count == [0]
print("PAPER_RECOVERY_MATH_ORIGIN_OK", mode)
"""


@pytest.mark.parametrize(
    "mutation",
    ["tuple_and_restore", "helper_code", "facts_property", "kind_export", "copied_holder"],
)
def test_native_recovery_math_defining_completion_before_first_consumer(mutation: str) -> None:
    project = Path(__file__).resolve().parents[3]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(project / "src")
    result = run_bounded(
        [sys.executable, "-c", _COLD_RECOVERY_ORIGIN, mutation],
        cwd=project,
        env=environment,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"PAPER_RECOVERY_MATH_ORIGIN_OK {mutation}" in result.stdout


def test_actual_genesis_census_cannot_stand_in_for_completed_order_recovery(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            history = await _NATIVE_FLAT_HISTORY(case.paper)
            root = case.owner._capture_root()
            machine = case.owner.machine_snapshot()
            assert type(machine) is NativePaperMachineSnapshot
            assert not machine.dispatches
            assert not machine.orders
            assert not machine.dispatch_states
            # Empty DATA is sufficient for this negative only because the
            # original complete GENESIS census has no order at all. It does
            # NOT authenticate these tuples or issue a Source recovery cut.
            now = RepositoryClock(case.owner).now_utc_ns()
            assert now is not None
            observation = NativePaperRecoveryObservation(
                history=history,
                machine=machine,
                expected=case.owner._current(root, RiskBook.PAPER),
                states=root.books[RiskBook.PAPER].states,
                cash_holds=tuple(root.books[RiskBook.PAPER].cash_holds),
                pending_effects=(),
                unresolved_dispatches=(),
                corrected_now_ns=now,
            )
            with pytest.raises(
                NativePaperRecoveryUnavailableError,
                match=r"^PAPER_RECOVERY_COMPLETED_PRIMARY_REQUIRED$",
            ):
                recovery_book_facts(observation)
            assert await physical_census(case) == before
            assert not case.owner._works
            assert not case.paper._native_commits

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "unknown_field", ["pending_effects", "unresolved_dispatches", "cash_holds"]
)
def test_unknown_inventory_is_never_an_empty_recovery_census(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, unknown_field: str
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            history = await _NATIVE_FLAT_HISTORY(case.paper)
            root = case.owner._capture_root()
            machine = case.owner.machine_snapshot()
            assert type(machine) is NativePaperMachineSnapshot
            now = RepositoryClock(case.owner).now_utc_ns()
            assert now is not None
            observation = NativePaperRecoveryObservation(
                history=history,
                machine=machine,
                expected=case.owner._current(root, RiskBook.PAPER),
                states=root.books[RiskBook.PAPER].states,
                cash_holds=tuple(root.books[RiskBook.PAPER].cash_holds),
                pending_effects=(),
                unresolved_dispatches=(),
                corrected_now_ns=now,
            )
            # Deliberately invalid negative DATA; no fake successful producer.
            broken = replace(observation)
            object.__setattr__(broken, unknown_field, None)
            with pytest.raises(
                NativePaperRecoveryUnavailableError,
                match=r"^PAPER_RECOVERY_COMPLETE_PHYSICAL_CENSUS_REQUIRED$",
            ):
                recovery_book_facts(broken)
            assert await physical_census(case) == before

    asyncio.run(scenario())


@pytest.mark.parametrize("changed_descriptor", [False, True])
def test_actual_source_refuses_unissued_recovery_before_donated_fields(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, changed_descriptor: bool
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            forged = object.__new__(NativePaperRecoveryCut)
            calls: list[None] = []

            def donated(_: object) -> object:
                calls.append(None)
                raise AssertionError("unissued recovery field executed")

            expected = (
                "PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED"
                if changed_descriptor
                else "PAPER_RECOVERY_ISSUED_CUT_REQUIRED"
            )
            with monkeypatch.context() as patch:
                if changed_descriptor:
                    patch.setattr(NativePaperRecoveryCut, "observation", property(donated))
                # None is a deliberate unissued-work negative; it never grants
                # a native operation. The original Source must refuse this cut
                # BEFORE its fields, Work getters or any publication callback.
                with pytest.raises(
                    NativePaperFinancialUnavailableError, match="^" + expected + "$"
                ):
                    await case.paper.owner.run(
                        lambda writer: case.financial.operating_state_unit(
                            forged, cast("NativePaperWork", None), writer
                        )
                    )
            assert calls == []
            assert await physical_census(case) == before
            assert not case.owner._works
            assert not case.paper._native_commits

    asyncio.run(scenario())
