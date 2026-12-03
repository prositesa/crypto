"""The ReviewV1 reply of a brain position review: its strict parser and its validator against the
MANAGE pack the review was asked about, mapped to ``ReviewDirective`` values (L0).

"What may this review reply say about the open trades of the pack it answers?" A brain review
(plan task OP17, role POSITION_MANAGER) answers with one ReviewV1 document; this module reads it
and checks it against an explicit index of the pack, and only what passes reaches
``manage_eval.manage_merge`` (PM-8). Refusals are VALUES, as in ``arming.arming_sheet_of``: a
record never raises, whatever it holds.

* ``review_v1_of`` (plan 6.10) reads ``{schema "review.v1", pack_ref, positions[]}``; each
  position is ``{trade_ref, action, reduce_fraction, stop_price, trail_callback_pct, reason,
  data_used}``. It refuses an unknown field (a ``horizon`` included: "there is no ADD, no widening
  and no horizon field: by schema"), a missing one, a JSON number where a decimal STRING belongs,
  a ``reduce_fraction`` off ``"0" | "0.25" | "0.5" | "0.75"``, an action outside HOLD, REDUCE,
  CLOSE, TIGHTEN_STOP and SET_TRAIL (ADD included), a reason outside the M§23 enum, a field that
  does not fit the action (a REDUCE of ``"0"``, a stop on anything but TIGHTEN_STOP, a callback on
  anything but SET_TRAIL) and a duplicate ``trade_ref``. ``review_v1_of_bytes`` first parses the
  bytes with ``canonical_json.loads_strict`` (a fraction or exponent number is refused there).
* ``validate_review`` checks a parsed reply against a ``ReviewPackIndex`` (the pack's
  ``pack_ref`` and, per trade, the captured ``state_ver``, side and stop in force):

  1. a reply for another pack is refused whole as STALE_PACK (M10-42);
  2. a ``trade_ref`` the pack does not hold is UNKNOWN_TRADE;
  3. a TIGHTEN_STOP whose stop is not STRICTLY tighter than the captured stop for the side (above
     it for a LONG, below it for a SHORT) is WIDENING (M10-41): it never reaches the merge;
  4. SET_TRAIL is CODE_ONLY (see the readings below);
  5. otherwise each position becomes a ``ReviewAnswer``: its ``ReviewDirective`` carries the
     pack's ``state_ver`` (the merge refuses it as STALE when the trade has moved since), HOLD
     becomes the directive with no action, REDUCE keeps its fraction (above zero).

  A reply with any fault is refused WHOLE: no answer means HOLD for every trade of the pack and
  the code exits keep running (OP17), so a refusal never blocks or weakens a code exit.

Readings (conservative, NOT decisions; the brain lead confirms or changes them):

* SET_TRAIL is refused as CODE_ONLY: the one exchange trailing order is the code's
  (``ManageAction.ADD_TRAIL`` is code-only and ``manage_merge`` refuses it as
  ``ReviewOutcome.CODE_ONLY``; ``ReviewDirective`` says whether OP17 refuses or maps SET_TRAIL is
  agreed with the brain lead, open). Were the refusal removed, SET_TRAIL would map to ADD_TRAIL,
  which the merge refuses too.
* One faulty position refuses the whole reply (as one faulty entry refuses a whole arming sheet).
* A REDUCE or CLOSE whose reason is not THESIS_INVALIDATED passes this validator: P4 AMENDMENT 6
  is ``manage_merge``'s check (``ReviewOutcome.NOT_INVALIDATED``) and is not duplicated here.
* ``data_used`` holds at most ``MAX_DATA_USED`` printable references (engineering bound); they are
  kept with the parsed position and never change a directive.

Owner document: the Phase 10-11 plan of 2026-10-15 (``.cache/p10-design/PLAN.md``) section 6.10
    (ReviewV1), task OP15 rule PM-8 (``manage_merge``: "a review never widens, extends H or adds
    (by the ReviewV1 schema and the validator)"), task OP17 (the validator corpus) and mutations
    M10-41 (a loosening accepted) and M10-42 (a review from an old pack applied); master-prompt
    M§22 and M§23 (``manage_vocab.ExitCategory``).
Filled in: Phase 11 (AR-P-11), task OP17, the L0 validator. The brain call, the MANAGE pack and
    the ReviewSink (``trader.agent.brain``) are not part of this module.

Pure L0: no I/O, no clock, no randomness, no float.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.canonical_json import (
    CONTENT_ID_CHARS,
    CROCKFORD_ALPHABET,
    CanonicalJsonError,
    canonical_bytes,
    loads_strict,
)
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_vocab import ExitCategory, ManageAction, ReviewDirective

SCHEMA: Final = "review.v1"
"""Plan 6.10: the ``schema`` value of a ReviewV1 reply."""
NONE_TEXT: Final = "NONE"
"""Plan 6.10: ``stop_price`` and ``trail_callback_pct`` of an action that sets neither."""
REDUCE_FRACTION_TEXTS: Final = ("0", "0.25", "0.5", "0.75")
"""Plan 6.10: ``reduce_fraction`` is one of these four decimal strings ("0" unless REDUCE)."""
TRAIL_CALLBACK_MIN: Final = Decimal("0.1")
TRAIL_CALLBACK_MAX: Final = Decimal(10)
"""Plan 6.10: ``trail_callback_pct`` is "NONE" or a decimal in 0.1..10 (inclusive)."""
MAX_REVIEW_POSITIONS: Final = 64
"""Engineering bound, no document id: the most positions one reply lists."""
MAX_DATA_USED: Final = 32
"""Engineering bound, no document id: the most data references one position lists."""
MAX_REF_CHARS: Final = 128
"""Engineering bound, no document id: the longest pack or data reference kept."""
MAX_DECIMAL_CHARS: Final = 40
"""Engineering bound, no document id: the longest decimal string read."""

REVIEW_KEYS: Final = ("schema", "pack_ref", "positions")
POSITION_KEYS: Final = (
    "trade_ref",
    "action",
    "reduce_fraction",
    "stop_price",
    "trail_callback_pct",
    "reason",
    "data_used",
)

_TRADE_REF: Final = re.compile(f"trd_[{CROCKFORD_ALPHABET}]{{{CONTENT_ID_CHARS}}}")
"""GLOSSARY 2.13: a trade is ``trd_`` + 26 Crockford characters (never ``NEW`` in a review)."""
_REF: Final = re.compile(r"[!-~]+")
_PLAIN_DECIMAL: Final = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?")
"""A plain non-negative decimal string: no sign, exponent, white space or leading zero."""


class ReviewV1Action(StrEnum):
    """Plan 6.10: what a review may ask for one trade. There is no ADD and no widening member."""

    HOLD = "HOLD"
    REDUCE = "REDUCE"
    CLOSE = "CLOSE"
    TIGHTEN_STOP = "TIGHTEN_STOP"
    SET_TRAIL = "SET_TRAIL"


CODE_ONLY_ACTIONS: Final = frozenset({ReviewV1Action.SET_TRAIL})
"""The conservative reading (pending the brain lead): the trailing order is the code's."""

