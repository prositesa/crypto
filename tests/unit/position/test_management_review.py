"""Strict management-review data binding; no provider, recovery or order authority."""

import json
from dataclasses import replace
from decimal import Decimal
from typing import Any, cast

import pytest

from trader_domain import manage_review as review
from trader_domain.canonical_json import loads_strict
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_review import (
    ManagementPackedPosition,
    PackedPosition,
    ReviewFaultCode,
    ReviewPackIndex,
    ReviewRefusal,
    ReviewV1,
    ReviewV2,
    ReviewV2Action,
    review_schema_bytes,
    review_v1_of_bytes,
    review_v2_of,
    review_v2_of_bytes,
    validate_management_review,
    validate_review,
)
from trader_domain.manage_vocab import ExitCategory

TRADE = "trd_01JA0000000000000000000001"
OTHER = "trd_01JA0000000000000000000002"
PACK = "mpk_original_unit_pack"
VERSION = 7


def position(action: str = "HOLD", **changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "trade_ref": TRADE,
        "state_ver": VERSION,
        "action": action,
        "reduce_fraction": "0.5" if action == "REDUCE" else "0",
        "stop_price": "99" if action == "TIGHTEN_STOP" else "NONE",
        "trail_callback_pct": "1.5" if action == "SET_TRAIL" else "NONE",
        "reason": "THESIS_INVALIDATED",
        "data_used": ["observed_position_1"],
    }
    return {**row, **changes}


def document(*rows: dict[str, object], **changes: object) -> dict[str, object]:
    return {"schema": "review.v2", "pack_ref": PACK, "positions": list(rows), **changes}


def parsed(record: object) -> ReviewV2:
    found = review_v2_of(record)
    assert isinstance(found, ReviewV2), found
    return found


def refused(found: object, code: ReviewFaultCode) -> None:
    assert isinstance(found, ReviewRefusal), found
    assert code in found.codes


def index(
    side: PositionDirection = PositionDirection.LONG, stop: Decimal | None = Decimal(98)
) -> dict[str, ManagementPackedPosition]:
    return {TRADE: ManagementPackedPosition(VERSION, side, stop)}


@pytest.mark.parametrize(
    "action", ["HOLD", "REDUCE", "CLOSE", "TIGHTEN_STOP", "SET_TRAIL", "RE_STUDY"]
)
def test_every_original_action_and_explicit_restudy_survive_parsing(action: str) -> None:
    answer = review_v2_of_bytes(json.dumps(document(position(action))).encode("utf-8"))
    assert isinstance(answer, ReviewV2)
    assert answer.positions[0].action.value == action
    assert answer.positions[0].state_ver == VERSION
    assert answer.positions[0].data_used == ("observed_position_1",)
    if action == "SET_TRAIL":
        refused(validate_management_review(answer, PACK, index()), ReviewFaultCode.CODE_ONLY)
    else:
        assert validate_management_review(answer, PACK, index()) is answer


def test_restudy_is_never_collapsed_to_hold_or_a_close() -> None:
    answer = parsed(document(position("RE_STUDY")))
    row = answer.positions[0]
    hold = parsed(document(position("HOLD")))
    close = parsed(document(position("CLOSE")))
    assert (row.action, hold.positions[0].action, close.positions[0].action) == (
        ReviewV2Action.RE_STUDY,
        ReviewV2Action.HOLD,
        ReviewV2Action.CLOSE,
    )
    assert (row.reduce_fraction, row.stop_price, row.trail_callback_pct) == (None, None, None)
    assert validate_management_review(answer, PACK, index(stop=None)) is answer


@pytest.mark.parametrize("action", ["NO_TRADE", "UNKNOWN", "ADD", "UPDATE_STOP", "re_study"])
def test_unapproved_actions_never_become_management_directives(action: str) -> None:
    refused(review_v2_of(document(position(action))), ReviewFaultCode.OUTSIDE_ENUM)


