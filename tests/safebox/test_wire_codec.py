"""The canonical JSON codec of the wire and of its mirror refuses what it must (task SI0).

Both codecs (``trader_safebox.wire`` and ``trader_domain.guard_wire``) are run through the same
cases: every sample round-trips to the same bytes; a duplicate key, NaN, Infinity, a fraction or
an exponent, an unknown top-level type, a missing or unknown field, a value of the wrong type, an
unknown enum value, a non-canonical Decimal and any byte that is not the canonical form are
refused; and the few type-level rules of the records hold.
"""

import types
from dataclasses import MISSING, FrozenInstanceError, fields, replace
from decimal import Decimal
from hashlib import sha256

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
        step = module.LadderStep(scope=_venue(module), ladder=module.Ladder.FAST, step=bad)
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
    step = module.LadderStep(scope=_venue(module), ladder=module.Ladder.FAST, step=0.04)
    with pytest.raises(module.WireError):
        module.encode(step)


def test_a_decimal_outside_the_exchange_bounds_has_no_wire_form(module: types.ModuleType) -> None:
    for bad in (Decimal("1E+31"), Decimal("1E-31"), Decimal("1." + "1" * 40)):
        step = module.LadderStep(scope=_venue(module), ladder=module.Ladder.FAST, step=bad)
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


