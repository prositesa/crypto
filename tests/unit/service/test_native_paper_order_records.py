"""Actual native owner/origin controls; approved ENTRY/TX2 integration stays OPEN."""

from __future__ import annotations

import asyncio
import faulthandler
import json
import linecache
import sys
import threading
from contextlib import asynccontextmanager, contextmanager, suppress
from dataclasses import dataclass, field, replace
from decimal import Decimal
from functools import partial
from itertools import pairwise
from types import FunctionType, GetSetDescriptorType, MemberDescriptorType
from typing import TYPE_CHECKING, cast
from unittest.mock import patch

import pytest
from pydantic import BaseModel, TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_market.rest_support import raw_body
from tests.unit.binance_market.support import load_mark_arrays
from tests.unit.binance_read.fake_exchange import Recorded, Reply, json_reply
from tests.unit.ctl import test_market_loopback_hub as controlled_peer
from tests.unit.risk import test_native_paper_prepared_entry as prepared_cases
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.service import test_native_paper_fresh_bootstrap as original_bootstrap
from tests.unit.service import test_native_paper_read_data as read_cases
from trader.adapters.base.transport import HttpResponse
from trader.adapters.base.transport.faults import TransportFault
from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.market_client import BinanceMarketClient, ExchangeNow
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.paper.market import PaperMarket
from trader.adapters.paper.venue import PaperVenue
from trader.admin.ctl import market_source as original_market_source
from trader.admin.ctl.market_real_wiring import AsyncioWaiter
from trader.admin.ctl.risk_wiring import HubRiskInputs
from trader.admin.ctl.virtual_account import policy_terms_from_settings, risk_release_sha256
from trader.config.keys import REGISTERED_KEYS
from trader.execution import dispatch as original_dispatch
from trader.execution.dispatch import send_window
from trader.execution.engine import ExecEngine, ExecStatus, ExecTiming
from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader.marketdata.candle_store import CandleStore, HistoryMerge
from trader.marketdata.history import PagingWorker, SeriesJob
from trader.marketdata.publisher import VerdictPublisher
from trader.risk import market_source as copy_callers
from trader.risk import native_paper as native_module
from trader.risk.engine import RiskEngine, retry_observation
from trader.risk.inputs import (
    GuardSources,
    MarketQuote,
    NativeStageAUnavailable,
    OwnedInstruments,
    RepositoryClock,
    RiskCollector,
    SyntheticBrackets,
    VenueSources,
)
from trader.risk.market_source import OwnedMarketController
from trader.risk.memory_store import EvaluationRequest
from trader.risk.paper_leverage import PaperLeverageBound
from trader.store.audit_db import AuditLog
from trader.store.repos.events import read_events
from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND, PaperRiskEvent
from trader.sys.power.boot import read_boot_id
from trader.sys.service.paper_contract_prices import NativePaperContractPrices
from trader.sys.service.paper_entry import NativePaperEntryAdmission
from trader.sys.service.paper_entry_publication import NativePaperEntryPublication
from trader.sys.service.paper_execution import observation_current, observation_facts_max_age_ns
from trader.sys.service.paper_funding import NativePaperFunding
from trader.sys.service.paper_order_records import NativePaperOrderRecords
from trader.sys.service.paper_plans import NativePaperPlans
from trader_domain import market_source as copy_values
from trader_domain.candles import Candle, Timeframe, parse_timeframe
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import LocalAction, LocalEvidence, OrderState
from trader_domain.market_models import BookTop, HubQuoteStatistics24hRead, KlineBar, KlinePage
from trader_domain.market_ports import (
    BookTopEvent,
    MarketRestError,
    MarketRestFault,
    MarkPriceEvents,
)
from trader_domain.market_quality import BookPolicy, QualityPolicy, SymbolVerdict
from trader_domain.market_source import (
    MarketSourcePublishStatus,
    _copy_market_value,
    _SourceOperations,
)
from trader_domain.paper_financial import native_paper_projection
from trader_domain.paper_ports import PaperSaved, encode_state
from trader_domain.risk_inputs import (
    DEPTH_BAND_FRACTION,
    FundingSample,
    GlobalQuality,
    GuardOrigin,
    NativePaperSourceV2,
    OperatingFacts,
    ReconciliationStatus,
    VenueOperatingFacts,
    VolumeSample,
    depth_sample,
)
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_limits import LimitSetStatus, RiskLimitSet
from trader_domain.risk_records import plain_object
from trader_domain.risk_reservations import ReservationItem, ReservationPhase
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterator, Mapping
    from types import CodeType, FrameType
    from typing import NoReturn

    from tests.contract.stream.scripted_server import ScriptedPeer
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.marketdata.session import MarketHub
    from trader.risk.inputs import _Read
    from trader.store.connection import WriterConnection
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader_domain.guard_wire import CanaryFacts, CeilingView, GuardFacts
    from trader_domain.risk_inputs import AccountState, CanaryOtherVenues, PaperAccountState
    from trader_domain.venues import InstrumentKey

native_financial_case = prepared_cases.financial_case
initial_inputs = read_cases.initial_inputs


def test_original_restore_and_retained_read_install_the_complete_machine(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    assert RiskBook.PAPER.value == "PAPER"
    assert PAPER_RISK_EVENT_KIND == "PAPER_RISK_PUBLICATION_V2"

    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            _runtime,
            repository,
            _risk,
            _intent,
        ):
            before = repository.machine_snapshot()
            assert before.risk_digest == repository._digest
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            source = await repository.capture_source_async(snapshot.stamp)
            current = repository.machine_snapshot()
            assert current.publication_id == source.risk_publication_id
            assert current.risk_digest == repository._digest
            assert current.dispatches == before.dispatches
            assert current.orders == before.orders
            assert current.dispatch_states == before.dispatch_states
            assert not repository._works
            assert not repository._closed

    asyncio.run(scenario())


@dataclass
class _ScriptedM78Cycle:
    """Controlled TOOL lifecycle DATA; no provider, approval or production AAL."""

    phases: tuple[str, ...] = ("CREATED",)
    intent: TradeIntent | None = None
    malformed: bool = False

    def parse(self, document: bytes) -> TradeIntent:
        assert self.phases == ("CREATED",)
        try:
            parsed = TradeIntent.model_validate_json(document, strict=True)
        except ValueError:
            self.malformed = True
            self.phases += ("INVALID",)
            raise
        self.intent = parsed
        self.phases += ("VALIDATED",)
        return parsed

    def begin(self) -> None:
        assert self.phases == ("CREATED", "VALIDATED")
        assert self.intent is not None
        assert not self.malformed
        self.phases += ("RUNNING",)

    def finish(self) -> None:
        assert self.phases == ("CREATED", "VALIDATED", "RUNNING")
        self.phases += ("COMPLETED",)

    def operating(self, now: int, *, db_ok: bool, audit_ok: bool) -> OperatingFacts:
        # This describes the actually parsed/running scripted cycle. It does not
        # claim an AI provider, native receipt or production health producer.
        return OperatingFacts(
            as_of_utc_ns=now,
            ai_available=self.phases == ("CREATED", "VALIDATED", "RUNNING"),
            db_ok=db_ok,
            audit_ok=audit_ok,
            malformed_ai_response=self.malformed,
        )


async def _actual_scripted_health(active: read_cases._Active) -> tuple[bool, bool]:
    case = active.case
    publication = case.paper._configuration_publication
    assert publication is not None

    def inspect(writer: object) -> tuple[bool, bool]:
        from trader.store.connection import WriterConnection  # noqa: PLC0415 -- Actual native Writer callback only.

        assert type(writer) is WriterConnection
        assert writer is case.paper.owner._writer
        assert not writer.transaction_active
        checked = writer.query("PRAGMA quick_check")
        audit = AuditLog(writer, case.paper.owner.clock).verify()
        committed = writer.query(
            "SELECT event_id,audit_seq FROM event_outbox WHERE event_id=?",
            (publication.event_id,),
        )
        assert len(committed) == 1
        assert committed[0][0] == publication.event_id
        sequence = committed[0][1]
        assert type(sequence) is int
        assert 0 < sequence <= audit.sequence
        return checked == [("ok",)], audit.sequence > 0

    return await case.paper.owner.run(inspect)


