"""The Trade Intent schema (Phase 4 plan, task R2, decision D-26 and amendment 3).

Strictness: an unknown key, a missing key, NaN, an infinity, a JSON number in a money field, a float
anywhere, a confidence outside [0, 1] and more than three take-profits are refused; a JSON number in
a recorded-only field is read EXACTLY (``parse_float=Decimal``). The shape of every action is
fixed. The id is the golden vector of GLOSSARY 2.13, checked against an independent encoder (the
RFC 4648 base32 of the standard library, re-lettered to the Crockford alphabet). Since the
multi-venue task MV1 the id is version 2: the canonical object holds ``venue`` (the listing
segment); the version 1 vector of the same intent was ``ti_NYXJT73P47Z0ZTAMGW56VMAGS2`` (recorded in
.cache/mv-impl/MV1/note.txt). The brains' scope is asked with the reference symbol.
"""

import base64
import hashlib
import json
from decimal import Decimal
from typing import Any, Final

import pytest
from pydantic import ValidationError

from tests.unit.risk.support import (
    ARMING_ID,
    CLIENT_ORDER_ID,
    DECISION_ID,
    OPPORTUNITY_ID,
    STRATEGY_VERSION,
    TRADE_ID,
    intent_document,
    intent_json,
    make_intent,
)
from trader_domain.canonical_json import crockford_base32  # the one definition (merge 2026-10-16)
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_inputs import authority_admissible
from trader_domain.risk_intent import (
    AUTHORITY_PREFIX,
    MAX_INTENT_JSON_CHARS,
    REGISTERED_KIND,
    AuthorityKind,
    AuthorityScope,
    IntentAction,
    IntentKey,
    IntentOrigin,
    IntentSchemaError,
    RiskBook,
    TradeIntent,
    authority_ref_valid,
    parse_intent_json,
    trade_intent_id,
)
from trader_domain.risk_records import plain_object
from trader_domain.venues import InstrumentKey

GOLDEN_KEY_TEXT: Final = (
    '{"action":"ENTER_LONG","book":"PAPER","leg":0,"strategy_version_id":"brk_vol@v1.2#9f3a1c22",'
    '"symbol":"BTCUSDT","target_ref":"NONE","trade_ref":"NEW",'
    '"trigger_ref":"opp_01JC0000000000000000000000","v":2,"venue":"USD_M"}'
)
GOLDEN_ID: Final = "ti_J02WC314PP7HE3S7PNVZS58E0F"
"""Version 2 (multi-venue task MV1), re-pinned once; version 1 was ti_NYXJT73P47Z0ZTAMGW56VMAGS2."""
RETIRED_V1_ID: Final = "ti_NYXJT73P47Z0ZTAMGW56VMAGS2"
RFC_4648: Final = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
CROCKFORD: Final = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _oracle_id(key: dict[str, Any]) -> str:
    """GLOSSARY 2.13 by other means: json + hashlib + base64.b32encode, re-lettered."""
    text = json.dumps({"v": 2, **key}, sort_keys=True, separators=(",", ":"))
    rfc = base64.b32encode(hashlib.sha256(text.encode("ascii")).digest()).decode("ascii")
    return "ti_" + rfc.rstrip("=").translate(str.maketrans(RFC_4648, CROCKFORD))[:26]


def _refused(document: dict[str, Any]) -> None:
    with pytest.raises(IntentSchemaError):
        parse_intent_json(json.dumps(document))


def _key_fields(intent: TradeIntent) -> dict[str, Any]:
    return {name: getattr(intent, name) for name in IntentKey.model_fields}


# --- parsing and strictness ----------------------------------------------------------------------


def test_the_example_intent_parses_and_reads_back() -> None:
    intent = parse_intent_json(intent_json())
    assert intent == make_intent()
    assert intent.entry_price == Decimal("82760.00")
    assert intent.action is IntentAction.ENTER_LONG
    assert intent.entry_direction is PositionDirection.LONG
    assert TradeIntent.model_validate(plain_object(intent)) == intent


