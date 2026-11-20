"""Actual native PAPER READ inventory, never virtual-account or ENTRY permission."""

import asyncio
from dataclasses import replace
from types import MappingProxyType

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
from trader.risk.commit_admission import same_financial_root
from trader.risk.inputs import NativeStageAUnavailable
from trader.risk.memory_store import _Root
from trader.risk.native_paper import NativePaperRiskRepository
from trader.risk.paper_config import NativePaperConfigurationOwner, PaperConfigurationUnavailable
from trader_domain import paper_financial as projection_module
from trader_domain.paper_config import PaperConfigAvailability
from trader_domain.paper_financial import native_paper_projection
from trader_domain.risk_inputs import NativePaperSourceV2
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey

__all__ = ["initial_inputs"]
_stage_a_donor_calls: list[str] = []


def _account_keys_donor(_owner: object, _root: object) -> tuple[InstrumentKey, ...]:
    _stage_a_donor_calls.append("donor")
    return ()


def _coordinate_join_controls(
    owner: NativePaperRiskRepository,
    configured: NativePaperConfigurationOwner,
    root: _Root,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The READ carries the durable financial coordinate it was taken at. An ECONOMIC FULL (a
    PAPER fill) keeps the Root's financial content and moves only the machine publication: the
    pre-fill READ no longer serves the inventory (mutant: drop the coordinate join from
    read_account_keys -> RED)."""
    task = asyncio.current_task()
    assert task is not None
    assert configured._observations[task].coordinate == owner._financial_coordinate()
    machine = owner._machine_snapshot
    assert machine is not None
    moved = "e" * 64 if machine.publication_id == "f" * 64 else "f" * 64
    with monkeypatch.context() as patch:
        patch.setattr(owner, "_machine_snapshot", replace(machine, publication_id=moved))
        assert same_financial_root(owner._capture_root(), root)
        with pytest.raises(PaperConfigurationUnavailable, match="same-task source read"):
            configured.read_account_keys(root)
    assert configured.read_account_keys(root) == ()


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
            # Financial content, never Root identity: an equal-content copy is the same root,
            # a changed financial field is not (mutant: pointer comparison, or a dropped field).
            assert configured.read_account_keys(replace(root)) == ()
            with pytest.raises(PaperConfigurationUnavailable, match="same-task source read"):
                configured.read_account_keys(
                    replace(root, books=MappingProxyType(dict(root.books)))
                )
            for changed in (
                replace(observed, epoch=object()),
                replace(observed, deadline_ns=case.paper.owner.clock.monotonic_ns() - 1),
                replace(observed, source=None),
                replace(observed, coordinate=None),
            ):
                with monkeypatch.context() as patch:
                    patch.setitem(configured._observations, task, changed)
                    with pytest.raises(
                        PaperConfigurationUnavailable, match="same-task source read"
                    ):
                        configured.read_account_keys(root)
                assert configured._observations[task] is observed
                assert configured.read_account_keys(root) == ()
            _coordinate_join_controls(case.owner, configured, root, monkeypatch)
            assert await physical_census(case) == before
            # A clock publication keeps the same financial content: the Task's actual READ
            # still serves its inventory (the commit judges the clock by content).
            case.clock.service.invalidate()
            assert case.owner._capture_root() is not root
            assert configured.read_account_keys(root) == ()
            with monkeypatch.context() as patch:
                patch.setattr(
                    case.owner, "_root", replace(root, records=(*root.records, b"unissued"))
                )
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


def test_actual_native_account_reader_refuses_replaced_operations_before_binding(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            intent = on_book(entry_case(), RiskBook.PAPER)[0]
            calls: list[str] = []
            read = NativePaperConfigurationOwner.read_account_keys
            original_projection = projection_module.native_paper_projection

            def donated_property(_owner: object) -> object:
                calls.append("property")
                return _account_keys_donor

            def donated_projection(source: NativePaperSourceV2) -> object:
                calls.append("projection")
                return original_projection(source)

            for node in ("property", "instance", "code", "projection"):
                await case.owner.capture_source_async(active.snapshot.stamp)
                root = case.owner._capture_root()
                assert _required_keys(root, intent, case.owner) == (intent.instrument_key,)
                before = await physical_census(case)
                with monkeypatch.context() as patch:
                    if node == "property":
                        patch.setattr(
                            NativePaperConfigurationOwner,
                            "read_account_keys",
                            property(donated_property),
                        )
                    elif node == "instance":
                        patch.setitem(
                            vars(active.configured), "read_account_keys", _account_keys_donor
                        )
                    elif node == "code":
                        patch.setitem(read.__globals__, "_stage_a_donor_calls", calls)
                        patch.setattr(read, "__code__", _account_keys_donor.__code__)
                    else:
                        patch.setattr(
                            projection_module, "native_paper_projection", donated_projection
                        )
                    with pytest.raises(PaperConfigurationUnavailable, match=r"reader .*changed"):
                        _required_keys(root, intent, case.owner)
                    assert calls == []
                assert _required_keys(root, intent, case.owner) == (intent.instrument_key,)
                assert await physical_census(case) == before
                assert calls == []
            assert NativePaperConfigurationOwner.read_account_keys is read
            assert projection_module.native_paper_projection is original_projection

    run_async(scenario())
