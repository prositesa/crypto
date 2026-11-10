"""Original Store-to-Root copy baseline, not latency or ENTRY acceptance.

The full captured catalogue enters the original HTTP parser and registered
producer. Monitoring only counts original synchronous Code; it supplies no
publication, completion, Clock, Source owner or permission.
"""

from __future__ import annotations

import json
import sys
from _thread import get_ident
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import FunctionType
from typing import TYPE_CHECKING, Any, cast

import pytest

import trader_domain as quality_parent
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_market.rest_support import raw_body
from tests.unit.binance_read.scripted import response
from tests.unit.ctl.market_source_support import BTC, NativeWorld, native_world
from tests.unit.scaffold.test_hypothesis import run_bounded
from trader.admin.ctl import market_source as bridge
from trader.risk import market_source as owned_source
from trader_domain import market_source as quality_source
from trader_domain import quality_publication as quality
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_source import MarketSourcePublishStatus, _SourceFamily

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import CodeType

    from trader_domain.market_quality import SymbolVerdict


ORIGINAL_WINDOW_COPIES = 1
MAX_WINDOW_COPIES = 64
MONITOR_NAME = "quality-copy-original-baseline"
_QUALITY_TEST_DONOR_CALLS: list[object] = []


@dataclass
class _Copies:
    starts: int = 0
    calls: int = 0
    returns: list[object] = field(default_factory=list)
    active: bool = False
    terminal: bool = False
    unwound: bool = False
    unexpected: bool = False
    tool: int = -1


@contextmanager
def _watch_copies(  # noqa: C901, PLR0915 -- One callback/tool ownership lifetime.
    on_start: Callable[[], None] | None = None,
) -> Iterator[_Copies]:
    """Count only the actual synchronous quality-update -> publish interval."""
    monitor = sys.monitoring
    updates = bridge.BinanceMarketSource._quality_updates.__code__
    publish = owned_source.OwnedMarketController._publish.__code__
    copy = quality.copy_quality_pass.__code__
    codes = (updates, publish, copy)
    owner = get_ident()
    observed = _Copies()
    tool = next((value for value in range(5, -1, -1) if monitor.get_tool(value) is None), None)
    if tool is None:
        raise RuntimeError("quality copy observer has no unused monitoring tool")
    observed.tool = tool
    monitor.use_tool_id(tool, MONITOR_NAME)

    def started(code: CodeType, _offset: int) -> None:
        if code not in codes or get_ident() != owner:
            return
        if code is updates:
            observed.starts += 1
            observed.unexpected |= observed.active or observed.starts != 1
            observed.active = True
            if on_start is not None:
                on_start()
        elif observed.active and code is publish:
            observed.terminal = True
        elif observed.active and code is copy:
            if observed.calls == MAX_WINDOW_COPIES:
                observed.unexpected = True
            else:
                observed.calls += 1

    def returned(code: CodeType, _offset: int, value: object) -> None:
        if code not in codes or get_ident() != owner:
            return
        if code is publish and observed.active:
            observed.returns.append(value)
            observed.active = False
            observed.terminal = False

    def unwound(code: CodeType, _offset: int, _error: BaseException) -> None:
        # PY_UNWIND is global-only: reject unrelated Code before thread/state reads.
        if code not in codes:
            return
        if get_ident() == owner and observed.active:
            observed.unwound = True
            observed.active = False
            observed.terminal = False

    callbacks = (
        (monitor.events.PY_START, started),
        (monitor.events.PY_RETURN, returned),
        (monitor.events.PY_UNWIND, unwound),
    )
    previous = []
    try:
        for event, callback in callbacks:
            previous.append((event, monitor.register_callback(tool, event, callback)))
        monitor.set_events(tool, monitor.events.PY_UNWIND)
        for code in codes:
            monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield observed
    finally:
        monitor.set_events(tool, 0)
        for code in codes:
            monitor.set_local_events(tool, code, 0)
        for event, callback in reversed(previous):
            monitor.register_callback(tool, event, callback)
        monitor.free_tool_id(tool)


