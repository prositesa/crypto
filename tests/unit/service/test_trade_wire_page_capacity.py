"""Measure full healthy Trade pages at the original native wire byte boundary."""

import json
from decimal import Decimal
from typing import Literal

import pytest

from tests.unit.domain.market_support import captured_listing
from tests.unit.marketdata.hubrig import ask_of, bid_of, mark_of
from tests.unit.marketdata.support import full_universe
from trader_domain import health_wire as wire
from trader_domain import trade_display as td
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ClockOffsetState
from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    SessionGroup,
)
from trader_domain.market_models import (
    BookTop,
    DataSource,
    MarkPriceTick,
    SessionState,
    SessionType,
    SymbolSnapshot,
)
from trader_domain.market_quality import (
    Admission,
    DataState,
    InputKind,
    InputVerdict,
    SymbolRequirements,
    VerdictStatus,
    aggregate_global,
    aggregate_symbol,
)
from trader_domain.order_book import BookState

_AS_OF = 9_000_000_000_000_000
_RECEIVED = 8_999_999_999_999_000
_EXCHANGE_MS = 1_791_619_800_000
_REVISION = 37


def _records() -> tuple[ContractRecord, ...]:
    """Complete captured records, filled to64 with actual captured classifications.

    The existing full_universe fixture supplies neutral finite filters for the extra
    extra real USD-M symbols; no generated/renamed symbol or external data producer.
    """
    records = {
        row.symbol: row
        for label in ("fapi", "dapi")
        for row in captured_listing(label).records
        if row.is_trading and row.family is not ContractFamily.UNKNOWN
    }
    for listing in full_universe():
        for row in listing.records:
            if len(records) == 64:
                break
            if row.is_trading and row.family is not ContractFamily.UNKNOWN:
                records.setdefault(row.symbol, row)
        if len(records) == 64:
            break
    return tuple(records[symbol] for symbol in sorted(records))


def _evidence(profile: Literal["realistic", "bounded"]) -> tuple[tuple[str, int], ...]:
    if profile == "realistic":
        return (("age_ms", 12), ("sample_count", 64), ("last_update_id", 1234567))
    return tuple(
        (f"bounded-evidence-{index:02d}-".ljust(48, "x"), 9_223_372_036_854_775_807)
        for index in range(16)
    )


def _fresh(kind: InputKind, profile: Literal["realistic", "bounded"]) -> InputVerdict:
    return InputVerdict(
        kind=kind,
        state=DataState.FRESH,
        status=VerdictStatus.PASS,
        since_mono_ns=_RECEIVED,
        evidence=_evidence(profile),
    )


