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
from dataclasses import dataclass, field, fields
from pathlib import Path
from types import FunctionType
from typing import TYPE_CHECKING, Any, TypeAliasType, cast, get_args, get_type_hints

import pytest

import trader_domain as quality_parent
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_market.rest_support import raw_body
from tests.unit.binance_read.scripted import response
from tests.unit.ctl.market_source_support import BTC, NativeWorld, native_world
from tests.unit.domain.candle_support import FETCH_MS, candles_of
from tests.unit.marketdata.support import receipt_at, run_async, top_event
from tests.unit.scaffold.test_hypothesis import run_bounded
from trader.admin.ctl import market_source as bridge
from trader.marketdata.refresh import SCHEDULE_STREAM
from trader.marketdata.state import ApplyResult, SourceClass
from trader.risk import market_source as owned_source
from trader_domain import market_source as quality_source
from trader_domain import quality_publication as quality
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_ports import SessionEvent
from trader_domain.market_quality import BarLookup, SeriesFacts
from trader_domain.market_source import MarketSourcePublishStatus, _SourceFamily
from trader_domain.venues import InstrumentKey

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


@dataclass
class _RowCopies:
    active: bool = False
    calls: int = 0
    constructors: int = 0
    windows: list[tuple[int, MarketSourcePublishStatus]] = field(default_factory=list)
    delta: quality_source._MarketDelta | None = None
    unexpected: bool = False
    tool: int = -1


@contextmanager
def _watch_row_copies(
    row: str, on_terminal: Callable[[], None] | None = None
) -> Iterator[_RowCopies]:
    """Count the terminal row copies (``calls``) and Owned constructor starts per window.

    Since repair 4 a terminal copy assembles the Owned row through its slots when the owner
    holds a row of the same key, so its ``calls`` count the one terminal copy function, and
    ``constructors`` counts every original Owned constructor start in the same window (the
    producer side never builds one). ``on_terminal`` runs inside the terminal copy.
    """
    updates = (
        bridge.BinanceMarketSource._instrument_updates.__code__
        if row == "instrument"
        else bridge.BinanceMarketSource._schedule_updates.__code__
    )
    copier = (
        quality_source._copy_instrument_pass.__code__
        if row == "instrument"
        else quality_source._copy_schedule_pass.__code__
    )
    constructor = (
        quality_source.OwnedInstrument.__init__.__code__
        if row == "instrument"
        else quality_source.OwnedSchedule.__init__.__code__
    )
    publish = owned_source.OwnedMarketController._publish.__code__
    state = _RowCopies()
    monitor = sys.monitoring
    tool = next((i for i in range(5, -1, -1) if monitor.get_tool(i) is None), None)
    assert tool is not None
    state.tool = tool
    monitor.use_tool_id(tool, "row-pass-original-constructor-count")

    def started(code: CodeType, _offset: int) -> None:
        if code is updates:
            state.unexpected |= state.active
            state.active, state.calls, state.constructors = True, 0, 0
        elif code is copier and state.active:
            state.calls += 1
            if on_terminal is not None:
                on_terminal()
        elif code is constructor and state.active:
            state.constructors += 1
        elif code is publish and state.active and state.delta is None:
            frame = sys._getframe(1)
            assert frame.f_code is code
            delta = frame.f_locals["delta"]
            assert type(delta) is quality_source._MarketDelta
            state.delta = delta

    def returned(code: CodeType, _offset: int, value: object) -> None:
        if code is publish and state.active:
            assert type(value) is MarketSourcePublishStatus
            assert len(state.windows) < MAX_WINDOW_COPIES
            state.windows.append((state.calls, value))
            state.active = False

    try:
        monitor.register_callback(tool, monitor.events.PY_START, started)
        monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
        for code in (updates, copier, constructor, publish):
            monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield state
    finally:
        for code in (updates, copier, constructor, publish):
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)


