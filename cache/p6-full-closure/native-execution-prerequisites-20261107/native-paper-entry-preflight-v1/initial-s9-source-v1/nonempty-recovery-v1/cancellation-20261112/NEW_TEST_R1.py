"""Real-owner S9 refusal controls; no fabricated completed-order positive.

The existing native GR1 fixture owns its genuine Source/Runtime/Clock/Writer.
The observation model is calculation DATA.  These cases do not issue a recovery
cut, supply a reconciled BookFacts positive, or stand in for the still-required
completed PRIMARY/effects/new-graph recovery case.
"""

import asyncio
import os
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import CodeType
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
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import NativePaperMachineSnapshot, NativePaperWork
from trader.store.repos.paper import _NATIVE_FLAT_HISTORY, PaperRepository
from trader.sys.service.paper_financial_source import NativePaperFinancialUnavailableError
from trader.sys.service.paper_recovery import (
    NativePaperRecoveryCut,
    NativePaperRecoveryObservation,
    NativePaperRecoveryUnavailableError,
    recovery_book_facts,
)
from trader_domain.risk_intent import RiskBook

__all__ = ["initial_inputs"]


@contextmanager
def _hold_original_operating_read() -> Iterator[
    tuple[asyncio.Event, threading.Event, asyncio.Event]
]:
    """Hold the actual Writer census; never replace its producer or its result."""
    original = PaperRepository._read_native_operating_recovery
    code = original.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    loop = asyncio.get_running_loop()
    entered, release, returned = asyncio.Event(), threading.Event(), asyncio.Event()
    calls = 0

    def started(actual: CodeType, _offset: int) -> None:
        nonlocal calls
        assert actual is code
        calls += 1
        assert calls == 1, "one original census only"
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), "bounded Writer census expired"

    def finished(actual: CodeType, _offset: int, _result: object) -> None:
        assert actual is code
        assert calls == 1
        loop.call_soon_threadsafe(returned.set)

    monitor.use_tool_id(tool, "operating-paper-recovery-original-read")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, finished) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield entered, release, returned
    finally:
        release.set()
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert PaperRepository._read_native_operating_recovery is original
        assert original.__code__ is code
        assert tuple(monitor.get_tool(i) for i in range(6)) == before


def test_cancelled_operating_census_keeps_original_writer_and_locks_until_return(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            root, machine = case.owner._capture_root(), case.owner.machine_snapshot()
            binding = case.financial._origin.bound[0]
            deadline = case.runtime._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            wait = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
            with _hold_original_operating_read() as (entered, release, returned):
                operation = asyncio.create_task(
                    case.runtime.restore_operating_risk(deadline_ns=deadline)
                )
                try:
                    try:
                        await asyncio.wait_for(entered.wait(), wait)
                    except BaseException:
                        release.set()
                        await operation  # Preserve an actual early failure, with no orphan Task.
                        raise
                    assert len(binding.operating_pending) == 1
                    retained, (pending, _witness) = next(iter(binding.operating_pending.items()))
                    assert pending.caller is operation
                    assert not returned.is_set()
                    operation.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await operation
                    assert pending.revoked
                    assert not retained.done()
                    assert binding.task is not None and binding.task() is retained
                    assert all(venue._lock.locked() for venue in binding.venues)
                    assert not binding.operating_cuts
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match=r"^PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED$",
                    ):
                        await case.runtime.restore_operating_risk(deadline_ns=deadline)
                    assert case.owner._capture_root() is root
                    assert case.owner.machine_snapshot() is machine
                finally:
                    release.set()
                    await asyncio.wait_for(case.financial.quiesce_economic(), wait)
                await asyncio.wait_for(returned.wait(), wait)
                outcome = await retained
                assert outcome.value is None
                assert type(outcome.error) is NativePaperFinancialUnavailableError
                assert str(outcome.error) == "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            assert not binding.operating_pending
            assert not binding.operating_cuts
            assert binding.task is None
            assert all(not venue._lock.locked() for venue in binding.venues)
            assert case.owner._capture_root() is root
            assert case.owner.machine_snapshot() is machine
            assert not case.owner._works
            assert not case.paper._native_commits
            assert await physical_census(case) == before

    asyncio.run(scenario())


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


