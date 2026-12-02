"""Original native wire records with synthetic context and event inputs."""

from decimal import Decimal

import pytest
from pydantic import TypeAdapter, ValidationError

from trader_domain.arming import (
    ArmingEntry,
    ArmingParams,
    ArmingSheet,
    ArmSides,
    ArmState,
    ExcludedSymbol,
    ExclusionReason,
    RationaleCode,
    ScopeKind,
)
from trader_domain.canonical_json import CanonicalJsonError
from trader_domain.native_wire import decode_native_wire, native_wire
from trader_domain.plan_eval import (
    AdaptCell,
    CellState,
    CostFacts,
    CoverageFacts,
    FactName,
    FactUpdate,
    PlanContext,
    TriggerEvent,
)
from trader_domain.plan_vocab import BarFrame, PredicateUnit


def context(catalogue: frozenset[str]) -> PlanContext:
    """Synthetic native nested records; no claim of a registered authority."""
    sheet = ArmingSheet(
        arm_id="arm_" + "0" * 26,
        decided_at_exch_ms=1_000,
        discussion_ref="epi_synthetic",
        entries=(
            ArmingEntry(
                lineage_id="synthetic_lineage",
                scope_kind=ScopeKind.GLOBAL,
                scope_value="ALL",
                state=ArmState.ARMED,
                sides=ArmSides.BOTH,
                size_factor=Decimal("0.5"),
                valid_minutes=5,
                rationale_code=RationaleCode.REGIME_FIT,
            ),
        ),
        excluded=(ExcludedSymbol("BTCUSDT", ExclusionReason.NEWS),),
        disarm_all=False,
    )
    return PlanContext(
        cell=AdaptCell(CellState.ON, "synthetic_adapt"),
        cost=CostFacts(Decimal(2), Decimal("0.1"), Decimal(1)),
        coverage=CoverageFacts(
            sheets=(sheet,),
            catalogue=catalogue,
            family="CRYPTO",
            cluster="SYNTHETIC",
            params=ArmingParams(max_valid_s=300),
        ),
        covered_until_ms=301_000,
    )


def fact_event() -> FactUpdate:
    return FactUpdate(
        seq=7,
        exch_ms=1_000,
        receipt_ms=1_001,
        scope="BTCUSDT",
        fact=FactName.DEPTH,
        frame=BarFrame.M1,
        window_s=60,
        value=Decimal("12.5"),
        unit=PredicateUnit.USD,
        exact=False,
    )


def test_nested_context_and_nonempty_catalogue_round_trip() -> None:
    adapter = TypeAdapter(PlanContext)
    original = context(frozenset(("z", "a")))
    encoded = native_wire(adapter, original)

    restored = decode_native_wire(adapter, encoded)

    assert restored == original
    assert restored.coverage.catalogue == frozenset(("a", "z"))
    assert restored.coverage.sheets[0].entries[0].size_factor == Decimal("0.5")
    assert '"catalogue":["a","z"]' in encoded
    assert native_wire(adapter, restored) == encoded


def test_unordered_construction_order_preserves_original_canonical_wire() -> None:
    adapter = TypeAdapter(PlanContext)
    forward = context(frozenset(("a", "z", "m")))
    reverse = context(frozenset(("m", "z", "a")))

    assert native_wire(adapter, forward) == native_wire(adapter, reverse)


def test_original_trigger_event_enum_and_decimal_round_trip() -> None:
    adapter: TypeAdapter[TriggerEvent] = TypeAdapter(TriggerEvent)
    original = fact_event()

    encoded = native_wire(adapter, original)
    restored = decode_native_wire(adapter, encoded)

    assert restored == original
    assert isinstance(restored, FactUpdate)
    assert restored.fact is FactName.DEPTH
    assert restored.frame is BarFrame.M1
    assert restored.unit is PredicateUnit.USD
    assert restored.value == Decimal("12.5")


@pytest.mark.parametrize("padding", [" ", "\n"])
def test_external_noncanonical_json_is_refused(padding: str) -> None:
    adapter = TypeAdapter(FactUpdate)
    encoded = native_wire(adapter, fact_event())

    with pytest.raises(ValueError, match="original canonical bytes"):
        decode_native_wire(adapter, padding + encoded)


def test_external_duplicate_json_key_is_refused() -> None:
    adapter = TypeAdapter(FactUpdate)
    encoded = native_wire(adapter, fact_event())
    duplicate = encoded.replace('"seq":7', '"seq":7,"seq":7')

    with pytest.raises(CanonicalJsonError, match="occurs twice"):
        decode_native_wire(adapter, duplicate)


@pytest.mark.parametrize("catalogue", ['["z","a"]', '["a","a","z"]'])
def test_external_set_order_or_duplicates_cannot_be_silently_normalized(catalogue: str) -> None:
    adapter = TypeAdapter(PlanContext)
    encoded = native_wire(adapter, context(frozenset(("a", "z"))))
    external = encoded.replace('["a","z"]', catalogue)

    with pytest.raises(ValueError, match="discarded, defaulted or altered fields"):
        decode_native_wire(adapter, external)


@pytest.mark.parametrize(
    ("original", "replacement"),
    [
        ('"exact":false,', ""),
        ('"value":"12.5"', '"value":"12.50"'),
        ('"window_s":60}', '"window_s":60,"zz_extra":1}'),
    ],
)
def test_external_native_fields_are_not_defaulted_discarded_or_altered(
    original: str, replacement: str
) -> None:
    adapter = TypeAdapter(FactUpdate)
    encoded = native_wire(adapter, fact_event())

    with pytest.raises(ValueError, match="discarded, defaulted or altered fields"):
        decode_native_wire(adapter, encoded.replace(original, replacement))


@pytest.mark.parametrize(
    ("original", "replacement"),
    [
        ('"fact":"DEPTH"', '"fact":"NOT_A_FACT"'),
        ('"seq":7', '"seq":"7"'),
    ],
)
def test_external_fields_still_use_original_native_validation(
    original: str, replacement: str
) -> None:
    adapter = TypeAdapter(FactUpdate)
    encoded = native_wire(adapter, fact_event())

    with pytest.raises(ValidationError):
        decode_native_wire(adapter, encoded.replace(original, replacement))
