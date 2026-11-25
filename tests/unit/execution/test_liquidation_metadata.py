"""Transient liquidation planning facts must preserve original receipt codecs."""

from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit
from trader_domain.exchange_models import OrderStatus, Side, TimeInForce
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    client_id,
)
from trader_domain.exec_journal import note_payload
from trader_domain.exec_machine import Evidence, EvidenceSource, OrderEvidence, ReadObservation
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venue_models import (
    AlgoType,
    MarginType,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import InstrumentKey, VenueId


def _codec_values(status: LiquidationStatus | None = None) -> dict[str, object]:
    scope = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
    key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
    position = VenuePosition(
        scope=scope,
        key=key,
        family=ContractFamily.CRYPTO_PERPETUAL,
        signed_quantity=Decimal("0.001"),
        qty_unit=QuantityUnit.BASE,
        entry_price=Decimal("82759.90"),
        mark_price=Decimal("82786.24"),
        liquidation_price=None,
        leverage=1,
        margin_type=MarginType.ISOLATED,
        margin_asset="USDT",
        unrealized_pnl=Decimal("0.02634"),
        update_time_ms=123,
    )
    result = VenueResult(
        ClassifiedOutcome(OutcomeClass.ACCEPTED, "paper:committed_read"),
        position,
        liquidation_status=status,
    )
    observation = ReadObservation(scope, key, position.family, "entry-codec-baseline", 456, result)
    return {"position": position, "result": result, "observation": observation}


# Literal original outputs captured on Linux97dcff before the product field existed.
_ORIGINAL_CODEC: dict[str, dict[str, str]] = {
    "observation": {
        "dump_json": (
            '{"scope":{"book":"PAPER","venue_id":"BINANCE","segment":"USD_M"}'
            ',"key":{"segment":"USD_M","symbol":"BTCUSDT"},"family":"CRYPTO_P'
            'ERPETUAL","client_id":"entry-codec-baseline","observed_mono_ns":'
            '456,"result":{"outcome":{"outcome_class":"ACCEPTED","rule":"pape'
            'r:committed_read","http_status":null,"exchange_code":null,"retry'
            '_after_s":null},"snapshot":{"scope":{"book":"PAPER","venue_id":"'
            'BINANCE","segment":"USD_M"},"key":{"segment":"USD_M","symbol":"B'
            'TCUSDT"},"family":"CRYPTO_PERPETUAL","signed_quantity":"0.001","'
            'qty_unit":"BASE","entry_price":"82759.90","mark_price":"82786.24'
            '","liquidation_price":null,"leverage":1,"margin_type":"ISOLATED"'
            ',"margin_asset":"USDT","unrealized_pnl":"0.02634","update_time_m'
            's":123},"native_code":null}}'
        ),
        "dump_python_repr": (
            "{'scope': {'book': <RiskBook.PAPER: 'PAPER'>, 'venue_id': <Venue"
            "Id.BINANCE: 'BINANCE'>, 'segment': <ContractVenue.USD_M: 'USD_M'"
            ">}, 'key': {'segment': <ContractVenue.USD_M: 'USD_M'>, 'symbol':"
            " 'BTCUSDT'}, 'family': <ContractFamily.CRYPTO_PERPETUAL: 'CRYPTO"
            "_PERPETUAL'>, 'client_id': 'entry-codec-baseline', 'observed_mon"
            "o_ns': 456, 'result': {'outcome': {'outcome_class': <OutcomeClas"
            "s.ACCEPTED: 'ACCEPTED'>, 'rule': 'paper:committed_read', 'http_s"
            "tatus': None, 'exchange_code': None, 'retry_after_s': None}, 'sn"
            "apshot': {'scope': {'book': <RiskBook.PAPER: 'PAPER'>, 'venue_id"
            "': <VenueId.BINANCE: 'BINANCE'>, 'segment': <ContractVenue.USD_M"
            ": 'USD_M'>}, 'key': {'segment': <ContractVenue.USD_M: 'USD_M'>, "
            "'symbol': 'BTCUSDT'}, 'family': <ContractFamily.CRYPTO_PERPETUAL"
            ": 'CRYPTO_PERPETUAL'>, 'signed_quantity': Decimal('0.001'), 'qty"
            "_unit': <QuantityUnit.BASE: 'BASE'>, 'entry_price': Decimal('827"
            "59.90'), 'mark_price': Decimal('82786.24'), 'liquidation_price':"
            " None, 'leverage': 1, 'margin_type': <MarginType.ISOLATED: 'ISOL"
            "ATED'>, 'margin_asset': 'USDT', 'unrealized_pnl': Decimal('0.026"
            "34'), 'update_time_ms': 123}, 'native_code': None}}"
        ),
        "json_mode_canonical": (
            '{"client_id":"entry-codec-baseline","family":"CRYPTO_PERPETUAL",'
            '"key":{"segment":"USD_M","symbol":"BTCUSDT"},"observed_mono_ns":'
            '456,"result":{"native_code":null,"outcome":{"exchange_code":null'
            ',"http_status":null,"outcome_class":"ACCEPTED","retry_after_s":n'
            'ull,"rule":"paper:committed_read"},"snapshot":{"entry_price":"82'
            '759.90","family":"CRYPTO_PERPETUAL","key":{"segment":"USD_M","sy'
            'mbol":"BTCUSDT"},"leverage":1,"liquidation_price":null,"margin_a'
            'sset":"USDT","margin_type":"ISOLATED","mark_price":"82786.24","q'
            'ty_unit":"BASE","scope":{"book":"PAPER","segment":"USD_M","venue'
            '_id":"BINANCE"},"signed_quantity":"0.001","unrealized_pnl":"0.02'
            '634","update_time_ms":123}},"scope":{"book":"PAPER","segment":"U'
            'SD_M","venue_id":"BINANCE"}}'
        ),
    },
    "position": {
        "dump_json": (
            '{"scope":{"book":"PAPER","venue_id":"BINANCE","segment":"USD_M"}'
            ',"key":{"segment":"USD_M","symbol":"BTCUSDT"},"family":"CRYPTO_P'
            'ERPETUAL","signed_quantity":"0.001","qty_unit":"BASE","entry_pri'
            'ce":"82759.90","mark_price":"82786.24","liquidation_price":null,'
            '"leverage":1,"margin_type":"ISOLATED","margin_asset":"USDT","unr'
            'ealized_pnl":"0.02634","update_time_ms":123}'
        ),
        "dump_python_repr": (
            "{'scope': {'book': <RiskBook.PAPER: 'PAPER'>, 'venue_id': <Venue"
            "Id.BINANCE: 'BINANCE'>, 'segment': <ContractVenue.USD_M: 'USD_M'"
            ">}, 'key': {'segment': <ContractVenue.USD_M: 'USD_M'>, 'symbol':"
            " 'BTCUSDT'}, 'family': <ContractFamily.CRYPTO_PERPETUAL: 'CRYPTO"
            "_PERPETUAL'>, 'signed_quantity': Decimal('0.001'), 'qty_unit': <"
            "QuantityUnit.BASE: 'BASE'>, 'entry_price': Decimal('82759.90'), "
            "'mark_price': Decimal('82786.24'), 'liquidation_price': None, 'l"
            "everage': 1, 'margin_type': <MarginType.ISOLATED: 'ISOLATED'>, '"
            "margin_asset': 'USDT', 'unrealized_pnl': Decimal('0.02634'), 'up"
            "date_time_ms': 123}"
        ),
        "json_mode_canonical": (
            '{"entry_price":"82759.90","family":"CRYPTO_PERPETUAL","key":{"se'
            'gment":"USD_M","symbol":"BTCUSDT"},"leverage":1,"liquidation_pri'
            'ce":null,"margin_asset":"USDT","margin_type":"ISOLATED","mark_pr'
            'ice":"82786.24","qty_unit":"BASE","scope":{"book":"PAPER","segme'
            'nt":"USD_M","venue_id":"BINANCE"},"signed_quantity":"0.001","unr'
            'ealized_pnl":"0.02634","update_time_ms":123}'
        ),
    },
    "result": {
        "dump_json": (
            '{"outcome":{"outcome_class":"ACCEPTED","rule":"paper:committed_r'
            'ead","http_status":null,"exchange_code":null,"retry_after_s":nul'
            'l},"snapshot":{"scope":{"book":"PAPER","venue_id":"BINANCE","seg'
            'ment":"USD_M"},"key":{"segment":"USD_M","symbol":"BTCUSDT"},"fam'
            'ily":"CRYPTO_PERPETUAL","signed_quantity":"0.001","qty_unit":"BA'
            'SE","entry_price":"82759.90","mark_price":"82786.24","liquidatio'
            'n_price":null,"leverage":1,"margin_type":"ISOLATED","margin_asse'
            't":"USDT","unrealized_pnl":"0.02634","update_time_ms":123},"nati'
            've_code":null}'
        ),
        "dump_python_repr": (
            "{'outcome': {'outcome_class': <OutcomeClass.ACCEPTED: 'ACCEPTED'"
            ">, 'rule': 'paper:committed_read', 'http_status': None, 'exchang"
            "e_code': None, 'retry_after_s': None}, 'snapshot': {'scope': {'b"
            "ook': <RiskBook.PAPER: 'PAPER'>, 'venue_id': <VenueId.BINANCE: '"
            "BINANCE'>, 'segment': <ContractVenue.USD_M: 'USD_M'>}, 'key': {'"
            "segment': <ContractVenue.USD_M: 'USD_M'>, 'symbol': 'BTCUSDT'}, "
            "'family': <ContractFamily.CRYPTO_PERPETUAL: 'CRYPTO_PERPETUAL'>,"
            " 'signed_quantity': Decimal('0.001'), 'qty_unit': <QuantityUnit."
            "BASE: 'BASE'>, 'entry_price': Decimal('82759.90'), 'mark_price':"
            " Decimal('82786.24'), 'liquidation_price': None, 'leverage': 1, "
            "'margin_type': <MarginType.ISOLATED: 'ISOLATED'>, 'margin_asset'"
            ": 'USDT', 'unrealized_pnl': Decimal('0.02634'), 'update_time_ms'"
            ": 123}, 'native_code': None}"
        ),
        "json_mode_canonical": (
            '{"native_code":null,"outcome":{"exchange_code":null,"http_status'
            '":null,"outcome_class":"ACCEPTED","retry_after_s":null,"rule":"p'
            'aper:committed_read"},"snapshot":{"entry_price":"82759.90","fami'
            'ly":"CRYPTO_PERPETUAL","key":{"segment":"USD_M","symbol":"BTCUSD'
            'T"},"leverage":1,"liquidation_price":null,"margin_asset":"USDT",'
            '"margin_type":"ISOLATED","mark_price":"82786.24","qty_unit":"BAS'
            'E","scope":{"book":"PAPER","segment":"USD_M","venue_id":"BINANCE'
            '"},"signed_quantity":"0.001","unrealized_pnl":"0.02634","update_'
            'time_ms":123}}'
        ),
    },
}


@pytest.mark.parametrize("status", [None, *LiquidationStatus])
def test_liquidation_metadata_preserves_original_codecs(status: LiquidationStatus | None) -> None:
    for name, value in _codec_values(status).items():
        adapter = TypeAdapter(type(value))
        expected = _ORIGINAL_CODEC[name]
        assert adapter.dump_json(value) == expected["dump_json"].encode("utf-8")
        assert repr(adapter.dump_python(value, mode="python")) == expected["dump_python_repr"]
        assert canonical_bytes(adapter.dump_python(value, mode="json")) == expected[
            "json_mode_canonical"
        ].encode("ascii")


def test_original_position_result_and_observation_bytes_still_decode() -> None:
    position = TypeAdapter(VenuePosition).validate_json(
        _ORIGINAL_CODEC["position"]["dump_json"], strict=True
    )
    result = TypeAdapter(VenueResult[VenuePosition]).validate_json(
        _ORIGINAL_CODEC["result"]["dump_json"], strict=True
    )
    observation = TypeAdapter(ReadObservation[VenuePosition]).validate_json(
        _ORIGINAL_CODEC["observation"]["dump_json"], strict=True
    )
    assert result.snapshot == position == observation.result.snapshot
    assert result.liquidation_status is None
    assert observation.result.liquidation_status is None


@pytest.mark.parametrize(
    ("supplied", "status"),
    [(False, None), (True, None), *((True, status) for status in LiquidationStatus)],
)
def test_query_note_roundtrip_excludes_only_transient_liquidation_metadata(
    status: LiquidationStatus | None, supplied: bool
) -> None:
    scope = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
    key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
    dispatch = DispatchKey("ti_" + "0" * 26, DispatchPurpose.PRIMARY, 0, 0)
    identity = client_id(dispatch, ClientIdRole.ENT, BookLetter.PAPER, key.segment, 0)
    order = VenueOrder(
        scope=scope,
        key=key,
        family=ContractFamily.CRYPTO_PERPETUAL,
        order_id="query-codec-order",
        client_id=identity,
        side=Side.BUY,
        order_type=AlgoType.LIMIT,
        status=OrderStatus.FILLED,
        quantity=Decimal("0.001"),
        executed_quantity=Decimal("0.001"),
        price=Decimal(82760),
        average_price=Decimal("82759.90"),
        tif=TimeInForce.GTC,
        good_till_date_ms=None,
        reduce_only=False,
        update_time_ms=123,
        ownership=Ownership.OWN,
    )
    outcome = ClassifiedOutcome(OutcomeClass.ACCEPTED, "paper:committed_read")
    result = (
        VenueResult(outcome, order, liquidation_status=status)
        if supplied
        else VenueResult(outcome, order)
    )
    evidence = OrderEvidence(EvidenceSource.QUERY, scope, key, order.family, identity, 456, result)
    note = loads_strict(note_payload(dispatch, evidence))
    assert isinstance(note, dict)
    expected = {
        "source": "Q",
        "scope": {"book": "PAPER", "venue_id": "BINANCE", "segment": "USD_M"},
        "key": {"segment": "USD_M", "symbol": "BTCUSDT"},
        "family": "CRYPTO_PERPETUAL",
        "client_id": identity,
        "observed_mono_ns": 456,
        "result": {
            "outcome": {
                "outcome_class": "ACCEPTED",
                "rule": "paper:committed_read",
                "http_status": None,
                "exchange_code": None,
                "retry_after_s": None,
            },
            "snapshot": {
                "scope": {"book": "PAPER", "venue_id": "BINANCE", "segment": "USD_M"},
                "key": {"segment": "USD_M", "symbol": "BTCUSDT"},
                "family": "CRYPTO_PERPETUAL",
                "order_id": "query-codec-order",
                "client_id": identity,
                "side": "BUY",
                "order_type": "LIMIT",
                "status": "FILLED",
                "quantity": "0.001",
                "executed_quantity": "0.001",
                "price": "82760",
                "average_price": "82759.9",
                "tif": "GTC",
                "good_till_date_ms": None,
                "reduce_only": False,
                "update_time_ms": 123,
                "ownership": "OWN",
            },
            "native_code": None,
        },
        "event": None,
        "ack_semantics": None,
    }
    # Literal independent wire fields preserve money/defaults; no schema tolerance.
    assert note["evidence"] == expected
    raw = canonical_bytes(note["evidence"])
    adapter = TypeAdapter[Evidence](Evidence)
    decoded = adapter.validate_json(raw, strict=True)
    assert isinstance(decoded, OrderEvidence)
    assert decoded.result is not None
    assert decoded.result.liquidation_status is None
    assert canonical_bytes(loads_strict(adapter.dump_json(decoded))) == raw
