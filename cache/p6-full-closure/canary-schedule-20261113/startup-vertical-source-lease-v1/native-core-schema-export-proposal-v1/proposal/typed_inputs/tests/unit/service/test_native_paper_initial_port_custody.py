"""Actual Store/Runtime port custody refusal; no genuine G1 or restored S9 claim."""

import asyncio

import pytest

from tests.unit.risk import test_native_paper_prepared_entry as prepared_cases
from trader.store.repos.base import RepositoryError
from trader.store.repos.paper import _NativeFlatSourcePorts

native_financial_case = prepared_cases.financial_case


def test_started_runtime_refuses_unissued_flat_ports_before_any_callback(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            _,
            _intent,
        ):
            paper = runtime._paper
            assert paper is not None
            original = paper._native_flat_ports
            assert original is None  # Declared legacy financial input, not native G1.
            before = repository._capture_root()
            calls: list[str] = []

            def donated_check(_source: object) -> None:
                calls.append("check")
                raise AssertionError("unissued flat-port callback executed")

            def donated_policy(_source: object, _policy: object) -> None:
                calls.append("policy")
                raise AssertionError("unissued flat policy callback executed")

            async def donated_restore(_source: object, _runtime: object) -> tuple[object, ...]:
                calls.append("restore")
                raise AssertionError("unissued initial S9 callback executed")

            counterfeit = tuple.__new__(
                _NativeFlatSourcePorts,
                (
                    type(native_financial_case.source),
                    donated_check,
                    donated_policy,
                    (("restore_initial_state", donated_restore),),
                ),
            )
            paper._native_flat_ports = counterfeit
            try:
                with pytest.raises(
                    RepositoryError, match=r"^PAPER_NATIVE_FLAT_CANONICAL_SOURCE_REQUIRED$"
                ):
                    await runtime.restore_initial_risk()
                assert calls == []
                assert repository._capture_root() is before
            finally:
                paper._native_flat_ports = original

            # Restoring the original concrete owner retains its original refusal.
            # No native financial source or RESTORED state is manufactured here.
            assert runtime.require_started_repository() is repository
            with pytest.raises(
                RuntimeError, match=r"^PAPER_RUNTIME_ORIGINAL_INITIAL_SOURCE_REQUIRED$"
            ):
                await runtime.restore_initial_risk()
            assert repository._capture_root() is before
            assert calls == []

    asyncio.run(scenario())
