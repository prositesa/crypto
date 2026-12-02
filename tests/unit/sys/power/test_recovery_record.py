"""Independent DATA goldens and input controls; no I/O, receipt or recovery producer."""

from dataclasses import replace
from decimal import Decimal
from typing import cast

import pytest

from trader.sys.power import recovery_record as subject
from trader.sys.power.power_start import PowerStartEvidence, PowerUnknown
from trader.sys.power.recovery_record import (
    RecoveryObservation,
    RecoveryRecordError,
    decode_recovery_observation,
    encode_recovery_observation,
)
from trader.sys.power.restart import RESTART_UNKNOWN, RestartEvidence
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractFamily, ContractVenue, quantity_unit_of
from trader_domain.outage_model import (
    BootClass,
    OutageEvent,
    OutageEventKind,
    OutageRecord,
    OutageWindow,
    PositionState,
    ProtectionState,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import MarginType, VenueIncome, VenuePosition, VenueScope
from trader_domain.venues import InstrumentKey, VenueId, venue_of

_WINDOW = OutageWindow(start_ms=1000, end_ms=2000, precision_s=10)
_POWER = PowerStartEvidence(
    restart=RestartEvidence(boot_class=BootClass.PROCESS_RESTART, window=_WINDOW),
    crashes_in_hour=0,
    unknown=(),
)
# These literal bytes are independently specified, not derived from the subject.
_UNREAD = b'{"outage":null,"power":null,"publication_id":null,"recovery_id":"unread","v":1}'
_UNKNOWN = (
    b'{"outage":null,"power":{"crashes_in_hour":null,"restart":'
    b'{"boot_class":null,"window":null},"unknown":["CRASH_LOG_FILE_REFUSED"]},'
    b'"publication_id":null,"recovery_id":"unknown","v":1}'
)
_POWER_BYTES = (
    b'{"crashes_in_hour":0,"restart":{"boot_class":"PROCESS_RESTART",'
    b'"window":{"end_ms":2000,"precision_s":10,"start_ms":1000}},"unknown":[]}'
)
_EMPTY_OUTAGE = (
    b'{"boot_class":"PROCESS_RESTART","container_start_ms":null,"gap_events":[], '
    b'"nvme_wait_ms":null,"positions_after":[],"positions_before":[], '
    b'"protected_ms":null,"recovered_ms":null,'
    b'"window":{"end_ms":2000,"precision_s":10,"start_ms":1000}}'
).replace(b", ", b",")
_KNOWN_EMPTY = (
    b'{"outage":'
    + _EMPTY_OUTAGE
    + b',"power":'
    + _POWER_BYTES
    + b',"publication_id":null,"recovery_id":"empty","v":1}'
)
_INCOME_OUTAGE = (
    b'{"boot_class":"PROCESS_RESTART","container_start_ms":null,"gap_events":['
    b'{"fact":{"amount":"-1.25","asset":"USDT","event_time_ms":2500,'
    b'"income_type":"FUNDING_FEE","key":null,"scope":{"book":"PAPER",'
    b'"segment":"USD_M","venue_id":"BINANCE"},"transaction_id":"funding-1"},'
    b'"kind":"FUNDING"}],"nvme_wait_ms":null,"positions_after":[], '
    b'"positions_before":null,"protected_ms":null,"recovered_ms":3000,'
    b'"window":{"end_ms":2000,"precision_s":10,"start_ms":1000}}'
).replace(b", ", b",")
_KNOWN_RECORD = (
    b'{"outage":'
    + _INCOME_OUTAGE
    + b',"power":'
    + _POWER_BYTES
    + b',"publication_id":"native publication metadata",'
    b'"recovery_id":"funding","v":1}'
)


def _outage(
    *,
    recovered_ms: int | None = None,
    gap_events: tuple[OutageEvent, ...] | None = None,
    positions_before: tuple[PositionState, ...] | None = None,
    positions_after: tuple[PositionState, ...] | None = None,
) -> OutageRecord:
    return OutageRecord(
        boot_class=BootClass.PROCESS_RESTART,
        window=_WINDOW,
        recovered_ms=recovered_ms,
        gap_events=gap_events,
        positions_before=positions_before,
        positions_after=positions_after,
    )


def test_unread_and_explicit_unknown_have_distinct_independent_goldens() -> None:
    unread = RecoveryObservation(recovery_id="unread", power=None)
    unknown = RecoveryObservation(
        recovery_id="unknown",
        power=PowerStartEvidence(
            restart=RESTART_UNKNOWN,
            crashes_in_hour=None,
            unknown=(PowerUnknown.CRASH_LOG_FILE_REFUSED,),
        ),
    )
    assert encode_recovery_observation(unread, max_bytes=len(_UNREAD)) == _UNREAD
    assert encode_recovery_observation(unknown, max_bytes=len(_UNKNOWN)) == _UNKNOWN
    assert decode_recovery_observation(_UNREAD, max_bytes=len(_UNREAD)) == unread
    restored = decode_recovery_observation(_UNKNOWN, max_bytes=len(_UNKNOWN))
    assert restored == unknown
    assert restored.power is not None
    assert restored.power.crashes_in_hour is None
    assert restored.power.restart.boot_class is None
    assert restored.power.restart.window is None


def test_known_empty_golden_does_not_turn_unknown_values_into_empty_or_zero() -> None:
    value = RecoveryObservation(
        recovery_id="empty",
        power=_POWER,
        outage=_outage(gap_events=(), positions_before=(), positions_after=()),
    )
    assert encode_recovery_observation(value, max_bytes=len(_KNOWN_EMPTY)) == _KNOWN_EMPTY
    restored = decode_recovery_observation(_KNOWN_EMPTY, max_bytes=len(_KNOWN_EMPTY))
    assert restored == value
    assert restored.outage is not None
    assert restored.outage.gap_events == ()
    assert restored.outage.positions_before == ()
    assert restored.outage.positions_after == ()
    assert restored.outage.recovered_ms is None
    assert restored.outage.nvme_wait_ms is None
    assert restored.power is not None
    assert restored.power.crashes_in_hour == 0
    unknown_sets = replace(value, outage=_outage())
    raw = encode_recovery_observation(unknown_sets, max_bytes=4096)
    assert b'"gap_events":null' in raw
    assert b'"positions_before":null' in raw
    assert b'"positions_after":null' in raw


def test_original_record_golden_preserves_scope_money_and_opaque_publication_metadata() -> None:
    income = VenueIncome(
        scope=VenueScope(
            book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        ),
        key=None,
        transaction_id="funding-1",
        income_type="FUNDING_FEE",
        asset="USDT",
        amount=Decimal("-1.250"),
        event_time_ms=2500,
    )
    value = RecoveryObservation(
        recovery_id="funding",
        power=_POWER,
        outage=_outage(
            recovered_ms=3000,
            gap_events=(OutageEvent(kind=OutageEventKind.FUNDING, fact=income),),
            positions_after=(),
        ),
        publication_id="native publication metadata",
    )
    assert encode_recovery_observation(value, max_bytes=len(_KNOWN_RECORD)) == _KNOWN_RECORD
    restored = decode_recovery_observation(_KNOWN_RECORD, max_bytes=len(_KNOWN_RECORD))
    assert restored == value
    assert restored.publication_id == "native publication metadata"
    assert restored.outage is not None
    assert restored.outage.gap_events is not None
    fact = restored.outage.gap_events[0].fact
    assert isinstance(fact, VenueIncome)
    assert fact.amount == Decimal("-1.25")
    assert fact.scope.book is RiskBook.PAPER


def _position(segment: ContractVenue, book: RiskBook) -> PositionState:
    return PositionState(
        position=VenuePosition(
            scope=VenueScope(book=book, venue_id=venue_of(segment), segment=segment),
            key=InstrumentKey(segment, "BTCUSDT"),
            family=ContractFamily.CRYPTO_PERPETUAL,
            signed_quantity=Decimal("-0.500"),
            qty_unit=quantity_unit_of(segment),
            entry_price=Decimal(40000),
            mark_price=Decimal(41000),
            liquidation_price=None,
            leverage=None,
            margin_type=MarginType.ISOLATED,
            margin_asset="USDT",
            unrealized_pnl=Decimal("-500.50"),
            update_time_ms=None,
        ),
        protection=ProtectionState.UNKNOWN,
    )


def test_positions_keep_original_book_venue_segment_and_money_types() -> None:
    positions = (
        _position(ContractVenue.USD_M, RiskBook.LIVE),
        _position(ContractVenue.BYBIT_LINEAR, RiskBook.PAPER),
    )
    value = RecoveryObservation(
        recovery_id="scoped", power=_POWER, outage=_outage(positions_before=positions)
    )
    raw = encode_recovery_observation(value, max_bytes=4096)
    assert b'"signed_quantity":"-0.5"' in raw
    assert b'"unrealized_pnl":"-500.5"' in raw
    restored = decode_recovery_observation(raw, max_bytes=4096)
    assert restored.outage is not None
    assert restored.outage.positions_before == positions
    assert positions[0].identity != positions[1].identity
    assert restored.outage.positions_after is None


@pytest.mark.parametrize("data", [_UNREAD, _UNKNOWN, _KNOWN_EMPTY, _KNOWN_RECORD])
def test_caller_bound_is_exact_and_checked_before_decode(
    data: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    value = decode_recovery_observation(data, max_bytes=len(data))

    def forbidden(_data: bytes) -> object:
        pytest.fail("oversized bytes must be refused before parsing")

    monkeypatch.setattr(subject, "loads_strict", forbidden)
    with pytest.raises(RecoveryRecordError, match="exceeds"):
        decode_recovery_observation(data, max_bytes=len(data) - 1)
    with pytest.raises(RecoveryRecordError, match="exceeds"):
        encode_recovery_observation(value, max_bytes=len(data) - 1)


@pytest.mark.parametrize("bound", [0, -1, True, 1.0, "1024", None])
def test_byte_bound_is_a_required_positive_native_integer(bound: object) -> None:
    with pytest.raises(RecoveryRecordError, match="positive native integer"):
        decode_recovery_observation(_UNREAD, max_bytes=cast("int", bound))
    with pytest.raises(RecoveryRecordError, match="positive native integer"):
        encode_recovery_observation(
            RecoveryObservation(recovery_id="unread", power=None), max_bytes=cast("int", bound)
        )


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"{",
        b"\xef\xbb\xbf" + _UNREAD,
        _UNREAD + b"\n",
        _UNREAD.replace(b'"v":1', b'"v":1,"v":1'),
        _UNREAD.replace(b'"v":1', b'"v":true'),
        _UNREAD.replace(b'"v":1', b'"v":2'),
        _UNKNOWN.replace(b'"boot_class":null', b'"boot_class":"HOST_REBOOT"'),
        _UNKNOWN.replace(b'"CRASH_LOG_FILE_REFUSED"', b'"UNKNOWN_REASON"'),
        _KNOWN_EMPTY.replace(b'"crashes_in_hour":0', b'"crashes_in_hour":false'),
        _KNOWN_EMPTY.replace(b'"crashes_in_hour":0', b'"crashes_in_hour":0,"extra":null'),
        _KNOWN_EMPTY.replace(_POWER_BYTES, b"null"),
        _KNOWN_EMPTY.replace(b'"PROCESS_RESTART"', b'"HOST_REBOOT"', 1),
        _KNOWN_EMPTY.replace(b'"start_ms":1000', b'"start_ms":999', 1),
        _KNOWN_RECORD.replace(b'"amount":"-1.25"', b'"amount":1'),
        _KNOWN_RECORD.replace(b'"amount":"-1.25"', b'"amount":-1.25'),
        _KNOWN_RECORD.replace(b'"amount":"-1.25"', b'"amount":"-1.250"'),
        _KNOWN_RECORD.replace(b'"venue_id":"BINANCE"', b'"venue_id":"BYBIT"'),
        _KNOWN_RECORD.replace(b'"recovery_id":"funding"', b'"recovery_id":""'),
        _KNOWN_RECORD.replace(
            b'"publication_id":"native publication metadata"', b'"publication_id":0'
        ),
    ],
)
def test_malformed_noncanonical_or_lossy_inputs_are_refused(data: bytes) -> None:
    with pytest.raises(RecoveryRecordError):
        decode_recovery_observation(data, max_bytes=4096)


