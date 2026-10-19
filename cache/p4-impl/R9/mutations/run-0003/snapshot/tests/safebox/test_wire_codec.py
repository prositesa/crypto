"""The canonical JSON codec of the wire and of its mirror refuses what it must (task SI0).

Both codecs (``trader_safebox.wire`` and ``trader_domain.guard_wire``) are run through the same
cases: every sample round-trips to the same bytes; a duplicate key, NaN, Infinity, a fraction or
an exponent, an unknown top-level type, a missing or unknown field, a value of the wrong type, an
unknown enum value, a non-canonical Decimal and any byte that is not the canonical form are
refused; and the few type-level rules of the records hold.
"""

import types
from decimal import Decimal

import pytest

from tests.safebox import samples
from trader_domain import guard_wire
from trader_safebox import wire

MODULES = (wire, guard_wire)
MODULE_IDS = ("wire", "guard_wire")
REFUSAL = samples.outcomes()[1].refusal
REFUSAL_BYTES = b'{"code":"GUARD.RATE","kind":"RACE","retry_after_ms":250}'


def _type(module: types.ModuleType, sample: object) -> type:
    name = type(sample).__name__
    found: type = next(record for record in module.RECORD_TYPES if record.__name__ == name)
    return found


@pytest.fixture(params=MODULES, ids=MODULE_IDS)
def module(request: pytest.FixtureRequest) -> types.ModuleType:
    chosen: types.ModuleType = request.param
    return chosen


def test_the_refusal_sample_has_the_expected_canonical_bytes() -> None:
    assert wire.encode(REFUSAL) == REFUSAL_BYTES


@pytest.mark.parametrize("sample", samples.every_sample(), ids=lambda value: type(value).__name__)
def test_every_sample_round_trips_to_the_same_bytes(
    module: types.ModuleType, sample: object
) -> None:
    data = wire.encode(sample)
    assert data.isascii()
    value = module.decode(_type(module, sample), data)
    assert module.encode(value) == data


def test_text_outside_ascii_is_escaped(module: types.ModuleType) -> None:
    data = wire.encode(samples.guard_facts())
    assert b"\\u5e01" in data  # the first character of the CJK symbol
    assert b"\\u062a" in data  # the first character of the Arabic reason
    module.decode(module.GuardFacts, data)


# --- strict reading ---------------------------------------------------------------------------


def test_a_duplicate_key_is_refused(module: types.ModuleType) -> None:
    doubled = b'{"code":"GUARD.RATE","code":"GUARD.RATE","kind":"RACE","retry_after_ms":250}'
    with pytest.raises(module.WireError, match="twice"):
        module.decode(module.GateRefusal, doubled)


def test_a_duplicate_key_in_a_nested_object_is_refused(module: types.ModuleType) -> None:
    data = wire.encode(samples.guard_facts())
    doubled = data.replace(b'"fast":"0.02",', b'"fast":"0.02","fast":"0.02",', 1)
    assert doubled != data
    with pytest.raises(module.WireError, match="twice"):
        module.decode(module.GuardFacts, doubled)


@pytest.mark.parametrize(
    ("data", "match"),
    [
        (b'{"code":"GUARD.RATE","kind":"RACE","retry_after_ms":NaN}', "NaN"),
        (b'{"code":"GUARD.RATE","kind":"RACE","retry_after_ms":Infinity}', "Infinity"),
        (b'{"code":"GUARD.RATE","kind":"RACE","retry_after_ms":-Infinity}', "Infinity"),
        (b'{"code":"GUARD.RATE","kind":"RACE","retry_after_ms":2.5}', "fraction"),
        (b'{"code":"GUARD.RATE","kind":"RACE","retry_after_ms":1e3}', "exponent"),
    ],
    ids=["nan", "infinity", "minus-infinity", "fraction", "exponent"],
)
def test_nan_infinity_and_non_integer_numbers_are_refused(
    module: types.ModuleType, data: bytes, match: str
) -> None:
    with pytest.raises(module.WireError, match=match):
        module.decode(module.GateRefusal, data)


def test_a_nan_or_infinite_decimal_has_no_wire_form(module: types.ModuleType) -> None:
    for bad in (Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), Decimal("-Infinity")):
        step = module.LadderStep(
            scope=module.LadderScope.GLOBAL, ladder=module.Ladder.FAST, step=bad
        )
        with pytest.raises(module.WireError):
            module.encode(step)