MANAGE_ACTION_OF: Final = MappingProxyType(
    {
        ReviewV1Action.HOLD: None,
        ReviewV1Action.REDUCE: ManageAction.REDUCE,
        ReviewV1Action.CLOSE: ManageAction.CLOSE,
        ReviewV1Action.TIGHTEN_STOP: ManageAction.TIGHTEN_STOP,
        ReviewV1Action.SET_TRAIL: ManageAction.ADD_TRAIL,
    }
)
"""The ``ReviewDirective`` action of each ReviewV1 action (HOLD has none). SET_TRAIL never gets
here while it is CODE_ONLY; if it did, the merge would refuse ADD_TRAIL as CODE_ONLY too."""


class ReviewFaultCode(StrEnum):
    """Why a ReviewV1 reply is refused."""

    NOT_JSON = "NOT_JSON"
    UNKNOWN_FIELD = "UNKNOWN_FIELD"
    MISSING_FIELD = "MISSING_FIELD"
    WRONG_TYPE = "WRONG_TYPE"
    OUTSIDE_ENUM = "OUTSIDE_ENUM"
    SCHEMA = "SCHEMA"
    PACK_REF = "PACK_REF"
    TRADE_REF = "TRADE_REF"
    REDUCE_FRACTION = "REDUCE_FRACTION"
    STOP_PRICE = "STOP_PRICE"
    TRAIL_CALLBACK = "TRAIL_CALLBACK"
    DATA_USED = "DATA_USED"
    TOO_MANY_POSITIONS = "TOO_MANY_POSITIONS"
    DUPLICATE_TRADE = "DUPLICATE_TRADE"
    STALE_PACK = "STALE_PACK"
    """The reply answers another pack (M10-42)."""
    UNKNOWN_TRADE = "UNKNOWN_TRADE"
    WIDENING = "WIDENING"
    """A TIGHTEN_STOP at or looser than the captured stop (M10-41)."""
    CODE_ONLY = "CODE_ONLY"
    STALE_VERSION = "STALE_VERSION"
    STOP_UNAVAILABLE = "STOP_UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class ReviewFault:
    """One refusal of a reply and the path it concerns (``positions[1].stop_price``)."""

    code: ReviewFaultCode
    where: str