def _captured_world() -> NativeWorld:
    """Use ALL original captured records, not the helper's small listing subset."""
    world = native_world()
    for label, prefix in (("fapi", "/fapi"), ("dapi", "/dapi")):
        world.http.on(
            f"{prefix}/v1/exchangeInfo", response(raw_body(f"exchange_info_{label}.json"))
        )
    world.load()
    frame = world.capture()
    assert {row.listing.venue for row in frame.listings} == {
        ContractVenue.USD_M,
        ContractVenue.COIN_M,
    }
    # These are the complete captured producer inputs; no listing/universe shrink.
    for row in frame.listings:
        label = "fapi" if row.listing.venue is ContractVenue.USD_M else "dapi"
        document = json.loads(raw_body(f"exchange_info_{label}.json"))
        expected = {item["symbol"] for item in document["symbols"]}
        retained = {item.symbol for item in row.listing.records}
        assert retained.isdisjoint(row.listing.skipped_symbols)
        assert retained | set(row.listing.skipped_symbols) == expected
        assert len(row.listing.records) + len(row.listing.skipped_symbols) == len(
            document["symbols"]
        )
    return world


def _final(publication: quality.QualityPassPublication) -> SymbolVerdict:
    return next(row.final for row in publication.rows if row.snapshot.record.symbol == BTC)


def test_original_captured_quality_pass_has_two_full_copies_before_root_install() -> None:
    world = _captured_world()
    finance = world.finance()
    with _watch_copies() as observed:
        world.hub._publisher.run_pass()
    assert observed.starts == 1
    assert observed.calls == ORIGINAL_WINDOW_COPIES
    assert observed.returns == [MarketSourcePublishStatus.PUBLISHED]
    assert not observed.active
    assert not observed.unwound
    assert not observed.unexpected
    assert sys.monitoring.get_tool(observed.tool) is None
    frame = world.capture()
    assert frame.quality is not None
    assert len(frame.quality.rows) == len(world.hub._store.snapshots())
    assert world.finance() == finance


