"""Native parsed risk originals, conservative refresh fences and one-shot Root CAS.

Captured exchangeInfo bytes enter the real fixed bundle client. Private hooks
only delegate real copies/allocations or inspect actual publication boundaries;
no test donates a Root, completion, parsed terminal or source certificate.
"""

import asyncio
import inspect
import json
from collections.abc import Iterator, Mapping
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Any, cast

import pytest

from tests.unit.binance_read.scripted import response
from tests.unit.ctl.market_source_support import BTC, COIN, ETH, USD, NativeWorld, native_world
from tests.unit.marketdata.support import run_async
from trader.adapters.binance import market_client as client_module
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.risk import market_source as owner_module
from trader.risk.market_source import _market_blocked
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue, QuantityUnit
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.market_source import (
    MarketControlKind,
    MarketSourcePublishStatus,
    OriginalTimeBasis,
    OwnedRiskListing,
    _ProducerInvocation,
    _RiskListingUpdate,
    _SourceFamily,
)
from trader_domain.risk_inputs import InstrumentRiskListing

DATA = Path(__file__).resolve().parents[1] / "adapters" / "binance" / "data"


def _body(venue: ContractVenue) -> dict[str, Any]:
    name = "exchange_info_risk_fapi.json" if venue is USD else "exchange_info_risk_dapi.json"
    value: dict[str, Any] = json.loads((DATA / name).read_bytes())
    return value


def _path(venue: ContractVenue) -> str:
    return "/fapi/v1/exchangeInfo" if venue is USD else "/dapi/v1/exchangeInfo"


def _serve(world: NativeWorld, venue: ContractVenue = USD) -> None:
    world.http.on(_path(venue), response(_body(venue)))


def _read(world: NativeWorld, venue: ContractVenue = USD) -> InstrumentRiskListing:
    return run_async(world.bundle.market.fetch_instrument_risk(venue))


def _history(world: NativeWorld, venue: ContractVenue = USD) -> OwnedRiskListing:
    result = world.source.reader.capture_risk_listing(venue)
    assert result is not None
    return result


def _blocked(world: NativeWorld, venue: ContractVenue = USD) -> bool:
    market = world.bundle.repository._capture_root().market
    assert market is not None
    return _market_blocked(market, _SourceFamily.RISK_LISTING, (venue.value,))


def _ended(world: NativeWorld) -> None:
    client = world.bundle.market
    assert world.source._risk_validation_slots == {}
    assert client._risk_source_terminal is None
    operations = client._source_operations
    assert operations._active == 0
    assert all(not slot.active and slot.pending is None for slot in operations._slots.values())


def _financial_children(world: NativeWorld) -> tuple[object, ...]:
    root = world.bundle.repository._capture_root()
    return (root.head, root.books, root.receipts, root.contexts, root.records, root.clock)


def _same_children(world: NativeWorld, expected: tuple[object, ...]) -> None:
    assert all(
        left is right for left, right in zip(_financial_children(world), expected, strict=True)
    )


