"""Actual immutable RAW operands and LocalOrderBook views; no runtime hook claim."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.domain.market_support import book_top, make_record, mark_tick
from trader.marketdata.events import NativeData, NativeDataKey, NativeDataKind, NativeFrameOrigin
from trader.marketdata.paper_capture import BookOrigin, RawPaperCollector
from trader.marketdata.state import Receipt
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import StreamHost, SymbolSnapshot
from trader_domain.market_quality import DataState, GlobalVerdict, SymbolVerdict
from trader_domain.market_source import OwnedContractPrice
from trader_domain.order_book import (
    ApplyOutcome,
    BookView,
    DepthDelta,
    DepthSnapshot,
    LocalOrderBook,
)
from trader_domain.paper_ports import PaperContractPrint
from trader_domain.stream_seam import StreamFrame
from trader_domain.trade_display import AggregateTrade
from trader_domain.venues import InstrumentKey

KEY = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
OTHER = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
AT = 100
RECEIVED = 90


def raw(symbol: str = KEY.symbol, *, at: int = AT) -> NativeData:
    frame = StreamFrame("{}", at, 1_000_000_000, 1, 2)
    origin = NativeFrameOrigin(
        frame=frame,
        receipt=Receipt.from_frame(frame),
        connection="fstream/public",
        generation=1,
        host=StreamHost.FSTREAM,
        clock=None,
    )
    return NativeData(
        key=NativeDataKey(NativeDataKind.AGGREGATE_TRADE, symbol),
        stream=f"{symbol.lower()}@aggTrade",
        value=AggregateTrade(
            symbol=symbol,
            event_ms=1000,
            trade_ms=999,
            aggregate_id=3,
            price=Decimal(100),
            quantity=Decimal(1),
            first_trade_id=5,
            last_trade_id=5,
            buyer_maker=False,
            normal_quantity=Decimal(0),
            venue_tag=1,
        ),
        origin=origin,
    )


class World:
    """Explicit original getter ports; the book output comes from LocalOrderBook."""

    def __init__(self) -> None:
        self.selected: tuple[InstrumentKey, ...] = (KEY, OTHER)
        self.key_calls = 0
        self.levels: list[tuple[str, int | None]] = []
        self.snapshots: dict[str, SymbolSnapshot] = {}
        self.books: dict[str, LocalOrderBook] = {}
        self.contracts: dict[InstrumentKey, PaperContractPrint] = {}
        self.verdicts: dict[str, SymbolVerdict] = {}
        self.book_origins: dict[InstrumentKey, BookOrigin] = {}
        self.native: dict[tuple[InstrumentKey, NativeDataKind], NativeData] = {}
        self.contract_origins: dict[InstrumentKey, OwnedContractPrice] = {}
        self.book_error: RuntimeError | None = None
        for key in self.selected:
            self.add(key)

    def add(self, key: InstrumentKey) -> None:
        record = make_record(symbol=key.symbol, pair=key.symbol)
        original = DepthSnapshot(
            9,
            1000,
            999,
            ((Decimal(100), Decimal(2)), (Decimal(99), Decimal(3))),
            ((Decimal(101), Decimal(2)), (Decimal(102), Decimal(3))),
            2,
        )
        book = LocalOrderBook(key.symbol, 8, 1)
        book.load_snapshot(original)
        view = book.view(None)
        assert view is not None
        self.books[key.symbol] = book
        self.snapshots[key.symbol] = SymbolSnapshot(
            record=record,
            top=book_top(
                symbol=key.symbol,
                bid=Decimal(100),
                ask=Decimal(101),
                update_id=view.last_update_id,
                event_ms=1000,
                tx_ms=999,
            ),
            top_received_mono_ns=RECEIVED,
            mark=mark_tick(symbol=key.symbol, mark=Decimal(100), event_ms=1000),
            mark_received_mono_ns=RECEIVED,
            book_state=view.state,
            book_last_update_id=view.last_update_id,
        )
        self.contracts[key] = PaperContractPrint(
            key=key,
            price=Decimal(100),
            event_ms=1000,
            received_mono_ns=RECEIVED,
        )
        self.verdicts[key.symbol] = SymbolVerdict(
            symbol=key.symbol,
            family=record.family,
            session_group=record.session_group,
            state=DataState.FRESH,
            own_state=DataState.FRESH,
            excluded=False,
            provisional=False,
            inputs=(),
            reasons=(),
            gate_open=True,
            ntc_codes=(),
            as_of_mono_ns=RECEIVED,
            book_judged=True,
        )
        self.book_origins[key] = BookOrigin(
            key=key,
            book_version=view.version,
            last_update_id=view.last_update_id,
            receipt=Receipt(80, 990_000_000),
            serving_visible_at_mono_ns=85,
            connection=None,
            generation=None,
            original=original,
        )

    def keys(self) -> tuple[InstrumentKey, ...]:
        self.key_calls += 1
        return self.selected

    def symbol(self, symbol: str) -> SymbolSnapshot | None:
        return self.snapshots.get(symbol)

    def symbols(self, family: ContractFamily | None) -> tuple[str, ...]:
        return tuple(
            name
            for name, value in self.snapshots.items()
            if family is None or value.record.family is family
        )

    def book(self, symbol: str, levels: int | None) -> BookView | None:
        self.levels.append((symbol, levels))
        if self.book_error is not None:
            raise self.book_error
        book = self.books.get(symbol)
        return None if book is None else book.view(levels)

    def verdict(self, symbol: str) -> SymbolVerdict:
        return self.verdicts[symbol]

    def global_verdict(self) -> GlobalVerdict:
        raise AssertionError("the collector does not read or invent a global quality decision")

    def latest(self, key: InstrumentKey) -> PaperContractPrint | None:
        return self.contracts.get(key)

    def book_origin(self, key: InstrumentKey, book: BookView) -> BookOrigin | None:
        del book
        return self.book_origins.get(key)

    def native_origin(self, key: InstrumentKey, kind: NativeDataKind) -> NativeData | None:
        return self.native.get((key, kind))

    def contract_origin(self, key: InstrumentKey) -> OwnedContractPrice | None:
        return self.contract_origins.get(key)

    def collector(self, *, max_keys: int = 2) -> RawPaperCollector:
        return RawPaperCollector(self, self, self.keys, max_keys=max_keys, origins=self)


def test_all_engine_keys_freeze_before_later_mutation_without_restamping_raw() -> None:
    world = World()
    original = raw()
    captured = world.collector().capture(original)
    assert world.key_calls == 1
    assert set(captured.inputs) == {KEY, OTHER}
    assert captured.raw is original
    assert captured.raw.origin.clock is None
    assert isinstance(captured.raw.value, AggregateTrade)
    assert captured.raw.value.normal_quantity == 0
    old_snapshot, old_book, old_contract, old_quality = captured.inputs[KEY]
    assert old_book is not None
    world.selected = (OTHER,)
    world.snapshots[KEY.symbol] = replace(
        world.snapshots[KEY.symbol], mark=mark_tick(symbol=KEY.symbol, mark=Decimal(200))
    )
    outcome = world.books[KEY.symbol].apply(
        DepthDelta(KEY.symbol, 10, 10, 9, 1001, 1000, ((Decimal(100), Decimal(1)),), ())
    )
    assert outcome is ApplyOutcome.APPLIED
    world.contracts.clear()
    assert captured.inputs[KEY] == (old_snapshot, old_book, old_contract, old_quality)
    assert old_book.bids[0][1] == 2
    with pytest.raises(TypeError):
        captured.inputs[KEY] = (None, None, None, None)  # type: ignore[index]
    assert captured.errors == ()


def test_full_owned_view_keeps_real_frontiers_without_claiming_complete_exchange_depth() -> None:
    world = World()
    captured = world.collector().capture(raw())
    book = captured.inputs[KEY][1]
    assert book == world.books[KEY.symbol].view(None)
    assert book is not None
    assert len(book.bids) == len(book.asks) == 2
    assert not book.complete_bid
    assert not book.complete_ask
    assert book.bid_frontier == Decimal(99)
    assert book.ask_frontier == Decimal(102)
    assert world.levels == [(KEY.symbol, None), (OTHER.symbol, None)]


@pytest.mark.parametrize("part", ["mark", "top", "contract", "book_receipt", "book_visible"])
def test_source_facts_after_original_raw_receipt_are_explicitly_missing(part: str) -> None:
    world = World()
    if part == "mark":
        world.snapshots[KEY.symbol] = replace(
            world.snapshots[KEY.symbol], mark_received_mono_ns=AT + 1
        )
    elif part == "top":
        world.snapshots[KEY.symbol] = replace(
            world.snapshots[KEY.symbol], top_received_mono_ns=AT + 1
        )
    elif part == "contract":
        world.contracts[KEY] = PaperContractPrint(
            key=KEY,
            price=Decimal(100),
            event_ms=1000,
            received_mono_ns=AT + 1,
        )
    elif part == "book_receipt":
        world.book_origins[KEY] = replace(
            world.book_origins[KEY],
            receipt=Receipt(AT + 1, 1_000_000_001),
            serving_visible_at_mono_ns=AT + 2,
        )
    else:
        world.book_origins[KEY] = replace(
            world.book_origins[KEY],
            serving_visible_at_mono_ns=AT + 1,
        )
    captured = world.collector().capture(raw())
    index = 0 if part in {"mark", "top"} else 2 if part == "contract" else 1
    assert captured.inputs[KEY][index] is None
    assert all(value is not None for value in captured.inputs[OTHER])
    assert captured.raw.origin.receipt.mono_ns == AT


@pytest.mark.parametrize("fault", ["receipt", "visible", "version", "last_id", "key", "order"])
def test_missing_or_mismatched_book_coordinate_never_falls_back_to_latest(fault: str) -> None:
    world = World()
    origin = world.book_origins[KEY]
    if fault == "receipt":
        origin = replace(origin, receipt=None)
    elif fault == "visible":
        origin = replace(origin, serving_visible_at_mono_ns=None)
    elif fault == "version":
        origin = replace(origin, book_version=origin.book_version + 1)
    elif fault == "last_id":
        origin = replace(origin, last_update_id=origin.last_update_id + 1)
    elif fault == "key":
        origin = replace(origin, key=OTHER)
    else:
        origin = replace(origin, serving_visible_at_mono_ns=79)
    world.book_origins[KEY] = origin
    captured = world.collector().capture(raw())
    assert captured.inputs[KEY][1] is None
    assert captured.origins[KEY].book == origin
    assert captured.inputs[KEY][0] is not None


def test_absent_optional_native_origins_do_not_gate_original_stamped_dtos_or_rest() -> None:
    world = World()
    world.snapshots[KEY.symbol] = replace(world.snapshots[KEY.symbol])
    value = world.contracts[KEY]
    world.contracts[KEY] = PaperContractPrint.model_validate(value.model_dump(), strict=True)
    world.book_origins[KEY] = replace(world.book_origins[KEY], original=None)
    captured = world.collector().capture(raw())
    assert all(value is not None for value in captured.inputs[KEY])
    assert captured.origins[KEY].mark is None
    assert captured.origins[KEY].top is None
    assert captured.origins[KEY].contract is None
    book_origin = captured.origins[KEY].book
    assert book_origin is not None
    assert book_origin.connection is None


def test_later_quality_assessment_is_not_relabelled_as_new_market_data() -> None:
    world = World()
    quality = replace(world.verdicts[KEY.symbol], as_of_mono_ns=AT + 20)
    world.verdicts[KEY.symbol] = quality
    captured = world.collector().capture(raw())
    assert captured.inputs[KEY][3] is quality
    assert all(value is not None for value in captured.inputs[KEY])


def test_optional_native_audit_requires_value_stamp_and_source_join_only() -> None:
    world = World()
    snapshot = world.snapshots[KEY.symbol]
    origin = raw(at=RECEIVED).origin
    for kind, value in (
        (NativeDataKind.MARK, snapshot.mark),
        (NativeDataKind.BOOK_TOP, snapshot.top),
    ):
        assert value is not None
        world.native[KEY, kind] = NativeData(
            key=NativeDataKey(kind, KEY.symbol), stream="original", value=value, origin=origin
        )
    world.contract_origins[KEY] = OwnedContractPrice(
        key=KEY,
        price=Decimal(100),
        event_ms=1000,
        received_mono_ns=RECEIVED,
        received_utc_ns=1_000_000_000,
        open_time_ms=0,
        closed=False,
    )
    captured = world.collector().capture(raw())
    assert captured.origins[KEY].mark == world.native[KEY, NativeDataKind.MARK]
    assert captured.origins[KEY].top == world.native[KEY, NativeDataKind.BOOK_TOP]
    assert captured.origins[KEY].contract == world.contract_origins[KEY]
    world.native[KEY, NativeDataKind.MARK] = replace(
        world.native[KEY, NativeDataKind.MARK],
        value=mark_tick(symbol=KEY.symbol, mark=Decimal(200)),
    )
    world.contract_origins[KEY] = replace(
        world.contract_origins[KEY], received_mono_ns=RECEIVED - 1
    )
    changed = world.collector().capture(raw())
    assert changed.origins[KEY].mark is None
    assert changed.origins[KEY].contract is None
    assert all(value is not None for value in changed.inputs[KEY])


def test_missing_key_and_reader_failure_keep_raw_and_actual_diagnostic() -> None:
    world = World()
    error = RuntimeError("book reader unavailable")
    world.book_error = error
    world.snapshots.pop(OTHER.symbol)
    world.contracts.pop(OTHER)
    original = raw()
    captured = world.collector().capture(original)
    assert captured.raw is original
    assert captured.inputs[KEY][1] is None
    assert captured.inputs[OTHER][:3] == (None, None, None)
    assert len(captured.errors) == 2
    assert all(item.read == "book" and item.error is error for item in captured.errors)


def test_unknown_legacy_book_origin_is_missing_without_new_clock_or_depth_proxy() -> None:
    world = World()
    collector = RawPaperCollector(world, world, world.keys, max_keys=2, origins=None)
    captured = collector.capture(raw())
    assert captured.inputs[KEY][1] is None
    assert captured.inputs[KEY][0] is world.snapshots[KEY.symbol]
    assert captured.inputs[KEY][2] is world.contracts[KEY]
    assert captured.origins[KEY].book is None


def test_scope_over_allocation_is_explicit_without_partial_capture_or_raw_loss() -> None:
    world = World()
    original = raw()
    captured = world.collector(max_keys=1).capture(original)
    assert captured.raw is original
    assert not captured.inputs
    assert not captured.origins
    assert world.levels == []
    assert len(captured.errors) == 1
    assert captured.errors[0].key is None
    assert captured.errors[0].read == "keys"
    assert isinstance(captured.errors[0].error, ValueError)


def test_original_objects_for_another_key_are_missing_without_dto_reconstruction() -> None:
    world = World()
    world.snapshots[KEY.symbol] = world.snapshots[OTHER.symbol]
    world.contracts[KEY] = world.contracts[OTHER]
    world.verdicts[KEY.symbol] = world.verdicts[OTHER.symbol]
    captured = world.collector().capture(raw())
    snapshot, book, contract, quality = captured.inputs[KEY]
    assert snapshot is None
    assert contract is None
    assert quality is None
    assert book == world.books[KEY.symbol].view(None)
    assert all(value is not None for value in captured.inputs[OTHER])