def test_genuine_financial_winner_during_terminal_quality_copy_is_not_rebased(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _captured_world()
    repository = world.bundle.repository
    original = ContractRecord.model_validate
    winner: list[tuple[object, ...]] = []
    with _watch_copies() as observed:

        def validate(_cls: type[ContractRecord], /, value: Any, **kwargs: Any) -> ContractRecord:
            if observed.terminal and not winner:
                winner.append(())
                assert repository._publication.acquire(blocking=False)
                repository._publication.release()
                world.financial_commit()
                winner[0] = world.finance()
            return original(value, **kwargs)

        monkeypatch.setattr(ContractRecord, "model_validate", classmethod(validate))
        world.hub._publisher.run_pass()
    assert winner
    assert observed.returns == [MarketSourcePublishStatus.STALE]
    assert not observed.unexpected
    assert sys.monitoring.get_tool(observed.tool) is None
    assert world.finance() == winner[0]
    frame = world.capture()
    assert frame.quality is None


def test_producer_and_two_public_captures_keep_independent_quality_graphs() -> None:
    world = _captured_world()
    world.hub._publisher.run_pass()
    first, second, pristine = world.capture(), world.capture(), world.capture()
    assert first.quality is not None
    assert second.quality is not None
    producer = world.hub._store._quality.publication
    assert producer is not None
    root = world.bundle.repository._capture_root()
    assert root.market is not None
    private = root.market.observations
    assert private.quality is not None
    assert dict(private.legacy_verdicts)[BTC] is not _final(private.quality)
    assert private.legacy_global is not private.quality.global_verdict
    gate = _final(second.quality).gate_open
    object.__setattr__(_final(producer), "gate_open", not gate)
    object.__setattr__(_final(first.quality), "gate_open", not gate)
    object.__setattr__(first.legacy_global, "clock_state", None)
    assert second == pristine == world.capture()
    assert _final(second.quality).gate_open is gate


@pytest.mark.parametrize("damage", ["publication", "row"])
def test_foreign_quality_candidate_refuses_before_any_donated_getter(damage: str) -> None:
    world = _captured_world()
    finance = world.finance()
    called: list[str] = []
    injected = []

    class Donor:
        def __getattribute__(self, name: str) -> object:
            if not name.startswith("__"):
                called.append(name)
                raise AssertionError("foreign quality getter executed")
            return object.__getattribute__(self, name)

    def corrupt() -> None:
        candidate = world.hub._store._quality_candidate
        assert type(candidate) is quality.QualityPassPublication
        injected.append(candidate)
        if damage == "publication":
            world.hub._store._quality_candidate = cast("quality.QualityPassPublication", Donor())
        else:
            object.__setattr__(candidate, "rows", (Donor(),))

    expected = "QualityPassPublication" if damage == "publication" else "QualityPassRow"
    with pytest.raises(TypeError, match=f"an exact {expected} is required"), _watch_copies(corrupt):
        world.hub._publisher.run_pass()
    assert len(injected) == 1
    assert called == []
    assert world.finance() == finance
    assert world.capture().quality is None
    store = world.hub._store
    assert store._quality_candidate is None
    assert store._quality_source_invocation is not None
    assert store._quality_source_invocation.aborted
    assert store._quality_source_invocation.ended
    assert store._source_operations._active == 0
    assert all(slot.pending is None for slot in store._source_operations._slots.values())
    assert store._source_operations._slots[(_SourceFamily.QUALITY, ("PASS",))].closed


@pytest.mark.parametrize(
    "damage", ["slot", "constructor", "constructor-code", "lookup", "annotation"]
)
def test_new_quality_record_metadata_refuses_before_donor_and_restores(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    finance = world.finance()
    calls: list[str] = []
    kind = quality_source._QualityPassUpdate
    annotations = kind.__annotations__
    original = annotations["publication"]

    def donor(*_args: object, **_kwargs: object) -> object:
        calls.append(damage)
        raise AssertionError("new quality metadata donor executed")

    with monkeypatch.context() as patch:
        if damage == "slot":
            patch.setattr(kind, "publication", property(donor))
        elif damage == "constructor":
            patch.setattr(kind, "__init__", donor)
        elif damage == "constructor-code":
            constructor = vars(kind)["__init__"]
            original_code = constructor.__code__
            assert len(original_code.co_freevars) == 1

            def close_code(cell: object) -> object:
                def changed(self: object, publication: object) -> None:
                    _held = (cell, self)
                    _QUALITY_TEST_DONOR_CALLS.append(publication)
                    raise AssertionError("new constructor code donor executed")

                return changed

            changed = cast("Any", close_code(None))
            patch.setattr(quality_source, "_QUALITY_TEST_DONOR_CALLS", calls, raising=False)
            patch.setattr(constructor, "__code__", changed.__code__)
        elif damage == "lookup":
            patch.setattr(kind, "__getattribute__", donor)
        else:
            annotations = kind.__annotations__
            original = annotations["publication"]
            annotations["publication"] = object()
        try:
            with pytest.raises((TypeError, RuntimeError), match=r"original|defining"):
                world.hub._publisher.run_pass()
        finally:
            if damage == "annotation":
                annotations["publication"] = original
    assert calls == []
    assert world.finance() == finance
    assert world.capture().quality is None
    world.hub._publisher.run_pass()
    assert world.capture().quality is not None
    assert world.finance() == finance


def test_new_quality_record_foreign_payload_is_not_a_copy_or_publication_grant() -> None:
    world = _captured_world()
    world.hub._publisher.run_pass()
    publication = world.hub._store._quality.publication
    assert publication is not None
    root = world.bundle.repository._capture_root()
    finance = world.finance()
    operations = quality_parent._require_quality_copy_origin()
    assert type(operations) is quality_source._QualityPassOperations
    prepared = operations.prepare(publication)
    assert prepared.publication is publication
    calls: list[str] = []

    class Donor:
        def __getattribute__(self, name: str) -> object:
            calls.append(name)
            raise AssertionError("foreign quality payload getter executed")

    object.__setattr__(prepared, "publication", Donor())
    with pytest.raises(TypeError, match="exact QualityPassPublication"):
        operations.copy(prepared)
    with pytest.raises(TypeError, match="issued quality copy completion"):
        quality_source._require_quality_pass_update(object())
    with pytest.raises(TypeError, match="exact _QualityPassUpdate"):
        operations.copy(Donor())
    assert calls == []
    assert world.bundle.repository._capture_root() is root
    assert world.finance() == finance
    object.__setattr__(prepared, "publication", publication)
    copied = operations.copy(prepared)
    assert copied.publication == publication
    assert copied.publication is not publication
    assert world.bundle.repository._capture_root() is root


@pytest.mark.parametrize("damage", ["duplicate-row", "strict-bool"])
def test_original_terminal_quality_codec_still_refuses_damaged_store_data(damage: str) -> None:
    world = _captured_world()
    finance = world.finance()

    def corrupt() -> None:
        candidate = world.hub._store._quality_candidate
        assert type(candidate) is quality.QualityPassPublication
        if damage == "duplicate-row":
            object.__setattr__(candidate, "rows", (*candidate.rows, candidate.rows[0]))
        else:
            object.__setattr__(candidate.rows[0].final, "gate_open", "true")

    with pytest.raises((TypeError, ValueError)), _watch_copies(corrupt):
        world.hub._publisher.run_pass()
    assert world.finance() == finance
    assert world.capture().quality is None
    assert world.hub._store._quality_candidate is None
    assert world.hub._store._source_operations._active == 0
    assert all(slot.pending is None for slot in world.hub._store._source_operations._slots.values())


def test_actual_store_invocation_winner_does_not_publish_the_displaced_candidate() -> None:
    world = _captured_world()
    world.hub._publisher.run_pass()
    store = world.hub._store
    previous_invocation = store._quality_source_invocation
    previous_market = world.bundle.repository._capture_root().market
    assert previous_market is not None
    previous = previous_market.observations.quality
    assert previous_invocation is not None
    assert previous is not None
    finance = world.finance()
    displaced: list[quality_source._ProducerInvocation] = []

    def displace() -> None:
        current = store._quality_source_invocation
        assert type(current) is quality_source._ProducerInvocation
        assert current is not previous_invocation
        # The genuine new pass closes old provenance BEFORE this hostile
        # ended-invocation displacement. It is not a genuine financial winner.
        closed = world.bundle.repository._capture_root().market
        assert closed is not None
        assert closed.observations.quality is None
        assert owned_source._market_blocked(closed, _SourceFamily.QUALITY, ("PASS",))
        displaced.append(current)
        store._quality_source_invocation = previous_invocation

    with _watch_copies(displace) as observed:
        world.hub._publisher.run_pass()
    displaced_market = world.bundle.repository._capture_root().market
    assert displaced_market is not None
    assert displaced_market.observations.quality is None
    assert owned_source._market_blocked(displaced_market, _SourceFamily.QUALITY, ("PASS",))
    fence = displaced_market.fences
    assert type(fence) is owned_source._MarketFence
    assert (fence.closed, fence.kind is quality_source.MarketControlKind.QUALITY_CLOSED) == (
        True,
        True,
    )
    assert (
        observed.starts,
        observed.calls,
        observed.returns,
        observed.terminal,
        observed.unexpected,
    ) == (1, 0, [], False, False)
    assert len(displaced) == 1
    assert (previous_invocation.ended, displaced[0].aborted, displaced[0].ended) == (
        True,
        True,
        True,
    )
    assert world.finance() == finance
    assert store._quality_candidate is None
    assert store._source_operations._active == 0
    assert all(slot.pending is None for slot in store._source_operations._slots.values())
    assert store._source_operations._slots[(_SourceFamily.QUALITY, ("PASS",))].closed
    with _watch_copies() as recovered:
        world.hub._publisher.run_pass()
    restored_market = world.bundle.repository._capture_root().market
    assert restored_market is not None
    assert restored_market.observations.quality is not None
    assert restored_market.observations.quality is not previous
    assert not owned_source._market_blocked(restored_market, _SourceFamily.QUALITY, ("PASS",))
    assert (recovered.calls, recovered.returns, recovered.unexpected) == (
        ORIGINAL_WINDOW_COPIES,
        [MarketSourcePublishStatus.PUBLISHED],
        False,
    )
    assert type(store._quality_source_invocation) is quality_source._ProducerInvocation
    assert (
        store._quality_source_invocation is not previous_invocation,
        store._quality_source_invocation.ended,
        store._quality_source_invocation.aborted,
    ) == (True, True, False)
    assert not store._source_operations._slots[(_SourceFamily.QUALITY, ("PASS",))].closed
    assert world.finance() == finance


_COLD_QUALITY_ORIGIN = r"""
import importlib
import sys
import trader_domain as parent
from trader_domain import market_source as source
edge, damage = sys.argv[1:]
original = source._require_quality_pass_update
completion = source._QUALITY_PASS_UPDATE_COMPLETION
source._quality_donor_calls = []
def donor(candidate):
    source._quality_donor_calls.append(candidate)
    raise AssertionError("cold quality donor executed")
def donor_factory(a, b, c, d):
    def donated(candidate):
        (a, b, c, d)
        _quality_donor_calls.append(candidate)
        raise AssertionError("cold quality code donor executed")
    return donated
original_code = original.__code__
if damage == "joint":
    source._require_quality_pass_update = donor
    source._QUALITY_PASS_UPDATE_COMPLETION = object()
else:
    replacement = donor_factory(None, None, None, None).__code__
    assert len(original_code.co_freevars) == len(replacement.co_freevars)
    original.__code__ = replacement
try:
    module = importlib.import_module(edge)
    try:
        module._quality_operations()
    except (TypeError, RuntimeError) as error:
        assert "QUALITY_COPY_DEFINING_ORIGIN_REQUIRED" in str(error)
    else:
        raise AssertionError("cold defining-origin donation accepted")
    assert source._quality_donor_calls == []
finally:
    source._require_quality_pass_update = original
    source._QUALITY_PASS_UPDATE_COMPLETION = completion
    original.__code__ = original_code
operations = module._quality_operations()
assert type(operations) is source._QualityPassOperations
assert operations is parent._require_quality_copy_origin()
assert source._quality_donor_calls == []
print("QUALITY_ORIGIN_DONOR0_RESTORED")
"""


@pytest.mark.parametrize("edge", ["trader.admin.ctl.market_source", "trader.risk.market_source"])
@pytest.mark.parametrize("damage", ["joint", "code"])
def test_cold_quality_child_origin_refuses_before_consumer_callback(edge: str, damage: str) -> None:
    root = Path(__file__).resolve().parents[3]
    bootstrap = "import sys; sys.path[:0] = " + repr([str(root / "src"), str(root)]) + "; "
    result = run_bounded(
        [sys.executable, "-I", "-B", "-c", bootstrap + _COLD_QUALITY_ORIGIN, edge, damage],
        cwd=root,
        env=None,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == "QUALITY_ORIGIN_DONOR0_RESTORED\n"
    assert result.stderr == ""


def test_original_actual_quality_completion_cannot_be_replayed_or_restaged() -> None:
    world = _captured_world()
    completed: list[quality_source._ProducerCompletion] = []
    code = quality_source._SourceOperations._claim.__code__
    thread = get_ident()
    tool = next(item for item in range(6) if sys.monitoring.get_tool(item) is None)

    def returned(actual: CodeType, _offset: int, value: object) -> None:
        if (
            get_ident() == thread
            and actual is code
            and type(value) is quality_source._ProducerCompletion
        ):
            completed.append(value)

    sys.monitoring.use_tool_id(tool, "quality-original-completion")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_RETURN)
        world.hub._publisher.run_pass()
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)
    assert len(completed) == 1
    completion = completed[0]
    assert completion.claimed
    assert completion.invocation.ended
    assert not completion.invocation.operations._valid(completion)
    assert world.capture().quality is not None
    before = world.bundle.repository._capture_root()
    finance = world.finance()
    expected = completion.invocation.expected_root
    assert expected is not None
    result = world.source._controller._publish(
        world.source,
        expected,
        quality_source._MarketDelta(completion, completion.updates),
    )
    assert result is MarketSourcePublishStatus.STALE
    assert (
        completion.invocation.operations._stage(completion.invocation, completion.updates) is None
    )
    assert world.bundle.repository._capture_root() is before
    assert world.finance() == finance
    assert sys.monitoring.get_tool(tool) is None


_COLD_QUALITY_DECLARATION = r"""
import sys
from types import ModuleType
import trader_domain as parent
calls = []
def donor(candidate):
    calls.append(candidate)
    raise AssertionError("foreign declaration callback executed")
try:
    parent._declare_quality_copy_origin()
except RuntimeError as error:
    assert str(error) == "QUALITY_COPY_DEFINING_ORIGIN_REQUIRED"
else:
    raise AssertionError("early declaration accepted")
foreign = ModuleType("trader_domain.market_source")
foreign._QualityPassOperations = type("ForeignOperations", (), {})
foreign._QUALITY_PASS_UPDATE_COMPLETION = object()
foreign._require_quality_pass_update = donor
sys.modules[foreign.__name__] = foreign
try:
    try:
        parent._declare_quality_copy_origin()
    except RuntimeError as error:
        assert str(error) == "QUALITY_COPY_DEFINING_ORIGIN_REQUIRED"
    else:
        raise AssertionError("foreign declaration accepted")
    assert calls == []
finally:
    del sys.modules[foreign.__name__]
from trader_domain import market_source as source
operations = parent._require_quality_copy_origin()
assert type(operations) is source._QualityPassOperations
try:
    parent._declare_quality_copy_origin()
except RuntimeError as error:
    assert str(error) == "QUALITY_COPY_DEFINING_ORIGIN_REQUIRED"
else:
    raise AssertionError("duplicate declaration accepted")
assert calls == []
print("QUALITY_DECLARATION_DONOR0_RESTORED")
"""


def test_cold_quality_declaration_rejects_early_foreign_and_duplicate_child() -> None:
    root = Path(__file__).resolve().parents[3]
    bootstrap = "import sys; sys.path[:0] = " + repr([str(root / "src"), str(root)]) + "; "
    result = run_bounded(
        [sys.executable, "-I", "-B", "-c", bootstrap + _COLD_QUALITY_DECLARATION],
        cwd=root,
        env=None,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == "QUALITY_DECLARATION_DONOR0_RESTORED\n"
    assert result.stderr == ""


_QUALITY_FIELDS_DONOR_CALLS: list[object] = []


def _quality_fields_code_donor(kind: object) -> tuple[()]:
    _QUALITY_FIELDS_DONOR_CALLS.append(kind)
    raise AssertionError("quality fields Code donor executed")


@pytest.mark.parametrize("damage", ["alias", "code"])
def test_new_quality_fields_dependency_refuses_before_metadata_callback_and_restores(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    world.hub._publisher.run_pass()
    publication = world.hub._store._quality.publication
    assert publication is not None
    operations = quality_parent._require_quality_copy_origin()
    assert type(operations) is quality_source._QualityPassOperations
    # All old Store/quality codec work and the real carrier construction occur
    # BEFORE taint. Donor0 below qualifies ONLY the new metadata/copy boundary.
    prepared = operations.prepare(publication)
    assert prepared.publication is publication
    before = world.bundle.repository._capture_root()
    finance = world.finance()
    original = vars(quality_source)["fields"]
    assert type(original) is FunctionType
    original_code = original.__code__
    called: list[object] = []

    def donor(kind: object) -> tuple[()]:
        called.append(kind)
        raise AssertionError("quality fields alias donor executed")

    refusal: TypeError | None = None
    with monkeypatch.context() as patch:
        if damage == "alias":
            patch.setattr(quality_source, "fields", donor)
        else:
            assert original_code.co_freevars == _quality_fields_code_donor.__code__.co_freevars
            patch.setitem(original.__globals__, "_QUALITY_FIELDS_DONOR_CALLS", called)
            patch.setattr(original, "__code__", _quality_fields_code_donor.__code__)
        try:
            operations.copy(prepared)
        except TypeError as error:
            refusal = error
    # Never clear donor hits: old shared codecs were deliberately not invoked
    # while the shared fields function Code was tainted.
    assert called == []
    assert refusal is not None
    assert str(refusal) == "the defining quality copy function is required"
    assert vars(quality_source)["fields"] is original
    assert original.__code__ is original_code
    assert world.bundle.repository._capture_root() is before
    assert world.finance() == finance
    copied = operations.copy(prepared)
    assert copied.publication == publication
    assert copied.publication is not publication
    with _watch_copies() as observed:
        world.hub._publisher.run_pass()
    assert observed.calls == ORIGINAL_WINDOW_COPIES
    assert observed.returns == [MarketSourcePublishStatus.PUBLISHED]
    assert not observed.unexpected
    assert world.capture().quality is not None
    assert world.finance() == finance
    assert called == []
