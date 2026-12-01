"""OP17: the ReviewV1 parser and validator (``trader_domain.manage_review``), its corpus and the
mutants that turn each of its controls RED (plan 6.10, PM-8, M10-41 and M10-42).

Every control runs the real parser and validator on a concrete record and compares the actual
result. Each control is a plain function so its mutant test runs the SAME body against one
in-test mutant of the subject and expects it to fail. All values are SYNTHETIC; nothing here is a
real brain reply, a native run or phase acceptance.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Any, cast

import pytest

from tests.unit.position.support import make_facts, make_filters, make_profile, make_state
from trader.plans.review import ReviewedPosition
from trader_domain import manage_review as mr
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_eval import decide_manage, manage_merge
from trader_domain.manage_review import (
    MANAGE_ACTION_OF,
    PackedPosition,
    ReviewAnswer,
    ReviewFaultCode,
    ReviewPackIndex,
    ReviewRefusal,
    ReviewV1Action,
    ValidatedReview,
    review_answers_of,
    review_v1_of_bytes,
)
from trader_domain.manage_vocab import (
    ExitCategory,
    ManageAction,
    ManageReason,
    ReviewDirective,
    ReviewOutcome,
)

D = Decimal
PACK = "pck_review_0001"
LONG_TRADE = "trd_01JA0000000000000000000001"
SHORT_TRADE = "trd_01JA0000000000000000000002"
STRANGER = "trd_01JA0000000000000000000009"
LONG_VER = 3
SHORT_VER = 5
INDEX = ReviewPackIndex(
    PACK,
    {
        LONG_TRADE: PackedPosition(LONG_VER, PositionDirection.LONG, D("98.00")),
        SHORT_TRADE: PackedPosition(SHORT_VER, PositionDirection.SHORT, D("102.00")),
    },
)

Record = dict[str, Any]
Mutant = Callable[[pytest.MonkeyPatch], None]


def _position(**changes: object) -> Record:
    base: Record = {
        "trade_ref": LONG_TRADE,
        "action": "HOLD",
        "reduce_fraction": "0",
        "stop_price": "NONE",
        "trail_callback_pct": "NONE",
        "reason": "THESIS_INVALIDATED",
        "data_used": ["mkt_01", "fund_02"],
    }
    base.update(changes)
    return base


def _without(record: Record, key: str) -> Record:
    return {k: v for k, v in record.items() if k != key}


def _reply(*positions: Record, **changes: object) -> Record:
    base: Record = {"schema": "review.v1", "pack_ref": PACK, "positions": list(positions)}
    base.update(changes)
    return base


def _answers(record: object) -> ValidatedReview | ReviewRefusal:
    """The subject: parse (bytes through loads_strict) and validate against ``INDEX``. The
    contract is that a record never raises: a raise is reported as a failed control."""
    try:
        if isinstance(record, bytes):
            parsed = review_v1_of_bytes(record)
            if isinstance(parsed, ReviewRefusal):
                return parsed
            return mr.validate_review(parsed, INDEX)
        return review_answers_of(record, INDEX)
    except Exception as exc:
        raise AssertionError(f"a record raised {type(exc).__name__}: {exc}") from exc


# ---------------------------------------------------------------------------------------------
# The corpus
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Refused:
    record: object
    code: ReviewFaultCode
    where: str


@dataclass(frozen=True, slots=True)
class Accepted:
    record: object
    answers: tuple[ReviewAnswer, ...]


def _directive(
    action: ManageAction | None,
    *,
    ver: int = LONG_VER,
    stop: str | None = None,
    fraction: str | None = None,
    category: ExitCategory = ExitCategory.THESIS_INVALIDATED,
) -> ReviewDirective:
    return ReviewDirective(
        action=action,
        category=category,
        state_ver=ver,
        stop=None if stop is None else D(stop),
        reduce_fraction=None if fraction is None else D(fraction),
    )


_MANY = [_position(trade_ref=f"trd_{index:026d}") for index in range(mr.MAX_REVIEW_POSITIONS + 1)]

REFUSED: dict[str, Refused] = {
    "unknown_field_horizon": Refused(
        _reply(_position(horizon="240")), ReviewFaultCode.UNKNOWN_FIELD, "positions[0].horizon"
    ),
    "unknown_top_field": Refused(
        _reply(_position(), note="free text"), ReviewFaultCode.UNKNOWN_FIELD, "note"
    ),
    "missing_field": Refused(
        _reply(_without(_position(), "reason")),
        ReviewFaultCode.MISSING_FIELD,
        "positions[0].reason",
    ),
    "json_number_fraction": Refused(
        _reply(_position(reduce_fraction=0)),
        ReviewFaultCode.WRONG_TYPE,
        "positions[0].reduce_fraction",
    ),
    "json_number_stop": Refused(
        _reply(_position(action="TIGHTEN_STOP", stop_price=99)),
        ReviewFaultCode.WRONG_TYPE,
        "positions[0].stop_price",
    ),
    "json_fraction_bytes": Refused(
        json.dumps(_reply(_position())).replace('"0"', "0.25").encode("utf-8"),
        ReviewFaultCode.NOT_JSON,
        "review",
    ),
    "off_list_fraction": Refused(
        _reply(_position(action="REDUCE", reduce_fraction="0.6")),
        ReviewFaultCode.REDUCE_FRACTION,
        "positions[0].reduce_fraction",
    ),
    "reduce_of_zero": Refused(
        _reply(_position(action="REDUCE", reduce_fraction="0")),
        ReviewFaultCode.REDUCE_FRACTION,
        "positions[0].reduce_fraction",
    ),
    "fraction_on_hold": Refused(
        _reply(_position(reduce_fraction="0.5")),
        ReviewFaultCode.REDUCE_FRACTION,
        "positions[0].reduce_fraction",
    ),
    "action_add": Refused(
        _reply(_position(action="ADD")), ReviewFaultCode.OUTSIDE_ENUM, "positions[0].action"
    ),
    "action_widen": Refused(
        _reply(_position(action="WIDEN_STOP")),
        ReviewFaultCode.OUTSIDE_ENUM,
        "positions[0].action",
    ),
    "reason_outside_m23": Refused(
        _reply(_position(reason="ORDINARY_DIP")),
        ReviewFaultCode.OUTSIDE_ENUM,
        "positions[0].reason",
    ),
    "stop_on_hold": Refused(
        _reply(_position(stop_price="99.00")),
        ReviewFaultCode.STOP_PRICE,
        "positions[0].stop_price",
    ),
    "tighten_without_stop": Refused(
        _reply(_position(action="TIGHTEN_STOP")),
        ReviewFaultCode.STOP_PRICE,
        "positions[0].stop_price",
    ),
    "stop_with_exponent": Refused(
        _reply(_position(action="TIGHTEN_STOP", stop_price="9.9E1")),
        ReviewFaultCode.STOP_PRICE,
        "positions[0].stop_price",
    ),
    "callback_out_of_range": Refused(
        _reply(_position(action="SET_TRAIL", trail_callback_pct="10.5")),
        ReviewFaultCode.TRAIL_CALLBACK,
        "positions[0].trail_callback_pct",
    ),
    "callback_on_hold": Refused(
        _reply(_position(trail_callback_pct="1.0")),
        ReviewFaultCode.TRAIL_CALLBACK,
        "positions[0].trail_callback_pct",
    ),
    "wrong_schema": Refused(
        _reply(_position(), schema="review.v2"), ReviewFaultCode.SCHEMA, "schema"
    ),
    "new_trade_ref": Refused(
        _reply(_position(trade_ref="NEW")), ReviewFaultCode.TRADE_REF, "positions[0].trade_ref"
    ),
    "duplicate_trade_ref": Refused(
        _reply(_position(), _position(action="CLOSE")),
        ReviewFaultCode.DUPLICATE_TRADE,
        "positions[1].trade_ref",
    ),
    "data_used_not_text": Refused(
        _reply(_position(data_used=["mkt_01", 7])),
        ReviewFaultCode.DATA_USED,
        "positions[0].data_used",
    ),
    "too_many_positions": Refused(_reply(*_MANY), ReviewFaultCode.TOO_MANY_POSITIONS, "positions"),
    "not_a_mapping": Refused(["review.v1"], ReviewFaultCode.WRONG_TYPE, "review"),
    "stale_pack": Refused(
        _reply(_position(action="CLOSE"), pack_ref="pck_review_0000"),
        ReviewFaultCode.STALE_PACK,
        "pack_ref",
    ),
    "unknown_trade": Refused(
        _reply(_position(trade_ref=STRANGER)),
        ReviewFaultCode.UNKNOWN_TRADE,
        "positions[0].trade_ref",
    ),
    "widening_long": Refused(
        _reply(_position(action="TIGHTEN_STOP", stop_price="97.90")),
        ReviewFaultCode.WIDENING,
        "positions[0].stop_price",
    ),
    "equal_stop_long": Refused(
        _reply(_position(action="TIGHTEN_STOP", stop_price="98.00")),
        ReviewFaultCode.WIDENING,
        "positions[0].stop_price",
    ),
    "widening_short": Refused(
        _reply(_position(trade_ref=SHORT_TRADE, action="TIGHTEN_STOP", stop_price="102.50")),
        ReviewFaultCode.WIDENING,
        "positions[0].stop_price",
    ),
    "set_trail_code_only": Refused(
        _reply(_position(action="SET_TRAIL", trail_callback_pct="1.5")),
        ReviewFaultCode.CODE_ONLY,
        "positions[0].action",
    ),
}

ACCEPTED: dict[str, Accepted] = {
    "hold": Accepted(_reply(_position()), (ReviewAnswer(LONG_TRADE, _directive(None)),)),
    "reduce_half": Accepted(
        _reply(_position(action="REDUCE", reduce_fraction="0.5")),
        (ReviewAnswer(LONG_TRADE, _directive(ManageAction.REDUCE, fraction="0.5")),),
    ),
    "close": Accepted(
        _reply(_position(action="CLOSE", reason="REGIME_CHANGE")),
        (
            ReviewAnswer(
                LONG_TRADE,
                _directive(ManageAction.CLOSE, category=ExitCategory.REGIME_CHANGE),
            ),
        ),
    ),
    "tighten_long": Accepted(
        _reply(_position(action="TIGHTEN_STOP", stop_price="99.50")),
        (ReviewAnswer(LONG_TRADE, _directive(ManageAction.TIGHTEN_STOP, stop="99.50")),),
    ),
    "tighten_short_and_hold_long": Accepted(
        _reply(
            _position(trade_ref=SHORT_TRADE, action="TIGHTEN_STOP", stop_price="101.00"),
            _position(),
        ),
        (
            ReviewAnswer(
                SHORT_TRADE,
                _directive(ManageAction.TIGHTEN_STOP, ver=SHORT_VER, stop="101.00"),
            ),
            ReviewAnswer(LONG_TRADE, _directive(None)),
        ),
    ),
    "bytes_reply": Accepted(
        json.dumps(_reply(_position(action="CLOSE"))).encode("utf-8"),
        (ReviewAnswer(LONG_TRADE, _directive(ManageAction.CLOSE)),),
    ),
}


def check_refused(name: str) -> None:
    """The control: the reply is refused, with the expected code at the expected path."""
    case = REFUSED[name]
    result = _answers(case.record)
    assert isinstance(result, ReviewRefusal), (name, result)
    assert (case.code, case.where) in {(f.code, f.where) for f in result.faults}, (
        name,
        result.faults,
    )


def check_accepted(name: str) -> None:
    """The control: the reply is accepted with exactly the expected directives."""
    case = ACCEPTED[name]
    result = _answers(case.record)
    assert isinstance(result, ValidatedReview), (name, result)
    assert result.pack_ref == PACK
    assert result.answers == case.answers, name


@pytest.mark.parametrize("name", sorted(REFUSED))
def test_the_refusal_corpus(name: str) -> None:
    check_refused(name)


@pytest.mark.parametrize("name", sorted(ACCEPTED))
def test_the_valid_corpus(name: str) -> None:
    check_accepted(name)


# ---------------------------------------------------------------------------------------------
# One mutant per control
# ---------------------------------------------------------------------------------------------


def _set(name: str, value: object) -> Mutant:
    def apply(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(mr, name, value)

    return apply


def _consistency_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    """A parser that reads a fraction, stop or callback without checking it fits the action."""
    fraction_of = mr._fraction_of
    optional = mr._optional_decimal

    def loose_fraction(fields: Any, _action: object) -> Decimal | None:
        return fraction_of(fields, None)

    def loose_optional(fields: Any, key: str, **kwargs: Any) -> Decimal | None:
        kwargs["wanted"] = fields.record[key] != mr.NONE_TEXT
        return optional(fields, key, **kwargs)

    monkeypatch.setattr(mr, "_fraction_of", loose_fraction)
    monkeypatch.setattr(mr, "_optional_decimal", loose_optional)


def _remapped(**changes: ManageAction | None) -> Mutant:
    mapping = dict(MANAGE_ACTION_OF)
    mapping.update({ReviewV1Action(key): value for key, value in changes.items()})
    return _set("MANAGE_ACTION_OF", MappingProxyType(mapping))


def _fake_loads(data: bytes) -> object:
    return json.loads(data.decode("utf-8"), parse_float=Decimal)


REFUSAL_MUTANTS: dict[str, Mutant] = {
    "unknown_field_horizon": _set("POSITION_KEYS", (*mr.POSITION_KEYS, "horizon")),
    "unknown_top_field": _set("REVIEW_KEYS", (*mr.REVIEW_KEYS, "note")),
    "missing_field": _set("POSITION_KEYS", tuple(k for k in mr.POSITION_KEYS if k != "reason")),
    "json_number_fraction": _set("_text_of", str),
    "json_number_stop": _set("_text_of", str),
    "json_fraction_bytes": _set("loads_strict", _fake_loads),
    "off_list_fraction": _set("REDUCE_FRACTION_TEXTS", (*mr.REDUCE_FRACTION_TEXTS, "0.6")),
    "reduce_of_zero": _consistency_ignored,
    "fraction_on_hold": _consistency_ignored,
    "action_add": _set("_action_of", lambda _text: ReviewV1Action.HOLD),
    "action_widen": _set("_action_of", lambda _text: ReviewV1Action.HOLD),
    "reason_outside_m23": _set("_reason_of", lambda _text: ExitCategory.THESIS_INVALIDATED),
    "stop_on_hold": _consistency_ignored,
    "tighten_without_stop": _consistency_ignored,
    "stop_with_exponent": _set("_decimal_text", Decimal),
    "callback_out_of_range": _set("_callback_ok", lambda _value: True),
    "callback_on_hold": _consistency_ignored,
    "wrong_schema": _set("SCHEMA", "review.v2"),
    "new_trade_ref": _set("_is_trade_ref", lambda _text: True),
    "duplicate_trade_ref": _set("_duplicate_faults", lambda _positions: []),
    "data_used_not_text": _set("_data_used_of", lambda _fields: ()),
    "too_many_positions": _set("MAX_REVIEW_POSITIONS", 10_000),
    "not_a_mapping": _set("_mapping", lambda _value: {}),
    "stale_pack": _set("_same_pack", lambda _reply, _index: True),
    "unknown_trade": _set(
        "_packed_of",
        lambda _index, _ref: PackedPosition(0, PositionDirection.LONG, D("1")),
    ),
    "widening_long": _set("_tightens", lambda _side, _stop, _captured: True),
    "equal_stop_long": _set("_tightens", lambda _side, stop, captured: stop >= captured),
    "widening_short": _set("_tightens", lambda _side, stop, captured: stop > captured),
    "set_trail_code_only": _set("CODE_ONLY_ACTIONS", frozenset()),
}

ACCEPTED_MUTANTS: dict[str, Mutant] = {
    "hold": _remapped(HOLD=ManageAction.CLOSE),
    "reduce_half": _set("REDUCE_FRACTION_TEXTS", ("0", "0.25", "0.75")),
    "close": _remapped(CLOSE=None),
    "tighten_long": _set("_tightens", lambda _side, stop, captured: stop < captured),
    "tighten_short_and_hold_long": _set("_tightens", lambda _side, stop, captured: stop > captured),
    "bytes_reply": _set("SCHEMA", "review.v0"),
}


def test_every_control_has_its_mutant() -> None:
    assert set(REFUSAL_MUTANTS) == set(REFUSED)
    assert set(ACCEPTED_MUTANTS) == set(ACCEPTED)


@pytest.mark.parametrize("name", sorted(REFUSED))
def test_each_refusal_mutant_turns_its_control_red(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    REFUSAL_MUTANTS[name](monkeypatch)
    with pytest.raises(AssertionError):
        check_refused(name)


@pytest.mark.parametrize("name", sorted(ACCEPTED))
def test_each_acceptance_mutant_turns_its_control_red(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    ACCEPTED_MUTANTS[name](monkeypatch)
    with pytest.raises(AssertionError):
        check_accepted(name)


# ---------------------------------------------------------------------------------------------
# Values and shapes
# ---------------------------------------------------------------------------------------------


def test_a_faulty_position_refuses_the_whole_reply() -> None:
    result = _answers(_reply(_position(trade_ref=SHORT_TRADE), _position(action="ADD")))
    assert isinstance(result, ReviewRefusal)
    assert result.codes == {ReviewFaultCode.OUTSIDE_ENUM}


def test_a_set_trail_maps_to_the_code_only_trail_were_it_not_refused() -> None:
    assert MANAGE_ACTION_OF[ReviewV1Action.SET_TRAIL] is ManageAction.ADD_TRAIL
    assert set(MANAGE_ACTION_OF) == set(ReviewV1Action)
    assert ManageAction.ADD_TRAIL not in {
        MANAGE_ACTION_OF[a] for a in set(ReviewV1Action) - mr.CODE_ONLY_ACTIONS
    }


def test_odd_values_never_raise() -> None:
    records: tuple[object, ...] = (
        None,
        b"",
        b"\xef\xbb\xbf{}",
        {},
        {"schema": None, "pack_ref": "", "positions": None},
        {"schema": "review.v1", "pack_ref": PACK, "positions": [None, "x", []]},
        _reply(_position(trade_ref="", action="", reason="", data_used=None)),
        _reply(_position(stop_price="", trail_callback_pct="", reduce_fraction="")),
    )
    for record in records:
        result = _answers(record)
        assert isinstance(result, ReviewRefusal), record


def test_the_pack_index_refuses_malformed_rows() -> None:
    with pytest.raises(ValueError, match="pack index"):
        ReviewPackIndex("", {})
    with pytest.raises(ValueError, match="pack index"):
        ReviewPackIndex(PACK, {"NEW": INDEX.positions[LONG_TRADE]})
    with pytest.raises(ValueError, match="packed position"):
        PackedPosition(0, PositionDirection.FLAT, D("1"))
    with pytest.raises(ValueError, match="packed position"):
        PackedPosition(-1, PositionDirection.LONG, D("1"))


def check_plain_string_side_refused() -> None:
    """A plain str side equals the StrEnum member but is not it: the pack refuses it."""
    for side in ("LONG", "SHORT"):
        with pytest.raises(ValueError, match="packed position"):
            PackedPosition(0, cast("PositionDirection", side), D("98"))
    assert PackedPosition(0, PositionDirection.LONG, D("98")).side is PositionDirection.LONG


def check_tightens_never_defaults_to_short() -> None:
    """M10-41 per side, by the exact member; a str side is never tighter (never read as SHORT)."""
    assert mr._tightens(PositionDirection.LONG, D("99"), D("98")) is True
    assert mr._tightens(PositionDirection.LONG, D("90"), D("98")) is False
    assert mr._tightens(PositionDirection.SHORT, D("101"), D("102")) is True
    assert mr._tightens(PositionDirection.SHORT, D("110"), D("102")) is False
    assert mr._tightens(cast("PositionDirection", "LONG"), D("90"), D("98")) is False
    assert mr._tightens(PositionDirection.FLAT, D("90"), D("98")) is False


def test_a_plain_string_side_is_refused() -> None:
    check_plain_string_side_refused()


def test_mutant_membership_side_check_turns_the_str_side_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The pre-fix ``in`` membership test accepts the str ``"LONG"``."""
    open_sides = {PositionDirection.LONG, PositionDirection.SHORT}
    monkeypatch.setattr(mr, "_is_open_side", lambda side: side in open_sides)
    with pytest.raises(pytest.fail.Exception):
        check_plain_string_side_refused()


