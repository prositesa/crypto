"""The safe-box wire and its L0 mirror are equal, in both directions (si-design C28, task SI0).

``trader_safebox.wire`` and ``trader_safebox.codes`` define the frame schemas v1; core codes
against ``trader_domain.guard_wire``, which never imports the safe box (AR-SB-02). These tests keep
the two equal: the same records in the same order, the same field names in the same order with the
same types, the same enum values (the safe box's own ``Venue`` and ``Family`` against the L0
``VenueId`` and ``ContractFamily``), the same GUARD codes with the same kinds, and the same
canonical bytes for the same value, each way. A field added on one side only fails here.
"""

import types
import typing
from collections.abc import Mapping
from decimal import Decimal
from enum import Enum

import pytest

from tests.safebox import samples
from trader_domain import guard_wire, risk_ceilings
from trader_domain.contract_family import ContractFamily
from trader_domain.venues import VenueId
from trader_safebox import codes, wire

# The enums of the wire that the mirror takes from L0 under another name.
RENAMED_ENUMS: Mapping[str, type[Enum]] = {"Venue": VenueId, "Family": ContractFamily}
NONE_TYPE = type(None)


def _describe(hint: object) -> object:
    """A structural description of a field type: enums by their values, records by name."""
    origin = typing.get_origin(hint)
    if origin is typing.Union or origin is types.UnionType:
        return ("union", tuple(_describe(arm) for arm in typing.get_args(hint)))
    if origin is tuple:
        item, ellipsis = typing.get_args(hint)
        assert ellipsis is Ellipsis
        return ("tuple", _describe(item))
    if origin is Mapping:
        key, value = typing.get_args(hint)
        return ("mapping", _describe(key), _describe(value))
    assert origin is None, hint
    assert isinstance(hint, type), hint
    if issubclass(hint, Enum):
        return ("enum", tuple((member.name, member.value) for member in hint))
    if hint in {Decimal, int, str, bool, NONE_TYPE}:
        return ("scalar", hint.__name__)
    return ("record", hint.__name__)


def _schema(module: types.ModuleType) -> dict[str, list[tuple[str, object]]]:
    return {
        record.__name__: [
            (name, _describe(hint)) for name, hint in typing.get_type_hints(record).items()
        ]
        for record in module.RECORD_TYPES
    }


def _enums(module: types.ModuleType) -> dict[str, tuple[tuple[str, str], ...]]:
    found: dict[str, tuple[tuple[str, str], ...]] = {}
    for name in dir(module):
        value = getattr(module, name)
        if (
            isinstance(value, type)
            and issubclass(value, Enum)
            and value.__module__
            in {
                module.__name__,
                "trader_safebox.codes",
            }
        ):
            found[name] = tuple((member.name, member.value) for member in value)
    return found


def test_the_records_are_the_same_records_in_the_same_order() -> None:
    assert [record.__name__ for record in wire.RECORD_TYPES] == [
        record.__name__ for record in guard_wire.RECORD_TYPES
    ]


def test_every_wire_field_is_in_the_mirror_with_the_same_type() -> None:
    mirror = _schema(guard_wire)
    for record, schema in _schema(wire).items():
        assert schema == mirror[record], record


def test_every_mirror_field_is_in_the_wire_with_the_same_type() -> None:
    box = _schema(wire)
    for record, schema in _schema(guard_wire).items():
        assert schema == box[record], record


def test_every_wire_enum_has_its_mirror_with_the_same_values() -> None:
    mirror = _enums(guard_wire)
    for name, members in _enums(wire).items():
        if name in RENAMED_ENUMS:
            l0 = RENAMED_ENUMS[name]
            assert tuple((member.name, member.value) for member in l0) == members, name
        else:
            assert mirror[name] == members, name
    assert _enums(codes) == {
        name: members for name, members in mirror.items() if name in {"GuardCode", "RefusalKind"}
    }


def test_every_mirror_enum_is_in_the_wire_with_the_same_values() -> None:
    box = _enums(wire) | _enums(codes)
    for name, members in _enums(guard_wire).items():
        assert box[name] == members, name