@pytest.mark.parametrize("version", [True, False, "7", Decimal(7), 7.0, -1, None])
def test_version_echo_is_an_explicit_native_nonnegative_integer(version: object) -> None:
    refused(review_v2_of(document(position(state_ver=version))), ReviewFaultCode.WRONG_TYPE)


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"horizon": "240"}, ReviewFaultCode.UNKNOWN_FIELD),
        ({"reduce_fraction": 0.5}, ReviewFaultCode.WRONG_TYPE),
        ({"action": "REDUCE", "reduce_fraction": "0.6"}, ReviewFaultCode.REDUCE_FRACTION),
        ({"action": "RE_STUDY", "reduce_fraction": "0.25"}, ReviewFaultCode.REDUCE_FRACTION),
        ({"action": "RE_STUDY", "stop_price": "99"}, ReviewFaultCode.STOP_PRICE),
        ({"action": "RE_STUDY", "trail_callback_pct": "1"}, ReviewFaultCode.TRAIL_CALLBACK),
        ({"data_used": [False]}, ReviewFaultCode.DATA_USED),
        ({"reason": "UNKNOWN"}, ReviewFaultCode.OUTSIDE_ENUM),
    ],
)
def test_v2_keeps_the_original_field_and_action_restrictions(
    changes: dict[str, object], code: ReviewFaultCode
) -> None:
    row = position()
    row.update(changes)
    refused(review_v2_of(document(row)), code)


@pytest.mark.parametrize("price", ["NaN", "Infinity", "-Infinity", "1e2", "-1", "0", " 99 "])
def test_stop_is_a_plain_positive_finite_decimal_string(price: str) -> None:
    refused(
        review_v2_of(document(position("TIGHTEN_STOP", stop_price=price))),
        ReviewFaultCode.STOP_PRICE,
    )


@pytest.mark.parametrize(
    "data",
    [
        b'{"schema":"review.v2","schema":"review.v2","pack_ref":"x","positions":[]}',
        b'{"schema":"review.v2","pack_ref":"x","positions":[],"number":NaN}',
        b'{"schema":"review.v2","pack_ref":"x","positions":[],"number":Infinity}',
        b'{"schema":"review.v2","pack_ref":"x","positions":[],"number":0.5}',
    ],
)
def test_json_uses_the_original_strict_decoder(data: bytes) -> None:
    refused(review_v2_of_bytes(data), ReviewFaultCode.NOT_JSON)


def test_one_bad_position_refuses_the_complete_reply_and_duplicates_refuse() -> None:
    refused(
        review_v2_of(document(position("CLOSE"), position("ADD", trade_ref=OTHER))),
        ReviewFaultCode.OUTSIDE_ENUM,
    )
    refused(
        review_v2_of(document(position("CLOSE"), position("RE_STUDY"))),
        ReviewFaultCode.DUPLICATE_TRADE,
    )
    missing = position()
    del missing["state_ver"]
    refused(review_v2_of(document(missing)), ReviewFaultCode.MISSING_FIELD)


def test_pack_trade_and_version_are_rechecked_without_rewriting_the_answer() -> None:
    answer = parsed(document(position("CLOSE")))
    refused(validate_management_review(answer, "mpk_other", index()), ReviewFaultCode.STALE_PACK)
    refused(validate_management_review(answer, PACK, {}), ReviewFaultCode.UNKNOWN_TRADE)
    advanced = {TRADE: replace(index()[TRADE], state_ver=VERSION + 1)}
    refused(validate_management_review(answer, PACK, advanced), ReviewFaultCode.STALE_VERSION)
    assert answer.positions[0].state_ver == VERSION
    assert validate_management_review(answer, PACK, index()) is answer


@pytest.mark.parametrize(
    ("side", "known", "proposed", "accepted"),
    [
        (PositionDirection.LONG, "98", "99", True),
        (PositionDirection.LONG, "98", "98", False),
        (PositionDirection.LONG, "98", "97", False),
        (PositionDirection.SHORT, "102", "101", True),
        (PositionDirection.SHORT, "102", "102", False),
        (PositionDirection.SHORT, "102", "103", False),
    ],
)
def test_stop_changes_keep_the_original_strict_side_specific_tightening(
    side: PositionDirection, known: str, proposed: str, *, accepted: bool
) -> None:
    answer = parsed(document(position("TIGHTEN_STOP", stop_price=proposed)))
    found = validate_management_review(answer, PACK, index(side, Decimal(known)))
    if accepted:
        assert found is answer
    else:
        refused(found, ReviewFaultCode.WIDENING)