@dataclass(frozen=True, slots=True)
class ReviewRefusal:
    """A reply that is refused whole, with every fault found."""

    faults: tuple[ReviewFault, ...]

    @property
    def codes(self) -> frozenset[ReviewFaultCode]:
        """The fault codes, for a quick membership test."""
        return frozenset(fault.code for fault in self.faults)


def _is_trade_ref(text: str) -> bool:
    return _TRADE_REF.fullmatch(text) is not None


def _is_ref(text: str) -> bool:
    return len(text) <= MAX_REF_CHARS and _REF.fullmatch(text) is not None


def _holds_text(value: object, holds: Callable[[str], bool]) -> bool:
    """True when ``value`` is a string for which ``holds`` is true."""
    return isinstance(value, str) and holds(value)


def _decimal_text(text: str) -> Decimal | None:
    """The value of a plain decimal string; ``None`` for anything else."""
    if len(text) > MAX_DECIMAL_CHARS or _PLAIN_DECIMAL.fullmatch(text) is None:
        return None
    return Decimal(text)


def _text_of(value: object) -> str | None:
    """The text a field holds; ``None`` for anything that is not a string (a JSON number too)."""
    return value if isinstance(value, str) else None


def _action_of(text: str) -> ReviewV1Action | None:
    try:
        return ReviewV1Action(text)
    except ValueError:
        return None


def _reason_of(text: str) -> ExitCategory | None:
    try:
        return ExitCategory(text)
    except ValueError:
        return None


def _callback_ok(value: Decimal) -> bool:
    return TRAIL_CALLBACK_MIN <= value <= TRAIL_CALLBACK_MAX


@dataclass(frozen=True, slots=True)
class ReviewV1Position:
    """One parsed position of a reply: ``None`` stands for "NONE" (and for a "0" fraction).

    Raises:
        ValueError: a field that does not fit the action, or a value outside plan 6.10.
    """

    trade_ref: str
    action: ReviewV1Action
    reduce_fraction: Decimal | None
    stop_price: Decimal | None
    trail_callback_pct: Decimal | None
    reason: ExitCategory
    data_used: tuple[str, ...]

    def __post_init__(self) -> None:
        fraction = self.reduce_fraction
        data_used: object = self.data_used
        checks = (
            _holds_text(self.trade_ref, _is_trade_ref),
            isinstance(self.action, ReviewV1Action),
            isinstance(self.reason, ExitCategory),
            (fraction is not None) == (self.action is ReviewV1Action.REDUCE),
            fraction is None or fraction in {Decimal(t) for t in REDUCE_FRACTION_TEXTS[1:]},
            (self.stop_price is not None) == (self.action is ReviewV1Action.TIGHTEN_STOP),
            self.stop_price is None or self.stop_price > 0,
            (self.trail_callback_pct is not None) == (self.action is ReviewV1Action.SET_TRAIL),
            self.trail_callback_pct is None or _callback_ok(self.trail_callback_pct),
            isinstance(data_used, tuple)
            and len(data_used) <= MAX_DATA_USED
            and all(_holds_text(ref, _is_ref) for ref in data_used),
        )
        if not all(checks):
            raise ValueError("a ReviewV1 position is outside plan 6.10")


@dataclass(frozen=True, slots=True)
class ReviewV1:
    """One parsed reply (plan 6.10).

    Raises:
        ValueError: a malformed pack reference, too many positions or a repeated trade.
    """

    pack_ref: str
    positions: tuple[ReviewV1Position, ...]

    def __post_init__(self) -> None:
        positions: object = self.positions
        trades = [position.trade_ref for position in self.positions]
        checks = (
            _holds_text(self.pack_ref, _is_ref),
            isinstance(positions, tuple)
            and len(positions) <= MAX_REVIEW_POSITIONS
            and all(isinstance(p, ReviewV1Position) for p in positions),
            len(set(trades)) == len(trades),
        )
        if not all(checks):
            raise ValueError("a ReviewV1 reply is outside plan 6.10")