def test_a_nan_decimal_text_is_refused(module: types.ModuleType) -> None:
    for text in (b"NaN", b"Infinity", b"sNaN", b"-0", b"1E+3", b"0.10", b"01", b"abc"):
        data = b'{"ladder":"FAST","scope":"GLOBAL","step":"' + text + b'"}'
        with pytest.raises(module.WireError):
            module.decode(module.LadderStep, data)


@pytest.mark.parametrize(
    "value",
    [{"code": "GUARD.RATE"}, Decimal(1), None, "text", 1, 1.5, (1,), b"x", object()],
    ids=["dict", "decimal", "none", "str", "int", "float", "tuple", "bytes", "object"],
)
def test_an_unknown_top_level_type_is_not_encoded(module: types.ModuleType, value: object) -> None:
    with pytest.raises(module.WireError, match="not a wire record"):
        module.encode(value)


def test_the_record_of_the_other_module_is_an_unknown_top_level_type() -> None:
    mirrored = guard_wire.decode(guard_wire.GateRefusal, REFUSAL_BYTES)
    with pytest.raises(wire.WireError, match="not a wire record"):
        wire.encode(mirrored)
    with pytest.raises(guard_wire.WireError, match="not a wire record"):
        guard_wire.encode(REFUSAL)


@pytest.mark.parametrize("target", [dict, Decimal, int, object], ids=["dict", "dec", "int", "obj"])
def test_an_unknown_top_level_type_is_not_decoded(module: types.ModuleType, target: type) -> None:
    with pytest.raises(module.WireError, match="not a wire record"):
        module.decode(target, REFUSAL_BYTES)


@pytest.mark.parametrize(
    "data",
    [b"[]", b"1", b'"x"', b"null", b"true", b""],
    ids=["array", "int", "str", "null", "bool", "empty"],
)
def test_a_top_level_value_that_is_not_an_object_is_refused(
    module: types.ModuleType, data: bytes
) -> None:
    with pytest.raises(module.WireError):
        module.decode(module.GateRefusal, data)


@pytest.mark.parametrize(
    "data",
    [
        b'{"code":"GUARD.RATE","kind":"RACE"}',
        b'{"code":"GUARD.RATE","extra":1,"kind":"RACE","retry_after_ms":250}',
        b'{"code":"GUARD.RATE","kind":"RACE","retry_after_ms":"250"}',
        b'{"code":"GUARD.RATE","kind":"RACE","retry_after_ms":true}',
        b'{"code":"GUARD.NOT_A_CODE","kind":"RACE","retry_after_ms":250}',
        b'{"code":"GUARD.RATE","kind":"race","retry_after_ms":250}',
        b'{"code":"GUARD.RATE","kind":"CATEGORICAL","retry_after_ms":250}',
        b'{"code":"GUARD.RATE","kind":"RACE","retry_after_ms":250} ',
        b'{"kind":"RACE","code":"GUARD.RATE","retry_after_ms":250}',
        b'{"code": "GUARD.RATE","kind":"RACE","retry_after_ms":250}',
        b'\xef\xbb\xbf{"code":"GUARD.RATE","kind":"RACE","retry_after_ms":250}',
        b'{"code":"GUARD.RATE","kind":"RACE","retry_after_ms":250,}',
        b'{"code":"GUARD.\\u0052ATE","kind":"RACE","retry_after_ms":250}',
        b'{"code":"GUARD.RATE\xff","kind":"RACE","retry_after_ms":250}',
    ],
    ids=[
        "missing-field", "unknown-field", "string-for-int", "bool-for-int", "unknown-code",
        "unknown-enum-spelling", "kind-not-of-its-code", "trailing-space", "unsorted-keys",
        "whitespace", "byte-order-mark", "trailing-comma", "needless-escape", "not-utf8",
    ],
)  # fmt: skip
def test_bytes_that_are_not_one_canonical_record_are_refused(
    module: types.ModuleType, data: bytes
) -> None:
    with pytest.raises(module.WireError):
        module.decode(module.GateRefusal, data)


def test_nesting_deeper_than_the_bound_is_refused_before_parsing(module: types.ModuleType) -> None:
    deep = b'{"code":' + b"[" * 10_000 + b"]" * 10_000 + b',"kind":"RACE","retry_after_ms":1}'
    with pytest.raises(module.WireError, match="deeper"):
        module.decode(module.GateRefusal, deep)