def test_controlled_script_lifecycle_uses_actual_committed_store_health(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            cycle = _ScriptedM78Cycle()
            intent = on_book(entry_case(), RiskBook.PAPER)[0]
            parsed = cycle.parse(canonical_bytes(plain_object(intent)))
            assert parsed == intent
            cycle.begin()
            db_ok, audit_ok = await _actual_scripted_health(active)
            assert db_ok
            assert audit_ok
            now = RepositoryClock(active.case.owner).now_utc_ns()
            assert now is not None
            observed = cycle.operating(now, db_ok=db_ok, audit_ok=audit_ok)
            assert observed.ai_available is True
            assert observed.db_ok is True
            assert observed.audit_ok is True
            assert observed.malformed_ai_response is False
            assert active.case.owner.lookup(EvaluationRequest(parsed)) is None
            cycle.finish()
            assert cycle.operating(now, db_ok=db_ok, audit_ok=audit_ok).ai_available is False
            assert cycle.phases == ("CREATED", "VALIDATED", "RUNNING", "COMPLETED")

    asyncio.run(scenario())


def test_actual_native_financial_root_cannot_supply_legacy_virtual_stage_a_keys(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Causal prerequisite control, not approved-entry/StageA acceptance."""

    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            repository = active.case.owner
            before = repository._capture_root()
            assert before.books[RiskBook.PAPER].virtual is None
            intent = on_book(entry_case(), RiskBook.PAPER)[0]
            with pytest.raises(NativeStageAUnavailable, match="native account is not initialized"):
                original_market_source._required_keys(before, intent)
            assert repository._capture_root() is before
            assert repository.lookup(EvaluationRequest(intent)) is None
            assert not repository._works

    asyncio.run(scenario())


@contextmanager
def _cancel_original_write_after_tx2() -> Iterator[list[int]]:
    """Observe one original dispatch boundary; no VenueWrites method is replaced."""
    original = original_dispatch._write
    code = original.__code__
    task = asyncio.current_task()
    assert task is not None
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    unused = tuple(index for index, owner in enumerate(before) if owner is None)
    assert unused, "the diagnostic never takes another user's monitoring tool"
    tool = unused[0]
    calls: list[int] = []

    def entered(actual: CodeType, offset: int) -> None:
        assert actual is code
        assert asyncio.current_task() is task
        calls.append(offset)
        assert len(calls) == 1, "the original handoff must never retry"
        raise asyncio.CancelledError

    monitor.use_tool_id(tool, "controlled-paper-post-tx2-cancel")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield calls
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert original_dispatch._write is original
        assert original.__code__ is code
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


_DECLARED_WATCHED = (
    ("BTCUSDT", 1),
    ("ETHUSDT", 1),
    ("XAUUSDT", 1),
    ("BTCUSDT_261225", 1),
    ("BTCUSDC", 1),
    ("BTCUSD_PERP", 2),
)
"""Every key the controlled native run keeps a local book and candles for (symbol, venue tag).

The owner's BTCUSDT plus the hub's default reference set by role while ``book.watch_symbols``
is empty (BTC and ETH perpetuals, gold, the BTC quarterly, BTCUSDC, the COIN-M BTC perpetual).
Measured on DIAG-P5-SIMPLIFY-T3-A: depth and kline requests arrived for each of them. A request
for any other symbol still fails its route; the declared universe and keys are unchanged.
"""


@dataclass(frozen=True, slots=True)
class _DeclaredPricePath:
    """One reproducible synthetic candle path per watched key; BTC keeps its original numbers.

    REST history and the kline stream both come from ``bar``, so the stream bar and the REST
    bar of the same minute are identical and every wider frame is the sum of its minutes.
    ``contract`` (COIN-M only) makes ``q`` the base-asset volume of ``volume`` contracts.
    """

    base: Decimal
    unit: Decimal
    volume: Decimal
    contract: Decimal | None = None

    def bar(self, opened: int, minutes: int) -> tuple[str, str, str, str, str, str, int, str, str]:
        minute = opened // 60_000
        price = self.base + 30 * self.unit
        quote = (
            self.volume * price
            if self.contract is None
            else (self.volume * self.contract / price).quantize(Decimal("0.00000001"))
        )
        return (
            format(self.base + minute % 71 * self.unit, "f"),
            format(self.base + 80 * self.unit, "f"),
            format(self.base - 10 * self.unit, "f"),
            format(self.base + (minute + minutes - 1) % 71 * self.unit, "f"),
            format(self.volume * minutes, "f"),
            format(quote * minutes, "f"),
            10 * minutes,
            format(self.volume / 2 * minutes, "f"),
            format(quote / 2 * minutes, "f"),
        )


def _declared_watched_terms() -> dict[tuple[str, int], tuple[Decimal, Decimal | None]]:
    """Captured tick size and COIN-M contract size of every watched key."""
    terms: dict[tuple[str, int], tuple[Decimal, Decimal | None]] = {}
    for label, tag in (("fapi", 1), ("dapi", 2)):
        records = cast(
            "list[dict[str, object]]",
            json.loads(raw_body(f"exchange_info_{label}.json"))["symbols"],
        )
        for record in records:
            key = (cast("str", record["symbol"]), tag)
            if key not in _DECLARED_WATCHED:
                continue
            filters = cast("list[dict[str, object]]", record["filters"])
            price_filter = next(row for row in filters if row["filterType"] == "PRICE_FILTER")
            tick = Decimal(cast("str", price_filter["tickSize"]))
            contract = None if tag == 1 else Decimal(str(record["contractSize"]))
            assert tick > 0
            assert contract is None or contract > 0
            terms[key] = tick, contract
    assert set(terms) == set(_DECLARED_WATCHED)
    return terms


def _declared_price_paths(
    universe: dict[tuple[str, int], tuple[dict[str, object], dict[str, object]]],
) -> dict[tuple[str, int], _DeclaredPricePath]:
    """BTC's original path; every other watched key moves on its own tick grid near its top."""
    paths = {("BTCUSDT", 1): _DeclaredPricePath(Decimal(82750), Decimal(1), Decimal(10))}
    for key, (tick, contract) in _declared_watched_terms().items():
        if key == ("BTCUSDT", 1):
            continue
        unit = tick * 10
        bid = Decimal(cast("str", universe[key][0]["b"]))
        base = (bid // unit) * unit - 13 * unit
        assert base - 10 * unit > 0
        paths[key] = _DeclaredPricePath(base, unit, Decimal(10), contract)
    return paths


@contextmanager
def _declared_history_peer(initial: InitialInputs) -> Iterator[list[tuple[str, int, int]]]:
    """Controlled historical business DATA delivered by the real loopback HTTP peer.

    Original HTTP, parser, budgets, CandleKeeper and native Source issuance stay
    in place. No add_history/mark_bootstrapped or StageA replacement is used.
    Every watched key gets its own path on its own host; ``pages`` keeps BTC's pages.
    """
    rig, _streams, _settings, _store = initial
    hosts = ((rig.futures, "/fapi/v1/klines", 1), (rig.coin_m, "/dapi/v1/klines", 2))
    originals = {path: fake.routes[path] for fake, path, _tag in hosts}
    tags = {path: tag for _fake, path, tag in hosts}
    paths = _declared_price_paths(_declared_universe_payloads(rig.futures.server_time_ms()))
    pages: list[tuple[str, int, int]] = []

    def history(message: Recorded) -> Reply:
        assert message.method == "GET"
        key = (message.query["symbol"], tags[message.path])
        assert key in paths
        path = paths[key]
        frame = parse_timeframe(message.query["interval"])
        assert frame is not None
        width = frame.milliseconds
        limit = int(message.query["limit"])
        assert 0 < limit <= 1500
        end = int(message.query.get("endTime", str(rig.futures.server_time_ms())))
        last = (end // width - (0 if "endTime" in message.query else 1)) * width
        first = last - (limit - 1) * width
        assert first >= 0
        rows: list[list[int | str]] = []
        for opened in range(first, last + width, width):
            # Explicit reproducible peer price path, not a native market fact
            # until the actual original ingestion publishes it.
            opening, high, low, closing, volume, quote, trades, taker, taker_quote = path.bar(
                opened, width // 60_000
            )
            rows.append(
                [
                    opened,
                    opening,
                    high,
                    low,
                    closing,
                    volume,
                    opened + width - 1,
                    quote,
                    trades,
                    taker,
                    taker_quote,
                    "0",
                ]
            )
        if key == ("BTCUSDT", 1):
            pages.append((frame.value, first, last))
        return json_reply(rows)

    for fake, path, _tag in hosts:
        fake.route(path, history)
    try:
        yield pages
    finally:
        for fake, path, _tag in hosts:
            fake.route(path, originals[path])
            assert fake.routes[path] is originals[path]


def _declared_universe_payloads(
    anchor_ms: int,
) -> dict[tuple[str, int], tuple[dict[str, object], dict[str, object]]]:
    """NEW synthetic peer DATA, using each declared contract's captured mark/tick.

    BTC's already proven wire/REST recipe is supplied by the existing peer. The
    other sixty quotes use captured minimum-lot quote liquidity (no order-size
    change) in a coherent synthetic market, not captured current
    receipts, capital, order quantity, or financial/operating permission.
    """
    marks: dict[tuple[str, int], dict[str, object]] = {}
    for wire in load_mark_arrays().values():
        for mark in cast("list[dict[str, object]]", json.loads(wire)["data"]):
            marks[cast("str", mark["s"]), cast("int", mark["st"])] = mark
    result: dict[tuple[str, int], tuple[dict[str, object], dict[str, object]]] = {}
    active: set[tuple[str, int]] = set()
    for label, tag in (("fapi", 1), ("dapi", 2)):
        records = cast(
            "list[dict[str, object]]",
            json.loads(raw_body(f"exchange_info_{label}.json"))["symbols"],
        )
        for record in records:
            if record.get("status", record.get("contractStatus")) != "TRADING":
                continue
            symbol = cast("str", record["symbol"])
            active.add((symbol, tag))
            if (symbol, tag) == ("BTCUSDT", 1):
                continue
            captured = marks[symbol, tag]
            filters = cast("list[dict[str, object]]", record["filters"])
            price_filter = next(row for row in filters if row["filterType"] == "PRICE_FILTER")
            lot = next(row for row in filters if row["filterType"] == "LOT_SIZE")
            tick = Decimal(cast("str", price_filter["tickSize"]))
            price = Decimal(cast("str", captured["p"]))
            bid, quantity = (price // tick) * tick, cast("str", lot["minQty"])
            ask = bid + tick
            assert Decimal(quantity) > 0
            assert Decimal(cast("str", price_filter["minPrice"])) <= bid < ask
            assert bid > 0
            assert ask <= Decimal(cast("str", price_filter["maxPrice"]))
            next_funding = cast("int", captured["T"])
            captured_at = cast("int", captured["E"])
            assert not next_funding or next_funding > captured_at
            top: dict[str, object] = {
                "e": "bookTicker",
                "s": symbol,
                "ps": record["pair"],
                "st": tag,
                "u": captured_at,
                "b": format(bid, "f"),
                "a": format(ask, "f"),
                "B": quantity,
                "A": quantity,
                "E": anchor_ms,
                "T": anchor_ms,
            }
            mark = {
                **captured,
                "E": anchor_ms,
                "T": 0 if not next_funding else anchor_ms + next_funding - captured_at,
            }
            result[symbol, tag] = top, mark
    assert len(active) == 61
    assert len(result) == 60
    return result


def _expanded_universe_frames(
    wires: list[str],
    now_ms: int,
    counter: int,
    universe: dict[tuple[str, int], tuple[dict[str, object], dict[str, object]]],
    *,
    now_mono_ns: int,
    due: dict[str, int],
) -> list[str]:
    """Fresh peer DATA at each topic's real cadence; ``due`` belongs to one connection.

    The peer's original 0.2 s control/depth/kline loop stays intact. Only these
    named market topics are due-gated; no old payload is retained or restamped.
    """
    output: list[str] = []
    for wire in wires:
        document = cast("dict[str, object]", json.loads(wire))
        name = cast("str", document["stream"])
        interval = None
        if name == "!bookTicker":
            interval = 5 * NS_PER_S
        elif name == "!markPrice@arr@1s" or name.endswith("@markPrice@1s"):
            interval = NS_PER_S
        elif name == "!markPrice@arr":
            interval = 3 * NS_PER_S
        if interval is not None:
            previous = due.get(name)
            if previous is not None and now_mono_ns < previous:
                continue
            due[name] = now_mono_ns + interval
        output.append(wire)
        if name == "!bookTicker":
            output.extend(
                json.dumps(
                    {
                        "stream": name,
                        "data": {
                            **top,
                            "u": cast("int", top["u"]) + counter,
                            "E": now_ms,
                            "T": now_ms,
                        },
                    }
                )
                for top, _mark in universe.values()
            )
        elif name in ("!markPrice@arr@1s", "!markPrice@arr"):
            original = cast("list[dict[str, object]]", document["data"])
            assert {(row["s"], row["st"]) for row in original} == {("BTCUSDT", 1)}
            document["data"] = [
                *original,
                *({**mark, "E": now_ms} for _top, mark in universe.values()),
            ]
            output[-1] = json.dumps(document)
    return output


def _declared_universe_rest_rows(
    originals: list[dict[str, object]],
    universe: dict[tuple[str, int], tuple[dict[str, object], dict[str, object]]],
    tag: int,
    kind: str,
    counter: int,
    now_ms: int,
) -> list[dict[str, object]]:
    """Same synthetic prices/ids for actual existing REST proofs; BTC is untouched."""
    assert kind in ("top", "mark")
    replacements: dict[str, dict[str, object]] = {}
    for (symbol, venue), (top, mark) in universe.items():
        if venue != tag:
            continue
        replacements[symbol] = (
            {
                "symbol": symbol,
                "pair": top["ps"],
                "bidPrice": top["b"],
                "bidQty": top["B"],
                "askPrice": top["a"],
                "askQty": top["A"],
                "time": now_ms,
                "lastUpdateId": cast("int", top["u"]) + counter,
            }
            if kind == "top"
            else {
                "symbol": symbol,
                "pair": top["ps"],
                "markPrice": mark["p"],
                "indexPrice": mark["i"],
                "estimatedSettlePrice": mark["P"],
                "lastFundingRate": mark["r"],
                "nextFundingTime": mark["T"],
                "time": now_ms,
            }
        )
    rows = [replacements.pop(cast("str", row["symbol"]), row) for row in originals]
    rows.extend(replacements.values())
    return rows


def _declared_universe_bulk_route(
    initial: InitialInputs,
    label: str,
    tag: int,
    kind: str,
    universe: dict[tuple[str, int], tuple[dict[str, object], dict[str, object]]],
    wire_counter: list[int],
) -> Callable[[Recorded], Reply]:
    rig = initial[0]
    name = "book_tickers" if kind == "top" else "premium_index"
    originals = cast("list[dict[str, object]]", json.loads(raw_body(f"{name}_{label}.json")))

    def reply(message: Recorded) -> Reply:
        assert message.method == "GET"
        now_ms = rig.futures.server_time_ms()
        return json_reply(
            _declared_universe_rest_rows(originals, universe, tag, kind, wire_counter[0], now_ms)
        )

    return reply


def _check_declared_universe_wire(
    wires: list[str],
    universe: dict[tuple[str, int], tuple[dict[str, object], dict[str, object]]],
) -> None:
    decoded = [BinanceStreamDecoder().decode(wire) for wire in wires]
    tops = [row for row in decoded if type(row) is BookTopEvent]
    arrays = [row for row in decoded if type(row) is MarkPriceEvents]
    expected = {("BTCUSDT", 1), *universe}
    assert len(tops) == 61
    assert len(arrays) == 1
    assert {(row.top.symbol, row.top.venue_tag) for row in tops} == expected
    assert {(row.symbol, row.venue_tag) for row in arrays[0].ticks} == expected
    assert len(arrays[0].ticks) == 61


@contextmanager
def _declared_quote_statistics_peer(initial: InitialInputs) -> Iterator[None]:
    """Declared statistics of the same peer price/quote-volume path, not a Source DTO."""
    rig = initial[0]
    path = "/fapi/v1/ticker/24hr"
    previous = rig.futures.routes.get(path)
    universe = _declared_universe_payloads(rig.futures.server_time_ms())

    def statistics(message: Recorded) -> Reply:
        assert message.method == "GET"
        assert message.query in ({"symbol": "BTCUSDT"}, {})
        closed = rig.futures.server_time_ms()
        btc: dict[str, object] = {
            "symbol": "BTCUSDT",
            "quoteVolume": str(827800 * 24 * 60),
            "lastPrice": str(82750 + closed // 60_000 % 71),
            "openTime": closed - 24 * 60 * 60 * 1000,
            "closeTime": closed,
        }
        if message.query:
            return json_reply(btc)
        # The optional display owner uses the same public endpoint without a symbol.
        # Its actual response is an array with the full ticker schema, not the
        # five-field single-symbol statistics object used by the risk collector.
        prices = {"BTCUSDT": cast("str", btc["lastPrice"])}
        prices.update(
            (symbol, cast("str", mark["p"]))
            for (symbol, tag), (_top, mark) in universe.items()
            if tag == 1
        )
        rows: list[dict[str, object]] = []
        for symbol, price in prices.items():
            rows.append(
                {
                    **btc,
                    "symbol": symbol,
                    "priceChange": "0",
                    "priceChangePercent": "0",
                    "weightedAvgPrice": price,
                    "lastPrice": price,
                    "lastQty": "10",
                    "openPrice": price,
                    "highPrice": price,
                    "lowPrice": price,
                    "volume": str(10 * 24 * 60),
                    "quoteVolume": (
                        btc["quoteVolume"]
                        if symbol == "BTCUSDT"
                        else format(Decimal(price) * (10 * 24 * 60), "f")
                    ),
                    "firstId": 1,
                    "lastId": 24 * 60,
                    "count": 24 * 60,
                }
            )
        return json_reply(rows)

    rig.futures.route(path, statistics)
    try:
        yield
    finally:
        if previous is None:
            rig.futures.routes.pop(path)
            assert path not in rig.futures.routes
        else:
            rig.futures.route(path, previous)
            assert rig.futures.routes[path] is previous


@dataclass(slots=True)
class _DeclaredNativeBook:
    """One stable synthetic exchange book; IDs are not reception/permission stamps.

    The REST snapshot, the diff stream, the symbol's bookTicker, its aggregate row and its
    REST bookTicker proof all share ``baseline + revision`` and the same top.
    """

    baseline: int
    bid: tuple[str, str]
    ask: tuple[str, str]
    snapshot: dict[str, object]
    path: _DeclaredPricePath
    symbol: str = "BTCUSDT"
    pair: str = "BTCUSDT"
    tag: int = 1
    revision: int = 0
    previous_depth: int = 0

    @property
    def topics(self) -> tuple[str, str, str]:
        lower = self.symbol.lower()
        return f"{lower}@bookTicker", f"{lower}@depth@100ms", f"{lower}@kline_1m"

    def top(self, now_ms: int) -> dict[str, object]:
        return {
            "e": "bookTicker",
            "u": self.baseline + self.revision,
            "s": self.symbol,
            "ps": self.pair,
            "b": self.bid[0],
            "B": self.bid[1],
            "a": self.ask[0],
            "A": self.ask[1],
            "T": now_ms,
            "E": now_ms,
            "st": self.tag,
        }

    def depth_update(self, now_ms: int) -> dict[str, object]:
        return {
            "e": "depthUpdate",
            "E": now_ms,
            "T": now_ms,
            "s": self.symbol,
            "ps": self.pair,
            "U": self.baseline + self.previous_depth + 1,
            "u": self.baseline + self.revision,
            "pu": self.baseline + self.previous_depth,
            "b": [],
            "a": [],
            "st": self.tag,
        }

    def kline(self, now_ms: int, counter: int) -> dict[str, object]:
        """The stream's kline: the current minute's forming bar (``x`` false), as the exchange
        pushes it during the minute, alternating with the previous minute's closed bar.

        The forming bar's close-so-far is the raw 1m contract price PaperMarket reads; a stream
        that only repeated the closed bar REST history already holds never published one. Both
        bars come from ``path.bar``, so a forming bar equals the closed bar of its minute later.
        """
        forming = counter % 2 == 1
        opened = (now_ms // 60_000 - (0 if forming else 1)) * 60_000
        opening, high, low, closing, volume, quote, trades, taker, taker_quote = self.path.bar(
            opened, 1
        )
        return {
            "e": "kline",
            "E": now_ms,
            "s": self.symbol,
            "st": self.tag,
            "k": {
                "t": opened,
                "T": opened + 60_000 - 1,
                "s": self.symbol,
                "i": "1m",
                "f": 1,
                "L": trades,
                "o": opening,
                "c": closing,
                "h": high,
                "l": low,
                "v": volume,
                "n": trades,
                "x": not forming,
                "q": quote,
                "V": taker,
                "Q": taker_quote,
                "B": "0",
            },
        }


def _declared_native_book(
    captured: dict[str, object], path: _DeclaredPricePath
) -> _DeclaredNativeBook:
    tops = json.loads(raw_body("book_tickers_fapi.json"))
    btc = next(row for row in tops if row["symbol"] == "BTCUSDT")
    baseline = max(int(cast("int", captured["lastUpdateId"])), int(btc["lastUpdateId"])) + 1
    bids = cast("list[list[str]]", captured["bids"])
    asks = cast("list[list[str]]", captured["asks"])
    return _DeclaredNativeBook(
        baseline, (bids[0][0], bids[0][1]), (asks[0][0], asks[0][1]), captured, path
    )


def _declared_watched_book(
    top: dict[str, object], tick: Decimal, path: _DeclaredPricePath
) -> _DeclaredNativeBook:
    """A NEW synthetic book at one watched key's declared universe top (same prices/quantity).

    As many levels per side as the captured BTC snapshot, one tick apart, so the snapshot top
    is exactly the bookTicker top. COIN-M snapshots name their symbol and pair like the
    captured COIN-M answer; USD-M snapshots do not, like the captured BTC answer.
    """
    symbol, pair, tag = cast("str", top["s"]), cast("str", top["ps"]), cast("int", top["st"])
    quantity = cast("str", top["B"])
    assert top["A"] == quantity
    bid, ask = Decimal(cast("str", top["b"])), Decimal(cast("str", top["a"]))
    levels = 100
    assert bid - (levels - 1) * tick > 0
    sides: dict[str, object] = {
        "bids": [[format(bid - index * tick, "f"), quantity] for index in range(levels)],
        "asks": [[format(ask + index * tick, "f"), quantity] for index in range(levels)],
    }
    snapshot = sides if tag == 1 else {"symbol": symbol, "pair": pair, **sides}
    return _DeclaredNativeBook(
        cast("int", top["u"]) + 1,
        (cast("str", top["b"]), quantity),
        (cast("str", top["a"]), quantity),
        snapshot,
        path,
        symbol,
        pair,
        tag,
    )


def _declared_watched_books(
    universe: dict[tuple[str, int], tuple[dict[str, object], dict[str, object]]],
) -> dict[tuple[str, int], _DeclaredNativeBook]:
    paths = _declared_price_paths(universe)
    terms = _declared_watched_terms()
    captured = json.loads(raw_body("depth_btcusdt_l100.json"))
    books = {("BTCUSDT", 1): _declared_native_book(captured, paths["BTCUSDT", 1])}
    for key in _DECLARED_WATCHED[1:]:
        books[key] = _declared_watched_book(universe[key][0], terms[key][0], paths[key])
    assert tuple(books) == _DECLARED_WATCHED
    return books


def _declared_peer_quiet(active: read_cases._Active) -> bool:
    return active.case.peer_quiet[0] or not active.case.peer_emitting[0]


@dataclass(slots=True)
class _DeclaredNativePeer:
    """Peer DATA sequencing/cadence only; all delivery still uses the original sockets."""

    active: read_cases._Active
    books: dict[tuple[str, int], _DeclaredNativeBook]
    universe: dict[tuple[str, int], tuple[dict[str, object], dict[str, object]]]
    original_frames: Callable[[list[str], int, dict[str, int]], list[str]]
    wire_counter: int = 0
    clock: SystemClock = field(default_factory=SystemClock)
    sockets: dict[int, tuple[dict[str, int], dict[str, int]]] = field(default_factory=dict)

    def aggregate_tops(
        self, wire: str, now_ms: int, now_mono_ns: int, due: dict[str, int]
    ) -> list[str]:
        # One event per symbol per five seconds, staggered on this actual socket.
        # Aggregate canary continuity is a declared fixture model, not a promise
        # about exchange arrivals. A paused socket does not replay old payloads.
        top = cast("dict[str, object]", json.loads(wire)["data"])
        epoch = due.setdefault("top_epoch", now_mono_ns)
        resumed = due.pop("top_resumed", None)
        rows = (top, *(row for row, _mark in self.universe.values()))
        output: list[str] = []
        for index, row in enumerate(rows):
            key = f"top:{index}"
            phase = index * 5 * NS_PER_S // len(rows)
            if resumed is not None:
                due[key] = max(due.get(key, 0), resumed + phase)
            deadline = due.setdefault(key, epoch + phase)
            if now_mono_ns < deadline:
                continue
            due[key] = now_mono_ns + 5 * NS_PER_S
            book = self.books.get((cast("str", row["s"]), cast("int", row["st"])))
            update_id = (
                book.baseline + book.revision
                if book is not None
                else cast("int", row["u"]) + self.wire_counter
            )
            output.append(
                json.dumps(
                    {
                        "stream": "!bookTicker",
                        "data": {**row, "u": update_id, "E": now_ms, "T": now_ms},
                    }
                )
            )
        return output

    def expand_frames(
        self, wires: list[str], now_ms: int, now_mono_ns: int, due: dict[str, int]
    ) -> list[str]:
        output: list[str] = []
        for wire in wires:
            if json.loads(wire)["stream"] == "!bookTicker":
                output.extend(self.aggregate_tops(wire, now_ms, now_mono_ns, due))
            else:
                output.extend(
                    _expanded_universe_frames(
                        [wire],
                        now_ms,
                        self.wire_counter,
                        self.universe,
                        now_mono_ns=now_mono_ns,
                        due=due,
                    )
                )
        return output

    def frames(self, names: list[str], now_ms: int, counters: dict[str, int]) -> list[str]:
        _identity, due = self.sockets.setdefault(id(counters), (counters, {}))
        quiet = _declared_peer_quiet(self.active)
        for book in self.books.values():
            book.previous_depth = due.get(f"depth_last:{book.symbol}", 0)
            ticker, depth, _kline = book.topics
            if not quiet and any(name in names for name in ("!bookTicker", ticker, depth)):
                book.revision += 1
        before = counters.get("!bookTicker", 0)
        wires = self.original_frames(names, now_ms, counters)
        self.wire_counter += counters.get("!bookTicker", 0) - before
        for book in self.books.values():
            if not quiet and book.topics[1] in names:
                due[f"depth_last:{book.symbol}"] = book.revision
        now_mono_ns = self.clock.monotonic_ns()
        if quiet:
            due["top_quiet"] = 1
        elif due.pop("top_quiet", 0):
            due["top_resumed"] = now_mono_ns
        return self.expand_frames(wires, now_ms, now_mono_ns, due)


def _declared_native_bulk_route(
    initial: InitialInputs, label: str, tag: int, kind: str, peer: _DeclaredNativePeer
) -> Callable[[Recorded], Reply]:
    rig = initial[0]
    name = "book_tickers" if kind == "top" else "premium_index"
    originals = cast("list[dict[str, object]]", json.loads(raw_body(f"{name}_{label}.json")))

    def reply(message: Recorded) -> Reply:
        assert message.method == "GET"
        now_ms = rig.futures.server_time_ms()
        rows = _declared_universe_rest_rows(
            originals, peer.universe, tag, kind, peer.wire_counter, now_ms
        )
        if kind == "top":
            proofs: list[dict[str, object]] = []
            for row in rows:
                book = peer.books.get((cast("str", row["symbol"]), tag))
                if book is None:
                    proofs.append(row)
                    continue
                top = book.top(now_ms)
                proofs.append(
                    {
                        **row,
                        "bidPrice": top["b"],
                        "bidQty": top["B"],
                        "askPrice": top["a"],
                        "askQty": top["A"],
                        "time": now_ms,
                        "lastUpdateId": top["u"],
                    }
                )
            rows = proofs
        return json_reply(rows)

    return reply


def _declared_native_depth_route(
    initial: InitialInputs,
    books: dict[tuple[str, int], _DeclaredNativeBook],
    tags: dict[str, int],
) -> Callable[[Recorded], Reply]:
    rig = initial[0]

    def depth(message: Recorded) -> Reply:
        assert message.method == "GET"
        key = (message.query["symbol"], tags[message.path])
        assert key in books
        book = books[key]
        # Current declared snapshot of THIS synthetic stable book; these are
        # not refreshed timestamps on any captured/native receipt.
        now = rig.futures.server_time_ms()
        return json_reply(
            {
                **book.snapshot,
                "lastUpdateId": book.baseline + book.revision,
                "E": now,
                "T": now,
            }
        )

    return depth


def _declared_native_frame(
    active: read_cases._Active,
    books: dict[tuple[str, int], _DeclaredNativeBook],
    original_frame: Callable[[str, int, int], str | None],
) -> Callable[[str, int, int], str | None]:
    """BTC's aggregate top plus each watched book's own bookTicker, diff and kline topics."""
    topics: dict[str, tuple[str, _DeclaredNativeBook]] = {
        "!bookTicker": ("top", books["BTCUSDT", 1])
    }
    for book in books.values():
        ticker, update, kline = book.topics
        topics |= {ticker: ("top", book), update: ("depth", book), kline: ("kline", book)}

    def frame(name: str, now_ms: int, counter: int) -> str | None:
        selected = topics.get(name)
        if selected is None:
            return original_frame(name, now_ms, counter)
        if _declared_peer_quiet(active):
            return None
        kind, book = selected
        if kind == "top":
            data = book.top(now_ms)
        elif kind == "depth":
            data = book.depth_update(now_ms)
        else:
            data = book.kline(now_ms, counter)
        return json.dumps({"stream": name, "data": data})

    return frame


@dataclass(slots=True)
class _DeclaredNativeExchange:
    """External book DATA survives consumer restarts on the same loopback exchange."""

    universe: dict[tuple[str, int], tuple[dict[str, object], dict[str, object]]]
    books: dict[tuple[str, int], _DeclaredNativeBook]


def _declared_native_exchange(now_ms: int) -> _DeclaredNativeExchange:
    universe = _declared_universe_payloads(now_ms)
    return _DeclaredNativeExchange(universe, _declared_watched_books(universe))


@contextmanager
def _declared_native_streams(
    active: read_cases._Active,
    initial: InitialInputs,
    *,
    exchange: _DeclaredNativeExchange | None = None,
) -> Iterator[None]:
    """All sixty-one declared contracts through the original socket/parser path.

    Every watched key (``_DECLARED_WATCHED``) also gets its own book, diff stream, bookTicker
    and kline stream on its own host.
    """
    rig = initial[0]
    depth_hosts = ((rig.futures, "/fapi/v1/depth", 1), (rig.coin_m, "/dapi/v1/depth", 2))
    depth_routes = {path: fake.routes[path] for fake, path, _tag in depth_hosts}
    original_frame = controlled_peer.synthetic_frame
    original_frames = controlled_peer.synthetic_frames
    if exchange is None:
        exchange = _declared_native_exchange(rig.futures.server_time_ms())
    universe = exchange.universe
    bulk_routes = {
        (label, kind): fake.routes[f"/{label}/v1/{endpoint}"]
        for fake, label in ((rig.futures, "fapi"), (rig.coin_m, "dapi"))
        for kind, endpoint in (("top", "ticker/bookTicker"), ("mark", "premiumIndex"))
    }
    books = exchange.books
    peer = _DeclaredNativePeer(active, books, universe, original_frames)
    depth = _declared_native_depth_route(
        initial, books, {path: tag for _fake, path, tag in depth_hosts}
    )
    frame = _declared_native_frame(active, books, original_frame)

    # Schema/data preflight only: these bytes are never installed in a Store or
    # offered as a native reception. Actual delivery below remains real I/O.
    now_ms = rig.futures.server_time_ms()
    probe = [frame("!bookTicker", now_ms, 1), frame("!markPrice@arr@1s", now_ms, 1)]
    assert all(wire is not None for wire in probe)
    _check_declared_universe_wire(
        _expanded_universe_frames(
            cast("list[str]", probe), now_ms, 1, universe, now_mono_ns=0, due={}
        ),
        universe,
    )
    for fake, path, _tag in depth_hosts:
        fake.route(path, depth)
    try:
        for fake, label, tag in ((rig.futures, "fapi", 1), (rig.coin_m, "dapi", 2)):
            for kind, endpoint in (("top", "ticker/bookTicker"), ("mark", "premiumIndex")):
                fake.route(
                    f"/{label}/v1/{endpoint}",
                    _declared_native_bulk_route(initial, label, tag, kind, peer),
                )
        with (
            patch.object(controlled_peer, "synthetic_frame", frame),
            patch.object(controlled_peer, "synthetic_frames", peer.frames),
        ):
            yield
    finally:
        for fake, path, _tag in depth_hosts:
            fake.route(path, depth_routes[path])
        for fake, label in ((rig.futures, "fapi"), (rig.coin_m, "dapi")):
            for kind, endpoint in (("top", "ticker/bookTicker"), ("mark", "premiumIndex")):
                fake.route(f"/{label}/v1/{endpoint}", bulk_routes[label, kind])
                assert fake.routes[f"/{label}/v1/{endpoint}"] is bulk_routes[label, kind]
        for fake, path, _tag in depth_hosts:
            assert fake.routes[path] is depth_routes[path]
        assert controlled_peer.synthetic_frame is original_frame
        assert controlled_peer.synthetic_frames is original_frames


_COPY_CONTRIBUTOR_PROBE = False


@dataclass(slots=True)
class _OriginalHttpObservation:
    codes: dict[CodeType, str]
    started_ns: int
    in_flight_at_entry: int
    max_concurrent: int
    now_mono_ns: Callable[[], int]
    events: list[tuple[int, str, str, int]] = field(default_factory=list)
    faults: list[tuple[int, str, str, str, int]] = field(default_factory=list)
    tasks: dict[int, int] = field(default_factory=dict)
    overflow: bool = False
    costs: dict[str, tuple[int, int, int]] = field(default_factory=dict)
    cost_open: dict[CodeType, int] = field(default_factory=dict)
    cost_overlap: bool = False
    observe_cost: bool = True
    observe_copy_contributors: bool = False
    copy_kinds: tuple[tuple[type[object], str], ...] = ()
    copy_callers: tuple[tuple[CodeType, str], ...] = ()
    copy_rows: dict[tuple[str, str], tuple[int, int, int]] = field(default_factory=dict)
    copy_open: tuple[str, str, int] | None = None
    copy_unknown: bool = False
    copy_overflow: bool = False
    monitoring_masks: dict[str, object] = field(default_factory=dict)
    observe_pages: bool = False
    page_codes: dict[CodeType, str] = field(default_factory=dict)
    page_lines: dict[CodeType, dict[int, str]] = field(default_factory=dict)
    page_rows: list[dict[str, object]] = field(default_factory=list)
    page_tasks: dict[int, int] = field(default_factory=dict)
    page_fetch_frames: dict[int, int] = field(default_factory=dict)
    page_ids: dict[int, int] = field(default_factory=dict)
    page_tool: int | None = None
    page_thread: int = 0
    page_producer: CodeType | None = None
    page_shared_owned: bool = False
    page_bracket_slot: int | None = None
    page_add_frame: int | None = None
    page_unknown: bool = False
    page_overflow: bool = False

    @staticmethod
    def _page_fields(value: object, kind: type, names: tuple[str, ...]) -> dict[str, object]:
        """Read fixed native storage, never an instance/property/serializer callback."""
        if type(value) is not kind:
            raise ValueError("PAGE_DATA_KIND_UNKNOWN")
        namespace = type.__getattribute__(kind, "__dict__")
        if any(type(key) is not str for key in namespace):
            raise ValueError("PAGE_DATA_FIELDS_UNKNOWN")
        if (
            namespace.get("__getattribute__") is not None
            or namespace.get("__getattr__") is not None
        ):
            raise ValueError("PAGE_DATA_GETTER_UNKNOWN")
        if kind in (HttpResponse, MarketRestError):
            owner = BaseModel if kind is HttpResponse else BaseException
            descriptor = type.__getattribute__(owner, "__dict__").get("__dict__")
            if (
                type(descriptor) is not GetSetDescriptorType
                or descriptor.__objclass__ is not owner
                or descriptor.__name__ != "__dict__"
                or any(name in namespace for name in names)
            ):
                raise ValueError("PAGE_DATA_STORAGE_UNKNOWN")
            raw = descriptor.__get__(value, kind)
            if type(raw) is not dict or any(type(key) is not str for key in raw):
                raise ValueError("PAGE_DATA_MAPPING_UNKNOWN")
            return {name: raw[name] for name in names}
        result: dict[str, object] = {}
        for name in names:
            descriptor = namespace.get(name)
            if (
                type(descriptor) is not MemberDescriptorType
                or descriptor.__objclass__ is not kind
                or descriptor.__name__ != name
            ):
                raise ValueError("PAGE_DATA_SLOT_UNKNOWN")
            result[name] = descriptor.__get__(value, kind)
        return result

    @staticmethod
    def _page_range(
        values: object, kind: type | None, frame: object, end_ms: object
    ) -> dict[str, object]:
        widths = {
            "1m": 60000,
            "3m": 180000,
            "5m": 300000,
            "15m": 900000,
            "30m": 1800000,
            "1h": 3600000,
            "4h": 14400000,
            "1d": 86400000,
        }
        if type(frame) is not str or frame not in widths:
            raise ValueError("PAGE_FRAME_UNKNOWN")
        if type(values) is not tuple and type(values) is not list:
            raise ValueError("PAGE_ROWS_UNKNOWN")
        if len(values) > 1500:
            raise ValueError("PAGE_ROWS_UNKNOWN")
        pairs: list[tuple[int, int]] = []
        for item in values:
            if kind is None:
                if type(item) is not list or len(item) != 12:
                    raise ValueError("PAGE_JSON_ROW_UNKNOWN")
                opened, closed = item[0], item[6]
            else:
                fields = _OriginalHttpObservation._page_fields(
                    item, kind, ("open_time_ms", "close_time_ms")
                )
                opened, closed = fields["open_time_ms"], fields["close_time_ms"]
            if (
                type(opened) is not int
                or type(closed) is not int
                or not 0 <= opened <= 2**63 - 1
                or not 0 <= closed <= 2**63 - 1
            ):
                raise ValueError("PAGE_UTC_UNKNOWN")
            pairs.append((opened, closed))
        width = widths[frame]
        return {
            "count": len(pairs),
            "first2_utc_ms": tuple(pairs[:2]),
            "last2_utc_ms": tuple(pairs[-2:]),
            "min_open_ms": min((x[0] for x in pairs), default=None),
            "max_close_ms": max((x[1] for x in pairs), default=None),
            "ascending_violations": sum(b[0] <= a[0] for a, b in pairwise(pairs)),
            "gap_intervals": sum(max(0, (b[0] - a[0]) // width - 1) for a, b in pairwise(pairs)),
            "alignment_violations": sum(a % width != 0 or b != a + width - 1 for a, b in pairs),
            "close_after_requested_end": sum(b > end_ms for _, b in pairs)
            if type(end_ms) is int
            else None,
        }

    def page_configuration(self, tool: int, all_codes: dict[CodeType, str]) -> dict[CodeType, int]:
        if not self.observe_pages:
            return {}
        self.page_tool = tool
        self.page_thread = threading.get_ident()
        events = sys.monitoring.events
        # Each observed function is found by its qualified name in its class namespace and
        # registered by its current Code object; each in-function LINE event is an offset from
        # that Code's first line, checked to be a line of the Code that starts with its anchor
        # statement. A move keeps the offsets; a changed body refuses PAGE_ORIGINAL_CODE_UNKNOWN.
        specs: tuple[tuple[type, str, str, int, tuple[tuple[int, str, str], ...]], ...] = (
            (
                BinanceMarketClient,
                "fetch_klines",
                "PAGE_FETCH",
                events.PY_START | events.PY_RETURN | events.LINE,
                (
                    (
                        14,
                        "FETCH_VALIDATED",
                        "params = [(SYMBOL_PARAM, name), (INTERVAL_PARAM, frame)",
                    ),
                ),
            ),
            (
                ReadClient,
                "get",
                "PAGE_HTTP",
                events.PY_RETURN | events.LINE,
                (
                    (
                        24,
                        "HTTP_RECEIPT",
                        "return self._interpret(operation, budget, ticket, response, endpoint)",
                    ),
                ),
            ),
            (
                PagingWorker,
                "_read_page",
                "PAGE_FAULT",
                events.LINE,
                ((16, "FAULT", "failure = self._judge(error, charge, refusals, attempts)"),),
            ),
            (PagingWorker, "_store_page", "PAGE_STORE", events.PY_START | events.PY_RETURN, ()),
            (
                CandleStore,
                "add_history",
                "PAGE_ADD",
                events.PY_START | events.PY_RETURN | events.LINE,
                (
                    (
                        38,
                        "ADD_COMPLETE",
                        "self._complete_source_series(source_operation, source_changes)",
                    ),
                    (39, "ADD_RETURN", "return merge"),
                    (41, "ADD_ABORT", "self._source_operations._abort(source_operation)"),
                ),
            ),
            (_SourceOperations, "_complete", "PAGE_PUBLISH", 0, ()),
        )
        masks = {}
        for kind, name, label, mask, anchors in specs:
            function = type.__getattribute__(kind, "__dict__").get(name)
            if (
                type(function) is not FunctionType
                or function.__code__.co_qualname != f"{kind.__name__}.{name}"
            ):
                raise ValueError("PAGE_ORIGINAL_CODE_UNKNOWN")
            code = function.__code__
            code_lines = {line for _start, _end, line in code.co_lines() if line is not None}
            at: dict[int, str] = {}
            for offset, event, anchor in anchors:
                line = code.co_firstlineno + offset
                text = linecache.getline(code.co_filename, line).strip()
                if line not in code_lines or not text.startswith(anchor):
                    raise ValueError("PAGE_ORIGINAL_CODE_UNKNOWN")
                at[line] = event
            self.page_codes[code] = label
            if at:
                self.page_lines[code] = at
            if mask:
                masks[code] = mask
        producer = type.__getattribute__(CandleStore, "__dict__")["_complete_source_series"]
        if (
            type(producer) is not FunctionType
            or producer.__code__.co_qualname != "CandleStore._complete_source_series"
        ):
            raise ValueError("PAGE_ORIGINAL_PRODUCER_UNKNOWN")
        self.page_producer = producer.__code__
        all_codes.update(self.page_codes)
        return masks

    def _page_has_caller(self, frame: FrameType, label: str) -> bool:
        parent = frame.f_back
        for _ in range(8):
            if parent is None:
                return False
            if self.page_codes.get(parent.f_code) == label:
                return True
            parent = parent.f_back
        return False

    def _page_fetch_matches(self, frame: FrameType) -> bool:
        task = asyncio.current_task()
        expected = self.page_fetch_frames.get(0 if task is None else id(task))
        parent: FrameType | None = frame
        for _ in range(8):
            if parent is None:
                return False
            if self.page_codes.get(parent.f_code) == "PAGE_FETCH":
                return id(parent) == expected
            parent = parent.f_back
        return False

    def _page_current(self) -> tuple[int, dict[str, object]] | None:
        if threading.get_ident() != self.page_thread:
            self.page_unknown = True
            return None
        task = asyncio.current_task()
        slot = self.page_tasks.get(0 if task is None else id(task))
        if slot is None:
            return None
        row = self.page_rows[slot]
        row["task_ordinal"] = self.tasks.get(0 if task is None else id(task))
        return slot, row

    def _page_new(self, frame: FrameType) -> None:
        task = asyncio.current_task()
        if task is None:
            self.page_unknown = True
            return
        local = frame.f_locals
        if not self._page_has_caller(frame, "PAGE_FAULT"):
            return
        if id(task) in self.page_fetch_frames:
            self.page_unknown = True
            return
        if len(self.page_rows) == 32:
            self.page_overflow = True
            self.page_tasks.pop(id(task), None)
            return
        values = {name: local[name] for name in ("symbol", "timeframe", "limit", "end_ms")}
        if (
            type(values["symbol"]) is not str
            or not 0 < len(values["symbol"]) <= 64
            or not values["symbol"].isascii()
            or not values["symbol"].isprintable()
            or type(values["timeframe"]) is not str
            or not 0 < len(values["timeframe"]) <= 4
            or type(values["limit"]) is not int
            or not 0 < values["limit"] <= 1500
            or (
                values["end_ms"] is not None
                and (type(values["end_ms"]) is not int or not 0 <= values["end_ms"] <= 2**63 - 1)
            )
        ):
            raise ValueError("PAGE_REQUEST_UNKNOWN")
        self.page_tasks[id(task)] = len(self.page_rows)
        self.page_fetch_frames[id(task)] = id(frame)
        self.page_rows.append(
            {
                "slot": len(self.page_rows) + 1,
                "task_ordinal": self.tasks.get(id(task)),
                "request": values,
            }
        )
        return

    def _page_start(self, code: CodeType, frame: FrameType) -> None:
        label, local = self.page_codes[code], frame.f_locals
        if label == "PAGE_FETCH":
            self._page_new(frame)
            return
        current = self._page_current()
        if current is None:
            return
        slot, row = current
        if label == "PAGE_STORE":
            page = local["page"]
            if type(page) is not KlinePage or self.page_ids.get(id(page)) != slot:
                raise ValueError("PAGE_IDENTITY_JOIN_UNKNOWN")
            job = self._page_fields(local["job"], SeriesJob, ("symbol", "timeframe"))
            if type(job["symbol"]) is not str or type(job["timeframe"]) is not Timeframe:
                raise ValueError("PAGE_JOB_UNKNOWN")
            request = row["request"]
            assert type(request) is dict
            end = local["end_ms"]
            if end is not None and type(end) is not int:
                raise ValueError("PAGE_STORE_END_UNKNOWN")
            if (
                job["symbol"] != request["symbol"]
                or str.__str__(job["timeframe"]) != request["timeframe"]
                or end != request["end_ms"]
            ):
                raise ValueError("PAGE_STORE_COORDINATES_UNKNOWN")
            row["store_request"] = {
                "symbol": job["symbol"],
                "frame": str.__str__(job["timeframe"]),
                "end_ms": end,
            }
        elif label == "PAGE_ADD":
            caller = frame.f_back
            if caller is None or self.page_codes.get(caller.f_code) != "PAGE_STORE":
                return
            if self.page_add_frame is not None:
                self.page_unknown = True
                return
            self.page_add_frame = id(frame)
            request = row["request"]
            assert type(request) is dict
            row["add_input"] = self._page_range(
                local["candles"], Candle, request["timeframe"], request["end_ms"]
            )

    def _page_return(self, code: CodeType, frame: FrameType, value: object) -> None:
        current = self._page_current()
        if current is None:
            return
        slot, row = current
        label = self.page_codes[code]
        request = row["request"]
        assert type(request) is dict
        if label == "PAGE_FETCH":
            fields = self._page_fields(
                value, KlinePage, ("bars", "end_ms", "fetched_utc_ns", "forming_dropped")
            )
            if (
                type(fields["fetched_utc_ns"]) is not int
                or not 0 <= fields["fetched_utc_ns"] <= 2**63 - 1
                or type(fields["forming_dropped"]) is not bool
                or (fields["end_ms"] is not None and type(fields["end_ms"]) is not int)
            ):
                raise ValueError("PAGE_RESULT_UNKNOWN")
            row["kline_page"] = {
                "end_ms": fields["end_ms"],
                "fetched_utc_ns": fields["fetched_utc_ns"],
                "forming_dropped": fields["forming_dropped"],
                **self._page_range(
                    fields["bars"], KlineBar, request["timeframe"], request["end_ms"]
                ),
            }
            if id(value) in self.page_ids:
                raise ValueError("PAGE_REUSED_ID_UNKNOWN")
            self.page_ids[id(value)] = slot
            task = asyncio.current_task()
            self.page_fetch_frames.pop(0 if task is None else id(task), None)
        elif label == "PAGE_HTTP":
            row["decoded_json"] = self._page_range(
                value, None, request["timeframe"], request["end_ms"]
            )
        elif label == "PAGE_STORE":
            if value is not None and (type(value) is not int or not 0 <= value <= 1500):
                raise ValueError("PAGE_STORE_RETURN_UNKNOWN")
            row["store_return"] = value
        elif label == "PAGE_ADD" and id(frame) == self.page_add_frame:
            fields = self._page_fields(
                value, HistoryMerge, ("added", "unchanged", "replaced", "refused", "trimmed")
            )
            if any(type(item) is not int or not 0 <= item <= 2**63 - 1 for item in fields.values()):
                raise ValueError("PAGE_MERGE_UNKNOWN")
            row["history_merge"] = fields
            self.page_bracket(enable=False)
            self.page_add_frame = None
        elif label == "PAGE_PUBLISH":
            caller = frame.f_back
            if (
                self.page_bracket_slot != slot
                or caller is None
                or caller.f_code is not self.page_producer
                or caller.f_back is None
                or id(caller.f_back) != self.page_add_frame
                or type(value) is not MarketSourcePublishStatus
            ):
                self.page_unknown = True
                return
            row["publication"] = str.__str__(value)

    def page_bracket(self, *, enable: bool) -> None:
        assert self.page_tool is not None
        code = next(code for code, label in self.page_codes.items() if label == "PAGE_PUBLISH")
        if enable:
            if self.page_shared_owned or sys.monitoring.get_local_events(self.page_tool, code):
                self.page_unknown = True
                return
            current = self._page_current()
            if current is None:
                return
            sys.monitoring.set_local_events(self.page_tool, code, sys.monitoring.events.PY_RETURN)
            self.page_shared_owned = True
            self.page_bracket_slot = current[0]
        elif self.page_shared_owned:
            sys.monitoring.set_local_events(self.page_tool, code, 0)
            self.page_shared_owned = False
            self.page_bracket_slot = None

    def _page_fault(self, local: Mapping[str, object]) -> dict[str, object]:
        fields = self._page_fields(local["error"], MarketRestError, ("fault",))
        if type(fields["fault"]) is not MarketRestFault:
            raise ValueError("PAGE_FAULT_KIND_UNKNOWN")
        refusals, attempts = local["refusals"], local["attempts"]
        if type(refusals) is not int or type(attempts) is not int:
            raise ValueError("PAGE_ATTEMPT_UNKNOWN")
        return {"kind": str.__str__(fields["fault"]), "refusals": refusals, "attempts": attempts}

    def _page_line(self, code: CodeType, line: int, frame: FrameType) -> None:
        current = self._page_current()
        if current is None:
            return
        _slot, row = current
        label, local = self.page_codes[code], frame.f_locals
        event = self.page_lines.get(code, {}).get(line)
        if label == "PAGE_FETCH" and event == "FETCH_VALIDATED":
            fields = self._page_fields(local["now"], ExchangeNow, ("now_ms", "uncertainty_ms"))
            if any(
                type(value) is not int or not 0 <= value <= 2**63 - 1 for value in fields.values()
            ):
                raise ValueError("PAGE_EXCHANGE_TIME_UNKNOWN")
            row["pre_request_exchange"] = fields
            name, interval, until = local["name"], local["frame"], local["until"]
            limit = local["limit"]
            request = row["request"]
            assert type(request) is dict
            validated = {"symbol": name, "timeframe": interval, "limit": limit, "end_ms": until}
            if (
                type(name) is not str
                or type(interval) is not str
                or type(limit) is not int
                or (until is not None and type(until) is not int)
                or validated != request
            ):
                raise ValueError("PAGE_VALIDATED_QUERY_UNKNOWN")
            row["validated_request"] = validated
        elif label == "PAGE_HTTP" and event == "HTTP_RECEIPT":
            fields = self._page_fields(
                local["response"], HttpResponse, ("status", "body", "elapsed_ms")
            )
            if (
                type(fields["status"]) is not int
                or not 100 <= fields["status"] <= 599
                or type(fields["body"]) is not bytes
                or type(fields["elapsed_ms"]) is not int
                or not 0 <= fields["elapsed_ms"] <= 2**63 - 1
            ):
                raise ValueError("PAGE_HTTP_RECEIPT_UNKNOWN")
            row["http_receipt"] = {
                "status": fields["status"],
                "body_bytes": len(fields["body"]),
                "elapsed_ms": fields["elapsed_ms"],
            }
        elif label == "PAGE_FAULT" and event == "FAULT":
            row["fault"] = self._page_fault(local)
            task = asyncio.current_task()
            self.page_fetch_frames.pop(0 if task is None else id(task), None)
        elif label == "PAGE_ADD" and id(frame) == self.page_add_frame:
            if event == "ADD_COMPLETE":
                self.page_bracket(enable=True)
            elif event in ("ADD_RETURN", "ADD_ABORT"):
                self.page_bracket(enable=False)
                if event == "ADD_ABORT":
                    self.page_add_frame = None

    def page_event(self, edge: str, code: CodeType, frame: FrameType, value: object = None) -> None:
        """Original Code first; only fixed scalar projections survive this callback."""
        if (
            code not in self.page_codes
            or frame.f_code is not code
            or threading.get_ident() != self.page_thread
        ):
            self.page_unknown = True
            return
        label = self.page_codes[code]
        if (
            label == "PAGE_HTTP" or (label == "PAGE_FETCH" and edge != "START")
        ) and not self._page_fetch_matches(frame):
            return
        try:
            if edge == "START":
                self._page_start(code, frame)
            elif edge == "RETURN":
                self._page_return(code, frame, value)
            elif edge == "LINE":
                self._page_line(code, cast("int", value), frame)
        except (KeyError, RuntimeError, TypeError, ValueError):
            self.page_unknown = True
            if self.page_shared_owned:
                self.page_bracket(enable=False)

    def page_line(self, code: CodeType, line: int) -> None:
        if line in self.page_lines.get(code, {}):
            self.page_event("LINE", code, sys._getframe(1), line)

    def page_retire(self) -> None:
        if self.page_shared_owned:
            self.page_bracket(enable=False)
        self.page_add_frame = None
        self.page_fetch_frames.clear()

    def page_data(self) -> dict[str, object]:
        complete = bool(self.page_rows) and all(
            type(row.get("task_ordinal")) is int
            and all(
                name in row
                for name in (
                    "validated_request",
                    "pre_request_exchange",
                    "http_receipt",
                    "decoded_json",
                    "kline_page",
                    "store_request",
                    "add_input",
                    "history_merge",
                    "publication",
                    "store_return",
                )
            )
            for row in self.page_rows
        )
        return {
            "enabled": self.observe_pages,
            "grade": "UNMEASURED"
            if not self.observe_pages
            else "COMPLETE_TO_SNAPSHOT"
            if complete and not self.page_unknown and not self.page_overflow
            else "UNKNOWN",
            "overflow": self.page_overflow,
            "unsupported_or_ambiguous": self.page_unknown,
            "rows": self.page_rows if self.observe_pages else None,
            "shared_mask_open_at_snapshot": self.page_shared_owned,
        }

    def configure_copy_contributors(self, enabled: bool) -> _OriginalHttpObservation:
        self.observe_copy_contributors = enabled
        if not enabled:
            return self
        assert self.observe_cost
        self.copy_kinds = (
            (copy_values.MarketSourceFrame, "FRAME"),
            (copy_values.OwnedRiskListing, "RISK_LISTING"),
            (copy_values.OwnedContractPrice, "CONTRACT_PRICE"),
            (BookPolicy, "BOOK_POLICY"),
            (QualityPolicy, "QUALITY_POLICY"),
            (BookTop, "BOOK_TOP"),
            (copy_values._ListingUpdate, "LISTING_UPDATE"),
            (copy_values._RiskListingUpdate, "RISK_LISTING_UPDATE"),
            (copy_values._ScheduleUpdate, "SCHEDULE_UPDATE"),
            (copy_values._InstrumentUpdate, "INSTRUMENT_UPDATE"),
            (copy_values._ConnectionUpdate, "CONNECTION_UPDATE"),
            (copy_values._BookUpdate, "BOOK_UPDATE"),
            (copy_values._SeriesUpdate, "SERIES_UPDATE"),
            (copy_values._SeriesContractPriceUpdate, "CONTRACT_PRICE_UPDATE"),
            (copy_values._WatchUpdate, "WATCH_UPDATE"),
            (copy_values._SeriesBindingUpdate, "SERIES_BINDING_UPDATE"),
            (copy_values._QualityUpdate, "QUALITY_UPDATE"),
            (copy_values._InvalidationUpdate, "INVALIDATION_UPDATE"),
        )
        self.copy_callers = (
            (copy_callers._initial.__code__, "ROOT_INITIAL"),
            (OwnedMarketController.capture_risk_listing.__code__, "RISK_LISTING_CAPTURE"),
            (OwnedMarketController._publish.__code__, "ROOT_PUBLISH"),
            (
                original_market_source.BinanceMarketSource._capture_native_quality_raw.__code__,
                "QUALITY_RAW",
            ),
            (original_market_source._nq_proofs.__code__, "QUALITY_PROOFS"),
            (OwnedInstruments.instrument.__code__, "INSTRUMENT_READ"),
            (copy_values._series_with_contract_price.__code__, "SERIES_PRICE"),
        )
        return self

    def copy_begin(self, code: CodeType, frame: FrameType) -> None:
        """Fixed entry locals become labels only; no frame or value escapes this call."""
        if frame.f_code is not code or self.copy_open is not None:
            self.copy_unknown = True
            return
        local, caller = frame.f_locals, frame.f_back
        kind, value = local.get("kind"), local.get("value")
        kind_label = next((label for original, label in self.copy_kinds if kind is original), None)
        caller_label = next(
            (
                label
                for original, label in self.copy_callers
                if caller is not None and caller.f_code is original
            ),
            None,
        )
        if kind_label is None or caller_label is None or type(value) is not kind:
            self.copy_unknown = True
            return
        self.copy_open = kind_label, caller_label, self.now_mono_ns()

    def copy_end(self) -> None:
        opened, self.copy_open = self.copy_open, None
        if opened is None:
            self.copy_unknown = True
            return
        kind, caller, started = opened
        key = kind, caller
        if key not in self.copy_rows and len(self.copy_rows) >= 64:
            self.copy_overflow = True
            return
        count, total, maximum = self.copy_rows.get(key, (0, 0, 0))
        elapsed = self.now_mono_ns() - started
        self.copy_rows[key] = count + 1, total + elapsed, max(maximum, elapsed)

    def copy_data(self) -> dict[str, object]:
        counted = sum(row[0] for row in self.copy_rows.values())
        expected = self.costs.get("COST_TYPED_COPY", (0, 0, 0))[0]
        return {
            "enabled": self.observe_copy_contributors,
            "grade": "UNMEASURED"
            if not self.observe_copy_contributors
            else "UNKNOWN"
            if self.copy_unknown
            or self.copy_overflow
            or self.copy_open is not None
            or counted != expected
            else "COMPLETE_TO_SNAPSHOT_OVERHEAD_UNQUALIFIED",
            "unknown": self.copy_unknown,
            "overflow": self.copy_overflow,
            "open_at_snapshot": self.copy_open is not None,
            "counted_returns": counted,
            "existing_typed_copy_returns": expected,
            "rows": tuple(
                (kind, caller, count, total, maximum)
                for (kind, caller), (count, total, maximum) in sorted(self.copy_rows.items())
            )
            if self.observe_copy_contributors
            else None,
        }

    def record_cost(self, edge: str, code: CodeType) -> None:
        now = self.now_mono_ns()
        if edge == "START":
            if code in self.cost_open:
                self.cost_overlap = True
            else:
                self.cost_open[code] = now
            return
        started = self.cost_open.pop(code, None)
        if started is None:
            self.cost_overlap = True
            return
        elapsed = now - started
        name = self.codes[code]
        count, total, maximum = self.costs.get(name, (0, 0, 0))
        self.costs[name] = count + 1, total + elapsed, max(maximum, elapsed)

    def record(self, edge: str, code: CodeType, value: object = None) -> None:
        if self.codes[code].startswith("COST_"):
            self.record_cost(edge, code)
            return
        task = asyncio.current_task()
        identity = 0 if task is None else id(task)
        ordinal = self.tasks.get(identity)
        if ordinal is None:
            if len(self.tasks) == 32:
                self.overflow = True
                return
            ordinal = self.tasks[identity] = len(self.tasks) + 1
        elapsed = self.now_mono_ns() - self.started_ns
        if len(self.events) < 128:
            self.events.append((ordinal, self.codes[code], edge, elapsed))
        else:
            self.overflow = True
        if self.codes[code] == "FAULT" and type(value) is TransportFault:
            if len(self.faults) < 16:
                self.faults.append(
                    (
                        ordinal,
                        value.phase.value,
                        value.fault_class.value,
                        value.reason.value,
                        elapsed,
                    )
                )
            else:
                self.overflow = True

    def begin(self, code: CodeType, _offset: int) -> None:
        if code in self.page_codes:
            self.page_event("START", code, sys._getframe(1))
            return
        if self.observe_copy_contributors and self.codes[code] == "COST_TYPED_COPY":
            self.copy_begin(code, sys._getframe(1))
        self.record("START", code)

    def returned(self, code: CodeType, _offset: int, value: object) -> None:
        if code in self.page_codes:
            self.page_event("RETURN", code, sys._getframe(1), value)
            return
        if self.observe_copy_contributors and self.codes[code] == "COST_TYPED_COPY":
            self.copy_end()
        self.record("RETURN", code, value)

    def data(self) -> dict[str, object]:
        return {
            "events": self.events,
            "faults": self.faults,
            "overflow": self.overflow,
            "in_flight_at_entry": self.in_flight_at_entry,
            "max_concurrent": self.max_concurrent,
            "cost_observer_enabled": self.observe_cost,
            "cost_measurement": "INCLUSIVE_PREFIX_OVERHEAD_UNQUALIFIED"
            if self.observe_cost
            else "UNMEASURED",
            "cost_count_total_max_ns": self.costs if self.observe_cost else None,
            "cost_open": tuple(self.codes[code] for code in self.cost_open)
            if self.observe_cost
            else None,
            "cost_overlap": self.cost_overlap if self.observe_cost else None,
            "monitoring_masks": self.monitoring_masks,
            "page_observation": self.page_data(),
            "typed_copy_contributors": self.copy_data(),
        }


@contextmanager
def _observe_original_http(
    transport: Httpx2Transport, *, observe_cost: bool = True, observe_pages: bool = False
) -> Iterator[_OriginalHttpObservation]:
    """Fixed I/O data; cost observation is test DATA, never a runtime decision."""
    codes = {
        Httpx2Transport._guarded.__code__: "GUARDED",
        Httpx2Transport._exchange.__code__: "EXCHANGE",
        Httpx2Transport._send_on.__code__: "SEND_ON",
        Httpx2Transport._collect.__code__: "COLLECT",
        Httpx2Transport._to_fault.__code__: "FAULT",
    }
    cost_codes = {
        VerdictPublisher.run_pass.__code__: "COST_QUALITY_PASS",
        OwnedMarketController._publish.__code__: "COST_RISK_PUBLISH",
        _copy_market_value.__code__: "COST_TYPED_COPY",
    }
    all_codes, now_mono_ns = {**codes, **cost_codes}, SystemClock().monotonic_ns
    if observe_cost:
        codes.update(cost_codes)
    observation = _OriginalHttpObservation(
        codes,
        now_mono_ns(),
        transport._in_flight,
        transport._settings.max_concurrent_requests,
        now_mono_ns=now_mono_ns,
        observe_cost=observe_cost,
        observe_pages=observe_pages,
    ).configure_copy_contributors(_COPY_CONTRIBUTOR_PROBE)
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    page_masks = observation.page_configuration(tool, all_codes)
    sys.monitoring.use_tool_id(tool, "original-http-native-diagnostic")
    callbacks = (
        (sys.monitoring.events.PY_START, observation.begin),
        (sys.monitoring.events.PY_RETURN, observation.returned),
        *(((sys.monitoring.events.LINE, observation.page_line),) if observe_pages else ()),
    )
    timer = threading.Timer(10, faulthandler.dump_traceback, kwargs={"all_threads": True})
    timer.daemon = True
    installed_codes: list[CodeType] = []
    installed_callbacks: list[int] = []
    try:
        global_before = sys.monitoring.get_events(tool)
        local_before = tuple(
            (name, sys.monitoring.get_local_events(tool, code)) for code, name in all_codes.items()
        )
        assert global_before == 0
        assert all(mask == 0 for _name, mask in local_before)
        for event, callback in callbacks:
            sys.monitoring.register_callback(tool, event, callback)
            installed_callbacks.append(event)
        flags = sys.monitoring.events.PY_START | sys.monitoring.events.PY_RETURN
        for code, mask in (dict.fromkeys(codes, flags) | page_masks).items():
            sys.monitoring.set_local_events(tool, code, mask)
            installed_codes.append(code)
        global_active, local_active = (
            sys.monitoring.get_events(tool),
            tuple(
                (name, sys.monitoring.get_local_events(tool, code))
                for code, name in all_codes.items()
            ),
        )
        expected = {
            name: page_masks.get(code, flags if code in codes else 0)
            for code, name in all_codes.items()
        }
        qualified = global_active == 0 and all(
            mask == expected[name] for name, mask in local_active
        )
        observation.monitoring_masks = {
            "global_before": global_before,
            "local_before": local_before,
            "global_active": global_active,
            "local_active": local_active,
            "expected": expected,
            "qualified": qualified,
        }
        assert qualified, "COST_OBSERVER_MASKS_UNCONFIRMED"
        timer.start()
        yield observation
    finally:
        active_error = sys.exception()
        timer.cancel()
        if timer.ident is not None:
            timer.join(timeout=1)
        observation.page_retire()
        for code in installed_codes:
            sys.monitoring.set_local_events(tool, code, 0)
        for event in installed_callbacks:
            sys.monitoring.register_callback(tool, event, None)
        retired = sys.monitoring.get_events(tool) == 0 and all(
            sys.monitoring.get_local_events(tool, code) == 0 for code in all_codes
        )
        observation.monitoring_masks["retired"] = retired
        sys.monitoring.free_tool_id(tool)
        assert not timer.is_alive()
        assert sys.monitoring.get_tool(tool) is None
        if not retired and active_error is None:
            raise AssertionError("COST_OBSERVER_RETIREMENT_UNCONFIRMED")


class _NativeHubReads(HubRiskInputs):
    """Test DATA port: inherit original projections without a legacy account alias."""

    def __init__(
        self, active: read_cases._Active, hub: MarketHub, funding: NativePaperFunding
    ) -> None:
        self.hub = hub
        self.clock = active.case.paper.owner.clock
        self.owned_clock = RepositoryClock(active.case.owner)
        self.schedule = None
        self.depths = {}
        self.public_read_gaps = []
        self.native_funding = funding
        statistics_source = hub._store._source_writer
        assert type(statistics_source) is original_market_source.BinanceMarketSource
        assert isinstance(statistics_source, original_market_source.BinanceMarketSource)
        self.statistics_source = statistics_source
        assert self.statistics_source._hub_required() is hub
        self.statistics: dict[InstrumentKey, HubQuoteStatistics24hRead] = {}
        terms = policy_terms_from_settings(active.case.runtime._settings)
        self.statistics_max_age_ns = terms.book_terms.max_price_age_ns
        # Production NativePaperInputs.funding/refresh judge the funding pair with
        # max_guard_age_ns (risk.guard.facts_max_age_ms, GUARD-AGE-10S-20261121); a fixed
        # 3 s here refused pairs 3047-3111 ms old that production accepts
        # (DIAG-FUNDPAIR-a1df0b26-B).
        self.funding_max_age_ns = terms.max_guard_age_ns

    def funding(self, key: InstrumentKey) -> FundingSample | None:
        cut = self.native_funding.capture(max_age_ns=self.funding_max_age_ns)
        self.native_funding.validate(cut, max_age_ns=self.funding_max_age_ns)
        row = next((value for value in cut.forecasts if value.key == key), None)
        if row is None:
            return None
        return FundingSample(
            symbol=key.symbol,
            venue=key.segment,
            predicted_rate=row.predicted_rate,
            last_rate=row.last_rate,
            as_of_utc_ns=row.utc_ns,
        )

    async def refresh_statistics(self, key: InstrumentKey) -> None:
        reading = await self.statistics_source.quote_statistics_24h_snapshot(key.symbol)
        self.statistics_source._validate_quote_statistics_24h_read(reading)
        assert reading.symbol == key.symbol
        assert reading.venue is key.segment
        self.statistics[key] = reading

    def quote(self, key: InstrumentKey) -> MarketQuote | None:
        observed = super().quote(key)
        reading = self.statistics.get(key)
        if observed is None or reading is None:
            return observed
        self.statistics_source._validate_quote_statistics_24h_read(reading)
        assert reading.symbol == key.symbol
        assert reading.venue is key.segment
        statistics = reading.observation.statistics
        now, mono = self.now(), self.clock.monotonic_ns()
        if not (
            0 <= now - statistics.close_ms * NS_PER_MS <= self.statistics_max_age_ns
            and 0 <= mono - reading.observation.body_available_mono_ns <= self.statistics_max_age_ns
        ):
            return observed
        return replace(
            observed,
            last_price=statistics.last_price,
            last_price_as_of_utc_ns=statistics.close_ms * NS_PER_MS,
            volume=VolumeSample(
                quote_volume_24h=statistics.quote_volume,
                as_of_utc_ns=statistics.close_ms * NS_PER_MS,
            ),
        )


class _PositiveNativeCollector(RiskCollector):
    """Positive fixture equivalent of NativePaperInputs' per-collection refresh.

    Only _controlled_manual_chain creates this collector. Unknown recovery graphs
    keep their ordinary disconnected RiskCollector; false operating facts remain
    false. Public reads retain producer timestamps and never publish financial FULL.
    """

    market_reads: _NativeHubReads

    async def _read(
        self,
        book: RiskBook,
        keys: tuple[InstrumentKey, ...],
        accounts: tuple[AccountState | PaperAccountState, ...],
    ) -> _Read:
        if book is RiskBook.PAPER:
            deadline = (
                self.market_reads.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            )
            await _refresh_native_reads_as_production(self.market_reads, keys, deadline)
        return await super()._read(book, keys, accounts)


@dataclass
class _ScriptedOperatingPort:
    cycle: _ScriptedM78Cycle
    market: _NativeHubReads
    db_ok: bool
    audit_ok: bool

    def operating(self) -> OperatingFacts:
        return self.cycle.operating(self.market.now(), db_ok=self.db_ok, audit_ok=self.audit_ok)

    def global_quality(self) -> GlobalQuality:
        return self.market.global_quality()


@dataclass
class _ActualPolicyCeilings:
    source: NativePaperSourceV2

    def ceilings(self) -> CeilingView:
        return native_paper_projection(self.source).policy.ceilings

    def guard_snapshot(
        self,
        _canary: Mapping[VenueId, CanaryFacts] | None,
        _other: CanaryOtherVenues | None,
    ) -> tuple[GuardFacts, GuardOrigin]:
        raise AssertionError("the original collector must derive its own native GR1 guard")


class _NoLegacyAccount:
    def account(self, _book: RiskBook, _venue: VenueId) -> None:
        raise AssertionError("native PAPER must consume its original Source2 accounts")


@dataclass
class _ControlledVenueStatus:
    market: _NativeHubReads
    source: NativePaperSourceV2

    def operating(self, venue: VenueId) -> VenueOperatingFacts:
        assert venue is VenueId.BINANCE
        projection = native_paper_projection(self.source)
        assert all(not row.positions and not row.working_entries for row in projection.accounts)
        # The controlled peer completed real public reads and the real native
        # flat census contains no unknown private exposure. This is test DATA,
        # not a Source reconciliation receipt or LIVE activation.
        return VenueOperatingFacts(
            as_of_utc_ns=self.market.now(),
            venue_id=venue,
            network_down=False,
            exchange_degraded=False,
            exchange_inconsistent=False,
            reconciliation=ReconciliationStatus.CLEAN,
            unknown_position_symbols=(),
            clock_usable=self.market.owned_clock.now_utc_ns() is not None,
            withdrawal_permission_detected=False,
            live_lock_passed=False,
        )

    def activation(self, _venue: VenueId) -> None:
        return None


@dataclass
class _ActualPaperOccupancy:
    records: NativePaperOrderRecords

    def occupied(self, _intent: TradeIntent) -> OccupiedInstruments:
        assert DispatchPurpose.SETTING_MARGIN.value == "SETTING_MARGIN"
        assert DispatchPurpose.SETTING_LEVERAGE.value == "SETTING_LEVERAGE"
        owners = {}
        for key in self.records.load_keys():
            if key.purpose.value in ("SETTING_MARGIN", "SETTING_LEVERAGE"):
                continue
            row = self.records.record(key)
            assert row is not None
            owners[row.instrument] = IntentOrigin(row.origin.value)
        return OccupiedInstruments(owners)


class _NoVenueAcknowledgement:
    def acknowledge(self, *_args: object) -> NoReturn:
        raise AssertionError("no venue ACK may be invented by the pre-write control")

    def outcome(self, *_args: object) -> NoReturn:
        raise AssertionError("no venue outcome may be invented by the pre-write control")


def _registered_timing(active: read_cases._Active) -> ExecTiming:
    settings = active.case.runtime._settings

    def number(name: str) -> int:
        key = next(key for key in REGISTERED_KEYS if key.name == name)
        value = settings.get(key)
        assert type(value) is int
        return value

    return ExecTiming(
        recv_window_write_ms=number("exec.recv_window_write_ms"),
        acceptance_margin_ms=number("exec.acceptance_margin_ms"),
        gate_write_timeout_ms=number("exec.gate.write_timeout_ms"),
        max_clock_uncertainty_ms=active.case.clock.service.policy.max_uncertainty_ms,
    )


async def _refresh_actual_manual_depth(reads: _NativeHubReads, key: InstrumentKey) -> None:
    snapshot = reads.hub.view.symbol(key.symbol)
    assert snapshot is not None
    assert snapshot.record.venue is key.segment
    depth = await reads.hub.depth_snapshot(key.symbol, 1000)
    reads.depths[key] = depth_sample(
        key.symbol,
        reads.moment(depth.taken_mono_ns),
        depth.snapshot.bids,
        depth.snapshot.asks,
        bids_whole=len(depth.snapshot.bids) < depth.limit,
        asks_whole=len(depth.snapshot.asks) < depth.limit,
        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=snapshot.record.contract_size,
        contract_value=None,
    )


@dataclass
class _ControlledManualChain:
    active: read_cases._Active
    risk: RiskEngine
    intake: IntentIntake
    plans: NativePaperPlans
    admission: NativePaperEntryAdmission
    records: NativePaperOrderRecords
    engine: ExecEngine
    cycle: _ScriptedM78Cycle
    intent: TradeIntent
    reads: _NativeHubReads


@asynccontextmanager
async def _controlled_manual_chain(  # noqa: PLR0915 -- Actual original composition and its ownership remain in one test helper.
    active: read_cases._Active,
    initial: InitialInputs,
    *,
    observe_cost: bool = True,
    observe_pages: bool = False,
    bind_economic: bool = False,
) -> AsyncIterator[_ControlledManualChain]:
    """The actual original manual composition (risk, intake, plans, admission, records, engine).

    ``bind_economic`` also binds the economic PRIMARY owners once, as NativePaperExecution
    does after building its engine (financial.bind_entry with its contract prices), so the
    original market observation can run; it is quiesced before the admission closes.
    """
    case = active.case
    settings = case.runtime._settings
    initial_snapshot = case.owner.read(RiskBook.PAPER)
    assert initial_snapshot is not None
    source2 = await case.owner.capture_source_async(initial_snapshot.stamp)
    projection = native_paper_projection(source2)
    assert all(
        not account.positions and not account.working_entries for account in projection.accounts
    )
    assert case.owner.machine_snapshot().dispatches == ()
    cycle = _ScriptedM78Cycle()
    selection = on_book(entry_case(), RiskBook.PAPER)[0]
    assert selection.origin is IntentOrigin.MANUAL
    db_ok, audit_ok = await _actual_scripted_health(active)
    assert db_ok
    assert audit_ok
    case.peer_quiet[0] = False
    case.peer_emitting[0] = True
    http_owner = case.public_source._bundle._transport
    assert type(http_owner) is Httpx2Transport
    with (
        _declared_history_peer(initial) as pages,
        _declared_native_streams(active, initial),
        _declared_quote_statistics_peer(initial),
        _observe_original_http(
            http_owner, observe_cost=observe_cost, observe_pages=observe_pages
        ) as http_trace,
    ):
        async with case.wiring.paper_runtime(case.clock) as market:
            source = market.hub._store._source_operations._sink
            assert type(source) is original_market_source.BinanceMarketSource
            assert source._controller is case.owner.market_source()
            await case.clock.market.fetch_instrument_risk(ContractVenue.USD_M)
            streams = initial[1]
            prior_peers = tuple(
                peer
                for server in (streams.fstream, streams.dstream)
                if server is not None
                for peer in server.peers
            )
            await market.hub.start()
            try:
                await case.clock.metered_rest.fetch_server_time()
                cutoff = market.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                while market.hub.view.symbol(selection.symbol) is None:
                    assert market.clock.monotonic_ns() < cutoff, (
                        "actual native listing unavailable before watch admission"
                    )
                    await asyncio.sleep(0.002)
                watch_result = market.hub.watch((selection.symbol,))
                assert selection.symbol in (*watch_result.added, *watch_result.already)
                assert not watch_result.unknown
                assert not watch_result.not_trading
                assert not watch_result.over_limit
                while True:
                    candles = market.hub.candles
                    coverage = (
                        None
                        if candles is None
                        else candles.coverage(selection.symbol, Timeframe.D1)
                    )
                    if (
                        coverage is not None
                        and coverage.count >= case.wiring.market_settings().history.min_days
                        and not coverage.incomplete
                        and market.hub.view.verdict(selection.symbol).gate_open
                    ):
                        break
                    if market.clock.monotonic_ns() >= cutoff:
                        verdict = market.hub.view.verdict(selection.symbol)
                        quality_data: dict[str, object] = {"grade": "UNKNOWN"}
                        try:
                            paired_quality = market.hub._store._published_quality_values()
                        except ValueError:
                            paired_quality = None
                        if paired_quality is not None:
                            paired_symbols, paired_global = paired_quality
                            evidence_keys = {
                                "age_ms",
                                "bad",
                                "counted",
                                "cover_age_ms",
                                "deadline_ms",
                                "deviation_cbps",
                                "excess_ms",
                                "frames",
                                "lag_p95_ms",
                                "lag_plus_uncertainty_ms",
                                "limit_ms",
                                "local_update_id",
                                "loop_p99_ms",
                                "minimum",
                                "mismatch_streak",
                                "proof_age_ms",
                                "proof_pending",
                                "rate_milli",
                                "reconnects",
                                "rest_update_id",
                                "resyncs",
                                "rtt_fapi_ms",
                                "rtt_dapi_ms",
                                "samples",
                                "scored",
                                "silence_ms",
                                "storm_n",
                                "verify_age_ms",
                                "waited_ms",
                            }
                            quality_supported = (
                                paired_symbols.get(selection.symbol) is verdict
                                and paired_global.as_of_mono_ns == verdict.as_of_mono_ns
                                and len(paired_global.inputs) == 6
                                and len(verdict.inputs) <= 6
                                and len(paired_global.reasons) <= 16
                                and len(paired_global.ntc_codes) <= 6
                                and all(
                                    len(row.reasons) <= 16
                                    and len(row.evidence) <= 16
                                    and all(
                                        type(name) is str
                                        and name in evidence_keys
                                        and type(number) is int
                                        and -(1 << 63) <= number < (1 << 63)
                                        for name, number in row.evidence
                                    )
                                    for row in (*paired_global.inputs, *verdict.inputs)
                                )
                            )
                            if quality_supported:
                                quality_data = {
                                    "grade": "BOUNDED_SAME_PUBLISHED_PASS",
                                    "same_stored_symbol": True,
                                    "same_pass": True,
                                    "global_state": paired_global.state.value,
                                    "global_reasons": tuple(
                                        reason.value for reason in paired_global.reasons
                                    ),
                                    "global_codes": tuple(
                                        code.value for code in paired_global.ntc_codes
                                    ),
                                    "global_inputs": tuple(
                                        (
                                            row.kind.value,
                                            row.state.value,
                                            row.status.value,
                                            tuple(reason.value for reason in row.reasons),
                                            row.evidence,
                                        )
                                        for row in paired_global.inputs
                                    ),
                                    "symbol_inputs": tuple(
                                        (
                                            row.kind.value,
                                            row.state.value,
                                            row.status.value,
                                            tuple(reason.value for reason in row.reasons),
                                            row.evidence,
                                        )
                                        for row in verdict.inputs
                                    ),
                                }
                        diagnostics = market.hub.diagnostics()
                        keeper = diagnostics.keeper
                        frame_coverage = tuple(
                            (
                                frame.value,
                                None
                                if candles is None
                                or (covered := candles.coverage(selection.symbol, frame)) is None
                                else (covered.count, covered.incomplete, len(covered.gaps)),
                            )
                            for frame in (Timeframe.M15, Timeframe.H1, Timeframe.H4)
                        )
                        books = tuple(
                            (
                                book.state.value,
                                book.last_update_id,
                                book.buffered_events,
                                book.building,
                            )
                            for book in diagnostics.books
                            if book.symbol == selection.symbol
                        )
                        peers = tuple(
                            peer
                            for server in (streams.fstream, streams.dstream)
                            if server is not None
                            for peer in server.peers
                            if peer not in prior_peers
                        )
                        subscribed = {
                            name: sum(
                                name in json.loads(message).get("params", ())
                                for peer in peers[:8]
                                for message in peer.received[:100]
                                if isinstance(message, str)
                                and json.loads(message).get("method") == "SUBSCRIBE"
                            )
                            for name in ("btcusdt@depth@100ms", "btcusdt@kline_1m")
                        }
                        faults = tuple(sorted(diagnostics.sync.snapshot_faults.items()))
                        page_counts = tuple(
                            (frame.value, sum(page[0] == frame.value for page in pages))
                            for frame in (Timeframe.M15, Timeframe.H1, Timeframe.H4, Timeframe.D1)
                        )
                        http_owner = case.public_source._bundle._transport
                        http_fields = object.__getattribute__(http_owner, "__dict__")
                        in_flight = http_fields.get("_in_flight")
                        holders = http_fields.get("_holders")
                        http_state = (
                            type(http_owner).__name__,
                            in_flight if type(in_flight) is int else None,
                            len(holders) if type(holders) is set else None,
                        )
                        pytest.fail(
                            "actual native history/quality unavailable; "
                            f"coverage_count={None if coverage is None else coverage.count}; "
                            "coverage_incomplete="
                            f"{None if coverage is None else coverage.incomplete}; "
                            f"coverage_gaps={None if coverage is None else len(coverage.gaps)}; "
                            f"required_days={case.wiring.market_settings().history.min_days}; "
                            f"http_pages={len(pages)}; state={verdict.state.value}; "
                            f"HANDLER_GENERATED={tuple(pages[:32])}; "
                            f"HANDLER_GENERATED_overflow={len(pages) > 32}; "
                            f"watch_added={len(watch_result.added)}; "
                            f"watch_already={len(watch_result.already)}; "
                            f"watch_unknown={len(watch_result.unknown)}; "
                            f"watch_not_trading={len(watch_result.not_trading)}; "
                            f"watch_over_limit={len(watch_result.over_limit)}; "
                            f"watched_count={len(market.hub.watched)}; "
                            f"reasons={tuple(reason.value for reason in verdict.reasons)}; "
                            f"codes={tuple(code.value for code in verdict.ntc_codes)}; "
                            f"paired_quality={json.dumps(quality_data)}; "
                            "boot_started="
                            f"{None if keeper is None else keeper.bootstraps_started}; "
                            "boot_complete="
                            f"{None if keeper is None else keeper.bootstraps_complete}; "
                            "boot_partial="
                            f"{None if keeper is None else keeper.bootstraps_partial}; "
                            f"boot_pages={None if keeper is None else keeper.bootstrap_pages}; "
                            f"clock_unusable={None if keeper is None else keeper.clock_unusable}; "
                            f"plan_refused={None if keeper is None else keeper.plan_refused}; "
                            f"keeper_crashes={None if keeper is None else keeper.crashes}"
                            f"; critical={frame_coverage}; books={books[:8]}; "
                            f"books_overflow={len(books) > 8}; subscribed={subscribed}; "
                            f"snapshots_requested={diagnostics.sync.snapshots_requested}; "
                            f"snapshots_loaded={diagnostics.sync.snapshots_loaded}; "
                            f"snapshots_failed={diagnostics.sync.snapshots_failed}; "
                            f"snapshot_faults={faults}; history_pages={page_counts}; "
                            f"http_peers={(initial[0].futures.origin, initial[0].coin_m.origin)}; "
                            f"http_owner_inflight_holders={http_state}; "
                            f"original_http_trace={json.dumps(http_trace.data())}; "
                            f"peer_ports={tuple(p.connection.local_address for p in peers[:8])}; "
                            f"peer_overflow={len(peers) > 8}; "
                            f"control_overflow={any(len(p.received) > 100 for p in peers[:8])}"
                        )
                    await asyncio.sleep(0.002)
                assert pages, "history must have crossed the real HTTP peer"
                funding = NativePaperFunding(source, (selection.instrument_key,))
                try:
                    await funding.refresh(
                        selection.instrument_key, deadline_ns=cutoff, max_age_ns=3 * NS_PER_S
                    )
                    reads = _NativeHubReads(active, market.hub, funding)
                    instruments = OwnedInstruments(case.owner.market_source())
                    brackets = SyntheticBrackets(instruments)
                    snapshot = market.hub.view.symbol(selection.symbol)
                    assert snapshot is not None
                    depth = await market.hub.depth_snapshot(selection.symbol, 1000)
                    reads.depths[selection.instrument_key] = depth_sample(
                        selection.symbol,
                        reads.moment(depth.taken_mono_ns),
                        depth.snapshot.bids,
                        depth.snapshot.asks,
                        bids_whole=len(depth.snapshot.bids) < depth.limit,
                        asks_whole=len(depth.snapshot.asks) < depth.limit,
                        band_fraction=DEPTH_BAND_FRACTION,
                        contract_size=snapshot.record.contract_size,
                        contract_value=None,
                    )
                    # Stop only the declared test peer, then observe its actual
                    # native reception drain. No production Root/clock is frozen.
                    case.peer_quiet[0] = True
                    case.peer_emitting[0] = False
                    await asyncio.sleep(2 * controlled_peer.PUSH_EVERY_S)
                    received = original_bootstrap._actual_native_mark(source)
                    await asyncio.sleep(controlled_peer.PUSH_EVERY_S)
                    assert original_bootstrap._actual_native_mark(source) == received
                    current = case.owner.read(RiskBook.PAPER)
                    assert current is not None
                    source2 = await case.owner.capture_source_async(current.stamp)
                    ceilings = _ActualPolicyCeilings(source2)
                    bounds = PaperLeverageBound(
                        RiskBook.PAPER,
                        guard=ceilings,
                        brackets=brackets,
                        clock=RepositoryClock(case.owner),
                    )
                    await reads.refresh_statistics(selection.instrument_key)
                    await _refresh_actual_manual_depth(reads, selection.instrument_key)
                    market.hub._publisher.run_pass()
                    document = plain_object(selection)
                    document["created_utc_ns"] = reads.now()
                    # entry_case asks RISK_FRACTION 0.00015, sized for a larger virtual wallet:
                    # on this 10000 USD native PAPER account with its 1674.28 USD loss per BTC
                    # that is 0.0009 BTC, below the 0.001 lot (RISK.SIZE_BELOW_MINIMUM). 0.0003
                    # asks one lot (0.0018 -> 0.001 BTC, 82.76 USD over the 50 USD minimum).
                    document["sizing"] = {"basis": "RISK_FRACTION", "value": "0.0003"}
                    intent = cycle.parse(canonical_bytes(document))
                    assert intent.origin is IntentOrigin.MANUAL
                    assert intent.instrument_key == selection.instrument_key
                    cycle.begin()
                    collector = _PositiveNativeCollector(
                        case.owner,
                        venues={
                            VenueId.BINANCE: VenueSources(
                                account=_NoLegacyAccount(),
                                instruments=instruments,
                                brackets=brackets,
                                fees=active.configured,
                                candles=reads,
                                depth=reads,
                                sessions=reads,
                                quotes=reads,
                                funding=reads,
                                status=_ControlledVenueStatus(reads, source2),
                            )
                        },
                        operating=_ScriptedOperatingPort(cycle, reads, db_ok, audit_ok),
                        clock=RepositoryClock(case.owner),
                        terms=policy_terms_from_settings(settings),
                        offline_limits=RiskLimitSet.from_values(
                            settings.values, status=LimitSetStatus.REGISTRY_DEFAULT
                        ),
                        guards=GuardSources(virtual_leverage={RiskBook.PAPER: bounds}),
                        stage_a=source.collect_stage_a,
                    )
                    collector.market_reads = reads
                    risk = RiskEngine(case.owner, collector, release_sha256=risk_release_sha256())
                    intake = IntentIntake(risk)
                    scope = VenueScope(
                        book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=intent.venue
                    )
                    plans = NativePaperPlans(
                        runtime=case.runtime,
                        financial=case.financial,
                        clock_bundle=case.clock,
                        market=source,
                        intake=intake,
                        scope=scope,
                    )
                    publication = NativePaperEntryPublication(
                        runtime=case.runtime, risk=risk, plans=plans
                    )
                    admission = NativePaperEntryAdmission(
                        runtime=case.runtime, risk=risk, publication=publication
                    )
                    records = NativePaperOrderRecords(case.runtime, admission)
                    unavailable = _NoVenueAcknowledgement()
                    venue = plans._owned().venue
                    assert type(venue) is PaperVenue
                    engine = ExecEngine(
                        clock=case.paper.owner.clock,
                        journal=records,
                        writes=venue,
                        rows=WRITE_TABLE,
                        admission=admission,
                        plans=plans,
                        uncertainty=_ActualUncertainty(case.clock),
                        orders=records,
                        oms=unavailable,
                        outcomes=unavailable,
                        occupancy=_ActualPaperOccupancy(records),
                        intake=intake,
                        timing=_registered_timing(active),
                        boot_id=read_boot_id(),
                        settlement=records,
                    )
                    engine.bind_order_machine(records)
                    records.bind_engine(engine)
                    try:
                        async with _economic_entry(
                            active, records, plans, source, bind=bind_economic
                        ):
                            yield _ControlledManualChain(
                                active,
                                risk,
                                intake,
                                plans,
                                admission,
                                records,
                                engine,
                                cycle,
                                intent,
                                reads,
                            )
                    finally:
                        admission.close()
                finally:
                    funding.close()
            finally:
                try:
                    await market.hub.stop()
                    assert not market.hub.running
                    assert market.hub.live_tasks == 0
                finally:
                    await _reap_new_market_peers(streams, prior_peers)
    cycle.finish()


@asynccontextmanager
async def _economic_entry(
    active: read_cases._Active,
    records: NativePaperOrderRecords,
    plans: NativePaperPlans,
    source: original_market_source.BinanceMarketSource,
    *,
    bind: bool,
) -> AsyncIterator[None]:
    """NativePaperExecution's own once-only economic binding (bind_entry with its contract
    prices), quiesced and closed on exit; nothing when ``bind`` is False."""
    if not bind:
        yield
        return
    case = active.case
    prices = NativePaperContractPrices(source, clock_bundle=case.clock)
    try:
        case.financial.bind_entry(records, plans, prices)
        yield
    finally:
        try:
            await case.financial.quiesce_economic()
        finally:
            prices.close()


async def _reap_new_market_peers(
    streams: controlled_peer.LoopbackStreams, prior: tuple[ScriptedPeer, ...]
) -> None:
    """Close only this helper's accepted peers on their actual original server loop."""
    peers = tuple(
        peer
        for server in (streams.fstream, streams.dstream)
        if server is not None
        for peer in server.peers
        if peer not in prior
    )
    loop = streams._loop
    assert loop is not None

    async def close_owned() -> None:
        for peer in peers:
            if not peer.finished.is_set():
                peer.abort()
        await asyncio.gather(*(peer.connection.wait_closed() for peer in peers))
        await asyncio.gather(*(peer.finished.wait() for peer in peers))
        assert all(peer.finished.is_set() for peer in peers)

    physical = asyncio.run_coroutine_threadsafe(close_owned(), loop)
    await asyncio.wait_for(
        asyncio.shield(asyncio.wrap_future(physical)), FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    )


@dataclass
class _ActualUncertainty:
    clock: NativePaperClockBundle

    def uncertainty_ns(self) -> int | None:
        estimate = self.clock.exchange_time.estimate()
        return estimate.uncertainty_ns if estimate.usable_for_signing else None


def test_actual_manual_p4_entry_commits_tx1_tx2_before_original_write_cancellation(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _controlled_manual_chain(active, initial_inputs, bind_economic=True) as chain,
        ):
            key = DispatchKey(chain.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            before = active.case.owner.machine_snapshot()
            assert chain.records.record(key) is None
            deadline = active.case.paper.owner.clock.monotonic_ns() + 30 * NS_PER_S
            with _cancel_original_write_after_tx2() as calls, pytest.raises(asyncio.CancelledError):
                await _submit_or_preserve_refusal(chain, deadline, calls)
            assert len(calls) == 1
            held = chain.intake.latest(chain.intent)
            assert held is not None
            assert held.answer is not None
            assert held.answer.approval is not None
            held.answer.approval.verify()
            record = chain.records.record(key)
            assert record is not None
            assert record.origin.value == "MANUAL"
            assert chain.records.dispatch_state(key) == "SENT"
            order = chain.records.order(key)
            assert order is not None
            assert order.state is OrderState.SENT
            after = active.case.owner.machine_snapshot()
            assert after.publication_id != before.publication_id
            assert after.risk_digest == active.case.owner._digest
            assert not active.case.owner._works
            repeated = await chain.engine.submit(chain.intent, deadline_ns=deadline)
            assert repeated.status is ExecStatus.DUPLICATE
            assert active.case.owner.machine_snapshot() is after
            assert chain.records.order(key) == order
            events = await _actual_paper_risk_events(active)
            entries = tuple(
                (event_id, event) for event_id, event in events if event.operation == "ENTRY"
            )
            journals = tuple(
                (event_id, event) for event_id, event in events if event.operation == "JOURNAL"
            )
            assert len(entries) == 1
            assert len(journals) == 1
            entry_id, _entry = entries[0]
            journal_id, journal = journals[0]
            assert journal_id == after.publication_id
            assert journal.parent_publication_id == entry_id
            assert journal.risk_codec == "UNCHANGED"
            assert journal.risk_json is None
            assert journal.risk_audit_sequences == ()
            recovered, recovered_records = _new_recovery_engine(chain)
            reports = await recovered.resume()
            assert len(reports) == 1
            assert reports[0].status is ExecStatus.UNKNOWN_OUTCOME
            assert recovered_records.dispatch_state(key) == "SENT"
            assert recovered_records.order(key) == order
            assert active.case.owner.machine_snapshot() is after
            assert await _actual_paper_risk_events(active) == events

    asyncio.run(scenario())


async def _actual_paper_risk_events(
    active: read_cases._Active,
) -> tuple[tuple[str, PaperRiskEvent], ...]:
    case = active.case

    def read(writer: WriterConnection) -> tuple[tuple[str, PaperRiskEvent], ...]:
        assert writer is case.paper.owner._writer
        assert not writer.transaction_active
        AuditLog(writer, case.paper.owner.clock).verify()
        result = tuple(
            (event.event_id, PaperRiskEvent.model_validate_json(canonical_bytes(event.payload)))
            for event in read_events(writer, after=0, limit=1000)
            if event.kind == PAPER_RISK_EVENT_KIND
        )
        assert result
        return result

    return await case.paper.owner.run(read)


async def _assert_retired_economic(active: read_cases._Active) -> PaperSaved:
    """EXPIRY-REPUBLISHES-ECONOMIC-20261122 control, after a never-sent reservation retired.

    The saved economic cut carries the risk root's reservation ledger (no undispatched margin
    left) through one RESERVATION_RETIRED row that repeats its predecessor's venue state and
    market instant, and the bound venue has that row installed."""
    assert RiskBook.PAPER.value == "PAPER"
    case = active.case
    history = await case.paper.native_flat_history()
    cut = history.financial
    assert cut is not None
    assert cut.inputs.reservation_ledger == case.owner._capture_root().books[RiskBook.PAPER].ledger
    assert [pool.undispatched_reservation_margin for pool in cut.pools] == [0] * len(cut.pools)
    (latest,) = history.latest
    assert latest is not None
    assert latest.transition.operation == "RESERVATION_RETIRED"
    assert latest.transition.expected_revision == latest.revision - 1
    assert latest.transition.utc_ns == cut.inputs.utc_ns
    (venue,) = case.financial._origin.bound[0].venues
    assert venue._saved == latest
    assert venue._state is not None
    assert encode_state(venue._state) == encode_state(latest.transition.state)
    return latest


def _new_recovery_engine(
    chain: _ControlledManualChain,
) -> tuple[ExecEngine, NativePaperOrderRecords]:
    case = chain.active.case
    records = NativePaperOrderRecords(case.runtime, chain.admission)
    unavailable = _NoVenueAcknowledgement()
    engine = ExecEngine(
        clock=case.paper.owner.clock,
        journal=records,
        writes=chain.plans._owned().venue,
        rows=WRITE_TABLE,
        admission=chain.admission,
        plans=chain.plans,
        uncertainty=_ActualUncertainty(case.clock),
        orders=records,
        oms=unavailable,
        outcomes=unavailable,
        occupancy=_ActualPaperOccupancy(records),
        intake=chain.intake,
        timing=_registered_timing(chain.active),
        boot_id=read_boot_id(),
        settlement=records,
    )
    engine.bind_order_machine(records)
    records.bind_engine(engine)
    return engine, records


@contextmanager
def _cancel_original_handoff_after_tx1() -> Iterator[list[int]]:
    """Stop after actual TX1; no commit, clock or handoff method is replaced."""
    original = ExecEngine._handoff_committed
    code = original.__code__
    task = asyncio.current_task()
    assert task is not None
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    unused = tuple(index for index, owner in enumerate(before) if owner is None)
    assert unused, "the diagnostic never takes another user's monitoring tool"
    tool = unused[0]
    calls: list[int] = []

    def entered(actual: CodeType, offset: int) -> None:
        assert actual is code
        assert asyncio.current_task() is task
        calls.append(offset)
        assert len(calls) == 1, "the original handoff must never retry"
        raise asyncio.CancelledError

    monitor.use_tool_id(tool, "controlled-paper-post-tx1-cancel")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield calls
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert ExecEngine._handoff_committed is original
        assert original.__code__ is code
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


def test_actual_manual_created_only_o2_after_original_horizon_expires(  # noqa: PLR0915 -- Keep actual TX1, expiry, original O2 and audited once-only oracles together.
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Same complete real transaction lifetime.
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _controlled_manual_chain(active, initial_inputs, bind_economic=True) as chain,
        ):
            key = DispatchKey(chain.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            deadline = active.case.paper.owner.clock.monotonic_ns() + 30 * NS_PER_S
            with (
                _cancel_original_handoff_after_tx1() as calls,
                pytest.raises(asyncio.CancelledError),
                _observe_original_phase3_rejection(),
            ):
                await _submit_or_preserve_refusal(chain, deadline, calls)
            assert len(calls) == 1
            record = chain.records.record(key)
            assert record is not None
            assert chain.records.dispatch_state(key) == "CREATED"
            created = chain.records.order(key)
            assert created is not None
            assert created.state is OrderState.CREATED
            before = active.case.owner._capture_root()
            before_machine = active.case.owner.machine_snapshot()
            cutoff, _last_sign = send_window(record, chain.engine.bounds)
            clock = active.case.paper.owner.clock
            # This is the actual original deadline subject, never a shortened
            # functional DB wait or a donated/re-stamped clock.
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await AsyncioWaiter(clock).wait_until(cutoff + 1)
            assert clock.monotonic_ns() > cutoff
            recovered, recovered_records = _new_recovery_engine(chain)
            reports = await recovered.resume()
            assert len(reports) == 1
            assert reports[0].status is ExecStatus.NOT_SENT
            assert recovered_records.dispatch_state(key) == "NOT_SENT"
            rejected = recovered_records.order(key)
            assert rejected is not None
            assert rejected.state is OrderState.REJECTED
            after = active.case.owner._capture_root()
            assert after.head == before.head
            assert after.records == before.records
            assert after.books[RiskBook.PAPER].revision == before.books[RiskBook.PAPER].revision + 1
            original = tuple(
                item
                for item in before.books[RiskBook.PAPER].ledger.items
                if item.spec.original.intent_id == chain.intent.intent_id
            )
            terminal = tuple(
                item
                for item in after.books[RiskBook.PAPER].ledger.items
                if item.spec.original.intent_id == chain.intent.intent_id
            )
            assert len(original) == 1
            assert len(terminal) == 1
            assert original[0].retained_units > 0
            assert terminal[0].retained_units == 0
            assert (
                active.case.owner.machine_snapshot().publication_id != before_machine.publication_id
            )
            events = await _actual_paper_risk_events(active)
            journals = tuple(event for _event_id, event in events if event.operation == "JOURNAL")
            assert len(journals) == 1
            journal = journals[0]
            # EXPIRY-REPUBLISHES-ECONOMIC-20261122: the O2 STEP follows the ECONOMIC publication
            # of the same FULL, whose re-saved cut no longer holds the released reservation.
            assert journal.parent_publication_id is not None
            retired = dict(events)[journal.parent_publication_id]
            assert retired.operation == "ECONOMIC"
            assert retired.risk_codec == "UNCHANGED"
            assert retired.parent_publication_id == before_machine.publication_id
            assert journal.economic_event_id == retired.economic_event_id
            assert journal.economic_cut_sha256 == retired.economic_cut_sha256
            await _assert_retired_economic(active)
            assert journal.risk_codec == "STEP"
            assert journal.risk_audit_sequences == ()
            assert journal.order_evidence_json is not None
            evidence = TypeAdapter(LocalEvidence).validate_json(
                journal.order_evidence_json, strict=True
            )
            assert evidence.action is LocalAction.RESTART_NO_TX2
            assert not active.case.owner._works
            final_machine = active.case.owner.machine_snapshot()
            assert await recovered.resume() == ()
            assert active.case.owner.machine_snapshot() is final_machine
            assert await _actual_paper_risk_events(active) == events

    asyncio.run(scenario())


def _own_reservation(chain: _ControlledManualChain) -> ReservationItem:
    assert RiskBook.PAPER.value == "PAPER"
    (item,) = (
        item
        for item in chain.active.case.owner._capture_root().books[RiskBook.PAPER].ledger.items
        if item.spec.original.intent_id == chain.intent.intent_id
    )
    return item


def test_expired_never_sent_reservation_resaves_the_economic_cut(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """EXPIRY-REPUBLISHES-ECONOMIC-20261122 control: an approval committed by the actual intake
    and never sent expires through the original expiry; that same FULL re-saves the economic
    cut, which no longer holds the reservation's undispatched margin."""

    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _controlled_manual_chain(active, initial_inputs, bind_economic=True) as chain,
        ):
            case = active.case
            deadline = case.paper.owner.clock.monotonic_ns() + 30 * NS_PER_S
            await _resume_declared_peer(chain)
            try:
                await _observe_market_as_production(chain, deadline)
                with retry_observation(partial(_observe_market_as_production, chain, deadline)):
                    await chain.intake.evaluate(
                        chain.intent, _ActualPaperOccupancy(chain.records).occupied(chain.intent)
                    )
                # The next observation catches the saved cut up with the committed reservation.
                await _observe_market_as_production(chain, deadline)
            finally:
                case.peer_quiet[0] = True
                case.peer_emitting[0] = False
            held = _own_reservation(chain)
            assert held.phase is ReservationPhase.RESERVED
            assert held.binding is None
            before = await case.paper.native_flat_history()
            assert before.financial is not None
            assert any(pool.undispatched_reservation_margin > 0 for pool in before.financial.pools)
            # The original expiry from the owned corrected clock, once the approval's TTL passed.
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                while True:
                    async with case.owner.admission(RiskBook.PAPER):
                        applied = await case.owner.expire_due_async(RiskBook.PAPER)
                    if applied is not None:
                        break
                    await asyncio.sleep(0.05)
            expired = _own_reservation(chain)
            assert expired.phase is ReservationPhase.EXPIRED
            assert expired.retained_units == 0
            await _assert_retired_economic(active)

    asyncio.run(scenario())


@contextmanager
def _observe_original_phase3_rejection() -> Iterator[None]:
    """Project stored first-refusal frames; never reread or refresh the market."""
    try:
        yield
    except ValueError as error:
        if type(error) is ValueError and error.args == (
            "Phase3 market verdict does not permit current Paper matching",
        ):
            verdict: SymbolVerdict | None = None
            machine: native_module.NativePaperMachineSnapshot | None = None
            traceback = error.__traceback__
            while traceback is not None:
                frame = traceback.tb_frame
                if frame.f_code is PaperMarket.observation.__code__:
                    stored_verdict = frame.f_locals.get("verdict")
                    if type(stored_verdict) is SymbolVerdict:
                        verdict = stored_verdict
                if frame.f_code is _observe_market_as_production.__code__:
                    stored_machine = frame.f_locals.get("machine")
                    if type(stored_machine) is native_module.NativePaperMachineSnapshot:
                        machine = stored_machine
                traceback = traceback.tb_next
            facts: dict[str, object] = {
                "grade": (
                    "MATCHED_ORIGINAL_FAILED_FRAMES"
                    if verdict is not None and machine is not None
                    else "UNKNOWN"
                ),
                "limits": "stored failure frames only; PAPER reference precedes market observation",
            }
            if verdict is not None:
                facts["verdict"] = {
                    "symbol": verdict.symbol,
                    "as_of_mono_ns": verdict.as_of_mono_ns,
                    "status": verdict.status.value,
                    "provisional": verdict.provisional,
                    "excluded": verdict.excluded,
                    "gate_open": verdict.gate_open,
                    "book_judged": verdict.book_judged,
                }
            if machine is not None:
                facts["paper_publication_id_before_observation"] = machine.publication_id
            note = "PHASE3-FIRST-REJECTION " + json.dumps(facts, separators=(",", ":"))
            BaseException.add_note(error, note)
            try:
                sys.stderr.write(note + "\n")
                sys.stderr.flush()
            except (OSError, ValueError):
                BaseException.add_note(error, "PHASE3-FIRST-REJECTION OBSERVATION_IO_DEBT")
        raise


async def _observe_market_as_production(
    chain: _ControlledManualChain, deadline: int, latest: dict[str, object] | None = None
) -> None:
    """NativePaperExecution's pristine, confirmed-setting and existing-primary routes.

    OBSERVE-RESERVED-NOT-SENT-20261121 control: the observation refreshes the market only; the
    book's reservations (a committed, not yet dispatched approval included) stay exactly as
    committed, never changed, released or invented. ``latest`` keeps, as production does, the
    observation's PaperSaved and the financial coordinate right after it."""
    case = chain.active.case
    machine = case.owner.machine_snapshot()
    before = case.owner.read(RiskBook.PAPER)
    if not machine.orders and not machine.dispatches and not machine.dispatch_states:
        saved = await case.financial.observe_flat_market(case.runtime, deadline_ns=deadline)
    elif machine.orders:
        saved = await case.financial.refresh_market(case.runtime, deadline_ns=deadline)
    else:
        saved = await case.financial.observe_settings_market(case.runtime, deadline_ns=deadline)
    if latest is not None:
        latest["saved"] = saved
        latest["coordinate"] = case.owner._financial_coordinate()
    after = case.owner.read(RiskBook.PAPER)
    assert before is not None
    assert after is not None
    assert after.ledger == before.ledger


async def _observe_market_unless_current_as_production(
    chain: _ControlledManualChain, deadline: int, latest: dict[str, object]
) -> None:
    """NativePaperExecution._observe_market_unless_current (OBSERVE-ONCE-PER-SUBMIT-20261121),
    with the same production predicate. Public read refresh belongs to the collector's
    actual _read, including when this financial observation is reused."""
    case = chain.active.case
    saved = latest.get("saved")
    unmoved = case.owner._financial_coordinate() == latest.get("coordinate")
    current = observation_current(
        saved if type(saved) is PaperSaved else None,
        RepositoryClock(case.owner).now_utc_ns(),
        observation_facts_max_age_ns(case.runtime._settings),
        unmoved=unmoved,
    )
    latest["reused"] = current
    if not current:
        await _observe_market_as_production(chain, deadline, latest)


async def _refresh_reads_as_production(chain: _ControlledManualChain, deadline: int) -> None:
    """Compatibility for explicit callers; shared positive _read owns normal refresh.

    Root removes market_delivery's temporary diagnostic wrapper after Core releases it.
    Financial observation itself never refreshes these cached read projections.
    """
    await _refresh_native_reads_as_production(chain.reads, (chain.intent.instrument_key,), deadline)


async def _refresh_native_reads_as_production(
    reads: _NativeHubReads, keys: tuple[InstrumentKey, ...], deadline: int
) -> None:
    """Same real quote/funding/depth producers as NativePaperInputs.ports.refresh."""
    for key in keys:
        await reads.refresh_statistics(key)
        await reads.native_funding.refresh(
            key, deadline_ns=deadline, max_age_ns=reads.funding_max_age_ns
        )
        await _refresh_actual_manual_depth(reads, key)


def test_positive_collector_refreshes_each_real_collect_without_financial_publication(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _controlled_manual_chain(
                active, initial_inputs, observe_cost=False, bind_economic=True
            ) as chain,
        ):
            await _resume_declared_peer(chain)
            case = active.case
            key = chain.intent.instrument_key
            previous_statistics = chain.reads.statistics[key]
            deadline = (
                case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            )
            latest: dict[str, object] = {}
            await _observe_market_as_production(chain, deadline, latest)
            await _observe_market_unless_current_as_production(chain, deadline, latest)
            assert chain.reads.statistics[key] is previous_statistics
            coordinate = case.owner._financial_coordinate()
            events = await _actual_paper_risk_events(active)
            snapshot = case.owner.read(RiskBook.PAPER)
            assert snapshot is not None
            collector = chain.risk._source
            peer = initial_inputs[0].futures
            path = "/fapi/v1/ticker/24hr"
            before_requests = len(peer.requests_for(path))
            observations: list[HubQuoteStatistics24hRead] = []
            for _collection in range(2):
                packet = await collector.collect(chain.intent, snapshot.stamp)
                assert packet.expected == snapshot.stamp
                reading = chain.reads.statistics[key]
                assert reading is not previous_statistics
                observations.append(reading)
                previous_statistics = reading
            requests = peer.requests_for(path)[before_requests:]
            assert len(requests) == 2
            assert all(
                request.method == "GET" and not request.has_api_key_header for request in requests
            )
            assert (
                observations[1].observation.body_available_mono_ns
                > observations[0].observation.body_available_mono_ns
            )
            quote = chain.reads.quote(key)
            assert quote is not None
            assert quote.volume is not None
            assert (
                quote.volume.as_of_utc_ns
                == observations[-1].observation.statistics.close_ms * NS_PER_MS
            )
            assert len(peer.requests_for(path)) == before_requests + 2
            route = peer.routes[path]
            try:
                peer.respond(path, {"code": -1000, "msg": "statistics unavailable"}, status=503)
                with pytest.raises(MarketRestError):
                    await collector.collect(chain.intent, snapshot.stamp)
                assert chain.reads.statistics[key] is observations[-1]
                assert len(peer.requests_for(path)) == before_requests + 3
            finally:
                peer.route(path, route)
            assert case.owner._financial_coordinate() == coordinate
            assert case.owner.read(RiskBook.PAPER) == snapshot
            assert await _actual_paper_risk_events(active) == events

    asyncio.run(scenario())


def _published_receptions(
    chain: _ControlledManualChain, source: original_market_source.BinanceMarketSource
) -> tuple[int | None, int | None]:
    """The Source root's own reception times of the intent key's stream mark (what funding
    reads) and of its book top (what the book connection's silence and BOOK_TOP read)."""
    root = source._controller._repository._capture_root()
    market = root.market
    row = (
        None if market is None else market.observations.instruments.get(chain.intent.instrument_key)
    )
    if row is None:
        return None, None
    return row.snapshot.mark_received_mono_ns, row.snapshot.top_received_mono_ns


async def _resume_declared_peer(chain: _ControlledManualChain) -> None:
    """Resume the peer; wait for actual new mark, top and BOTH serving canaries.

    Native PRIMARY canary capture measured a 3601 ms aggregate reception gap, already
    3249 ms before its first resumed aggregate wire was prepared. A new per-symbol
    book top did not prove the distinct public aggregate canary had resumed. Keep
    MD-01's real silence limit; wait for the original canary receptions instead.
    This helper does not require entry gates: negative cases retain their restrictions.
    """
    case = chain.active.case
    source = chain.plans._owned().market
    mark_before, top_before = _published_receptions(chain, source)
    links = source._hub_required()._publisher._links
    initial_links = links.link_facts()
    before_canaries = {
        name: initial_links[name].last_frame_mono_ns
        for name in ("fstream/public", "fstream/market")
    }
    case.peer_quiet[0] = False
    case.peer_emitting[0] = True
    clock = case.paper.owner.clock
    cutoff = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    while True:
        mark, top = _published_receptions(chain, source)
        current_links = links.link_facts()
        canaries_arrived = all(
            (received := current_links[name].last_frame_mono_ns) is not None
            and (previous is None or received > previous)
            for name, previous in before_canaries.items()
        )
        if (
            mark is not None
            and top is not None
            and (mark_before is None or mark > mark_before)
            and (top_before is None or top > top_before)
            and canaries_arrived
        ):
            return
        assert clock.monotonic_ns() < cutoff, (
            "the resumed peer published no new mark, top and canaries"
        )
        await asyncio.sleep(0.01)


@contextmanager
def _hold_resume_aggregate_canary(
    chain: _ControlledManualChain,
) -> Iterator[tuple[asyncio.Event, Callable[[], None]]]:
    """Real aggregate DATA stays held while the original symbol/mark sockets advance."""
    source = chain.plans._owned().market
    before_mark, before_top = _published_receptions(chain, source)
    assert before_mark is not None
    assert before_top is not None
    original_aggregate = _DeclaredNativePeer.aggregate_tops
    original_receptions = _published_receptions
    held = [True]
    pair_read = asyncio.Event()

    def aggregate(
        peer: _DeclaredNativePeer,
        wire: str,
        now_ms: int,
        now_mono_ns: int,
        due: dict[str, int],
    ) -> list[str]:
        if held[0]:
            return []
        return original_aggregate(peer, wire, now_ms, now_mono_ns, due)

    def receptions(
        current_chain: _ControlledManualChain,
        current_source: original_market_source.BinanceMarketSource,
    ) -> tuple[int | None, int | None]:
        # Exactly one original call, with original arguments/result/exception.
        pair = original_receptions(current_chain, current_source)
        if current_chain is chain and current_source is source:
            mark, top = pair
            if mark is not None and top is not None and mark > before_mark and top > before_top:
                pair_read.set()
        return pair

    def release() -> None:
        held[0] = False

    with (
        patch.object(_DeclaredNativePeer, "aggregate_tops", aggregate),
        patch.object(sys.modules[__name__], "_published_receptions", receptions),
    ):
        try:
            yield pair_read, release
        finally:
            release()


def test_manual_peer_resume_waits_for_actual_aggregate_canary_after_new_mark_and_top(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """New real symbol prices cannot stand for the held aggregate canary socket."""

    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _controlled_manual_chain(active, initial_inputs) as chain,
        ):
            source = chain.plans._owned().market
            links = source._hub_required()._publisher._links
            before_links = links.link_facts()
            before_public = before_links["fstream/public"].last_frame_mono_ns
            assert before_public is not None
            subject: asyncio.Task[None] | None = None
            with _hold_resume_aggregate_canary(chain) as (pair_read, release):
                try:
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        subject = asyncio.create_task(_resume_declared_peer(chain))
                        await pair_read.wait()
                        assert (
                            links.link_facts()["fstream/public"].last_frame_mono_ns == before_public
                        )
                        # No await lies between the original pair read and the
                        # helper's decision; this waiter runs after return/yield.
                        assert not subject.done(), (
                            "resume returned before the original aggregate canary advanced"
                        )
                        release()
                        await subject
                        after_links = links.link_facts()
                        after_public = after_links["fstream/public"].last_frame_mono_ns
                        assert after_public is not None
                        assert after_public > before_public
                        before_market = before_links["fstream/market"].last_frame_mono_ns
                        after_market = after_links["fstream/market"].last_frame_mono_ns
                        assert after_market is not None
                        assert before_market is None or after_market > before_market
                finally:
                    release()
                    if subject is not None:
                        subject.cancel()
                        with suppress(asyncio.CancelledError):
                            await subject

    asyncio.run(scenario())


async def _submit_or_preserve_refusal(
    chain: _ControlledManualChain, deadline: int, calls: list[int]
) -> NoReturn:
    # The production composition (NativePaperExecution._submit) first observes the market
    # (its _observe_market: a flat book observes, a book with orders refreshes), then answers
    # the intent in the intake before ExecEngine.submit; the engine refuses an intent the
    # intake never answered (RISK.STATE_NOT_RESTORED, H5-02) and only rechecks a prior answer.
    # Without that observation the native GR1 guard facts are as old as the last MARKET
    # transition and the risk gate answers CALC_FAILURE (guard facts stale).
    # The exchange keeps pushing while production submits: the chain's quiet test peer is
    # resumed first, so the observation, the intake and the engine's recheck read marks
    # inside their freshness bounds (a peer stopped before them left the funding mark 3.28 s
    # old against its 3 s bound in the intake collection). It is quiet again afterwards.
    case = chain.active.case
    await _resume_declared_peer(chain)
    latest: dict[str, object] = {}
    try:
        await _observe_market_as_production(chain, deadline, latest)
        # As NativePaperExecution._submit: a Stale commit is retried on a fresh observation;
        # OBSERVE-ONCE-PER-SUBMIT-20261121: the TX1 plan reuses the latest observation while its
        # facts are within their limits.
        with retry_observation(
            partial(_observe_market_as_production, chain, deadline, latest),
            before_tx1=partial(
                _observe_market_unless_current_as_production, chain, deadline, latest
            ),
        ):
            await chain.intake.evaluate(
                chain.intent, _ActualPaperOccupancy(chain.records).occupied(chain.intent)
            )
            # FRESH-FACTS-AT-RECHECK-20261121, as NativePaperExecution._submit: a fresh
            # observation right before the engine's recheck (and before each of its re-reads).
            await _observe_market_as_production(chain, deadline, latest)
            report = await chain.engine.submit(chain.intent, deadline_ns=deadline)
    finally:
        case.peer_quiet[0] = True
        case.peer_emitting[0] = False
    state = None if report.order_state is None else report.order_state.value
    code = None if report.code is None else report.code.value
    pytest.fail(
        "original submission returned before required cancellation boundary: "
        f"status={report.status.value}; code={code}; order_state={state}; "
        f"boundary_calls={len(calls)}"
    )


_SNAPSHOT_DONOR_CALLS: list[str] = []
_SNAPSHOT_DONOR_VALUE: native_module.NativePaperMachineSnapshot | None = None