class _Fields:
    """Reads the fields of one record and collects its faults."""

    def __init__(self, record: Mapping[str, object], where: str) -> None:
        self.record = record
        self.where = where
        self.faults: list[ReviewFault] = []

    def at(self, key: str) -> str:
        return f"{self.where}.{key}" if self.where else key

    def fault(self, code: ReviewFaultCode, key: str) -> None:
        self.faults.append(ReviewFault(code, self.at(key)))

    def keys(self, expected: Sequence[str]) -> bool:
        present = set(self.record)
        for key in sorted(present - set(expected)):
            self.fault(ReviewFaultCode.UNKNOWN_FIELD, key)
        for key in expected:
            if key not in present:
                self.fault(ReviewFaultCode.MISSING_FIELD, key)
        return not self.faults

    def text(self, key: str) -> str | None:
        """The text at ``key``; ``None`` (with a WRONG_TYPE fault) when it is not a string."""
        value = _text_of(self.record[key])
        if value is None:
            self.fault(ReviewFaultCode.WRONG_TYPE, key)
        return value

    def checked(self, key: str, holds: Callable[[str], bool], code: ReviewFaultCode) -> str:
        """The text at ``key``, with ``code`` recorded when it fails ``holds`` (the empty string
        included: it is checked like any other value)."""
        value = self.text(key)
        if value is None:
            return ""
        if not holds(value):
            self.fault(code, key)
        return value


def _mapping(value: object) -> Mapping[str, object] | None:
    if isinstance(value, Mapping) and all(isinstance(key, str) for key in value):
        return value
    return None


def _fraction_of(fields: _Fields, action: ReviewV1Action | None) -> Decimal | None:
    text = fields.text("reduce_fraction")
    if text is None:
        return None
    if text not in REDUCE_FRACTION_TEXTS:
        fields.fault(ReviewFaultCode.REDUCE_FRACTION, "reduce_fraction")
        return None
    value = Decimal(text)
    if action is not None and (value > 0) != (action is ReviewV1Action.REDUCE):
        fields.fault(ReviewFaultCode.REDUCE_FRACTION, "reduce_fraction")
    return value if value > 0 else None


def _optional_decimal(
    fields: _Fields,
    key: str,
    *,
    wanted: bool,
    holds: Callable[[Decimal], bool],
    code: ReviewFaultCode,
) -> Decimal | None:
    """A decimal string when ``wanted`` (the action sets it), "NONE" otherwise."""
    text = fields.text(key)
    if text is None:
        return None
    if text == NONE_TEXT:
        if wanted:
            fields.fault(code, key)
        return None
    value = _decimal_text(text)
    if value is None or not holds(value) or not wanted:
        fields.fault(code, key)
        return None
    return value


def _data_used_of(fields: _Fields) -> tuple[str, ...]:
    value = fields.record["data_used"]
    if not isinstance(value, list | tuple):
        fields.fault(ReviewFaultCode.WRONG_TYPE, "data_used")
        return ()
    refs = tuple(item for item in value if isinstance(item, str) and _is_ref(item))
    if len(value) > MAX_DATA_USED or len(refs) != len(value):
        fields.fault(ReviewFaultCode.DATA_USED, "data_used")
    return refs


def _position_of(record: object, where: str) -> ReviewV1Position | list[ReviewFault]:
    mapping = _mapping(record)
    if mapping is None:
        return [ReviewFault(ReviewFaultCode.WRONG_TYPE, where)]
    fields = _Fields(mapping, where)
    if not fields.keys(POSITION_KEYS):
        return fields.faults
    trade_ref = fields.checked("trade_ref", _is_trade_ref, ReviewFaultCode.TRADE_REF)
    action_text = fields.text("action")
    action = None if action_text is None else _action_of(action_text)
    if action_text is not None and action is None:
        fields.fault(ReviewFaultCode.OUTSIDE_ENUM, "action")
    reason_text = fields.text("reason")
    reason = None if reason_text is None else _reason_of(reason_text)
    if reason_text is not None and reason is None:
        fields.fault(ReviewFaultCode.OUTSIDE_ENUM, "reason")
    fraction = _fraction_of(fields, action)
    stop = _optional_decimal(
        fields,
        "stop_price",
        wanted=action is ReviewV1Action.TIGHTEN_STOP,
        holds=lambda value: value > 0,
        code=ReviewFaultCode.STOP_PRICE,
    )
    callback = _optional_decimal(
        fields,
        "trail_callback_pct",
        wanted=action is ReviewV1Action.SET_TRAIL,
        holds=_callback_ok,
        code=ReviewFaultCode.TRAIL_CALLBACK,
    )
    data_used = _data_used_of(fields)
    if fields.faults or action is None or reason is None:
        return fields.faults
    return ReviewV1Position(
        trade_ref=trade_ref,
        action=action,
        reduce_fraction=fraction,
        stop_price=stop,
        trail_callback_pct=callback,
        reason=reason,
        data_used=data_used,
    )


def _duplicate_faults(positions: Sequence[ReviewV1Position]) -> list[ReviewFault]:
    faults: list[ReviewFault] = []
    seen: set[str] = set()
    for index, position in enumerate(positions):
        if position.trade_ref in seen:
            faults.append(
                ReviewFault(ReviewFaultCode.DUPLICATE_TRADE, f"positions[{index}].trade_ref")
            )
        seen.add(position.trade_ref)
    return faults