def test_tightens_matches_each_side_exactly() -> None:
    check_tightens_never_defaults_to_short()


def test_mutant_short_default_turns_the_tightens_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The pre-fix body read every non-LONG side, a str side included, as SHORT."""

    def short_default(side: PositionDirection, stop: Decimal, captured: Decimal) -> bool:
        if side is PositionDirection.LONG:
            return stop > captured
        return stop < captured

    monkeypatch.setattr(mr, "_tightens", short_default)
    with pytest.raises(AssertionError):
        check_tightens_never_defaults_to_short()


def test_each_answer_is_a_review_envelope_position() -> None:
    result = _answers(ACCEPTED["tighten_short_and_hold_long"].record)
    assert isinstance(result, ValidatedReview)
    for answer in result.answers:
        envelope = ReviewedPosition(
            trade_ref=answer.trade_ref,
            state_ver=answer.directive.state_ver,
            directive=answer.directive,
        )
        assert envelope.directive == answer.directive


# ---------------------------------------------------------------------------------------------
# End to end: the validator in front of manage_merge
# ---------------------------------------------------------------------------------------------


def _deliver(record: object, merge: Callable[..., Any]) -> object:
    """Validate a reply for the standard long trade and merge each answer with the code."""
    profile = make_profile()
    state = make_state(profile)
    facts = make_facts(mark=D("102.50"))
    filters = make_filters()
    index = ReviewPackIndex(
        PACK, {LONG_TRADE: PackedPosition(state.state_ver, profile.side, state.stop)}
    )
    validated = review_answers_of(record, index)
    if isinstance(validated, ReviewRefusal):
        return validated
    code = decide_manage(profile, state, facts, filters)
    return [
        merge(code, answer.directive, profile=profile, state=state, facts=facts, filters=filters)
        for answer in validated.answers
    ]


def check_end_to_end() -> None:
    """A validated tightening reaches manage_merge unchanged and is applied; a widening is
    refused by the validator and never reaches the merge."""
    calls: list[ReviewDirective] = []

    def spy(code: Any, review: ReviewDirective, **kwargs: Any) -> Any:
        calls.append(review)
        return manage_merge(code, review, **kwargs)

    tight = _position(action="TIGHTEN_STOP", stop_price="100.805")
    merged = _deliver(_reply(tight), spy)
    assert isinstance(merged, list)
    assert len(merged) == 1
    expected = _directive(ManageAction.TIGHTEN_STOP, ver=0, stop="100.805")
    assert calls == [expected]
    assert merged == _deliver(_reply(tight), manage_merge)
    assert merged[0].review is ReviewOutcome.APPLIED
    assert [(s.action, s.reason, s.stop) for s in merged[0].steps] == [
        (ManageAction.TIGHTEN_STOP, ManageReason.REVIEW_TIGHTEN, D("100.80"))
    ]
    calls.clear()
    widening = _deliver(_reply(_position(action="TIGHTEN_STOP", stop_price="97.90")), spy)
    assert isinstance(widening, ReviewRefusal)
    assert widening.codes == {ReviewFaultCode.WIDENING}
    assert calls == []


def test_a_validated_directive_reaches_the_merge_and_a_widening_never_does() -> None:
    check_end_to_end()


def test_mutant_accepted_widening_reaches_the_merge_and_turns_the_check_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """M10-41 at the boundary: a validator that lets a loosening through reaches the merge."""
    monkeypatch.setattr(mr, "_tightens", lambda _side, _stop, _captured: True)
    with pytest.raises(AssertionError):
        check_end_to_end()


def test_review_schema_position_allocation_is_explicit() -> None:
    assert mr.MAX_REVIEW_POSITIONS == 64