def test_bytes_are_parsed_too() -> None:
    assert parse_intent_json(intent_json().encode("utf-8")) == make_intent()


@pytest.mark.parametrize(
    "document",
    [
        intent_document(unknown_field=1),
        intent_document(
            protection={"stop": None, "take_profits": [], "trailing": None, "extra": 1}
        ),
        intent_document(sizing={"basis": "RISK_FRACTION", "value": "0.001", "size": "1"}),
    ],
    ids=["top level", "protection", "sizing"],
)
def test_an_unknown_key_is_refused_at_every_level(document: dict[str, Any]) -> None:
    _refused(document)


@pytest.mark.parametrize("name", ["leverage_request", "authority_scope", "reduce_fraction", "leg"])
def test_a_missing_key_is_refused_even_when_it_may_be_null(name: str) -> None:
    document = intent_document()
    del document[name]
    _refused(document)


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_the_json_constants_nan_and_infinity_are_refused(constant: str) -> None:
    text = intent_json().replace('"risk_reward": "2.0"', f'"risk_reward": {constant}')
    assert constant in text
    with pytest.raises(IntentSchemaError):
        parse_intent_json(text)


@pytest.mark.parametrize("text", ["NaN", "Infinity", "1E+5", "+1", ".5", "5.", " 5", "01", "1,5"])
def test_a_money_field_takes_a_plain_decimal_string_only(text: str) -> None:
    _refused(intent_document(entry_price=text))


@pytest.mark.parametrize("number", ["82760.0", "82760", "8.276E4"])
def test_a_json_number_in_a_money_field_is_refused(number: str) -> None:
    text = intent_json().replace('"entry_price": "82760.00"', f'"entry_price": {number}')
    assert f'"entry_price": {number}' in text
    with pytest.raises(IntentSchemaError):
        parse_intent_json(text)


def test_a_json_number_in_a_nested_money_field_is_refused() -> None:
    text = intent_json().replace('"trigger_price": "81518.60"', '"trigger_price": 81518.6')
    with pytest.raises(IntentSchemaError):
        parse_intent_json(text)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("entry_price", 82760.0),
        ("raw_confidence", 0.6),
        ("risk_reward", 2.0),
        ("expected_value_r", 0.3),
        ("leg", 0.0),
        ("leverage_request", 5.0),
        ("created_utc_ns", 1.0),
    ],
)
def test_a_float_is_refused_everywhere(name: str, value: float) -> None:
    with pytest.raises(ValidationError):
        make_intent(**{name: value})


def test_a_json_number_in_a_recorded_field_is_read_exactly() -> None:
    """``parse_float=Decimal``: 0.1 is one tenth, never the nearest binary float."""
    text = (
        intent_json()
        .replace('"risk_reward": "2.0"', '"risk_reward": 2.5')
        .replace('"raw_confidence": "0.6"', '"raw_confidence": 0.1')
        .replace('"expected_value_r": "0.3"', '"expected_value_r": -0.30000000000000004')
    )
    intent = parse_intent_json(text)
    assert intent.risk_reward == Decimal("2.5")
    assert intent.raw_confidence == Decimal("0.1")
    assert intent.expected_value_r == Decimal("-0.30000000000000004")
    binary_tenth = Decimal("0.1000000000000000055511151231257827021181583404541015625")
    assert intent.raw_confidence != binary_tenth


@pytest.mark.parametrize("value", ["0", "1", "0.5", 0, 1])
def test_a_confidence_in_the_unit_interval_is_accepted(value: object) -> None:
    assert make_intent(raw_confidence=value).raw_confidence == Decimal(str(value))


@pytest.mark.parametrize("value", ["1.01", "-0.01", "2", -1, True])
def test_a_confidence_outside_the_unit_interval_is_refused(value: object) -> None:
    with pytest.raises(ValidationError):
        make_intent(raw_confidence=value)