def review_v1_of(record: object) -> ReviewV1 | ReviewRefusal:
    """The reply a record describes, or every fault found (plan 6.10's refusal corpus)."""
    mapping = _mapping(record)
    if mapping is None:
        return ReviewRefusal((ReviewFault(ReviewFaultCode.WRONG_TYPE, "review"),))
    fields = _Fields(mapping, "")
    if not fields.keys(REVIEW_KEYS):
        return ReviewRefusal(tuple(fields.faults))
    fields.checked("schema", lambda text: text == SCHEMA, ReviewFaultCode.SCHEMA)
    pack_ref = fields.checked("pack_ref", _is_ref, ReviewFaultCode.PACK_REF)
    rows = mapping["positions"]
    positions: list[ReviewV1Position] = []
    faults = fields.faults
    if not isinstance(rows, list | tuple):
        faults.append(ReviewFault(ReviewFaultCode.WRONG_TYPE, "positions"))
    else:
        if len(rows) > MAX_REVIEW_POSITIONS:
            faults.append(ReviewFault(ReviewFaultCode.TOO_MANY_POSITIONS, "positions"))
        for index, row in enumerate(rows):
            parsed = _position_of(row, f"positions[{index}]")
            if isinstance(parsed, list):
                faults += parsed
            else:
                positions.append(parsed)
    faults += _duplicate_faults(positions)
    if faults:
        return ReviewRefusal(tuple(faults))
    return ReviewV1(pack_ref=pack_ref, positions=tuple(positions))


def review_v1_of_bytes(data: bytes) -> ReviewV1 | ReviewRefusal:
    """``review_v1_of`` of the strict JSON ``data`` (``canonical_json.loads_strict``)."""
    try:
        record = loads_strict(data)
    except CanonicalJsonError:
        return ReviewRefusal((ReviewFault(ReviewFaultCode.NOT_JSON, "review"),))
    return review_v1_of(record)


# ---------------------------------------------------------------------------------------------
# Validation against the pack
# ---------------------------------------------------------------------------------------------


def _is_open_side(side: object) -> bool:
    """True only for the exact LONG or SHORT member: ``PositionDirection`` is a StrEnum, so a
    membership test would let the plain string ``"LONG"`` through and ``_tightens`` would then
    read it as neither side."""
    return side is PositionDirection.LONG or side is PositionDirection.SHORT


@dataclass(frozen=True, slots=True)
class PackedPosition:
    """What the pack captured of one open trade: its ``state_ver``, side and stop in force.

    Raises:
        ValueError: a version below zero, a side that is not LONG or SHORT, a stop not above zero.
    """

    state_ver: int
    side: PositionDirection
    stop: Decimal

    def __post_init__(self) -> None:
        version: object = self.state_ver
        stop: object = self.stop
        checks = (
            type(version) is int and self.state_ver >= 0,
            _is_open_side(self.side),
            isinstance(stop, Decimal) and self.stop.is_finite() and self.stop > 0,
        )
        if not all(checks):
            raise ValueError("a packed position is outside the MANAGE pack")


@dataclass(frozen=True, slots=True)
class ReviewPackIndex:
    """The pack a review answers: its ``pack_ref`` and its trades by ``trade_ref``.

    Raises:
        ValueError: a malformed pack reference or trade reference, or a row that is not a
            ``PackedPosition``.
    """

    pack_ref: str
    positions: Mapping[str, PackedPosition]

    def __post_init__(self) -> None:
        rows = dict(self.positions)
        checks = (
            _holds_text(self.pack_ref, _is_ref),
            all(_holds_text(ref, _is_trade_ref) for ref in rows),
            all(isinstance(row, PackedPosition) for row in rows.values()),
        )
        if not all(checks):
            raise ValueError("a review pack index is outside the MANAGE pack")
        object.__setattr__(self, "positions", MappingProxyType(rows))


@dataclass(frozen=True, slots=True)
class ReviewAnswer:
    """One validated answer: the trade and the directive ``manage_merge`` receives for it."""

    trade_ref: str
    directive: ReviewDirective


@dataclass(frozen=True, slots=True)
class ValidatedReview:
    """A reply that passed the validator: the pack it answers and one answer per position."""

    pack_ref: str
    answers: tuple[ReviewAnswer, ...]


def _same_pack(reply: ReviewV1, index: ReviewPackIndex) -> bool:
    return reply.pack_ref == index.pack_ref