@pytest.mark.parametrize("venue", [USD, COIN])
def test_actual_captured_risk_read_has_one_charge_original_host_time_and_no_probe(
    venue: ContractVenue,
) -> None:
    world = native_world()
    _serve(world, venue)
    assert world.source.reader.capture_risk_listing(venue) is None
    original_clock = world.bundle.repository._capture_root().clock
    meter = world.bundle.metered_rest
    before = world.clock.now_utc_ns()
    returned = _read(world, venue)
    held = _history(world, venue)
    assert returned == held.listing
    assert returned is not held.listing
    assert returned.specs
    assert returned.specs[0] is not held.listing.specs[0]
    assert held.read_time_basis is OriginalTimeBasis.HOST_UTC_UNMAPPED
    assert returned.as_of_utc_ns == before + NS_PER_MS
    assert all(item.as_of_utc_ns == returned.as_of_utc_ns for item in returned.specs)
    assert returned.as_of_utc_ns != _body(venue)["serverTime"] * NS_PER_MS
    assert world.http.paths() == [_path(venue)]
    request = world.http.requests[0]
    assert request.query == ()
    assert request.headers == ()
    assert request.origin == (
        world.bundle._settings.futures_origin
        if venue is USD
        else world.bundle._settings.coin_m_origin
    )
    host = HostKind.FUTURES if venue is USD else HostKind.COIN_M
    assert world.bundle._budgets[host].snapshot().own_in_window == 1
    assert meter is world.bundle.metered_rest
    assert meter.samples == 0
    assert world.bundle.repository._capture_root().clock is original_clock
    assert not _blocked(world, venue)
    actual = returned.spec(BTC if venue is USD else "BTCUSD_PERP")
    assert actual is not None
    raw = next(row for row in _body(venue)["symbols"] if row["symbol"] == actual.symbol)
    filters = {row["filterType"]: row for row in raw["filters"]}
    assert actual.tick == Decimal(filters["PRICE_FILTER"]["tickSize"])
    assert actual.step == Decimal(filters["LOT_SIZE"]["stepSize"])
    assert actual.market_max_qty == Decimal(filters["MARKET_LOT_SIZE"]["maxQty"])
    assert actual.quantity_unit is (
        QuantityUnit.BASE if venue is USD else QuantityUnit.CONTRACT_INVERSE
    )
    if venue is COIN:
        assert actual.contract_size == Decimal(str(raw["contractSize"]))
        assert actual.min_notional is None
    _ended(world)


def test_native_listing_and_risk_are_two_distinct_actual_reads_and_originals() -> None:
    world = native_world()
    assert run_async(world.hub._universe.read_once(USD))
    first = world.capture().listings
    assert len(first) == 1
    _serve(world)
    result = _read(world)
    assert world.http.paths() == [_path(USD), _path(USD)]
    assert world.bundle._budgets[HostKind.FUTURES].snapshot().own_in_window == 2
    assert result.as_of_utc_ns > first[0].listing.fetched_utc_ns
    assert world.capture().listings == first
    assert _history(world).listing == result
    assert world.bundle.metered_rest.samples == 0


def test_risk_scope_is_closed_before_actual_budget_and_quality_cannot_repair_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()
    _serve(world)
    _read(world)
    old = _history(world)
    budget = world.bundle._budgets[HostKind.FUTURES]
    admit = budget.admit
    visits: list[int] = []

    def checked_admit(*args: Any, **kwargs: Any) -> Any:
        visits.append(len(world.http.requests))
        assert _blocked(world)
        assert world.capture().quality is None
        world.hub._publisher.run_pass()
        assert _blocked(world)
        return admit(*args, **kwargs)

    before = len(world.http.requests)
    with monkeypatch.context() as patch:
        patch.setattr(budget, "admit", checked_admit)
        _read(world)
    assert visits == [before]
    assert len(world.http.requests) == before + 1
    # The genuine quality publication wins the original Root CAS; this read
    # still returns its ordinary result but cannot rebase its native terminal.
    assert _history(world) == old
    assert _blocked(world)
    assert world.source.writer.publish_listing(USD) is MarketSourcePublishStatus.STALE
    assert _blocked(world)
    _read(world)
    assert not _blocked(world)
    _ended(world)