def test_a_lone_surrogate_has_no_wire_form(module: types.ModuleType) -> None:
    request = module.WriteRequest(
        request_id="req_\ud800",
        venue=_venue(module),
        segment="USD_M",
        endpoint_id="e",
        params={},
        client_id="c",
        intent_id=None,
        envelope=None,
    )
    with pytest.raises(module.WireError):
        module.encode(request)
    escaped = wire.encode(samples.reducing_request()).replace(b'"req_2"', b'"req_\\ud800"')
    with pytest.raises(module.WireError):
        module.decode(module.WriteRequest, escaped)


def test_a_value_of_the_wrong_type_is_not_encoded(module: types.ModuleType) -> None:
    for retry in (1.5, "250", True, Decimal(250)):
        refusal = module.GateRefusal(
            code=module.GuardCode.RATE, kind=module.RefusalKind.RACE, retry_after_ms=retry
        )
        with pytest.raises(module.WireError):
            module.encode(refusal)
    step = module.LadderStep(scope=module.LadderScope.GLOBAL, ladder=module.Ladder.FAST, step=0.04)
    with pytest.raises(module.WireError):
        module.encode(step)


def test_a_decimal_outside_the_exchange_bounds_has_no_wire_form(module: types.ModuleType) -> None:
    for bad in (Decimal("1E+31"), Decimal("1E-31"), Decimal("1." + "1" * 40)):
        step = module.LadderStep(
            scope=module.LadderScope.GLOBAL, ladder=module.Ladder.FAST, step=bad
        )
        with pytest.raises(module.WireError):
            module.encode(step)


# --- the type-level rules of the records ------------------------------------------------------


def test_a_refusal_carries_the_kind_of_its_code(module: types.ModuleType) -> None:
    with pytest.raises(module.WireError):
        module.GateRefusal(
            code=module.GuardCode.RISK_PER_TRADE, kind=module.RefusalKind.RACE, retry_after_ms=None
        )
    with pytest.raises(module.WireError):
        module.GateRefusal(
            code=module.GuardCode.ALLOWLIST, kind=module.RefusalKind.CATEGORICAL, retry_after_ms=5
        )


def test_an_outcome_carries_exactly_the_part_of_its_kind(module: types.ModuleType) -> None:
    with pytest.raises(module.WireError):
        module.GateOutcome(
            request_id="r",
            outcome=module.GateOutcomeKind.SENT,
            sent=None,
            refusal=None,
            not_ready=module.NotReadyReason.CLOCK,
            fault_phase=None,
        )
    with pytest.raises(module.WireError):
        module.GateOutcome(
            request_id="r",
            outcome=module.GateOutcomeKind.FAULT,
            sent=None,
            refusal=None,
            not_ready=module.NotReadyReason.CLOCK,
            fault_phase=module.FaultPhase.READ,
        )


def test_the_ceiling_view_holds_every_ceiling_key_once(module: types.ModuleType) -> None:
    view = module.decode(module.CeilingView, wire.encode(samples.ceiling_view()))
    values = dict(view.values)
    del values[module.CeilingKey.OPEN_POSITIONS]
    with pytest.raises(module.WireError):
        module.CeilingView(**{**_fields(view), "values": values})
    swapped = dict(view.values)
    swapped[module.CeilingKey.MARGIN_MODE] = Decimal(1)
    with pytest.raises(module.WireError):
        module.CeilingView(**{**_fields(view), "values": swapped})


def test_the_fast_ladder_is_global_and_the_others_are_per_venue(module: types.ModuleType) -> None:
    with pytest.raises(module.WireError):
        module.LadderStep(scope=_venue(module), ladder=module.Ladder.FAST, step=Decimal("0.02"))
    with pytest.raises(module.WireError):
        module.LadderStep(
            scope=module.LadderScope.GLOBAL, ladder=module.Ladder.DAILY_LOSS, step=Decimal("0.1")
        )


def test_an_attested_answer_is_at_most_64_kib(module: types.ModuleType) -> None:
    frame = module.decode(module.AttestFrame, wire.encode(samples.attest_frame()))
    module.AttestFrame(**{**_fields(frame), "answer_bytes": "x" * module.MAX_ANSWER_BYTES})
    with pytest.raises(module.WireError):
        module.AttestFrame(
            **{**_fields(frame), "answer_bytes": "x" * (module.MAX_ANSWER_BYTES + 1)}
        )


def _fields(record: object) -> dict[str, object]:
    return {name: getattr(record, name) for name in type(record).__annotations__}


def _venue(module: types.ModuleType) -> object:
    return module.decode(
        module.LadderStep,
        b'{"ladder":"DAILY_LOSS","scope":"BINANCE","step":"0.1"}',
    ).scope