def _packed_of(index: ReviewPackIndex, trade_ref: str) -> PackedPosition | None:
    return index.positions.get(trade_ref)


def _tightens(side: PositionDirection, stop: Decimal, captured: Decimal) -> bool:
    """True when ``stop`` is strictly tighter than ``captured`` for ``side`` (M10-41).

    Each side is matched by its exact member; anything else is never tighter, so it is refused
    as widening rather than read as SHORT.
    """
    if side is PositionDirection.LONG:
        return stop > captured
    if side is PositionDirection.SHORT:
        return stop < captured
    return False


def _directive_of(position: ReviewV1Position, packed: PackedPosition) -> ReviewDirective:
    return ReviewDirective(
        action=MANAGE_ACTION_OF[position.action],
        category=position.reason,
        state_ver=packed.state_ver,
        stop=position.stop_price,
        reduce_fraction=position.reduce_fraction,
    )


def validate_review(reply: ReviewV1, index: ReviewPackIndex) -> ValidatedReview | ReviewRefusal:
    """The directives of ``reply`` for the trades of ``index``, or why the reply is refused."""
    if not _same_pack(reply, index):
        return ReviewRefusal((ReviewFault(ReviewFaultCode.STALE_PACK, "pack_ref"),))
    faults: list[ReviewFault] = []
    answers: list[ReviewAnswer] = []
    for number, position in enumerate(reply.positions):
        where = f"positions[{number}]"
        packed = _packed_of(index, position.trade_ref)
        if packed is None:
            faults.append(ReviewFault(ReviewFaultCode.UNKNOWN_TRADE, f"{where}.trade_ref"))
            continue
        if position.action in CODE_ONLY_ACTIONS:
            faults.append(ReviewFault(ReviewFaultCode.CODE_ONLY, f"{where}.action"))
            continue
        if position.stop_price is not None and not _tightens(
            packed.side, position.stop_price, packed.stop
        ):
            faults.append(ReviewFault(ReviewFaultCode.WIDENING, f"{where}.stop_price"))
            continue
        answers.append(ReviewAnswer(position.trade_ref, _directive_of(position, packed)))
    if faults:
        return ReviewRefusal(tuple(faults))
    return ValidatedReview(pack_ref=reply.pack_ref, answers=tuple(answers))


def review_answers_of(record: object, index: ReviewPackIndex) -> ValidatedReview | ReviewRefusal:
    """``validate_review`` of ``review_v1_of(record)``: the parse refusal when it does not parse."""
    reply = review_v1_of(record)
    if isinstance(reply, ReviewRefusal):
        return reply
    return validate_review(reply, index)


# Version 2: explicit recovered-position review. The V1 parser and validator above
# remain unchanged. A V2 result is advice for the existing management consumer;
# parsing, matching a version or RE_STUDY never grants an order or risk authority.

MANAGEMENT_SCHEMA: Final = "review.v2"
MANAGEMENT_POSITION_KEYS: Final = (*POSITION_KEYS, "state_ver")


class ReviewV2Action(StrEnum):
    """The original review actions and an explicit request for further study."""

    HOLD = "HOLD"
    REDUCE = "REDUCE"
    CLOSE = "CLOSE"
    TIGHTEN_STOP = "TIGHTEN_STOP"
    SET_TRAIL = "SET_TRAIL"
    RE_STUDY = "RE_STUDY"


@dataclass(frozen=True, slots=True)
class ReviewV2Position:
    """One explicit version-bound management answer; RE_STUDY remains its own action."""

    trade_ref: str
    state_ver: int
    action: ReviewV2Action
    reduce_fraction: Decimal | None
    stop_price: Decimal | None
    trail_callback_pct: Decimal | None
    reason: ExitCategory
    data_used: tuple[str, ...]

    def __post_init__(self) -> None:
        if type(self.state_ver) is not int or self.state_ver < 0:
            raise ValueError("a management answer echoes a nonnegative native version")
        if not isinstance(self.action, ReviewV2Action):
            raise TypeError("a management answer uses a review.v2 action")
        # Only the neutral field shape is shared with HOLD. The returned action
        # remains RE_STUDY and is never interpreted as HOLD or an order here.
        shape = (
            ReviewV1Action.HOLD
            if self.action is ReviewV2Action.RE_STUDY
            else ReviewV1Action(self.action.value)
        )
        ReviewV1Position(
            self.trade_ref,
            shape,
            self.reduce_fraction,
            self.stop_price,
            self.trail_callback_pct,
            self.reason,
            self.data_used,
        )