@pytest.mark.parametrize("failure", ["http", "parse", "budget"])
def test_actual_failure_keeps_history_and_closed_scope_until_another_read(failure: str) -> None:
    world = native_world()
    _serve(world)
    _read(world)
    old = _history(world)
    children = _financial_children(world)
    requests = len(world.http.requests)
    budget = world.bundle._budgets[HostKind.FUTURES]
    if failure == "http":
        world.http.on(_path(USD), response({"code": -1000, "msg": "fixture"}, status=500))
    elif failure == "parse":
        world.http.on(_path(USD), response({"symbols": "wrong-native-shape"}))
    else:
        budget.ban(1)
    with pytest.raises(MarketRestError) as caught:
        _read(world)
    if failure == "http":
        assert caught.value.fault is MarketRestFault.SERVER_ERROR
    elif failure == "parse":
        assert caught.value.fault is MarketRestFault.UNREADABLE
    else:
        assert caught.value.fault is MarketRestFault.BANNED
    assert len(world.http.requests) == requests + (failure != "budget")
    assert _history(world) == old
    assert _blocked(world)
    _same_children(world, children)
    _ended(world)
    _serve(world)
    until = budget.snapshot().banned_until_mono_ns
    if until is not None:
        world.clock.advance_ns(until - world.clock.monotonic_ns())
    _read(world)
    assert not _blocked(world)
    _ended(world)


def test_actual_cancelled_http_await_keeps_old_history_and_clears_all_terminal_context() -> None:
    world = native_world()
    _serve(world)
    _read(world)
    old = _history(world)

    async def scenario() -> None:
        world.http.arrived.clear()
        world.http.hold = asyncio.Event()
        pending = asyncio.create_task(world.bundle.market.fetch_instrument_risk(USD))
        await world.http.arrived.wait()
        assert _blocked(world)
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        world.http.hold = None

    run_async(scenario())
    assert _history(world) == old
    assert _blocked(world)
    _ended(world)
    _read(world)
    assert not _blocked(world)


@pytest.mark.parametrize("winner", ["financial", "clock", "native-quality"])
def test_real_root_winner_during_http_is_preserved_without_risk_rebase(winner: str) -> None:
    world = native_world()
    world.load()
    _serve(world)
    _read(world)
    old = _history(world)
    expected: list[tuple[object, ...]] = []
    snapshots: list[tuple[object, ...]] = []

    def answer(_request: Any) -> Any:
        if winner == "financial":
            world.financial_commit()
        elif winner == "clock":
            world.bundle.service.invalidate()
        else:
            world.hub._publisher.run_pass()
        expected.append(_financial_children(world))
        snapshots.append(world.finance())
        return response(_body(USD))

    world.http.on(_path(USD), answer)
    before = len(world.http.requests)
    returned = _read(world)
    assert len(expected) == 1
    assert len(world.http.requests) == before + 1
    assert returned.as_of_utc_ns > old.listing.as_of_utc_ns
    _same_children(world, expected[0])
    assert world.finance() == snapshots[0]
    assert _history(world) == old
    assert _blocked(world)
    _ended(world)
    _serve(world)
    _read(world)
    assert not _blocked(world)