def _take_profits(count: int, fraction: str) -> dict[str, Any]:
    levels = [
        {"trigger_price": f"8{index}000.0", "fraction_of_position": fraction}
        for index in range(5, 5 + count)
    ]
    return {
        "stop": {"trigger_price": "81518.60", "working_type": "MARK_PRICE"},
        "take_profits": levels,
        "trailing": None,
    }


def test_three_take_profits_are_accepted_and_four_are_refused() -> None:
    protection = make_intent(protection=_take_profits(3, "0.3")).protection
    assert protection is not None
    assert len(protection.take_profits) == 3
    _refused(intent_document(protection=_take_profits(4, "0.2")))


def test_take_profits_never_close_more_than_the_position() -> None:
    make_intent(protection=_take_profits(2, "0.5"))
    _refused(intent_document(protection=_take_profits(2, "0.51")))


def test_a_repeated_key_is_refused() -> None:
    text = intent_json().replace('"leg": 0', '"leg": 0, "leg": 1')
    with pytest.raises(IntentSchemaError):
        parse_intent_json(text)


def test_a_document_that_is_too_long_is_refused_before_parsing() -> None:
    with pytest.raises(IntentSchemaError, match="too long"):
        parse_intent_json(" " * (MAX_INTENT_JSON_CHARS + 1))


def test_text_that_is_not_json_is_refused() -> None:
    with pytest.raises(IntentSchemaError):
        parse_intent_json("{not json")
    with pytest.raises(IntentSchemaError):
        parse_intent_json(b"\xff\xfe\x00")


def test_the_error_names_fields_never_values() -> None:
    with pytest.raises(IntentSchemaError) as caught:
        parse_intent_json(json.dumps(intent_document(entry_price="secret-price-123")))
    message = str(caught.value)
    assert "entry_price" in message
    assert "secret" not in message
    assert message.isascii()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("leverage_request", 0),
        ("leverage_request", 126),
        ("leverage_request", True),
        ("leverage_request", "5"),
        ("timeframe", "5m"),
        ("timeframe", "1d"),
        ("margin_type_pref", "UNKNOWN"),
        ("book", "paper"),
        ("symbol", "btcusdt"),
        ("venue", "SPOT"),
        ("venue", None),
        ("reference_symbol", "BTC-USDT"),
        ("reference_symbol", "btcusdt"),
        ("reference_symbol", None),
        ("strategy_version_id", "brk_vol@v1.2"),
        ("decision_id", "dec_123"),
        ("opportunity_id", "opp_0000000000000000000000000I"),
        ("trigger_ref", "has space"),
        ("evidence_refs", ["x"] * 17),
        ("created_utc_ns", -1),
        ("authority_valid_until_utc_ns", -1),
        ("authority_kind", "VOTE"),
    ],
)
def test_out_of_range_or_malformed_values_are_refused(name: str, value: object) -> None:
    with pytest.raises(ValidationError):
        make_intent(**{name: value})


def test_accepted_requests_keep_their_values() -> None:
    intent = make_intent(leverage_request=125, margin_type_pref="CROSSED", timeframe="15m")
    assert intent.leverage_request == 125
    assert intent.timeframe == "15m"


# --- the shape of each action --------------------------------------------------------------------

_NO_ORDER: Final = {"order_kind": None, "entry_price": None, "time_in_force": None}
_NO_ENTRY: Final = {
    "sizing": None,
    "leverage_request": None,
    "margin_type_pref": None,
    "invalidation_price": None,
}
_MARKET: Final = {"order_kind": "MARKET", "entry_price": None, "time_in_force": None}
_ON_TRADE: Final = {"trade_ref": TRADE_ID, "leg": 2}


def _shaped(action: str, **fields: Any) -> dict[str, Any]:
    return intent_document(action=action, **{**_ON_TRADE, **fields})


