"""Defining native installed-machine producers cannot become donated callbacks."""

import asyncio
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.risk import test_native_paper_prepared_entry as prepared_cases
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import NativePaperRiskRepository

if TYPE_CHECKING:
    from types import FunctionType

native_financial_case = prepared_cases.financial_case
_machine_producer_donor_calls: list[str] = []


def _producer_donor(_owner: object, *_args: object, **_kwargs: object) -> None:
    _machine_producer_donor_calls.append("donor")


@pytest.mark.parametrize("name", ["__init__", "_account_physical"])
def test_actual_installed_machine_refuses_changed_producer_code_before_effect(
    native_financial_case: prepared_cases._FinancialCase,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            _runtime,
            repository,
            _risk,
            _intent,
        ):
            before = repository.machine_snapshot()
            root, digest = repository._capture_root(), repository._digest
            target = cast("FunctionType", vars(NativePaperRiskRepository)[name])
            calls: list[str] = []
            assert target.__code__.co_freevars == _producer_donor.__code__.co_freevars
            with monkeypatch.context() as patch:
                patch.setitem(target.__globals__, "_machine_producer_donor_calls", calls)
                patch.setattr(target, "__code__", _producer_donor.__code__)
                with pytest.raises(InvalidCommit, match="REPOSITORY_OPERATION_CHANGED"):
                    repository.machine_snapshot()
                assert calls == []
            assert repository.machine_snapshot() is before
            assert repository._capture_root() is root
            assert repository._digest == digest
            assert not repository._works
            assert calls == []

    asyncio.run(scenario())