def test_genuine_financial_root_winner_inside_final_copy_is_not_partially_overwritten(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    _serve(world)
    _read(world)
    old = _history(world)
    original = cast("Any", owner_module)._copy_market_value
    winner: list[tuple[object, ...]] = []
    snapshots: list[tuple[object, ...]] = []

    def copy(value: Any, kind: Any) -> Any:
        result = original(value, kind)
        if type(value) is _RiskListingUpdate and not winner:
            world.financial_commit()
            winner.append(_financial_children(world))
            snapshots.append(world.finance())
        return result

    with monkeypatch.context() as patch:
        patch.setattr(owner_module, "_copy_market_value", copy)
        _read(world)
    assert len(winner) == 1
    _same_children(world, winner[0])
    assert world.finance() == snapshots[0]
    assert _history(world) == old
    assert _blocked(world)
    _ended(world)


def test_overlapping_real_same_segment_reads_leave_both_candidates_consumed() -> None:
    world = native_world()
    _serve(world)
    _read(world)
    old = _history(world)

    async def scenario() -> None:
        world.http.arrived.clear()
        world.http.hold = asyncio.Event()
        gate = world.http.hold
        first = asyncio.create_task(world.bundle.market.fetch_instrument_risk(USD))
        await world.http.arrived.wait()
        world.http.hold = None
        second = await world.bundle.market.fetch_instrument_risk(USD)
        assert second.specs
        assert _blocked(world)
        # First send is still suspended on its actual original Event object.
        assert not first.done()
        gate.set()
        assert (await first).specs

    run_async(scenario())
    assert _history(world) == old
    assert _blocked(world)
    _ended(world)
    _read(world)
    assert not _blocked(world)


def test_full_segment_replacement_prunes_removed_and_skipped_but_not_other_originals() -> None:
    world = native_world()
    world.load()
    native_listing = world.capture().listings
    for venue in (USD, COIN):
        _serve(world, venue)
        _read(world, venue)
    coin = _history(world, COIN)
    before = _history(world)
    document = _body(USD)
    document["symbols"] = [row for row in document["symbols"] if row["symbol"] in {BTC, ETH}]
    victim = next(row for row in document["symbols"] if row["symbol"] == ETH)
    victim["filters"] = [row for row in victim["filters"] if row["filterType"] != "LOT_SIZE"]
    world.http.on(_path(USD), response(document))
    newer = _read(world)
    assert tuple(item.symbol for item in newer.specs) == (BTC,)
    assert newer.skipped_symbols == (ETH,)
    assert newer.spec(ETH) is None
    assert len(before.listing.specs) > len(newer.specs)
    assert _history(world, COIN) == coin
    assert world.capture().listings == native_listing
    assert world.hub.watch((BTC,)).added == (BTC,)
    assert world.hub.unwatch((BTC,)) == (BTC,)
    assert _history(world).listing == newer
    assert world.bundle.market.diagnostics().rejected_rows == 1


def test_returned_and_repeated_captured_graphs_are_detached_and_capture_reads_no_clocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    _serve(world)
    returned = _read(world)
    first, second = _history(world), _history(world)
    expected_tick = second.listing.specs[0].tick
    returned.specs[0].__dict__["tick"] = Decimal(999)
    first.listing.specs[0].__dict__["tick"] = Decimal(888)
    first.listing.__dict__["as_of_utc_ns"] = 0
    assert second.listing.specs[0].tick == expected_tick
    assert _history(world) == second
    before = len(world.http.requests)

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("historical capture must not observe a clock or fetch")

    with monkeypatch.context() as patch:
        patch.setattr(ManualClock, "now_utc_ns", forbidden)
        patch.setattr(ManualClock, "monotonic_ns", forbidden)
        patch.setattr(world.http, "send", forbidden)
        assert _history(world) == second
    assert len(world.http.requests) == before


@pytest.mark.parametrize("bad", [None, "USD_M", True, ContractVenue.BYBIT_LINEAR])
def test_invalid_segment_refuses_before_source_close_charge_or_transport(bad: Any) -> None:
    world = native_world()
    root = world.bundle.repository._capture_root()
    with pytest.raises(MarketRestError) as caught:
        _read(world, bad)
    assert caught.value.fault is MarketRestFault.REJECTED
    assert world.bundle.repository._capture_root() is root
    assert world.http.requests == []
    assert world.bundle._budgets[HostKind.FUTURES].snapshot().own_in_window == 0
    with pytest.raises((TypeError, ValueError)):
        world.source.reader.capture_risk_listing(bad)


@pytest.mark.parametrize(
    "bad",
    [
        "missing",
        "paired-missing",
        "bool",
        "tuple",
        "enum",
        "decimal",
        "extra",
        "private",
        "nested-missing",
    ],
)
def test_malformed_original_graph_from_actual_parser_is_not_repaired(
    monkeypatch: pytest.MonkeyPatch,
    bad: str,
) -> None:
    world = native_world()
    _serve(world)
    _read(world)
    old = _history(world)
    original = cast("Any", client_module).parse_instrument_risk

    def corrupt(*args: Any, **kwargs: Any) -> Any:
        parsed = original(*args, **kwargs)
        value = parsed.value
        if bad in {"missing", "paired-missing"}:
            del value.__dict__["skipped_symbols"]
            if bad == "paired-missing":
                value.__pydantic_fields_set__.discard("skipped_symbols")
        elif bad == "bool":
            value.__dict__["as_of_utc_ns"] = True
        elif bad == "tuple":
            value.__dict__["specs"] = list(value.specs)
        elif bad == "enum":
            value.__dict__["venue"] = value.venue.value
        elif bad == "decimal":
            value.specs[0].__dict__["tick"] = str(value.specs[0].tick)
        elif bad == "extra":
            value.__dict__["extra"] = 1
        elif bad == "private":
            object.__setattr__(value, "__pydantic_private__", {"hidden": 1})
        else:
            del value.specs[0].__dict__["market_step"]
        return parsed

    with monkeypatch.context() as patch:
        patch.setattr(client_module, "parse_instrument_risk", corrupt)
        with pytest.raises((TypeError, ValueError)):
            _read(world)
    assert _history(world) == old
    assert _blocked(world)
    _ended(world)


class ForeignBasis(StrEnum):
    HOST = "HOST_UTC_UNMAPPED"


@pytest.mark.parametrize("basis", [None, "HOST_UTC_UNMAPPED", True, ForeignBasis.HOST])
def test_direct_leaf_is_strict_structural_data_and_not_a_public_publish_path(basis: Any) -> None:
    world = native_world()
    _serve(world)
    listing = _read(world)
    with pytest.raises((TypeError, ValueError)):
        OwnedRiskListing(listing=listing, read_time_basis=basis)
    assert "publish_risk_listing" not in dir(world.source.writer)
    assert list(inspect.signature(BinanceMarketClient.fetch_instrument_risk).parameters) == [
        "self",
        "venue",
    ]


def test_bound_constructor_reentry_refuses_before_any_budget_callback_or_assignment() -> None:
    world = native_world()
    _serve(world)
    _read(world)
    client = world.bundle.market
    root = world.bundle.repository._capture_root()
    old = _history(world)
    state = dict(vars(client))
    diagnostics = client.diagnostics()
    callbacks: list[str] = []

    class ForbiddenBudgets(Mapping[HostKind, WeightBudget]):
        def __iter__(self) -> Iterator[HostKind]:
            callbacks.append("iter")
            raise AssertionError("bound constructor touched its new arguments")

        def __len__(self) -> int:
            callbacks.append("len")
            raise AssertionError("bound constructor touched its new arguments")

        def __getitem__(self, key: HostKind) -> WeightBudget:
            callbacks.append(str(key))
            raise AssertionError("bound constructor touched its new arguments")

    with pytest.raises(RuntimeError, match="bound"):
        BinanceMarketClient.__init__(
            client,
            cast("Any", object()),
            budgets=ForbiddenBudgets(),
            clock=cast("Any", object()),
            exchange_now=cast("Any", object()),
        )
    assert callbacks == []
    assert vars(client).keys() == state.keys()
    assert all(vars(client)[name] is value for name, value in state.items())
    assert client.diagnostics() == diagnostics
    assert world.bundle.repository._capture_root() is root
    assert _history(world) == old
    assert not _blocked(world)


def test_fabricated_invocation_cannot_close_a_scope_or_mint_an_actual_terminal() -> None:
    world = native_world()
    _serve(world)
    _read(world)
    client = world.bundle.market
    operations = client._source_operations
    root = world.bundle.repository._capture_root()
    requests = len(world.http.requests)
    fake = _ProducerInvocation(
        operations,
        client,
        _SourceFamily.RISK_LISTING,
        (USD.value,),
        "BinanceMarketClient.fetch_instrument_risk",
        operations._revision,
    )
    with pytest.raises((TypeError, ValueError, RuntimeError)):
        world.source._source_begin(fake, MarketControlKind.RISK_LISTING_REFRESH)
    assert world.bundle.repository._capture_root() is root
    assert len(world.http.requests) == requests
    assert not _blocked(world)
    _ended(world)


def test_unbound_read_suspended_during_legal_reinit_finishes_on_its_original_operations() -> None:
    world = native_world(bind=False)
    _serve(world)
    client = world.bundle.market
    old_operations = client._source_operations

    async def scenario() -> None:
        world.http.hold = asyncio.Event()
        gate = world.http.hold
        pending = asyncio.create_task(client.fetch_instrument_risk(USD))
        await world.http.arrived.wait()
        assert old_operations._active == 1
        BinanceMarketClient.__init__(
            client,
            client._client,
            budgets=client._budgets,
            clock=client._clock,
            exchange_now=client._exchange_now,
        )
        assert client._source_operations is not old_operations
        gate.set()
        assert (await pending).specs
        world.http.hold = None

    run_async(scenario())
    assert old_operations._active == 0
    assert all(not slot.active and slot.pending is None for slot in old_operations._slots.values())
    assert world.source.reader.capture_risk_listing(USD) is None
    assert _read(world).specs
    assert client._source_operations._active == 0
    # An ordinary prebind result is never imported by later native binding.
    # Build a fresh actual bridge graph rather than transplanting an old DTO.
    other = native_world(bind=False)
    _serve(other)
    _read(other)
    other.source.bind(other.hub)
    assert other.source.reader.capture_risk_listing(USD) is None
    _read(other)
    assert not _blocked(other)


@pytest.mark.parametrize(
    "method",
    ["fetch_instrument_risk", "_get", "_rows", "_whole", "raw_get", "class_whole", "class_raw_get"],
)
def test_replaced_concrete_method_closes_before_refusal_and_never_calls_substitute(
    monkeypatch: pytest.MonkeyPatch,
    method: str,
) -> None:
    world = native_world()
    _serve(world)
    _read(world)
    old = _history(world)
    original_read = world.bundle.market.fetch_instrument_risk
    calls: list[str] = []

    def substitute(*_args: Any, **_kwargs: Any) -> Any:
        calls.append(method)
        raise AssertionError("replaced method reached")

    target: Any
    if method in {"raw_get", "class_raw_get"}:
        target = (
            type(world.bundle._raw_client)
            if method == "class_raw_get"
            else world.bundle._raw_client
        )
        field = "get"
    elif method == "class_whole":
        target, field = BinanceMarketClient, "_whole"
    else:
        target, field = world.bundle.market, method
    count = len(world.http.requests)
    with monkeypatch.context() as patch:
        patch.setattr(target, field, substitute)
        with pytest.raises((TypeError, ValueError, RuntimeError)):
            run_async(original_read(USD))
    assert calls == []
    assert len(world.http.requests) == count
    assert _history(world) == old
    assert _blocked(world)
    _ended(world)


@pytest.mark.parametrize(
    "change", ["signer", "budget-object", "budget-keys", "clock", "exchange-now"]
)
def test_replaced_native_collaborator_cannot_leave_an_old_risk_scope_open(
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    world = native_world()
    _serve(world)
    _read(world)
    old = _history(world)
    count = len(world.http.requests)
    with monkeypatch.context() as patch:
        if change == "signer":
            patch.setattr(world.bundle._raw_client, "_signer", object())
        elif change.startswith("budget"):
            budgets = dict(world.bundle.market._budgets)
            if change == "budget-object":
                budgets[HostKind.FUTURES] = WeightBudget(
                    world.clock, limit_per_minute=2400, non_protect_fraction=0.9
                )
            else:
                del budgets[HostKind.FUTURES]
            patch.setattr(world.bundle.market, "_budgets", budgets)
        elif change == "clock":
            patch.setattr(world.bundle.market, "_clock", ManualClock(world.clock.now_utc_ns()))
        else:
            patch.setattr(world.bundle.market, "_exchange_now", lambda: None)
        with pytest.raises((TypeError, ValueError, RuntimeError)):
            _read(world)
    assert len(world.http.requests) == count
    assert _history(world) == old
    assert _blocked(world)
    _ended(world)


def test_identical_budget_objects_in_a_new_mapping_are_still_the_same_charge_path() -> None:
    world = native_world()
    _serve(world)
    before = world.bundle.market._budgets
    world.bundle.market._budgets = dict(before)
    assert world.bundle.market._budgets is not before
    assert _read(world).specs
    assert not _blocked(world)
    assert world.bundle._budgets[HostKind.FUTURES].snapshot().own_in_window == 1


@pytest.mark.parametrize("stage", ["last-copy", "candidate-allocation"])
@pytest.mark.parametrize(
    "change", ["raw_get", "_whole", "equal-terminal", "class_whole", "class_raw_get"]
)
def test_final_offlock_check_rejects_actual_late_binding_or_held_slot_substitution(
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    change: str,
) -> None:
    world = native_world()
    _serve(world)
    _read(world)
    old = _history(world)
    children = _financial_children(world)
    visits: list[str] = []
    repo = world.bundle.repository

    def alter() -> None:
        if visits:
            return
        assert world.source._risk_validation_slots
        assert repo._publication.acquire(blocking=False), (
            "candidate work ran under publication lock"
        )
        repo._publication.release()
        visits.append(change)
        if change == "equal-terminal":
            terminal = world.bundle.market._risk_source_terminal
            assert terminal is not None
            replacement = (terminal[0], terminal[1])
            assert replacement == terminal
            assert replacement is not terminal
            world.bundle.market._risk_source_terminal = cast("Any", replacement)
        else:
            target: Any
            if change in {"raw_get", "class_raw_get"}:
                target = (
                    type(world.bundle._raw_client)
                    if change == "class_raw_get"
                    else world.bundle._raw_client
                )
                field = "get"
            else:
                target = BinanceMarketClient if change == "class_whole" else world.bundle.market
                field = "_whole"
            patch.setattr(target, field, lambda *_args, **_kwargs: None)

    original_copy = cast("Any", owner_module)._copy_market_value
    original_candidate = owner_module._OwnedMarket

    def copy(value: Any, kind: Any) -> Any:
        result = original_copy(value, kind)
        if type(value) is _RiskListingUpdate:
            alter()
        return result

    def candidate(*args: Any, **kwargs: Any) -> Any:
        result = original_candidate(*args, **kwargs)
        if world.source._risk_validation_slots:
            alter()
        return result

    with monkeypatch.context() as patch:
        patch.setattr(
            owner_module,
            "_copy_market_value" if stage == "last-copy" else "_OwnedMarket",
            copy if stage == "last-copy" else candidate,
        )
        with pytest.raises((TypeError, ValueError, RuntimeError)):
            _read(world)
    assert visits == [change]
    assert _history(world) == old
    assert _blocked(world)
    _same_children(world, children)
    _ended(world)
    _read(world)
    assert not _blocked(world)


def test_final_native_validator_is_outside_same_lock_and_legacy_families_do_not_call_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    _serve(world)
    original = world.source._source_validate
    visits: list[object] = []

    def validate(invocation: Any) -> None:
        assert world.bundle.repository._publication.acquire(blocking=False)
        world.bundle.repository._publication.release()
        assert (
            world.source._risk_validation_slots.get(invocation)
            is world.bundle.market._risk_source_terminal
        )
        visits.append(invocation)
        original(invocation)

    with monkeypatch.context() as patch:
        patch.setattr(world.source, "_source_validate", validate)
        _read(world)
        assert len(visits) == 1
        assert run_async(world.hub._universe.read_once(USD))
        assert len(visits) == 1
    assert not _blocked(world)
    _ended(world)