VALID_SHAPES: Final = {
    "ENTER_SHORT": intent_document(action="ENTER_SHORT", **_MARKET),
    "ADD": _shaped("ADD"),
    "REPLACE_ENTRY": _shaped("REPLACE_ENTRY", target_ref=CLIENT_ORDER_ID),
    "REDUCE": _shaped(
        "REDUCE", **_MARKET, **_NO_ENTRY, reduce_fraction="0.5", protection=None, timeframe=None
    ),
    "CLOSE": _shaped("CLOSE", **_NO_ENTRY, protection=None, timeframe=None),
    "MOVE_PROTECTION": _shaped("MOVE_PROTECTION", **_NO_ORDER, **_NO_ENTRY),
    "CANCEL_ENTRY": _shaped(
        "CANCEL_ENTRY",
        **_NO_ORDER,
        **_NO_ENTRY,
        target_ref=CLIENT_ORDER_ID,
        protection=None,
        timeframe=None,
    ),
}


@pytest.mark.parametrize("action", list(VALID_SHAPES))
def test_every_action_has_a_valid_shape(action: str) -> None:
    intent = parse_intent_json(json.dumps(VALID_SHAPES[action]))
    assert intent.action is IntentAction(action)


INVALID_SHAPES: Final = {
    "an entry on an existing trade": intent_document(trade_ref=TRADE_ID),
    "an entry with a leg": intent_document(leg=1),
    "an ADD on NEW": intent_document(action="ADD"),
    "an entry naming an order": intent_document(target_ref=CLIENT_ORDER_ID),
    "a cancel without its order": {**VALID_SHAPES["CANCEL_ENTRY"], "target_ref": "NONE"},
    "a cancel with a size": {
        **VALID_SHAPES["CANCEL_ENTRY"],
        "sizing": {"basis": "RISK_FRACTION", "value": "0.001"},
    },
    "a cancel with a timeframe": {**VALID_SHAPES["CANCEL_ENTRY"], "timeframe": "1h"},
    "a reduction without its fraction": {**VALID_SHAPES["REDUCE"], "reduce_fraction": None},
    "a reduction of the whole position": {**VALID_SHAPES["REDUCE"], "reduce_fraction": "1"},
    "a close with a fraction": {**VALID_SHAPES["CLOSE"], "reduce_fraction": "0.5"},
    "a close with a stop block": {
        **VALID_SHAPES["CLOSE"],
        "protection": intent_document()["protection"],
    },
    "a protection move with an order": {**VALID_SHAPES["MOVE_PROTECTION"], **_MARKET},
    "a protection move without protection": {**VALID_SHAPES["MOVE_PROTECTION"], "protection": None},
    "an entry without a size": intent_document(sizing=None),
    "an entry without protection": intent_document(protection=None),
    "an entry without a timeframe": intent_document(timeframe=None),
    "an entry without an order kind": intent_document(**_NO_ORDER),
    "a MARKET entry with a price": intent_document(order_kind="MARKET", time_in_force=None),
    "a LIMIT entry without a price": intent_document(entry_price=None),
    "a LIMIT entry without a time in force": intent_document(time_in_force=None),
    "a MARKET replacement": {**VALID_SHAPES["REPLACE_ENTRY"], **_MARKET},
    "an AI intent without its decision": intent_document(decision_id=None),
    "a reduction asking for leverage": {**VALID_SHAPES["REDUCE"], "leverage_request": 3},
}


@pytest.mark.parametrize("case", list(INVALID_SHAPES))
def test_a_field_the_action_does_not_use_or_needs_is_refused(case: str) -> None:
    _refused(INVALID_SHAPES[case])


def test_a_manual_intent_needs_no_decision_and_no_authority() -> None:
    intent = make_intent(
        origin="MANUAL",
        decision_id=None,
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
    )
    assert intent.origin is IntentOrigin.MANUAL