def test_every_ladder_is_scoped_to_its_own_venue(module: types.ModuleType) -> None:
    for ladder in module.Ladder:
        step = module.LadderStep(scope=_venue(module), ladder=ladder, step=Decimal("0.02"))
        assert step.scope is _venue(module)
        if ladder is not module.Ladder.FAST:
            with pytest.raises(module.WireError):
                module.LadderStep(
                    scope=module.LadderScope.GLOBAL, ladder=ladder, step=Decimal("0.02")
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


# Pinned from actual pre-upgrade modules, not two upgraded mirrors agreeing.
LEGACY_SAMPLE_SHA256: tuple[tuple[str, str], ...] = (
    ("CeilingView", "405cc4a812527b328b1a7c4271438e193072e0853f0eb1b20f81a3343eccc968"),
    ("GuardFacts", "aabe4bc9252184837a6c80f457ea36b653e7a587b013e0f58513607f193a870d"),
    ("WriteRequest", "bca2ceb58ba27f2d5f36c8746d319d2234c32d27ab4d404f7d6cf509baf4cd9f"),
    ("WriteRequest", "6e5238ea484117e7a663854bdf8dd359abaac3b63bc1322607b8381185ab97e3"),
    ("GateOutcome", "45e54717d05965406297ee0c496302f35697fdb3bd5f6ec8b21f866b23444093"),
    ("GateOutcome", "bf8114d8da0ce9b791fcde5eb302550ed78b6665f41e977564ee566c8fb113e4"),
    ("GateOutcome", "2526bb743d00a586f96aa75fb95c235222eb0370d8abbf90952fa77fa9c861bf"),
    ("GateOutcome", "18675bdeba308656d00cbea05e1407572c2ee6b02391ea3716d96417f766194d"),
    ("GateOutcome", "f104c9221fb1a4c76cc37e080705ecfd47024b9985c588353b7a3028a03b421e"),
    ("AuthorityStatementV1", "d7dfa9ee6876dc6d5dc347e7f3cb1d2123e71cf81a9bd9f6d73b559098687c09"),
    ("AttestFrame", "335636e2be9c2c8e29c9d00ea20d91b355d10de6f1fbdc9aea19079fc238bc6f"),
    ("LadderStep", "a1fefa791ace8be3714d8cfcdffc3cd3f174f284fa9c4c5f83742bfda9097ea4"),
    ("LadderStep", "b8b15caa72f66d601025854d41703fa8645b04496baa29fd1526743667e1058a"),
    ("VenueGuardFacts", "f44afed3ed6ef8d5e636466d85911f646db26fc8096b2fd9a1da0aa03eacbc9c"),
    ("VenueSwitch", "d72f71342d62f7da359e0263205d4553c455d6701678a4aa475e8b034b786874"),
    ("VenueSteps", "c67083764d6243671fb6723796137a3846485ecebc6d645db7057d182c85480c"),
    ("StepsPending", "f043e07dc41878680179b98d0de952e97caa1d1e2c760c7b68883ea1ded31640"),
    ("B3Steps", "30f90b880552c245f2d9f3dfd274b9d1756641bcf1cbfce7961b98750092393d"),
    ("PositionFact", "11649e0e1e47547fb9a30f15b36cbba1f8ceb7c67a6f74ea5837e4f9d3b472af"),
    ("CanaryFacts", "27f2313a8028a6624ae59e6acf52ee668c8864fb46ae36d8ffd0f884e8e124b2"),
    ("GlobalSteps", "b04f3b32efe23dfe12edb380d896703bf64c3b4fec635b80ee75b968ed621ae4"),
    ("HumanResume", "efc80ef497e3775e0beb9d50985134e8aa4f497ced4e0a562f7464a2c3b60043"),
    ("RegisteredAuthority", "28f9de8baf26386b91a534d99790c9502c40e0a5792ae7f66501e5ac9b89bbad"),
    ("ReleaseSuspect", "3096cec3ac2ce98fbdb29979c9addd9ecd34f704736000e8b2f7e5e2b87588eb"),
    ("LiquidityLimits", "505f1f7944980cf6ca17b2db00271cd35a961b7139844a9477fbd9e8d791b7db"),
    ("GateEnvelope", "aae05d11b4abaf9c9a3d36cca58f4b21724e14e2e6a0be1892fcf7a0d65309e6"),
    ("SentAnswer", "d4ad3f7b6e7c7d5fe73306cc255cc9ed9438ddb4ce01fa75356d5e32b39b5f6a"),
    ("GateRefusal", "c366e3aa2563e65eb8a30904ac80f2fcc0ec810b5c30df1834af57df8b95772c"),
)


def _legacy_venue(sample: wire.VenueGuardFacts) -> wire.VenueGuardFacts:
    return replace(
        sample,
        total_hwm_nav=None,
        total_latch=False,
        headroom_total_usd=None,
        open_count=None,
        gap_exposure_usd=None,
        headroom_gap_usd=None,
        realized_day_net_usd=None,
        fast_step=None,
    )


def _legacy_sample(sample: object) -> object:
    if isinstance(sample, wire.VenueGuardFacts):
        return _legacy_venue(sample)
    if isinstance(sample, wire.GuardFacts):
        return replace(
            sample, venues={venue: _legacy_venue(row) for venue, row in sample.venues.items()}
        )
    if isinstance(sample, wire.LadderStep) and sample.ladder is wire.Ladder.FAST:
        # Historical wire records remain readable; actual guard step admission is per venue.
        return replace(sample, scope=wire.LadderScope.GLOBAL)
    return sample


def test_pre_upgrade_samples_keep_their_original_canonical_bytes(
    module: types.ModuleType,
) -> None:
    legacy = tuple(_legacy_sample(sample) for sample in samples.every_sample()[:-1])
    assert len(legacy) == len(LEGACY_SAMPLE_SHA256)
    for sample, (name, expected) in zip(legacy, LEGACY_SAMPLE_SHA256, strict=True):
        assert type(sample).__name__ == name
        data = wire.encode(sample)
        assert sha256(data).hexdigest() == expected
        decoded = module.decode(_type(module, sample), data)
        assert module.encode(decoded) == data


def test_absent_legacy_financial_facts_remain_unknown(module: types.ModuleType) -> None:
    old = _legacy_venue(samples.venue_guard_facts(quiet=True))
    data = wire.encode(old)
    decoded = module.decode(module.VenueGuardFacts, data)
    assert decoded.total_hwm_nav is None
    assert decoded.headroom_total_usd is None
    assert decoded.realized_day_net_usd is None
    assert module.encode(decoded) == data


@pytest.mark.parametrize("legacy", [False, True])
def test_own_fast_step_extends_each_prior_financial_schema_independently(
    module: types.ModuleType,
    legacy: bool,
) -> None:
    prior = samples.venue_guard_facts(quiet=True)
    if legacy:
        prior = _legacy_venue(prior)
    original = wire.encode(prior)
    assert b'"fast_step"' not in original
    decoded = module.decode(module.VenueGuardFacts, original)
    assert decoded.fast_step is None
    assert module.encode(decoded) == original
    current = replace(decoded, fast_step=Decimal(".02"))
    encoded = module.encode(current)
    assert b'"fast_step":"0.02"' in encoded
    assert module.encode(module.decode(module.VenueGuardFacts, encoded)) == encoded
    assert wire.encode(wire.decode(wire.VenueGuardFacts, encoded)) == encoded
    assert module.encode(replace(current, fast_step=None)) == original


@pytest.mark.parametrize(
    "value",
    [Decimal(0), Decimal("-.01"), Decimal("1.01"), Decimal("NaN"), Decimal("Infinity"), 0.02, True],
)
def test_known_fast_step_refuses_invalid_or_inexact_values(
    module: types.ModuleType,
    value: object,
) -> None:
    data = wire.encode(samples.venue_guard_facts(quiet=True))
    current = module.decode(module.VenueGuardFacts, data)
    with pytest.raises(module.WireError):
        module.VenueGuardFacts(**(_fields(current) | {"fast_step": value}))


@pytest.mark.parametrize("value", [Decimal(0), Decimal(-1), Decimal("5.00"), Decimal("0.125")])
def test_legacy_decimal_band_keeps_its_constructor_and_codec_contract(
    module: types.ModuleType, value: Decimal
) -> None:
    original = module.decode(module.CeilingView, wire.encode(samples.ceiling_view()))
    view = module.CeilingView(**{**_fields(original), "band_tol_bps": value})
    assert view.band_tol_bps is value
    data = module.encode(view)
    decoded = module.decode(module.CeilingView, data)
    assert decoded.band_tol_bps == value
    assert module.encode(decoded) == data


def test_band_tolerance_rule_is_a_closed_frozen_keyword_only_record(
    module: types.ModuleType,
) -> None:
    rule = module.BandToleranceRule(min_bps=Decimal(5), min_ticks=2)
    assert tuple(item.name for item in fields(rule)) == ("min_bps", "min_ticks")
    assert all(item.default is MISSING and item.default_factory is MISSING for item in fields(rule))
    assert not hasattr(rule, "__dict__")
    with pytest.raises(FrozenInstanceError):
        rule.min_ticks = 3
    with pytest.raises(TypeError):
        module.BandToleranceRule(Decimal(5), 2)
    with pytest.raises(TypeError):
        module.BandToleranceRule(min_bps=Decimal(5))
    with pytest.raises(TypeError):
        module.BandToleranceRule(min_bps=Decimal(5), min_ticks=2, extra=0)
    assert module.encode(rule) == b'{"min_bps":"5","min_ticks":2}'
    assert module.encode(
        module.decode(module.BandToleranceRule, module.encode(rule))
    ) == module.encode(rule)


class _DecimalSubclass(Decimal):
    pass


class _IntSubclass(int):
    pass


@pytest.mark.parametrize(
    ("min_bps", "min_ticks"),
    [
        (Decimal("NaN"), 2),
        (Decimal("sNaN"), 2),
        (Decimal("Infinity"), 2),
        (Decimal("-Infinity"), 2),
        (Decimal(4), 2),
        (Decimal(6), 2),
        (5, 2),
        (5.0, 2),
        (True, 2),
        ("5", 2),
        (_DecimalSubclass(5), 2),
        (Decimal(5), True),
        (Decimal(5), 2.0),
        (Decimal(5), Decimal(2)),
        (Decimal(5), "2"),
        (Decimal(5), 1),
        (Decimal(5), 3),
        (Decimal(5), _IntSubclass(2)),
    ],
    ids=[
        "nan",
        "snan",
        "positive-infinity",
        "negative-infinity",
        "floor-four",
        "floor-six",
        "integer-floor",
        "float-floor",
        "bool-floor",
        "text-floor",
        "decimal-subclass",
        "bool-ticks",
        "float-ticks",
        "decimal-ticks",
        "text-ticks",
        "one-tick",
        "three-ticks",
        "integer-subclass",
    ],
)
def test_band_tolerance_rule_refuses_non_native_nonfinite_or_wrong_values(
    module: types.ModuleType, min_bps: object, min_ticks: object
) -> None:
    with pytest.raises(module.WireError, match="native finite Decimal5 and native int2"):
        module.BandToleranceRule(min_bps=min_bps, min_ticks=min_ticks)


@pytest.mark.parametrize(
    "data",
    [
        b'{"min_bps":"NaN","min_ticks":2}',
        b'{"min_bps":"Infinity","min_ticks":2}',
        b'{"min_bps":5,"min_ticks":2}',
        b'{"min_bps":5.0,"min_ticks":2}',
        b'{"min_bps":"4","min_ticks":2}',
        b'{"min_bps":"6","min_ticks":2}',
        b'{"min_bps":"5.0","min_ticks":2}',
        b'{"min_bps":"5","min_ticks":true}',
        b'{"min_bps":"5","min_ticks":2.0}',
        b'{"min_bps":"5","min_ticks":1}',
        b'{"min_bps":"5","min_ticks":3}',
        b'{"extra":0,"min_bps":"5","min_ticks":2}',
        b'{"min_bps":"5"}',
    ],
    ids=[
        "nan",
        "infinity",
        "integer-floor",
        "float-floor",
        "floor-four",
        "floor-six",
        "noncanonical-floor",
        "bool-ticks",
        "float-ticks",
        "one-tick",
        "three-ticks",
        "extra-field",
        "missing-ticks",
    ],
)
def test_band_tolerance_rule_wire_refuses_bad_values_or_shape(
    module: types.ModuleType, data: bytes
) -> None:
    with pytest.raises(module.WireError):
        module.decode(module.BandToleranceRule, data)


def test_symbolic_ceiling_view_roundtrips_separately_from_the_legacy_sample(
    module: types.ModuleType,
) -> None:
    original = module.decode(module.CeilingView, wire.encode(samples.ceiling_view()))
    rule = module.BandToleranceRule(min_bps=Decimal(5), min_ticks=2)
    view = module.CeilingView(**{**_fields(original), "band_tol_bps": rule})
    data = module.encode(view)
    assert b'"band_tol_bps":{"min_bps":"5","min_ticks":2}' in data
    decoded = module.decode(module.CeilingView, data)
    assert type(decoded.band_tol_bps) is module.BandToleranceRule
    assert module.encode(decoded) == data
    assert {name: value for name, value in _fields(decoded).items() if name != "band_tol_bps"} == {
        name: value for name, value in _fields(original).items() if name != "band_tol_bps"
    }
    broken = data.replace(b'"min_ticks":2', b'"min_ticks":true')
    assert broken != data
    with pytest.raises(module.WireError):
        module.decode(module.CeilingView, broken)