def test_canonical_extra_fields_are_refused_without_quietly_dropping_them() -> None:
    raw = loads_strict(_UNREAD)
    assert isinstance(raw, dict)
    raw["unexpected"] = None
    with pytest.raises(RecoveryRecordError):
        decode_recovery_observation(canonical_bytes(raw), max_bytes=4096)


@pytest.mark.parametrize("identifier", ["", "has\x00nul", 123, False])
def test_identifiers_are_plain_nonempty_text_without_nul(identifier: object) -> None:
    with pytest.raises(ValueError, match="nonempty native text without NUL"):
        RecoveryObservation(recovery_id=cast("str", identifier), power=None)
    with pytest.raises(ValueError, match="nonempty native text without NUL"):
        RecoveryObservation(
            recovery_id="supplied", power=None, publication_id=cast("str", identifier)
        )


def test_outage_requires_matching_known_power_without_inventing_missing_facts() -> None:
    record = _outage()
    with pytest.raises(ValueError, match="matching known"):
        RecoveryObservation(recovery_id="unread", power=None, outage=record)
    unknown = PowerStartEvidence(restart=RESTART_UNKNOWN, crashes_in_hour=0, unknown=())
    with pytest.raises(ValueError, match="matching known"):
        RecoveryObservation(recovery_id="unknown", power=unknown, outage=record)
    with pytest.raises(ValueError, match="differ"):
        RecoveryObservation(
            recovery_id="boot",
            power=_POWER,
            outage=replace(record, boot_class=BootClass.HOST_REBOOT),
        )
    with pytest.raises(ValueError, match="differ"):
        RecoveryObservation(
            recovery_id="window",
            power=_POWER,
            outage=replace(record, window=OutageWindow(start_ms=999, end_ms=2000)),
        )