def _healthy_page(profile: Literal["realistic", "bounded"]) -> td.TradeUniversePage:
    global_verdict = aggregate_global(
        tuple(
            _fresh(kind, profile)
            for kind in (
                InputKind.LATENCY,
                InputKind.REST_RTT,
                InputKind.LOOP_LAG,
                InputKind.RECONNECTS,
                InputKind.RESUME,
                InputKind.BREADTH,
            )
        ),
        (),
        ClockOffsetState.OK,
        _AS_OF,
    )
    rows = []
    for record in _records():
        tag = 1 if record.venue is ContractVenue.USD_M else 2
        session = (
            None
            if record.session_group is SessionGroup.NONE
            else SessionState(
                group=record.session_group,
                session_type=SessionType.REGULAR,
                start_ms=_EXCHANGE_MS - 60_000,
                end_ms=_EXCHANGE_MS + 60_000,
                event_ms=_EXCHANGE_MS,
            )
        )
        snapshot = SymbolSnapshot(
            record=record,
            top=BookTop(
                symbol=record.symbol,
                bid=bid_of(record),
                bid_qty=Decimal(100),
                ask=ask_of(record),
                ask_qty=Decimal(120),
                update_id=1234567,
                event_ms=_EXCHANGE_MS,
                tx_ms=_EXCHANGE_MS - 1,
                source=DataSource.STREAM,
                venue_tag=tag,
            ),
            top_received_mono_ns=_RECEIVED,
            mark=MarkPriceTick(
                symbol=record.symbol,
                mark=mark_of(record),
                index=mark_of(record),
                next_funding_ms=_EXCHANGE_MS + 28_800_000,
                event_ms=_EXCHANGE_MS,
                source=DataSource.STREAM,
                estimated_settle=mark_of(record),
                funding_rate=Decimal("0.0001"),
                venue_tag=tag,
            ),
            mark_received_mono_ns=_RECEIVED,
            session=session,
            session_received_mono_ns=None if session is None else _RECEIVED,
            book_state=BookState.SYNCED,
            book_last_update_id=1234567,
        )
        verdict = aggregate_symbol(
            record,
            Admission.SCORED,
            tuple(
                _fresh(kind, profile)
                for kind in (
                    InputKind.CONNECTION,
                    InputKind.MARK,
                    InputKind.BOOK_TOP,
                    InputKind.PRICE,
                    InputKind.BOOK,
                    InputKind.CANDLES,
                )
            ),
            SymbolRequirements(book=True, candles=True),
            global_verdict,
            _AS_OF,
        )
        ticker = td.TradeTicker24h(
            symbol=record.symbol,
            venue=record.venue,
            volume_unit=(
                td.TradeVolumeUnit.BASE_QUOTE
                if record.venue is ContractVenue.USD_M
                else td.TradeVolumeUnit.CONTRACT_BASE
            ),
            event_ms=_EXCHANGE_MS,
            price_change=Decimal("0.125"),
            price_change_percent=Decimal("0.25"),
            weighted_average_price=mark_of(record),
            last_price=mark_of(record),
            last_quantity=Decimal("12.5"),
            open_price=bid_of(record),
            high_price=ask_of(record),
            low_price=bid_of(record),
            volume=Decimal("10000.125"),
            counter_volume=Decimal("1000000.125"),
            open_time_ms=_EXCHANGE_MS - 86_400_000,
            close_time_ms=_EXCHANGE_MS,
            first_trade_id=1000000,
            last_trade_id=1234567,
            trade_count=234568,
            pair=record.pair,
            venue_tag=tag,
        )
        rows.append(
            td.TradeUniverseRow(
                record=record,
                snapshot=snapshot,
                verdict=verdict,
                ticker24h=td.ObservedTicker24h(
                    ticker=ticker,
                    received_mono_ns=_RECEIVED,
                    source=DataSource.STREAM,
                    connection="fstream/market",
                    generation=23,
                ),
            )
        )
    return td.TradeUniversePage(
        as_of_mono_ns=_AS_OF, revision=_REVISION, rows=tuple(rows), next_after=None
    )


@pytest.mark.parametrize("profile", ["realistic", "bounded"])
def test_full_healthy_64_row_page_encodes_at_original_wire_cap(
    profile: Literal["realistic", "bounded"],
    capsys: pytest.CaptureFixture[str],
) -> None:
    page = _healthy_page(profile)
    assert len(page.rows) == 64
    assert len({row.record.symbol for row in page.rows}) == 64
    assert {row.record.venue for row in page.rows} == {ContractVenue.USD_M, ContractVenue.COIN_M}
    assert all(row.verdict.gate_open and not row.verdict.excluded for row in page.rows)
    assert all(len(row.verdict.inputs) == 6 for row in page.rows)
    assert any(row.snapshot.session is not None for row in page.rows)
    assert all(row.snapshot.top is not None and row.snapshot.mark is not None for row in page.rows)
    reply = wire.TradeUniverseReply(
        v=1, request_id="page-capacity-64", verb="trade.universe", page=page
    )
    body = canonical_bytes(reply.model_dump(mode="python"))
    with capsys.disabled():
        print(  # noqa: T201 - measured frame bytes must precede the first actual codec failure
            json.dumps(
                {
                    "profile": profile,
                    "rows": len(page.rows),
                    "body_bytes": len(body),
                    "cap_bytes": 262144,
                    "revision": page.revision,
                    "as_of": page.as_of_mono_ns,
                }
            ),
            flush=True,
        )
    frame = wire.encode_reply(reply)
    assert wire.frame_length(frame[:4]) == len(body)
    assert frame[4:] == body
    assert len(body) <= 262144
    assert wire.decode_reply(frame) == reply