def test_a_missing_stop_reaches_the_engine() -> None:
    """``RISK.NO_STOP`` is the engine's to give (task R9), so the schema lets it through."""
    protection = make_intent(protection={"stop": None, "take_profits": [], "trailing": None})
    assert protection.protection is not None
    assert protection.protection.stop is None


# --- the brains' authority (plan amendment 3) ----------------------------------------------------


def test_a_malformed_authority_reaches_the_engine_which_refuses_it() -> None:
    intent = make_intent(authority_ref="plan-42", authority_kind="PLAN")
    assert not authority_ref_valid(intent.authority_ref, intent.authority_kind)


@pytest.mark.parametrize(
    ("ref", "kind", "valid"),
    [
        (DECISION_ID, AuthorityKind.PLAN, True),
        (ARMING_ID, AuthorityKind.ARMING, True),
        (ARMING_ID, AuthorityKind.LAB_ASSUMED_ARMED, True),
        (DECISION_ID, AuthorityKind.ARMING, False),
        (DECISION_ID, AuthorityKind.LAB_ASSUMED_ARMED, False),
        (ARMING_ID, AuthorityKind.PLAN, False),
        (None, AuthorityKind.PLAN, False),
        (DECISION_ID, None, False),
        ("dec_01JA000000000000000000000", AuthorityKind.PLAN, False),
        ("dec_01JA00000000000000000000O0", AuthorityKind.PLAN, False),
        (OPPORTUNITY_ID, AuthorityKind.PLAN, False),
    ],
)
def test_authority_ref_valid(ref: str | None, kind: AuthorityKind | None, valid: bool) -> None:
    assert authority_ref_valid(ref, kind) is valid


@pytest.mark.parametrize("book", list(RiskBook))
def test_the_lab_assumed_arming_reaches_the_engine_which_judges_its_book(book: RiskBook) -> None:
    """Hand-off H-5: the schema takes the lab's kind on every book and the engine admits it only on
    BACKTEST and SIMULATION; it stands for an arming, carries the arming prefix and is covered by
    a registered ARMING."""
    assert [kind.value for kind in AuthorityKind] == ["PLAN", "ARMING", "LAB_ASSUMED_ARMED"]
    assert set(AUTHORITY_PREFIX) == set(AuthorityKind)
    assert dict(REGISTERED_KIND) == {
        AuthorityKind.PLAN: "PLAN",
        AuthorityKind.ARMING: "ARMING",
        AuthorityKind.LAB_ASSUMED_ARMED: "ARMING",
    }
    intent = parse_intent_json(
        intent_json(book=book.value, authority_ref=ARMING_ID, authority_kind="LAB_ASSUMED_ARMED")
    )
    assert intent.book is book
    assert intent.authority_kind is AuthorityKind.LAB_ASSUMED_ARMED
    assert authority_ref_valid(intent.authority_ref, intent.authority_kind)
    lab = book in {RiskBook.BACKTEST, RiskBook.SIMULATION}
    assert authority_admissible(intent.book, intent.authority_kind) is lab


def _scope(**fields: Any) -> AuthorityScope:
    base: dict[str, Any] = {
        "symbols": [],
        "clusters": [],
        "families": [],
        "excluded_symbols": [],
        "sides": ["LONG"],
    }
    return AuthorityScope.model_validate({**base, **fields})


