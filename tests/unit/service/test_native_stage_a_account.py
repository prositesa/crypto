"""Actual native PAPER READ inventory, never virtual-account or ENTRY permission."""

import asyncio
from dataclasses import replace

import pytest

from tests.unit.marketdata.support import run_async
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.service.test_native_paper_initial_state import (
    InitialInputs,
    initial_inputs,
    physical_census,
)
from tests.unit.service.test_native_paper_read_data import (
    _active_case,
    _issued_read,
    _returned_read_gate,
    _stage,
)
from trader.admin.ctl.market_source import _required_keys
from trader.risk.inputs import NativeStageAUnavailable
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader_domain.paper_config import PaperConfigAvailability
from trader_domain.paper_financial import native_paper_projection
from trader_domain.risk_intent import RiskBook

__all__ = ["initial_inputs"]


def test_native_stage_a_uses_actual_read_and_keeps_task_root_epoch_and_deadline_guards(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _active_case(initial_inputs, monkeypatch) as active:
            case, configured = active.case, active.configured
            root = case.owner._capture_root()
            assert root.books[RiskBook.PAPER].virtual is None
            intent = on_book(entry_case(), RiskBook.PAPER)[0]
            # Actual activation is not an economic READ observation.
            assert configured.capture().availability is PaperConfigAvailability.ACTIVE
            with pytest.raises(PaperConfigurationUnavailable, match="same-task source read"):
                configured.read_account_keys(root)
            with pytest.raises(NativeStageAUnavailable, match="account is not initialized"):
                _required_keys(root, intent)  # Original virtual-only call still refuses.
            source = await case.owner.capture_source_async(active.snapshot.stamp)
            task = asyncio.current_task()
            assert task is not None
            observed = configured._observations[task]
            assert observed.source is source
            assert observed.root is root
            projection = native_paper_projection(source)
            assert all(not row.positions and not row.working_entries for row in projection.accounts)
            before = await physical_census(case)
            assert configured.read_account_keys(root) == ()
            assert _required_keys(root, intent, case.owner) == (intent.instrument_key,)

            async def foreign_task() -> None:
                with pytest.raises(PaperConfigurationUnavailable, match="same-task source read"):
                    configured.read_account_keys(root)

            await asyncio.create_task(foreign_task())
            with pytest.raises(PaperConfigurationUnavailable, match="same-task source read"):
                configured.read_account_keys(replace(root))
            for changed in (
                replace(observed, epoch=object()),
                replace(observed, deadline_ns=case.paper.owner.clock.monotonic_ns() - 1),
                replace(observed, source=None),
            ):
                with monkeypatch.context() as patch:
                    patch.setitem(configured._observations, task, changed)
                    with pytest.raises(
                        PaperConfigurationUnavailable, match="same-task source read"
                    ):
                        configured.read_account_keys(root)
                assert configured._observations[task] is observed
                assert configured.read_account_keys(root) == ()
            assert await physical_census(case) == before
            case.clock.service.invalidate()
            with pytest.raises(PaperConfigurationUnavailable, match="same-task source read"):
                configured.read_account_keys(root)

    run_async(scenario())


def test_native_account_observation_refuses_copied_source_at_actual_read_return(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            with _returned_read_gate() as (entered, release):
                task = asyncio.create_task(case.owner.capture_source_async(active.snapshot.stamp))
                try:
                    await _stage(case, entered, task)
                    work = await _issued_read(case, task)
                    proof = case.paper._configuration_read_scopes[work]
                    assert proof.source is work._physical_result
                    assert proof.source is not None
                    copied = proof.source.model_copy()
                    assert copied == proof.source
                    assert copied is not proof.source
                    with monkeypatch.context() as patch:
                        patch.setitem(
                            case.paper._configuration_read_scopes,
                            work,
                            replace(proof, source=copied),
                        )
                        release.set()
                        with pytest.raises(
                            PaperConfigurationUnavailable, match="read task/root was replaced"
                        ):
                            await task
                finally:
                    release.set()
                    if not task.done():
                        await task
            assert await physical_census(case) == before
            assert task not in active.configured._observations

    run_async(scenario())