def _drive_row(world: NativeWorld, row: str, *, update_id: int = 100) -> None:
    if row == "instrument":
        event = top_event(update_id=update_id, event_ms=world.clock.now_utc_ns() // 1_000_000)
        assert (
            world.hub._store.apply_book_top(
                event,
                receipt_at(world.clock),
                source_class=SourceClass.REALTIME,
                connection="row-test",
            )
            is ApplyResult.APPLIED
        )
    else:
        assert run_async(world.hub._schedule.read_once())


def _row_points(world: NativeWorld, row: str) -> tuple[object, object, object]:
    root = world.bundle.repository._capture_root()
    assert root.market is not None
    rows = root.market.observations
    if row == "instrument":
        point = rows.instruments[InstrumentKey(ContractVenue.USD_M, BTC)]
        return point, point.snapshot, world.hub._store.snapshot(BTC)
    assert rows.schedule is not None
    return rows.schedule, rows.schedule.schedule, world.hub._schedule._source_schedule


def _assert_row_detachment(world: NativeWorld, row: str) -> None:
    point, detached, original = _row_points(world, row)
    assert detached == original
    assert detached is not original
    first, second = world.capture(), world.capture()
    if row == "instrument":
        public1 = next(item for item in first.instruments if item.snapshot.record.symbol == BTC)
        public2 = next(item for item in second.instruments if item.snapshot.record.symbol == BTC)
        expected = world.source._instrument(BTC)
        assert point == expected
        assert point is not expected
        assert public1 == public2 == point
        assert public1 is not public2
        assert public1 is not point
        assert public1.snapshot is not public2.snapshot
        assert public1.snapshot is not detached
        snapshot = world.hub._store.snapshot(BTC)
        assert snapshot is not None
        top = snapshot.top
        assert top is not None
        assert public1.snapshot.top is not None
        previous_bid = public1.snapshot.top.bid
        object.__setattr__(top, "bid", top.bid + 1)
        assert public1.snapshot.top.bid == previous_bid
        assert cast("Any", detached).top.bid == previous_bid
    else:
        assert first.schedule is not None
        assert second.schedule is not None
        assert first.schedule == second.schedule == point
        assert first.schedule is not second.schedule
        assert first.schedule is not point
        assert first.schedule.schedule is not second.schedule.schedule
        assert point == world.source._schedule()
        previous = cast("Any", original).fetched_utc_ns
        object.__setattr__(original, "fetched_utc_ns", previous + 1)
        assert cast("Any", detached).fetched_utc_ns == previous
        assert first.schedule.schedule.fetched_utc_ns == previous


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_actual_row_producer_copies_once_at_terminal_and_detaches_every_public_graph(
    row: str,
) -> None:
    world = _captured_world()
    if row == "schedule":
        # Prime genuine session receipts before measuring one fresh schedule read.
        _drive_row(world, row)
    finance = world.finance()
    with _watch_row_copies(row) as observed:
        _drive_row(world, row)
    assert observed.windows
    assert all(
        count == 1 and result is MarketSourcePublishStatus.PUBLISHED
        for count, result in observed.windows
    )
    # The owner holds a row of this key, so the one terminal copy assembles it through its
    # slots: no producer-side and no terminal Owned constructor in the window.
    assert observed.constructors == 0
    assert not observed.unexpected
    assert not observed.active
    assert sys.monitoring.get_tool(observed.tool) is None
    _assert_row_detachment(world, row)
    assert world.finance() == finance


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_actual_row_financial_winner_refuses_old_candidate_and_does_not_rebase(row: str) -> None:
    world = _captured_world()
    if row == "schedule":
        _drive_row(world, row)
    winner: list[tuple[object, ...]] = []

    def commit() -> None:
        if not winner:
            winner.append(())
            world.financial_commit()
            winner[0] = world.finance()

    with _watch_row_copies(row, commit) as observed:
        _drive_row(world, row)
    assert winner
    assert observed.windows[0][1] is MarketSourcePublishStatus.STALE
    assert world.finance() == winner[0]
    assert observed.delta is not None
    invocation = observed.delta.completion.invocation
    assert invocation.ended
    assert invocation.operations._active == 0
    assert all(slot.pending is None for slot in invocation.operations._slots.values())
    _drive_row(world, row, update_id=101)
    _row_points(world, row)
    assert world.finance() == winner[0]


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_actual_completed_row_delta_cannot_be_replayed_or_donated(row: str) -> None:
    world = _captured_world()
    with _watch_row_copies(row) as observed:
        _drive_row(world, row)
    delta = observed.delta
    assert delta is not None
    invocation = delta.completion.invocation
    assert invocation.ended
    root = world.bundle.repository._capture_root()
    finance = world.finance()
    assert (
        world.source._controller._publish(world.source, invocation.expected_root, delta)
        is MarketSourcePublishStatus.STALE
    )
    with pytest.raises(TypeError, match="fixed native owner"):
        world.source._controller._publish(object(), invocation.expected_root, delta)
    assert world.bundle.repository._capture_root() is root
    assert world.finance() == finance


def _prepared_row(world: NativeWorld, row: str) -> object:
    operations = quality_parent._require_quality_copy_origin()
    if row == "instrument":
        point = world.source._instrument(BTC)
        assert point is not None
        return operations.prepare_instrument(
            BTC,
            point.snapshot,
            (point.top_connection, point.mark_connection, point.book_connection),
            (
                point.tracked_since_mono_ns,
                point.activity_rate_per_s,
                point.activity_evaluated_mono_ns,
            ),
        )
    assert run_async(world.hub._schedule.read_once())
    schedule = world.source._schedule()
    assert schedule is not None
    return operations.prepare_schedule(
        schedule.schedule,
        schedule.accepted_mono_ns,
        schedule.read_time_basis,
        schedule.selected_sessions,
    )


@pytest.mark.parametrize("absent", ["schedule", "receipt", "both"])
def test_row_schedule_clear_preserves_original_none_semantics_without_publication_grant(
    absent: str,
) -> None:
    world = _captured_world()
    prepared = _prepared_row(world, "schedule")
    assert type(prepared) is quality_source._SchedulePassUpdate
    operations = quality_parent._require_quality_copy_origin()
    root = world.bundle.repository._capture_root()
    cleared = operations.prepare_schedule(
        None if absent in ("schedule", "both") else prepared.schedule,
        None if absent in ("receipt", "both") else prepared.accepted_mono_ns,
        prepared.read_time_basis,
        prepared.selected_sessions,
    )
    result = operations.copy_row(cleared)
    assert type(result) is quality_source._ScheduleUpdate
    assert result.value is None
    assert world.bundle.repository._capture_root() is root


_ROW_PASS_CALLBACK_CALLS: list[object] = []


def _row_helper_code_donor(*args: object, **_kwargs: object) -> object:
    _ROW_PASS_CALLBACK_CALLS.append(args)
    raise AssertionError("row helper Code donor executed")


def _row_constructor_code_donor(cell: object) -> Callable[..., None]:
    def changed(self: object, *_args: object, **_kwargs: object) -> None:
        _held = (cell, self)
        _ROW_PASS_CALLBACK_CALLS.append(_args)
        raise AssertionError("row constructor Code donor executed")

    return changed


def _taint_row_function_code(
    patch: pytest.MonkeyPatch, function: object, replacement: object, calls: list[object]
) -> None:
    assert type(function) is FunctionType
    assert type(replacement) is FunctionType
    assert len(function.__code__.co_freevars) == len(replacement.__code__.co_freevars)
    patch.setitem(function.__globals__, "_ROW_PASS_CALLBACK_CALLS", calls)
    patch.setattr(function, "__code__", replacement.__code__)


def _taint_row_constructor(
    patch: pytest.MonkeyPatch,
    target: type[object],
    damage: str,
    calls: list[object],
    donor: Callable[..., object],
) -> None:
    if damage.endswith("-code"):
        _taint_row_function_code(
            patch, vars(target)["__init__"], _row_constructor_code_donor(None), calls
        )
    else:
        patch.setattr(target, "__init__", donor)


@pytest.mark.parametrize("row", ["instrument", "schedule"])
@pytest.mark.parametrize(
    "damage",
    [
        "slot",
        "lookup",
        "constructor",
        "constructor-code",
        "terminal-constructor",
        "terminal-constructor-code",
        "annotation",
        "field-class",
        "helper-alias",
        "helper-code",
    ],
)
def test_new_row_metadata_refuses_before_donor_and_restores(
    row: str, damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    prepared = _prepared_row(world, row)
    operations = quality_parent._require_quality_copy_origin()
    kind = (
        quality_source._InstrumentPassUpdate
        if row == "instrument"
        else quality_source._SchedulePassUpdate
    )
    name = "snapshot" if row == "instrument" else "schedule"
    calls: list[object] = []
    annotations = kind.__annotations__
    original_annotation = annotations[name]

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("row metadata donor executed")

    error: BaseException | None = None
    with monkeypatch.context() as patch:
        if damage == "slot":
            patch.setattr(kind, name, property(donor))
        elif damage == "lookup":
            patch.setattr(kind, "__getattribute__", donor)
        elif damage in (
            "constructor",
            "constructor-code",
            "terminal-constructor",
            "terminal-constructor-code",
        ):
            target = (
                (
                    quality_source.OwnedInstrument
                    if row == "instrument"
                    else quality_source.OwnedSchedule
                )
                if damage.startswith("terminal-")
                else kind
            )
            _taint_row_constructor(patch, target, damage, calls, donor)
        elif damage == "annotation":
            annotations[name] = object()
        elif damage == "field-class":
            spec = vars(kind)["__dataclass_fields__"][name]
            patch.setattr(type(spec), "__getattribute__", donor)
        else:
            helper = "_copy_instrument_pass" if row == "instrument" else "_copy_schedule_pass"
            if damage == "helper-alias":
                patch.setattr(quality_source, helper, donor)
            else:
                _taint_row_function_code(
                    patch, vars(quality_source)[helper], _row_helper_code_donor, calls
                )
        try:
            operations.copy_row(prepared)
        except (TypeError, RuntimeError) as caught:
            error = caught
        finally:
            if damage == "annotation":
                annotations[name] = original_annotation
    assert calls == []
    assert error is not None
    assert "original" in str(error) or "defining" in str(error)
    restored = quality_parent._require_quality_copy_origin()
    result = restored.copy_row(prepared)
    assert result.value is not None
    _drive_row(world, row)


@pytest.mark.parametrize(
    "name", ["prepare", "copy", "prepare_instrument", "prepare_schedule", "copy_row"]
)
def test_actual_issued_holder_callback_slot_donation_refuses_before_callback_and_restores(
    name: str,
) -> None:
    world = _captured_world()
    operations = quality_parent._require_quality_copy_origin()
    original = getattr(operations, name)
    calls: list[object] = []

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("issued holder callback donor executed")

    try:
        object.__setattr__(operations, name, donor)
        with pytest.raises(TypeError, match="original row pass operations"):
            quality_parent._require_quality_copy_origin()
    finally:
        object.__setattr__(operations, name, original)
    assert calls == []
    assert quality_parent._require_quality_copy_origin() is operations
    _drive_row(world, "instrument")


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_terminal_row_strict_codec_rejects_bool_and_foreign_payload_without_getters(
    row: str,
) -> None:
    world = _captured_world()
    prepared = _prepared_row(world, row)
    operations = quality_parent._require_quality_copy_origin()
    calls: list[str] = []

    class Donor:
        def __getattribute__(self, name: str) -> object:
            calls.append(name)
            raise AssertionError("foreign row getter executed")

    with pytest.raises(TypeError, match="exact original instrument or schedule pass"):
        operations.copy_row(Donor())
    name = "snapshot" if row == "instrument" else "schedule"
    original = getattr(prepared, name)
    object.__setattr__(prepared, name, Donor())
    with pytest.raises((TypeError, ValueError)):
        operations.copy_row(prepared)
    assert calls == []
    object.__setattr__(prepared, name, original)
    scalar = "tracked_since_mono_ns" if row == "instrument" else "accepted_mono_ns"
    original_scalar = getattr(prepared, scalar)
    object.__setattr__(prepared, scalar, True)
    with pytest.raises((TypeError, ValueError)):
        operations.copy_row(prepared)
    object.__setattr__(prepared, scalar, original_scalar)
    assert operations.copy_row(prepared).value is not None


@pytest.mark.parametrize("damaged", ["instrument", "schedule"])
def test_unused_row_metadata_does_not_veto_old_quality_or_the_other_row(
    damaged: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    prepared = _prepared_row(world, damaged)
    operations = quality_parent._require_quality_copy_origin()
    finance = world.finance()
    kind = (
        quality_source._InstrumentPassUpdate
        if damaged == "instrument"
        else quality_source._SchedulePassUpdate
    )
    name = "snapshot" if damaged == "instrument" else "schedule"
    calls: list[object] = []

    def donor(value: object) -> object:
        calls.append(value)
        raise AssertionError("unused row descriptor donor executed")

    with monkeypatch.context() as patch:
        patch.setattr(kind, name, property(donor))
        world.hub._publisher.run_pass()
        assert world.capture().quality is not None
        _drive_row(world, "schedule" if damaged == "instrument" else "instrument")
        with pytest.raises(TypeError, match=r"original|defining"):
            operations.copy_row(prepared)
    assert calls == []
    assert world.finance() == finance
    assert quality_parent._require_quality_copy_origin().copy_row(prepared).value is not None


def test_row_terminal_key_validation_keeps_original_reducer_and_no_data_publication_grant() -> None:
    world = _captured_world()
    operations = quality_parent._require_quality_copy_origin()
    point = world.source._instrument(BTC)
    assert point is not None
    prepared = operations.prepare_instrument(
        "ETHUSDT",
        point.snapshot,
        (point.top_connection, point.mark_connection, point.book_connection),
        (point.tracked_since_mono_ns, point.activity_rate_per_s, point.activity_evaluated_mono_ns),
    )
    root = world.bundle.repository._capture_root()
    assert root.market is not None
    copied = operations.copy_row(prepared)
    with pytest.raises(ValueError, match="instrument original belongs to another native key"):
        owned_source._changed(root.market.observations, copied)
    assert world.bundle.repository._capture_root() is root


def test_unlisted_actual_store_top_keeps_original_no_update_branch_and_finance() -> None:
    world = _captured_world()
    root = world.bundle.repository._capture_root()
    finance = world.finance()
    event = top_event(symbol="NOTLISTEDUSDT", event_ms=world.clock.now_utc_ns() // 1_000_000)
    with _watch_row_copies("instrument") as observed:
        result = world.hub._store.apply_book_top(
            event, receipt_at(world.clock), source_class=SourceClass.REALTIME, connection="row-test"
        )
    assert result is ApplyResult.GHOST
    assert observed.windows == []
    assert observed.calls == 0
    assert world.bundle.repository._capture_root() is root
    assert world.finance() == finance
    assert world.hub._store._source_operations._active == 0


def test_actual_session_producer_without_keeper_schedule_publishes_original_clear_only() -> None:
    world = _captured_world()
    keeper = world.hub._schedule
    assert keeper._source_schedule is None
    schedule = run_async(keeper._rest.fetch_trading_schedule())
    assert schedule.sessions
    finance = world.finance()
    event = SessionEvent(stream=SCHEDULE_STREAM, state=schedule.sessions[0])
    with _watch_row_copies("schedule") as observed:
        world.hub._store.apply_session(event, receipt_at(world.clock))
    # One terminal copy of the original clear; it builds no Owned schedule.
    assert MarketSourcePublishStatus.PUBLISHED.value == "PUBLISHED"
    assert observed.windows == [(1, MarketSourcePublishStatus.PUBLISHED)]
    assert observed.constructors == 0
    assert not observed.active
    assert not observed.unexpected
    assert world.capture().schedule is None
    assert world.finance() == finance
    assert keeper._source_schedule is None


def test_actual_malformed_row_terminal_aborts_staged_invocation_and_fresh_producer_recovers() -> (
    None
):
    world = _captured_world()
    store = world.hub._store
    meta = store._meta[BTC]
    tracked = meta.tracked_since_ns
    finance = world.finance()
    try:
        object.__setattr__(meta, "tracked_since_ns", True)
        with (
            _watch_row_copies("instrument") as observed,
            pytest.raises(TypeError, match="exact original native field type"),
        ):
            _drive_row(world, "instrument")
    finally:
        object.__setattr__(meta, "tracked_since_ns", tracked)
    assert observed.delta is not None
    invocation = observed.delta.completion.invocation
    assert invocation.aborted
    assert invocation.ended
    assert invocation.operations._active == 0
    assert all(slot.pending is None for slot in invocation.operations._slots.values())
    assert invocation.operations._slots[(_SourceFamily.INSTRUMENT, (BTC,))].closed
    assert sys.monitoring.get_tool(observed.tool) is None
    assert world.finance() == finance
    with _watch_row_copies("instrument") as restored:
        _drive_row(world, "instrument", update_id=101)
    assert restored.windows == [(1, MarketSourcePublishStatus.PUBLISHED)]
    assert not restored.active
    assert not restored.unexpected
    assert world.finance() == finance


@pytest.mark.parametrize("method", ["__hash__", "__eq__"])
def test_row_key_method_code_is_original_before_terminal_key_use(
    method: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    prepared = _prepared_row(world, "instrument")
    operations = quality_parent._require_quality_copy_origin()
    calls: list[object] = []
    function = vars(InstrumentKey)[method]
    error: TypeError | None = None
    with monkeypatch.context() as patch:
        _taint_row_function_code(patch, function, _row_helper_code_donor, calls)
        try:
            operations.copy_row(prepared)
        except TypeError as caught:
            error = caught
    assert calls == []
    assert error is not None
    assert str(error) == "the defining row copy function is required"
    assert quality_parent._require_quality_copy_origin().copy_row(prepared).value is not None


@contextmanager
def _watch_original_session_constructor(
    kind: type[quality_source.OwnedSession],
) -> Iterator[list[int]]:
    function = vars(kind)["__init__"]
    assert type(function) is FunctionType
    actual = function.__code__
    owner = get_ident()
    entries: list[int] = []
    monitor = sys.monitoring
    tool = next((i for i in range(5, -1, -1) if monitor.get_tool(i) is None), None)
    assert tool is not None
    monitor.use_tool_id(tool, "original-session-preinvoke-only")
    previous_mask = monitor.get_local_events(tool, actual)
    assert previous_mask == 0
    assert monitor.get_events(tool) == 0

    def entered(code: CodeType, _offset: int) -> None:
        if code is actual and get_ident() == owner:
            assert len(entries) < MAX_WINDOW_COPIES
            entries.append(1)

    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    try:
        monitor.set_local_events(tool, actual, monitor.events.PY_START)
        yield entries
    finally:
        monitor.set_local_events(tool, actual, previous_mask)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)


@pytest.mark.parametrize(
    "damage", ["domain-alias", "constructor-alias", "constructor-code", "consumer-alias"]
)
def test_primed_actual_schedule_session_constructor_is_checked_before_invocation_and_restores(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    _drive_row(world, "schedule")
    keeper = world.hub._schedule
    assert keeper._source_schedule is not None
    assert world.hub._store._source_sessions
    finance = world.finance()
    original = quality_source.OwnedSession
    calls: list[object] = []

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("preinvoke session constructor donor executed")

    error: BaseException | None = None
    with _watch_original_session_constructor(original) as entries, monkeypatch.context() as patch:
        if damage == "domain-alias":
            patch.setattr(quality_source, "OwnedSession", donor)
        elif damage == "consumer-alias":
            patch.setattr(bridge, "OwnedSession", donor)
        elif damage == "constructor-alias":
            patch.setattr(original, "__init__", donor)
        else:
            _taint_row_function_code(
                patch, vars(original)["__init__"], _row_constructor_code_donor(None), calls
            )
        try:
            _drive_row(world, "schedule")
        except (TypeError, RuntimeError) as caught:
            error = caught
    assert calls == []
    assert entries == []
    assert error is not None
    assert "original" in str(error) or "defining" in str(error)
    assert quality_source.OwnedSession is original
    assert vars(bridge)["OwnedSession"] is original
    assert world.finance() == finance
    assert keeper._source_operations._active == 0
    assert all(slot.pending is None for slot in keeper._source_operations._slots.values())
    with _watch_row_copies("schedule") as restored:
        _drive_row(world, "schedule")
    assert restored.windows == [(1, MarketSourcePublishStatus.PUBLISHED)]
    assert not restored.active
    assert not restored.unexpected
    assert world.finance() == finance


def test_issued_schedule_session_metadata_slot_rejects_callback_donation_before_return() -> None:
    operations = quality_parent._require_quality_copy_origin()
    original = operations.schedule_session_type
    calls: list[object] = []

    def donor() -> type[quality_source.OwnedSession]:
        calls.append(())
        raise AssertionError("session metadata callback donor executed")

    try:
        object.__setattr__(operations, "schedule_session_type", donor)
        with pytest.raises(TypeError, match="original row pass operations"):
            quality_parent._require_quality_copy_origin()
    finally:
        object.__setattr__(operations, "schedule_session_type", original)
    assert calls == []
    assert (
        quality_parent._require_quality_copy_origin().schedule_session_type()
        is quality_source.OwnedSession
    )


@contextmanager
def _watch_original_owned_hint_calls(kind: type[object]) -> Iterator[list[type[object]]]:
    """Observe original stdlib hint resolution without replacing any fenced helper."""
    function = get_type_hints
    assert type(function) is FunctionType
    code = function.__code__
    owner = get_ident()
    calls: list[type[object]] = []
    monitor = sys.monitoring
    tool = next((i for i in range(5, -1, -1) if monitor.get_tool(i) is None), None)
    assert tool is not None
    monitor.use_tool_id(tool, "owned-fresh-annotation-hint-count")
    assert monitor.get_events(tool) == 0
    previous_mask = monitor.get_local_events(tool, code)
    assert previous_mask == 0

    def entered(actual: CodeType, _offset: int) -> None:
        if actual is code and get_ident() == owner:
            frame = sys._getframe(1)
            try:
                if frame.f_code is code and frame.f_locals["obj"] is kind:
                    assert len(calls) < MAX_WINDOW_COPIES
                    calls.append(kind)
            finally:
                del frame

    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield calls
    finally:
        monitor.set_local_events(tool, code, previous_mask)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert vars(quality_source)["get_type_hints"] is function
        assert function.__code__ is code


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_actual_owned_fresh_annotations_match_full_hints_and_avoid_repeated_resolution(
    row: str,
) -> None:
    world = _captured_world()
    if row == "schedule":
        # Same genuine fresh-session phase as the original terminal-copy baseline.
        _drive_row(world, row)
        assert world.hub._store._source_sessions
    applied = world.hub._schedule._counters.applied
    kind = quality_source.OwnedInstrument if row == "instrument" else quality_source.OwnedSchedule
    assert kind.__mro__[1] is quality_source._CheckedValue
    for base in kind.__mro__[1:]:
        assert not vars(base).get("__annotations__", {})
    annotations = kind.__annotations__
    fresh = dict(annotations)
    assert fresh is not annotations
    assert fresh == get_type_hints(kind)
    assert set(fresh) == {item.name for item in fields(cast("Any", kind))}
    finance = world.finance()
    with _watch_original_owned_hint_calls(kind) as hints:
        # A real positive observation first; no counter reset hides a callback.
        assert get_type_hints(kind) == fresh
        with _watch_row_copies(row) as copies:
            _drive_row(world, row)
    assert hints == [kind]
    assert world.hub._schedule._counters.applied == applied
    assert copies.windows == [(1, MarketSourcePublishStatus.PUBLISHED)]
    assert not copies.unexpected
    _assert_row_detachment(world, row)
    assert world.finance() == finance
    assert kind.__annotations__ is annotations
    assert fresh == annotations


@pytest.mark.parametrize("row", ["instrument", "schedule"])
@pytest.mark.parametrize("damage", ["annotations", "hint-alias", "hint-code", "field-map"])
def test_actual_owned_annotation_fast_path_keeps_pregetter_metadata_refusal_and_restoration(
    row: str, damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    prepared = _prepared_row(world, row)
    kind = quality_source.OwnedInstrument if row == "instrument" else quality_source.OwnedSchedule
    operations = quality_parent._require_quality_copy_origin()
    calls: list[object] = []

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("fresh annotation metadata donor executed")

    error: TypeError | None = None
    with monkeypatch.context() as patch:
        if damage == "annotations":
            patch.setitem(kind.__annotations__, "extra", int)
        elif damage == "field-map":
            patch.setattr(kind, "__dataclass_fields__", dict(vars(kind)["__dataclass_fields__"]))
        elif damage == "hint-alias":
            patch.setattr(quality_source, "get_type_hints", donor)
        else:
            _taint_row_function_code(patch, get_type_hints, _row_helper_code_donor, calls)
        try:
            operations.copy_row(prepared)
        except TypeError as caught:
            error = caught
    assert calls == []
    assert error is not None
    assert "original" in str(error) or "defining" in str(error)
    assert operations.copy_row(prepared).value is not None


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_actual_owned_fresh_annotations_keep_strict_nested_fields_and_missing_shell_refusal(
    row: str,
) -> None:
    world = _captured_world()
    _drive_row(world, row)
    original, _detached, _stored = _row_points(world, row)
    kind = type(original)
    kwargs = {item.name: getattr(original, item.name) for item in fields(cast("Any", kind))}
    malformed = dict(kwargs)
    malformed["snapshot" if row == "instrument" else "schedule"] = None
    with pytest.raises(TypeError, match="exact original native field type"):
        cast("Callable[..., object]", kind)(**malformed)
    shell = object.__new__(kind)
    with pytest.raises(AttributeError):
        quality_source._checked_fields(shell)
    healthy = cast("Callable[..., object]", kind)(**kwargs)
    assert healthy == original
    assert healthy is not original
    field_name = "snapshot" if row == "instrument" else "schedule"
    assert getattr(healthy, field_name) is not getattr(original, field_name)


@pytest.mark.parametrize(
    "kind_name",
    [
        "BookTop",
        "MarkPriceTick",
        "SessionState",
        "SymbolSnapshot",
        "TradingSchedule",
        "ConnectionFacts",
        "BookView",
        "BookFacts",
        "RestProof",
        "Candle",
        "CandleGap",
        "SeriesFacts",
        "InstrumentKey",
        "OwnedListing",
        "OwnedRiskListing",
        "OwnedSchedule",
        "OwnedSession",
        "OwnedInstrument",
        "OwnedConnection",
        "OwnedBook",
        "OwnedSeries",
        "OwnedContractPrice",
        "OwnedInvalidation",
        "MarketSourceFrame",
        "_ListingUpdate",
        "_RiskListingUpdate",
        "_ScheduleUpdate",
        "_InstrumentUpdate",
        "_ConnectionUpdate",
        "_BookUpdate",
        "_SeriesUpdate",
        "_SeriesContractPriceUpdate",
        "_WatchUpdate",
        "_SeriesBindingUpdate",
        "_QualityUpdate",
        "_InvalidationUpdate",
    ],
)
def test_all_original_clone_dataclasses_have_fresh_complete_resolved_own_hints(
    kind_name: str,
) -> None:
    kind = cast("type[object]", vars(quality_source)[kind_name])
    original = kind.__annotations__
    fresh = dict(original)
    complete = get_type_hints(kind)
    assert fresh is not original
    assert fresh == complete
    assert set(fresh) == {item.name for item in fields(cast("Any", kind))}
    assert all(not isinstance(value, str) for value in fresh.values())
    for base in kind.__mro__[1:]:
        assert not vars(base).get("__annotations__", {})
    fresh.clear()
    assert kind.__annotations__ is original
    assert original == complete


def test_original_book_level_alias_is_not_expanded_by_full_hint_resolution() -> None:
    kind = cast("type[object]", vars(quality_source)["BookView"])
    original = kind.__annotations__["bids"]
    resolved = get_type_hints(kind)["bids"]
    alias = get_args(original)[0]
    assert type(alias) is TypeAliasType
    assert alias.__name__ == "Level"
    assert get_args(resolved)[0] is alias
    assert resolved == original
    assert get_args(alias.__value__) == (
        vars(quality_source)["Decimal"],
        vars(quality_source)["Decimal"],
    )


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_actual_nested_row_clone_avoids_hint_resolution_without_skipping_strict_copy(
    row: str,
) -> None:
    world = _captured_world()
    if row == "schedule":
        _drive_row(world, row)
        assert world.hub._store._source_sessions
    kind = cast(
        "type[object]",
        vars(quality_source)["SymbolSnapshot" if row == "instrument" else "TradingSchedule"],
    )
    applied = world.hub._schedule._counters.applied
    finance = world.finance()
    with _watch_original_owned_hint_calls(kind) as hints:
        assert get_type_hints(kind) == kind.__annotations__
        with _watch_row_copies(row) as copies:
            _drive_row(world, row)
    assert hints == [kind]
    assert copies.windows == [(1, MarketSourcePublishStatus.PUBLISHED)]
    assert not copies.unexpected
    assert not copies.active
    assert world.hub._schedule._counters.applied == applied
    _assert_row_detachment(world, row)
    assert world.finance() == finance


@pytest.mark.parametrize("row", ["instrument", "schedule"])
@pytest.mark.parametrize("damage", ["annotations", "getter"])
def test_actual_nested_clone_metadata_damage_refuses_before_getter_and_restores(
    row: str, damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    prepared = _prepared_row(world, row)
    finance = world.finance()
    operations = quality_parent._require_quality_copy_origin()
    kind = cast(
        "type[object]",
        vars(quality_source)["SymbolSnapshot" if row == "instrument" else "TradingSchedule"],
    )
    calls: list[object] = []

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("nested clone getter donor executed")

    error: TypeError | None = None
    with monkeypatch.context() as patch:
        if damage == "annotations":
            patch.setitem(kind.__annotations__, "extra", int)
        else:
            patch.setattr(kind, "__getattribute__", donor)
        try:
            operations.copy_row(prepared)
        except TypeError as caught:
            error = caught
    assert calls == []
    assert error is not None
    assert "original" in str(error) or "defining" in str(error)
    result = operations.copy_row(prepared)
    assert result.value is not None
    _drive_row(world, row)
    _assert_row_detachment(world, row)
    assert world.finance() == finance


def _nested_checked_original(
    row: str,
) -> tuple[NativeWorld, quality_source.OwnedSession | quality_source.OwnedSeries]:
    world = _captured_world()
    if row == "session":
        _drive_row(world, "schedule")
        schedule = world.capture().schedule
        assert schedule is not None
        assert schedule.selected_sessions
        return world, schedule.selected_sessions[0]
    assert row == "series"
    bars = tuple(
        candle for candle in candles_of("btcusdt_1m", closed_before_ms=FETCH_MS) if candle.closed
    )
    assert bars
    first, last = bars[0], bars[-1]
    facts = SeriesFacts(
        timeframe=first.timeframe,
        latest_closed_open_ms=last.open_time_ms,
        lookup=BarLookup.NOT_ASKED,
        hole_since_mono_ns=None,
        rest_mismatch=False,
    )
    # Complete captured closed-bar DATA, never a Source or readiness grant.
    return world, quality_source.OwnedSeries(
        key=InstrumentKey(ContractVenue.USD_M, first.symbol),
        timeframe=first.timeframe,
        closed=bars,
        count=len(bars),
        first_open_ms=first.open_time_ms,
        last_open_ms=last.open_time_ms,
        gaps=(),
        incomplete=False,
        facts=facts,
        original_observed_mono_ns=world.clock.monotonic_ns(),
    )


def _nested_checked_children(
    value: quality_source.OwnedSession | quality_source.OwnedSeries,
) -> tuple[object, ...]:
    if type(value) is quality_source.OwnedSession:
        return (value.state,)
    assert type(value) is quality_source.OwnedSeries
    return value.closed


@contextmanager
def _watch_nested_checked_constructors(
    outer: type[object],
    inner: type[object],
) -> Iterator[dict[str, int]]:
    codes = tuple(vars(kind)["__init__"].__code__ for kind in (outer, inner))
    assert codes[0] is not codes[1]
    counts = {"outer": 0, "inner": 0}
    owner = get_ident()
    monitor = sys.monitoring
    tool = next((i for i in range(5, -1, -1) if monitor.get_tool(i) is None), None)
    assert tool is not None
    monitor.use_tool_id(tool, "nested-strict-copy-constructor-count")
    assert monitor.get_events(tool) == 0
    assert all(monitor.get_local_events(tool, code) == 0 for code in codes)

    def entered(code: CodeType, _offset: int) -> None:
        if get_ident() == owner:
            if code is codes[0]:
                counts["outer"] += 1
            elif code is codes[1]:
                counts["inner"] += 1

    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    try:
        for code in codes:
            monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield counts
    finally:
        for code in codes:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)


@pytest.mark.parametrize("row", ["session", "series"])
def test_nested_checked_copy_calls_same_strict_constructor_once_and_detaches_every_child(
    row: str,
) -> None:
    world, original = _nested_checked_original(row)
    finance = world.finance()
    children = _nested_checked_children(original)
    assert children
    kind, child_kind = type(original), type(children[0])
    # The unchanged old generic recipe is the counterfactual, with the SAME
    # original helpers and constructor; no fenced callable is replaced.
    with _watch_nested_checked_constructors(kind, child_kind) as before:
        hints = dict(kind.__annotations__)
        raw = {
            item.name: quality_source._typed(getattr(original, item.name), hints[item.name])
            for item in fields(kind)
        }
        baseline = cast("Callable[..., Any]", kind)(**raw)
    assert before == {"outer": 1, "inner": 2 * len(children)}
    with _watch_nested_checked_constructors(kind, child_kind) as after:
        copied = cast("Any", quality_source._clone(original))
    assert after == {"outer": 1, "inner": len(children)}
    assert baseline == copied == original
    assert baseline is not copied
    assert copied is not original
    copied_children = _nested_checked_children(copied)
    assert len(copied_children) == len(children)
    assert all(
        result is not retained and type(result) is type(retained) and result == retained
        for result, retained in zip(copied_children, children, strict=True)
    )
    # A second independent copy still owns its own complete detached graph.
    again = cast("Any", quality_source._clone(original))
    assert all(
        left is not right
        for left, right in zip(copied_children, _nested_checked_children(again), strict=True)
    )
    assert world.finance() == finance


@pytest.mark.parametrize("row", ["session", "series"])
@pytest.mark.parametrize("damage", ["missing", "malformed-child", "malformed-scalar"])
def test_nested_checked_copy_preserves_missing_and_malformed_original_refusal(
    row: str,
    damage: str,
) -> None:
    world, original = _nested_checked_original(row)
    finance = world.finance()
    if damage == "missing":
        shell = object.__new__(type(original))
        with pytest.raises(ValueError, match="original declared dataclass field is missing"):
            quality_source._clone(shell)
    else:
        name = (
            ("state" if row == "session" else "closed")
            if damage == "malformed-child"
            else ("received_mono_ns" if row == "session" else "count")
        )
        retained = getattr(original, name)
        object.__setattr__(original, name, None if damage == "malformed-child" else True)
        try:
            with pytest.raises(TypeError, match="exact original"):
                quality_source._clone(original)
        finally:
            object.__setattr__(original, name, retained)
    copied = quality_source._clone(original)
    assert copied == original
    assert copied is not original
    assert world.finance() == finance


def _taint_nested_original(
    patch: pytest.MonkeyPatch,
    damage: str,
    donor: Callable[..., object],
    calls: list[object],
) -> None:
    entry = quality_source._clone
    assert type(entry) is FunctionType
    assert entry.__closure__ is not None
    cell = entry.__closure__[entry.__code__.co_freevars.index("original")]
    operation = cell.cell_contents
    if damage == "operation-metadata-alias":
        target = entry.__closure__[entry.__code__.co_freevars.index("require_class")]
        patch.setattr(target, "cell_contents", donor)
    elif damage == "operation-namespace":
        target = entry.__closure__[entry.__code__.co_freevars.index("namespace")]
        foreign = type("ForeignCloneHome", (dict,), {"get": donor})()
        patch.setattr(target, "cell_contents", foreign)
    elif damage == "operation-code":
        _taint_row_function_code(patch, operation, _row_helper_code_donor, calls)
    elif damage == "operation-defaults":
        patch.setattr(operation, "__defaults__", (donor,))
    else:
        assert damage == "operation-alias"
        patch.setattr(cell, "cell_contents", donor)


@pytest.mark.parametrize("row", ["session", "series"])
@pytest.mark.parametrize(
    "damage",
    [
        "operation-alias",
        "operation-code",
        "operation-defaults",
        "operation-metadata-alias",
        "operation-namespace",
        "outer-alias",
        "inner-alias",
        "constructor",
        "constructor-code",
        "nested-constructor",
        "nested-constructor-code",
        "checked-alias",
        "checked-code",
        "typed-alias",
        "typed-code",
        "fields-alias",
        "fields-code",
        "hints-alias",
        "hints-code",
        "annotations",
        "field-name",
        "getter",
    ],
)
def test_nested_checked_copy_authenticates_selected_metadata_before_any_donor_and_restores(
    row: str,
    damage: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world, original = _nested_checked_original(row)
    finance = world.finance()
    kind = type(original)
    child_kind = type(_nested_checked_children(original)[0])
    calls: list[object] = []

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("nested checked-copy donor executed")

    error: TypeError | None = None
    with monkeypatch.context() as patch:
        if damage.startswith("operation-"):
            _taint_nested_original(patch, damage, donor, calls)
        elif damage in ("outer-alias", "inner-alias"):
            target = kind if damage == "outer-alias" else child_kind
            patch.setattr(quality_source, target.__name__, type("ForeignNestedOriginal", (), {}))
        elif damage.startswith(("constructor", "nested-constructor")):
            target = child_kind if damage.startswith("nested-") else kind
            _taint_row_constructor(patch, target, damage, calls, donor)
        elif damage.startswith(("checked-", "typed-", "fields-", "hints-")):
            binding = {
                "checked": "_checked_fields",
                "typed": "_typed",
                "fields": "fields",
                "hints": "get_type_hints",
            }[damage.split("-", 1)[0]]
            function = vars(quality_source)[binding]
            if damage.endswith("-code"):
                _taint_row_function_code(patch, function, _row_helper_code_donor, calls)
            else:
                patch.setattr(quality_source, binding, donor)
        elif damage == "annotations":
            patch.setitem(kind.__annotations__, "extra", int)
        elif damage == "field-name":
            patch.setattr(fields(kind)[0], "name", "foreign")
        else:
            assert damage == "getter"
            patch.setattr(kind, "__getattribute__", donor)
        try:
            quality_source._clone(original)
        except TypeError as caught:
            error = caught
    assert calls == []
    assert error is not None
    assert "original" in str(error) or "defining" in str(error)
    result = quality_source._clone(original)
    assert result == original
    assert result is not original
    _drive_row(world, "schedule")
    _assert_row_detachment(world, "schedule")
    assert world.finance() == finance


@pytest.mark.parametrize("row", ["session", "series"])
def test_nested_checked_metadata_groups_do_not_adopt_the_other_unused_kind(
    row: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world, original = _nested_checked_original(row)
    unused = quality_source.OwnedSeries if row == "session" else quality_source.OwnedSession
    finance = world.finance()
    with monkeypatch.context() as patch:
        patch.setitem(unused.__annotations__, "foreign", int)
        copied = quality_source._clone(original)
    assert copied == original
    assert copied is not original
    assert world.finance() == finance


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_old_checked_copiers_do_not_depend_on_new_unused_nested_group(
    row: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _captured_world()
    _drive_row(world, row)
    original, _detached, _stored = _row_points(world, row)
    unused = quality_source.OwnedSession if row == "instrument" else quality_source.OwnedSeries
    finance = world.finance()
    with monkeypatch.context() as patch:
        patch.setitem(unused.__annotations__, "foreign", int)
        copied = quality_source._clone(original)
    assert copied == original
    assert copied is not original
    assert world.finance() == finance


_COLD_NESTED_ORIGIN = r"""
import sys
from dataclasses import replace
from types import FunctionType
from tests.unit.risk.test_market_source_quality_copy import _nested_checked_original
from trader_domain import market_source as source
world, original = _nested_checked_original("series")
frame = replace(world.capture(), series=(original,))
assert frame.series and frame.series[0].closed
finance = world.finance()
calls = []
def donor(*args, **kwargs):
    calls.append(args)
    raise AssertionError("jointly donated copier called")
role = (donor, donor.__code__, donor.__globals__, donor.__closure__, (),
        donor.__defaults__, donor.__kwdefaults__, ())
absent = object()
previous_pair = vars(source).get("_CHECKED_NESTED_MARKET_COPY", absent)
source._CHECKED_NESTED_MARKET_COPY = (donor, role)
try:
    # The old942 counterexample is inert now: no global pair dispatch exists.
    # Full genuine copying must still happen, not an early unrelated refusal.
    copied = source._copy_market_value(frame, source.MarketSourceFrame)
    assert copied == frame and copied is not frame
    assert copied.series[0] is not frame.series[0]
    assert all(a is not b for a, b in zip(copied.series[0].closed,
                                       frame.series[0].closed, strict=True))
    assert calls == []
    entry = source._clone
    assert type(entry) is FunctionType and entry.__closure__ is not None
    cell = entry.__closure__[entry.__code__.co_freevars.index("original")]
    retained = cell.cell_contents
    try:
        # A matching global witness cannot replace the independently captured
        # original body. This active alias donation must refuse before donor.
        cell.cell_contents = donor
        try:
            source._copy_market_value(frame, source.MarketSourceFrame)
        except TypeError as error:
            assert str(error) == "the defining original market clone is required"
        else:
            raise AssertionError("donated original body accepted")
        assert calls == []
    finally:
        cell.cell_contents = retained
finally:
    if previous_pair is absent:
        del source._CHECKED_NESTED_MARKET_COPY
    else:
        source._CHECKED_NESTED_MARKET_COPY = previous_pair
healthy = source._copy_market_value(frame, source.MarketSourceFrame)
assert healthy == frame and healthy is not frame
assert world.finance() == finance
assert calls == []
assert previous_pair is absent
print("NESTED_FIXED_ORIGIN_JOINT_DONOR_ZERO_FULL_COPY_RESTORED")
"""


def test_cold_direct_market_frame_copy_cannot_adopt_joint_global_copier_and_witness() -> None:
    root = Path(__file__).resolve().parents[3]
    bootstrap = "import sys; sys.path[:0] = " + repr([str(root / "src"), str(root)]) + "; "
    result = run_bounded(
        [sys.executable, "-I", "-B", "-W", "error", "-c", bootstrap + _COLD_NESTED_ORIGIN],
        cwd=root,
        env=None,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == "NESTED_FIXED_ORIGIN_JOINT_DONOR_ZERO_FULL_COPY_RESTORED\n"
    assert result.stderr == ""