@dataclass(frozen=True, slots=True)
class ReviewV2:
    """A strict management reply. Missing answers carry no implicit action."""

    pack_ref: str
    positions: tuple[ReviewV2Position, ...]

    def __post_init__(self) -> None:
        if not _holds_text(self.pack_ref, _is_ref) or (
            type(self.positions) is not tuple
            or len(self.positions) > MAX_REVIEW_POSITIONS
            or any(not isinstance(row, ReviewV2Position) for row in self.positions)
        ):
            raise ValueError("a management reply is outside review.v2")
        if len({row.trade_ref for row in self.positions}) != len(self.positions):
            raise ValueError("a management reply repeats a trade")


def _restudy_of(fields: _Fields) -> ReviewV1Position | list[ReviewFault]:
    """Reuse V1's field readers for the explicit neutral RE_STUDY shape."""
    trade = fields.checked("trade_ref", _is_trade_ref, ReviewFaultCode.TRADE_REF)
    reason_text = fields.text("reason")
    reason = None if reason_text is None else _reason_of(reason_text)
    if reason_text is not None and reason is None:
        fields.fault(ReviewFaultCode.OUTSIDE_ENUM, "reason")
    fraction = _fraction_of(fields, ReviewV1Action.HOLD)
    stop = _optional_decimal(
        fields,
        "stop_price",
        wanted=False,
        holds=lambda value: value > 0,
        code=ReviewFaultCode.STOP_PRICE,
    )
    callback = _optional_decimal(
        fields,
        "trail_callback_pct",
        wanted=False,
        holds=_callback_ok,
        code=ReviewFaultCode.TRAIL_CALLBACK,
    )
    data_used = _data_used_of(fields)
    if fields.faults or reason is None:
        return fields.faults
    return ReviewV1Position(trade, ReviewV1Action.HOLD, fraction, stop, callback, reason, data_used)


def _management_position_of(record: object, where: str) -> ReviewV2Position | list[ReviewFault]:
    mapping = _mapping(record)
    if mapping is None:
        return [ReviewFault(ReviewFaultCode.WRONG_TYPE, where)]
    fields = _Fields(mapping, where)
    if not fields.keys(MANAGEMENT_POSITION_KEYS):
        return fields.faults
    version = mapping["state_ver"]
    if type(version) is not int or version < 0:
        fields.fault(ReviewFaultCode.WRONG_TYPE, "state_ver")
        return fields.faults
    restudy = mapping["action"] == ReviewV2Action.RE_STUDY.value
    parsed = (
        _restudy_of(fields)
        if restudy
        else _position_of({key: mapping[key] for key in POSITION_KEYS}, where)
    )
    if isinstance(parsed, list):
        return parsed
    return ReviewV2Position(
        parsed.trade_ref,
        version,
        ReviewV2Action.RE_STUDY if restudy else ReviewV2Action(parsed.action.value),
        parsed.reduce_fraction,
        parsed.stop_price,
        parsed.trail_callback_pct,
        parsed.reason,
        parsed.data_used,
    )


def review_v2_of(record: object) -> ReviewV2 | ReviewRefusal:
    """Parse the exact V1 fields plus an explicit current state-version echo."""
    mapping = _mapping(record)
    if mapping is None:
        return ReviewRefusal((ReviewFault(ReviewFaultCode.WRONG_TYPE, "review"),))
    fields = _Fields(mapping, "")
    if not fields.keys(REVIEW_KEYS):
        return ReviewRefusal(tuple(fields.faults))
    fields.checked("schema", lambda text: text == MANAGEMENT_SCHEMA, ReviewFaultCode.SCHEMA)
    pack_ref = fields.checked("pack_ref", _is_ref, ReviewFaultCode.PACK_REF)
    rows = mapping["positions"]
    positions: list[ReviewV2Position] = []
    faults = fields.faults
    if not isinstance(rows, list | tuple):
        faults.append(ReviewFault(ReviewFaultCode.WRONG_TYPE, "positions"))
    else:
        if len(rows) > MAX_REVIEW_POSITIONS:
            faults.append(ReviewFault(ReviewFaultCode.TOO_MANY_POSITIONS, "positions"))
        seen: set[str] = set()
        for index, row in enumerate(rows):
            where = f"positions[{index}]"
            parsed = _management_position_of(row, where)
            if isinstance(parsed, list):
                faults.extend(parsed)
            else:
                if parsed.trade_ref in seen:
                    faults.append(
                        ReviewFault(ReviewFaultCode.DUPLICATE_TRADE, where + ".trade_ref")
                    )
                seen.add(parsed.trade_ref)
                positions.append(parsed)
    if faults:
        return ReviewRefusal(tuple(faults))
    return ReviewV2(pack_ref, tuple(positions))


