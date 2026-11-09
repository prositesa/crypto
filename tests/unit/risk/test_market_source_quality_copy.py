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
from typing import TYPE_CHECKING, Any, cast

import pytest

from tests.unit.binance_market.rest_support import raw_body
from tests.unit.binance_read.scripted import response
from tests.unit.ctl.market_source_support import BTC, NativeWorld, native_world
from trader.admin.ctl import market_source as bridge
from trader.risk import market_source as owned_source
from trader_domain import quality_publication as quality
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_source import MarketSourcePublishStatus, _SourceFamily

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import CodeType

    from trader_domain.market_quality import SymbolVerdict


ORIGINAL_WINDOW_COPIES = 2
MAX_WINDOW_COPIES = 64
MONITOR_NAME = "quality-copy-original-baseline"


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