def test_a_scope_covers_its_symbols_clusters_and_families_on_its_sides() -> None:
    long, short = PositionDirection.LONG, PositionDirection.SHORT
    crypto = ContractFamily.CRYPTO_PERPETUAL
    by_symbol = _scope(symbols=["BTCUSDT"])
    assert by_symbol.covers("BTCUSDT", crypto, long)
    assert not by_symbol.covers("BTCUSDT", crypto, short)
    assert not by_symbol.covers("ETHUSDT", crypto, long)
    by_cluster = _scope(clusters=[{"name": "majors", "symbols": ["ETHUSDT"]}], sides=["SHORT"])
    assert by_cluster.covers("ETHUSDT", crypto, short)
    assert not by_cluster.covers("BTCUSDT", crypto, short)
    by_family = _scope(families=["CRYPTO_PERPETUAL"], excluded_symbols=["DOGEUSDT"])
    assert by_family.covers("SOLUSDT", crypto, long)
    assert not by_family.covers("DOGEUSDT", crypto, long)
    assert not by_family.covers("TSLAUSDT", ContractFamily.TRADIFI_PERPETUAL, long)
    assert not by_family.covers("SOLUSDT", ContractFamily.UNKNOWN, long)


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"symbols": ["BTCUSDT"], "sides": []},
        {"symbols": ["BTCUSDT"], "sides": ["FLAT"]},
        {"symbols": ["BTCUSDT", "BTCUSDT"]},
        {"families": ["UNKNOWN"]},
        {"symbols": ["BTCUSDT"], "sides": ["LONG", "LONG"]},
        {"clusters": [{"name": "a", "symbols": []}]},
        {"clusters": [{"name": "a b", "symbols": ["BTCUSDT"]}]},
    ],
)
def test_a_malformed_scope_is_refused(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _scope(**fields)


# --- trade_intent_id (GLOSSARY 2.13) -------------------------------------------------------------


def test_the_golden_intent_id() -> None:
    key = _key_fields(make_intent())
    text = json.dumps({"v": 2, **key}, sort_keys=True, separators=(",", ":"))
    assert text == GOLDEN_KEY_TEXT
    assert _oracle_id(key) == GOLDEN_ID
    assert make_intent().intent_id == GOLDEN_ID
    assert trade_intent_id(make_intent().intent_key) == GOLDEN_ID
    assert make_intent().intent_id != RETIRED_V1_ID


def test_the_retired_version_1_vector_is_the_old_object_without_the_venue() -> None:
    """The re-pin changed the id only by the version and the venue (GLOSSARY 2.13)."""
    key = {name: value for name, value in _key_fields(make_intent()).items() if name != "venue"}
    text = json.dumps({"v": 1, **key}, sort_keys=True, separators=(",", ":"))
    rfc = base64.b32encode(hashlib.sha256(text.encode("ascii")).digest()).decode("ascii")
    v1 = "ti_" + rfc.rstrip("=").translate(str.maketrans(RFC_4648, CROCKFORD))[:26]
    assert v1 == RETIRED_V1_ID
    assert set(IntentKey.model_fields) - set(key) == {"venue"}


def test_crockford_base32_is_rfc_4648_relettered() -> None:
    for data in (b"", b"\x00", b"\xff", bytes(range(32)), hashlib.sha256(b"x").digest()):
        rfc = base64.b32encode(data).decode("ascii").rstrip("=")
        assert crockford_base32(data) == rfc.translate(str.maketrans(RFC_4648, CROCKFORD))


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("strategy_version_id", "brk_vol@v1.3#9f3a1c22"),
        ("book", "LIVE"),
        ("symbol", "ETHUSDT"),
        ("venue", "BYBIT_LINEAR"),
        ("venue", "COIN_M"),
        ("action", "ENTER_SHORT"),
        ("trigger_ref", "evt_01JC0000000000000000000000"),
    ],
)
def test_every_key_field_changes_the_id(name: str, value: str) -> None:
    changed = make_intent(**{name: value})
    assert changed.intent_id != GOLDEN_ID
    assert changed.intent_id == _oracle_id(_key_fields(changed))


def test_leg_trade_ref_and_target_ref_change_the_id() -> None:
    replace = parse_intent_json(json.dumps(VALID_SHAPES["REPLACE_ENTRY"]))
    later = replace.model_copy(update={"leg": 3})
    assert len({replace.intent_id, later.intent_id, GOLDEN_ID}) == 3
    assert replace.intent_id == _oracle_id(_key_fields(replace))