def review_v2_of_bytes(data: bytes) -> ReviewV2 | ReviewRefusal:
    """Read strict JSON through the same decoder as review.v1."""
    try:
        record = loads_strict(data)
    except CanonicalJsonError:
        return ReviewRefusal((ReviewFault(ReviewFaultCode.NOT_JSON, "review"),))
    return review_v2_of(record)


@dataclass(frozen=True, slots=True)
class ManagementPackedPosition:
    """Actual current position facts; an unknown prior stop is explicitly absent."""

    state_ver: int
    side: PositionDirection
    stop: Decimal | None

    def __post_init__(self) -> None:
        version: object = self.state_ver
        stop: object = self.stop
        if type(version) is not int or self.state_ver < 0 or not _is_open_side(self.side):
            raise ValueError("native current position version and side required")
        if stop is not None and (
            not isinstance(stop, Decimal) or not stop.is_finite() or stop <= 0
        ):
            raise ValueError("a known current stop is a positive finite Decimal")


def validate_management_review(
    reply: ReviewV2, pack_ref: str, positions: Mapping[str, ManagementPackedPosition]
) -> ReviewV2 | ReviewRefusal:
    """Bind the exact pack/trade/version and retain all V1 action restrictions.

    A passed reply remains advice. In particular a parsed CLOSE/REDUCE is not a
    risk verdict, and RE_STUDY never closes, holds or reissues an entry by itself.
    """
    if reply.pack_ref != pack_ref:
        return ReviewRefusal((ReviewFault(ReviewFaultCode.STALE_PACK, "pack_ref"),))
    faults: list[ReviewFault] = []
    for number, row in enumerate(reply.positions):
        where = f"positions[{number}]"
        captured = positions.get(row.trade_ref)
        if captured is None:
            faults.append(ReviewFault(ReviewFaultCode.UNKNOWN_TRADE, where + ".trade_ref"))
        elif captured.state_ver != row.state_ver:
            faults.append(ReviewFault(ReviewFaultCode.STALE_VERSION, where + ".state_ver"))
        elif row.action is ReviewV2Action.SET_TRAIL:
            faults.append(ReviewFault(ReviewFaultCode.CODE_ONLY, where + ".action"))
        elif row.stop_price is not None:
            if captured.stop is None:
                faults.append(ReviewFault(ReviewFaultCode.STOP_UNAVAILABLE, where + ".stop_price"))
            elif not _tightens(captured.side, row.stop_price, captured.stop):
                faults.append(ReviewFault(ReviewFaultCode.WIDENING, where + ".stop_price"))
    return ReviewRefusal(tuple(faults)) if faults else reply


def _portable_review_schema(schema_id: str) -> dict[str, object]:
    """Portable closed field grammar; action semantics remain the parser's checks."""
    if schema_id not in {SCHEMA, MANAGEMENT_SCHEMA}:
        raise ValueError("unknown review output schema")
    actions = ReviewV1Action if schema_id == SCHEMA else ReviewV2Action
    reference: dict[str, object] = {
        "type": "string",
        "minLength": 1,
        "maxLength": MAX_REF_CHARS,
        "pattern": r"^[!-~]+$",
    }
    decimal: dict[str, object] = {
        "type": "string",
        "maxLength": MAX_DECIMAL_CHARS,
        "pattern": rf"^(?:{NONE_TEXT}|{_PLAIN_DECIMAL.pattern})$",
    }
    properties: dict[str, object] = {
        "trade_ref": {"type": "string", "pattern": "^" + _TRADE_REF.pattern + "$"},
        "action": {"type": "string", "enum": [action.value for action in actions]},
        "reduce_fraction": {"type": "string", "enum": list(REDUCE_FRACTION_TEXTS)},
        "stop_price": decimal,
        "trail_callback_pct": decimal,
        "reason": {"type": "string", "enum": [reason.value for reason in ExitCategory]},
        "data_used": {"type": "array", "maxItems": MAX_DATA_USED, "items": reference},
    }
    if schema_id == MANAGEMENT_SCHEMA:
        properties["state_ver"] = {"type": "integer", "minimum": 0}
    position = {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }
    top = {
        "schema": {"type": "string", "enum": [schema_id]},
        "pack_ref": reference,
        "positions": {"type": "array", "maxItems": MAX_REVIEW_POSITIONS, "items": position},
    }
    return {
        "title": schema_id,
        "type": "object",
        "properties": top,
        "required": list(REVIEW_KEYS),
        "additionalProperties": False,
    }


def review_schema_bytes(schema_id: str) -> bytes:
    """Canonical portable review.v1/v2 schema bytes, without provider or order authority."""
    return canonical_bytes(_portable_review_schema(schema_id))