def test_missing_historical_stop_stays_unknown_and_cannot_authorize_a_change() -> None:
    tighten = parsed(document(position("TIGHTEN_STOP")))
    refused(
        validate_management_review(tighten, PACK, index(stop=None)),
        ReviewFaultCode.STOP_UNAVAILABLE,
    )
    for action in ("HOLD", "CLOSE", "REDUCE", "RE_STUDY"):
        answer = parsed(document(position(action)))
        assert validate_management_review(answer, PACK, index(stop=None)) is answer


def test_v1_remains_strict_and_uses_its_original_index_and_actions() -> None:
    row = position("TIGHTEN_STOP")
    del row["state_ver"]
    answer = review_v1_of_bytes(json.dumps(document(row, schema="review.v1")).encode("utf-8"))
    assert isinstance(answer, ReviewV1)
    bound = ReviewPackIndex(
        PACK, {TRADE: PackedPosition(VERSION, PositionDirection.LONG, Decimal(98))}
    )
    checked = validate_review(answer, bound)
    assert isinstance(checked, review.ValidatedReview)
    assert checked.answers[0].directive.state_ver == VERSION
    assert checked.answers[0].directive.stop == Decimal(99)
    refused(
        review_v1_of_bytes(json.dumps(document(position(), schema="review.v1")).encode("utf-8")),
        ReviewFaultCode.UNKNOWN_FIELD,
    )
    row["action"] = "RE_STUDY"
    row["stop_price"] = "NONE"
    refused(
        review_v1_of_bytes(json.dumps(document(row, schema="review.v1")).encode("utf-8")),
        ReviewFaultCode.OUTSIDE_ENUM,
    )


@pytest.mark.parametrize("schema_id", ["review.v1", "review.v2"])
def test_portable_schemas_keep_the_closed_parser_grammar(schema_id: str) -> None:
    data = review_schema_bytes(schema_id)
    schema = cast("dict[str, Any]", loads_strict(data))
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"schema", "pack_ref", "positions"}
    assert schema["properties"]["schema"]["enum"] == [schema_id]
    row = schema["properties"]["positions"]["items"]
    expected = {
        "trade_ref",
        "action",
        "reduce_fraction",
        "stop_price",
        "trail_callback_pct",
        "reason",
        "data_used",
    }
    actions = {"HOLD", "REDUCE", "CLOSE", "TIGHTEN_STOP", "SET_TRAIL"}
    if schema_id == "review.v2":
        expected.add("state_ver")
        actions.add("RE_STUDY")
        assert row["properties"]["state_ver"] == {"type": "integer", "minimum": 0}
    assert row["additionalProperties"] is False
    assert set(row["properties"]) == set(row["required"]) == expected
    assert set(row["properties"]["action"]["enum"]) == actions
    assert row["properties"]["reduce_fraction"]["enum"] == ["0", "0.25", "0.5", "0.75"]
    assert row["properties"]["stop_price"]["type"] == "string"
    assert review_schema_bytes(schema_id) == data
    with pytest.raises(ValueError, match="unknown review output schema"):
        review_schema_bytes("review.unknown")


def test_management_index_requires_actual_native_side_version_and_optional_finite_stop() -> None:
    with pytest.raises(ValueError, match="native current position version and side"):
        ManagementPackedPosition(state_ver=True, side=PositionDirection.LONG, stop=Decimal(98))
    with pytest.raises(ValueError, match="native current position version and side"):
        ManagementPackedPosition(VERSION, "LONG", Decimal(98))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="a known current stop is a positive finite Decimal"):
        ManagementPackedPosition(VERSION, PositionDirection.LONG, Decimal("NaN"))
    assert index(stop=None)[TRADE].stop is None
    answer = parsed(document(position("RE_STUDY")))
    assert answer.positions[0].reason is ExitCategory.THESIS_INVALIDATED