_COLD_OPERATING_EXECUTION_ORIGIN = r"""
import sys
from trader import risk
from trader.risk.memory_store import InvalidCommit

mode = sys.argv[1]
assert 'trader.risk.native_paper' not in sys.modules
assert 'trader.risk.paper_prepared' not in sys.modules

if mode == 'early':
    try:
        risk._declare_native_operating_execution_origin()
    except RuntimeError as error:
        assert str(error) == 'PAPER_OPERATING_EXECUTION_DEFINING_EOF_REQUIRED', str(error)
    else:
        raise AssertionError('early native origin issued')

from trader.risk import native_paper as native
assert 'trader.risk.paper_prepared' not in sys.modules
names = {
    'check_alias': '_system_execution_originals',
    'check_code': '_system_execution_originals',
    'require_alias': '_require_native_paper_system_execution',
    'require_code': '_require_native_paper_system_execution',
}
calls = []
native._OPERATING_REQUIRE_DONOR_CALLS = calls

def donor(*args, **kwargs):
    _OPERATING_REQUIRE_DONOR_CALLS.append('executed')
    raise AssertionError('donated native execution bridge executed')

if mode in names:
    name = names[mode]
    original = vars(native)[name]
    old_code = original.__code__
    try:
        if mode.endswith('_alias'):
            setattr(native, name, donor)
        else:
            # Preserve the actual function and closure shape. Assignment must
            # succeed; a Python Code/freevar mismatch is not a refusal oracle.
            labels = old_code.co_freevars
            source = ('def make():\n'
                + ''.join('    ' + label + ' = None\n' for label in labels)
                + '    def donated(*args, **kwargs):\n'
                + '        (' + ', '.join(labels) + ',)\n'
                + "        _OPERATING_REQUIRE_DONOR_CALLS.append('executed')\n"
                + "        raise AssertionError('donated native execution Code executed')\n"
                + '    return donated\n')
            namespace = {}
            exec(source, vars(native), namespace)
            donated = namespace['make']()
            assert donated.__code__.co_freevars == labels
            original.__code__ = donated.__code__
        try:
            from trader.risk import paper_prepared
        except InvalidCommit as error:
            assert str(error) == 'PAPER_SYSTEM_ORIGINAL_EXECUTION_OPERATIONS_REQUIRED', str(error)
        else:
            raise AssertionError('cold donated bridge accepted')
        assert calls == []
        assert 'trader.risk.paper_prepared' not in sys.modules
    finally:
        original.__code__ = old_code
        setattr(native, name, original)
elif mode in {'foreign', 'duplicate'}:
    try:
        if mode == 'foreign':
            risk._declare_native_operating_execution_origin()
        else:
            # A second real-module EOF-shaped call still cannot reissue origin.
            exec(compile(
                "sys.modules['trader.risk']._declare_native_operating_execution_origin()",
                native.__file__, 'exec'), vars(native))
    except RuntimeError as error:
        assert str(error) == 'PAPER_OPERATING_EXECUTION_DEFINING_EOF_REQUIRED', str(error)
    else:
        raise AssertionError('native origin reissued')
elif mode != 'early':
    raise AssertionError(mode)

del native._OPERATING_REQUIRE_DONOR_CALLS
from trader.risk import paper_prepared as restored
from trader.sys.service import paper_runtime as runtime
kind, capture, storage, check = native._require_native_paper_system_execution(
    native._NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, '_operating_runtime_operations'
)()
assert kind is restored._RuntimeMetadata
assert capture is restored._runtime_capture
assert storage is restored._runtime_storage
assert check is vars(kind)['check']
assert type(runtime._NATIVE_PAPER_PREPARATION_METADATA) is kind
assert calls == []
print('PAPER_OPERATING_EXECUTION_ORIGIN_OK', mode)
"""