def test_the_venues_of_the_wire_are_exactly_those_of_venue_id() -> None:
    # Kraken (si-design C25, 6.D) joins both at once, when VenueId gains it.
    assert [venue.value for venue in wire.Venue] == [venue.value for venue in VenueId]


def test_every_guard_code_has_the_same_value_and_kind_on_both_sides() -> None:
    box = [(code.name, code.value, codes.kind_of(code).value) for code in codes.GuardCode]
    mirror = [
        (code.name, code.value, guard_wire.kind_of(code).value) for code in guard_wire.GuardCode
    ]
    assert box == mirror
    assert dict(codes.GUARD_CODE_KINDS) == {
        codes.GuardCode(code.value): codes.RefusalKind(kind.value)
        for code, kind in guard_wire.GUARD_CODE_KINDS.items()
    }


def test_the_bounds_are_the_same() -> None:
    assert wire.MAX_NESTING == guard_wire.MAX_NESTING
    assert wire.MAX_ANSWER_BYTES == guard_wire.MAX_ANSWER_BYTES


@pytest.mark.parametrize("sample", samples.every_sample(), ids=lambda value: type(value).__name__)
def test_the_mirror_reads_and_writes_the_same_bytes_as_the_wire(sample: object) -> None:
    data = wire.encode(sample)
    mirrored: object = guard_wire.decode(_mirror_type(sample), data)
    assert guard_wire.encode(mirrored) == data
    assert wire.decode(type(sample), guard_wire.encode(mirrored)) == sample


def test_the_samples_cover_every_record_type() -> None:
    assert {type(sample) for sample in samples.every_sample()} == set(wire.RECORD_TYPES)


def test_the_risk_engine_names_are_the_mirror_types() -> None:
    """P4 AMENDMENT 8 section 2: the L0 types of risk_ceilings are the mirrored wire types."""
    assert risk_ceilings.CeilingKey is guard_wire.CeilingKey
    assert risk_ceilings.CeilingView is guard_wire.CeilingView
    assert risk_ceilings.GuardFacts is guard_wire.GuardFacts
    assert risk_ceilings.VenueGuardFacts is guard_wire.VenueGuardFacts
    assert risk_ceilings.Ladder is guard_wire.Ladder
    assert risk_ceilings.LadderStep is guard_wire.LadderStep
    assert risk_ceilings.LadderScope is guard_wire.LadderScope
    assert [key.value for key in risk_ceilings.CeilingKey] == [
        "RISK_PER_TRADE", "DAILY_LOSS", "DRAWDOWN_FLATTEN", "DRAWDOWN_REST_S", "TOTAL_LOSS",
        "LEVERAGE", "LIQ_BUFFER_MULT", "FAST_DAILY_LOSS", "OPEN_POSITIONS", "MARGIN_MODE",
    ]  # fmt: skip


def _mirror_type(sample: object) -> type:
    name = type(sample).__name__
    return next(record for record in guard_wire.RECORD_TYPES if record.__name__ == name)

def test_symbolic_ceiling_view_has_symmetric_closed_rule_bytes() -> None:
    original = samples.ceiling_view()
    symbolic = wire.CeilingView(
        **{**vars_from_fields(original), "band_tol_bps": samples.band_tolerance_rule()}
    )
    data = wire.encode(symbolic)
    mirrored = guard_wire.decode(guard_wire.CeilingView, data)
    assert type(mirrored.band_tol_bps) is guard_wire.BandToleranceRule
    assert mirrored.band_tol_bps.min_bps == Decimal(5)
    assert mirrored.band_tol_bps.min_ticks == 2
    assert guard_wire.encode(mirrored) == data
    assert wire.decode(wire.CeilingView, data) == symbolic
    assert tuple(typing.get_type_hints(wire.BandToleranceRule)) == ("min_bps", "min_ticks")
    assert _schema(wire)["BandToleranceRule"] == _schema(guard_wire)["BandToleranceRule"]


def vars_from_fields(record: object) -> dict[str, object]:
    return {name: getattr(record, name) for name in type(record).__annotations__}