def test_size_prices_decision_and_time_do_not_change_the_id() -> None:
    other = make_intent(
        entry_price="80000.0",
        sizing={"basis": "NOTIONAL_FRACTION", "value": "0.1"},
        decision_id=f"dec_{'1' * 26}",
        created_utc_ns=1,
        raw_confidence="0.9",
        reference_symbol="XBTUSDT",
    )
    assert other.intent_id == GOLDEN_ID


def test_the_same_decision_on_two_segments_is_two_intents() -> None:
    """BTCUSDT on USD-M and on Bybit linear (multi-venue task MV1): two ids, two instruments."""
    usd_m = make_intent()
    bybit = make_intent(venue="BYBIT_LINEAR")
    okx = make_intent(venue="OKX_SWAP", symbol="BTC-USDT-SWAP")
    assert len({usd_m.intent_id, bybit.intent_id, okx.intent_id}) == 3
    assert usd_m.instrument_key == InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
    assert bybit.instrument_key == InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
    assert okx.instrument_key == InstrumentKey(ContractVenue.OKX_SWAP, "BTC-USDT-SWAP")
    assert {usd_m.reference_symbol, bybit.reference_symbol, okx.reference_symbol} == {"BTCUSDT"}
    assert okx.intent_id == _oracle_id(_key_fields(okx))


def test_a_non_ascii_symbol_is_hashed_escaped() -> None:
    intent = make_intent(symbol="币安人生USDT", reference_symbol="币安人生USDT")
    assert intent.reference_symbol == "币安人生USDT"
    assert intent.intent_id == _oracle_id(_key_fields(intent))
    assert intent.book is RiskBook.PAPER
    assert intent.strategy_version_id == STRATEGY_VERSION


def _scoped(**scope: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "symbols": [],
        "clusters": [],
        "families": [],
        "excluded_symbols": [],
        "sides": ["LONG"],
    }
    return {**base, **scope}


def test_the_scope_is_asked_with_the_reference_symbol_never_the_venue_symbol() -> None:
    """Multi-venue task MV1 (mutation M1-2): the brains write reference symbols, so an intent
    routed to OKX BTC-USDT-SWAP or to Bybit SHIB1000USDT is covered by a scope of BTCUSDT or
    1000SHIBUSDT, and never by a scope that names the venue symbol."""
    long, short = PositionDirection.LONG, PositionDirection.SHORT
    crypto = ContractFamily.CRYPTO_PERPETUAL
    okx = make_intent(venue="OKX_SWAP", symbol="BTC-USDT-SWAP")
    assert okx.authority_covers(crypto, long)
    assert not okx.authority_covers(crypto, short)
    by_venue_symbol = make_intent(
        venue="OKX_SWAP",
        symbol="BTC-USDT-SWAP",
        authority_scope=_scoped(symbols=["BTC-USDT-SWAP"]),
    )
    assert not by_venue_symbol.authority_covers(crypto, long)
    bybit = make_intent(
        venue="BYBIT_LINEAR",
        symbol="SHIB1000USDT",
        reference_symbol="1000SHIBUSDT",
        authority_scope=_scoped(symbols=["1000SHIBUSDT"]),
    )
    assert bybit.authority_covers(crypto, long)
    bybit_by_venue_symbol = make_intent(
        venue="BYBIT_LINEAR",
        symbol="SHIB1000USDT",
        reference_symbol="1000SHIBUSDT",
        authority_scope=_scoped(symbols=["SHIB1000USDT"]),
    )
    assert not bybit_by_venue_symbol.authority_covers(crypto, long)
    excluded = make_intent(
        venue="OKX_SWAP",
        symbol="BTC-USDT-SWAP",
        authority_scope=_scoped(families=["CRYPTO_PERPETUAL"], excluded_symbols=["BTCUSDT"]),
    )
    assert not excluded.authority_covers(crypto, long)
    manual = make_intent(
        origin="MANUAL",
        decision_id=None,
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
    )
    assert not manual.authority_covers(crypto, long)