@pytest.mark.parametrize(
    "mutation",
    ["check_alias", "check_code", "require_alias", "require_code", "early", "foreign", "duplicate"],
)
def test_operating_execution_origin_before_first_preparation_import(mutation: str) -> None:
    project = Path(__file__).resolve().parents[3]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(project / "src")
    result = run_bounded(
        [sys.executable, "-c", _COLD_OPERATING_EXECUTION_ORIGIN, mutation],
        cwd=project,
        env=environment,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"PAPER_OPERATING_EXECUTION_ORIGIN_OK {mutation}" in result.stdout


_COLD_OPERATING_CAPTURE = r"""
import sys
from dataclasses import replace
from trader.store.repos import paper as store
from trader.sys.service import paper_recovery as recovery
from trader.risk.native_paper import _economic_backend_originals, _native_paper_issuer
from trader.risk.memory_store import InvalidCommit
from trader.store.repos.base import RepositoryError

mode = sys.argv[1]
calls = []
original_completion = recovery._NATIVE_OPERATING_RECOVERY_COMPLETION
original_kind = recovery.NativePaperRecoveryCut
original_init = vars(original_kind)['__init__']
original_observation = vars(recovery.NativePaperRecoveryObservation)['history']
original_hash = vars(original_kind).get('__hash__')
original_prepare = recovery.prepare_operating_recovery
original_prepare_code = original_prepare.__code__
original_guard = store._NATIVE_OPERATING_RECOVERY_CANONICAL
original_ops_prepare = original_completion.prepare

def donor(*args, **kwargs):
    calls.append('executed')
    raise AssertionError('donated operating capture executed')

def checked():
    _economic_backend_originals()
    issuer = _native_paper_issuer()
    issuer.canonical(current=False)
    operation = next(fn for name, fn, code, scope, bound in issuer.economic
        if name == '_NATIVE_OPERATING_RECOVERY_CANONICAL' and not bound)
    return operation(recovery._NATIVE_OPERATING_RECOVERY_COMPLETION)

try:
    if mode == 'cut_kind':
        class Foreign:
            __init__ = donor
        recovery.NativePaperRecoveryCut = Foreign
    elif mode == 'cut_constructor':
        original_kind.__init__ = donor
    elif mode == 'observation_slot':
        recovery.NativePaperRecoveryObservation.history = property(donor)
    elif mode == 'cut_hash':
        original_kind.__hash__ = donor
    elif mode == 'prepare_code':
        original_prepare.__code__ = donor.__code__
    elif mode == 'completion_copy':
        recovery._NATIVE_OPERATING_RECOVERY_COMPLETION = replace(original_completion)
    elif mode == 'completion_pair':
        recovery._NATIVE_OPERATING_RECOVERY_COMPLETION = replace(original_completion, check=donor)
    elif mode == 'operations_field':
        object.__setattr__(original_completion, 'prepare', donor)
    elif mode == 'store_guard_alias':
        store._NATIVE_OPERATING_RECOVERY_CANONICAL = donor
    else:
        raise AssertionError(mode)
    # Source is a later consumer. Its import must not redefine the original
    # module/ctor/Code/slot or turn paired counterfeit exports into an origin.
    from trader.sys.service import paper_financial_source
    try:
        checked()
    except InvalidCommit as error:
        assert str(error) == 'native PAPER original economic operation changed', str(error)
        assert mode == 'store_guard_alias'
    except RepositoryError as error:
        assert str(error) == 'PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED', str(error)
        assert mode != 'store_guard_alias'
    else:
        raise AssertionError('donated operating capture was accepted')
    assert calls == []
finally:
    recovery.NativePaperRecoveryCut = original_kind
    original_kind.__init__ = original_init
    recovery.NativePaperRecoveryObservation.history = original_observation
    if original_hash is None:
        if '__hash__' in vars(original_kind):
            del original_kind.__hash__
    else:
        original_kind.__hash__ = original_hash
    original_prepare.__code__ = original_prepare_code
    recovery._NATIVE_OPERATING_RECOVERY_COMPLETION = original_completion
    object.__setattr__(original_completion, 'prepare', original_ops_prepare)
    store._NATIVE_OPERATING_RECOVERY_CANONICAL = original_guard

restored = checked()
assert restored is original_completion
assert restored.cut is original_kind
assert restored.prepare is original_prepare
assert calls == []
print('PAPER_OPERATING_CAPTURE_ORIGINAL_OK', mode)
"""


@pytest.mark.parametrize(
    "mutation",
    [
        "cut_kind",
        "cut_constructor",
        "observation_slot",
        "cut_hash",
        "prepare_code",
        "completion_copy",
        "completion_pair",
        "operations_field",
        "store_guard_alias",
    ],
)
def test_operating_capture_defining_origin_before_source_consumer(mutation: str) -> None:
    project = Path(__file__).resolve().parents[3]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(project / "src")
    result = run_bounded(
        [sys.executable, "-c", _COLD_OPERATING_CAPTURE, mutation],
        cwd=project,
        env=environment,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"PAPER_OPERATING_CAPTURE_ORIGINAL_OK {mutation}" in result.stdout


def test_actual_operating_bridge_reads_genesis_without_inventing_completed_primary(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            root = case.owner._capture_root()
            machine = case.owner.machine_snapshot()
            deadline = case.runtime._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            with pytest.raises(
                NativePaperRecoveryUnavailableError,
                match=r"^PAPER_RECOVERY_COMPLETED_PRIMARY_REQUIRED$",
            ):
                await case.runtime.restore_operating_risk(deadline_ns=deadline)
            assert case.owner._capture_root() is root
            assert case.owner.machine_snapshot() is machine
            assert await physical_census(case) == before
            assert not case.owner._works
            assert not case.paper._native_commits
            binding = case.financial._origin.bound[0]
            assert not binding.operating_pending
            assert not binding.operating_cuts
            assert binding.task is None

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


_COLD_OPERATING_RUNTIME = r"""
import sys
from trader.risk import native_paper as native
from trader.risk.memory_store import InvalidCommit

mode = sys.argv[1]
calls = []

def require(name):
    return native._require_native_paper_system_execution(
        native._NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, name
    )

if mode == 'early':
    assert 'trader.risk.paper_prepared' not in sys.modules
    try:
        require('_declare_operating_preparation')()
    except InvalidCommit as error:
        assert str(error) == 'PAPER_OPERATING_PREPARATION_DEFINING_EOF_REQUIRED'
    else:
        raise AssertionError('early completion issued')

from trader.risk import paper_prepared as prepared
from trader.sys.service import paper_runtime as runtime
originals = require('_operating_runtime_operations')()
metadata = runtime._NATIVE_PAPER_PREPARATION_METADATA
completion = prepared._NATIVE_OPERATING_PREPARATION_COMPLETION
capture = prepared._runtime_capture
storage = prepared._runtime_storage
storage_code = storage.__code__
runtime_slot = vars(prepared._RuntimeMetadata)['runtime']
runtime_surface = metadata.runtime
original_cls = runtime_surface.cls
prepared._OPERATING_TEST_CALLS = calls

def donor(*args, **kwargs):
    _OPERATING_TEST_CALLS.append('executed')
    raise AssertionError('donated runtime metadata executed')

class Foreign:
    @property
    def __mro__(self):
        calls.append('getter')
        raise AssertionError('donated MRO getter executed')

    @property
    def check(self):
        calls.append('getter')
        raise AssertionError('donated surface getter executed')

try:
    if mode == 'foreign':
        operation = lambda: require('_declare_operating_runtime')()
        expected = 'PAPER_OPERATING_RUNTIME_DEFINING_EOF_REQUIRED'
    elif mode == 'duplicate':
        # Even real module globals/filename cannot issue the completed origin twice.
        operation = lambda: exec(compile(
            '_require_native_paper_system_execution('
            '_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_declare_operating_runtime")()',
            runtime.__file__, 'exec'), vars(runtime))
        expected = 'PAPER_OPERATING_RUNTIME_DEFINING_EOF_REQUIRED'
    elif mode == 'joint_alias':
        prepared._runtime_capture = donor
        prepared._NATIVE_OPERATING_PREPARATION_COMPLETION = object()
        operation = lambda: require('_operating_runtime_operations')()
        expected = 'PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED'
    elif mode == 'function_code':
        storage.__code__ = donor.__code__
        operation = lambda: require('_operating_runtime_operations')()
        expected = 'PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED'
    elif mode == 'metadata_slot':
        prepared._RuntimeMetadata.runtime = property(donor)
        operation = lambda: require('_operating_runtime_operations')()
        expected = 'PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED'
    elif mode == 'metadata_member':
        object.__setattr__(metadata, 'runtime', Foreign())
        operation = lambda: require('_operating_runtime_operations')()
        expected = 'PAPER_OPERATING_RUNTIME_METADATA_CHANGED'
    elif mode == 'surface_member':
        object.__setattr__(runtime_surface, 'cls', Foreign())
        operation = lambda: require('_operating_runtime_operations')()
        expected = 'PAPER_OPERATING_RUNTIME_METADATA_CHANGED'
    elif mode == 'early':
        operation = lambda: require('_operating_runtime_operations')()
        expected = None
    else:
        raise AssertionError(mode)
    if expected is None:
        assert operation() == originals
    else:
        try:
            operation()
        except InvalidCommit as error:
            assert str(error) == expected, str(error)
        else:
            raise AssertionError('changed runtime completion accepted')
    assert calls == []
finally:
    prepared._runtime_capture = capture
    prepared._NATIVE_OPERATING_PREPARATION_COMPLETION = completion
    storage.__code__ = storage_code
    prepared._RuntimeMetadata.runtime = runtime_slot
    object.__setattr__(metadata, 'runtime', runtime_surface)
    object.__setattr__(runtime_surface, 'cls', original_cls)
    del prepared._OPERATING_TEST_CALLS

assert require('_operating_runtime_operations')() == originals
assert calls == []
print('PAPER_OPERATING_RUNTIME_ORIGINAL_OK', mode)
"""


@pytest.mark.parametrize(
    "mutation",
    [
        "early",
        "foreign",
        "duplicate",
        "joint_alias",
        "function_code",
        "metadata_slot",
        "metadata_member",
        "surface_member",
    ],
)
def test_operating_runtime_defining_completion_before_callbacks(mutation: str) -> None:
    project = Path(__file__).resolve().parents[3]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(project / "src")
    result = run_bounded(
        [sys.executable, "-c", _COLD_OPERATING_RUNTIME, mutation],
        cwd=project,
        env=environment,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"PAPER_OPERATING_RUNTIME_ORIGINAL_OK {mutation}" in result.stdout


@pytest.mark.parametrize("mutation", ["copied_runtime", "instance_shadow"])
def test_actual_operating_runtime_requires_original_constructor_before_callback(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            calls: list[None] = []

            def donor() -> None:
                calls.append(None)
                raise AssertionError("unissued runtime callback executed")

            target = case.runtime
            if mutation == "copied_runtime":
                target = object.__new__(type(case.runtime))
                vars(target).update(vars(case.runtime))
                expected = "PAPER_RUNTIME_ORIGINAL_STORE_RESULT_REQUIRED"
            else:
                assert "_current" not in vars(target)
                vars(target)["_current"] = donor
                expected = "PAPER_PREPARATION_RUNTIME_METHOD_SHADOW_REFUSED"
            deadline = case.runtime._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            try:
                with pytest.raises((RuntimeError, InvalidCommit), match="^" + expected + "$"):
                    await type(case.runtime).restore_operating_risk(target, deadline_ns=deadline)
            finally:
                if mutation == "instance_shadow":
                    vars(target).pop("_current")
                else:
                    vars(target).clear()
            assert calls == []
            assert await physical_census(case) == before
            assert not case.owner._works
            assert not case.paper._native_commits

    asyncio.run(scenario())
