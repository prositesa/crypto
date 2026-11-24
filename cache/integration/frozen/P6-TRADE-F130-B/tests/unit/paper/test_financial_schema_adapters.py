"""Declared schema reuse, with every original financial value check retained.

Fixtures are public synthetic DATA. These controls confer no native financial,
Source, actor or runtime authority, and host runs never qualify Linux throughput.
"""

from collections.abc import Callable
from dataclasses import fields, is_dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Annotated, get_args, get_origin

import pytest
from pydantic import BaseModel, TypeAdapter, ValidationError
from pydantic_core import core_schema

from tests.unit.risk.test_ceilings import _ceiling, _steps
from tests.unit.sim import profile as sim_profile
from trader.adapters.paper.state import capture_engine
from trader_domain import paper_financial as financial
from trader_domain import paper_ports
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.financial_job_scope import financial_job_scope
from trader_domain.paper_native_flat import NativeFlatInstrumentGenesis
from trader_domain.paper_ports import PaperState, PaperTransition
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.venue_core import VenueCore
from trader_domain.venue_models import VenueCapabilities, VenueScope
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import VenueId


def _policy(*, native: bool = True) -> financial.PaperFinancialPolicy:
    base = sim_profile()
    scope = VenueScope(
        book=RiskBook.PAPER, venue_id=base.capabilities.scope.venue_id, segment=base.key.segment
    )
    capabilities = VenueCapabilities.model_validate(
        {**base.capabilities.model_dump(mode="python"), "scope": scope}, strict=True
    )
    profile = VenueProfile.model_validate(
        {
            **base.model_dump(mode="python"),
            "key": base.key,
            "capabilities": capabilities,
            "profile_id": "SCHEMA-PARITY-PUBLIC-DATA",
        },
        strict=True,
    )
    instrument = (
        NativeFlatInstrumentGenesis(
            kind="NATIVE_FLAT_POOL_V1", profile=profile, initial_wallet=Decimal(10000)
        )
        if native
        else financial.PaperInstrumentGenesis(
            profile=profile,
            initial_wallet=Decimal(10000),
            isolated_collateral=Decimal(1000),
            leverage=5,
        )
    )
    return financial.PaperFinancialPolicy(
        version=1,
        policy_id="SCHEMA-PARITY-PUBLIC-DATA",
        pools=(
            financial.PaperPoolGenesis(
                venue=VenueId.BINANCE,
                segment=profile.key.segment,
                asset="USDT",
                seed_id="SCHEMA-PARITY-PUBLIC-SEED",
                wallet=Decimal(10000),
                usd_price=Decimal(1),
            ),
        ),
        instruments=(instrument,),
        ceilings=_ceiling(),
        steps=_steps(VenueId.BINANCE),
    )


# Verbatim original c48006bc typed codec, with only recursive helper names and
# unchanged module references made explicit. This is a test comparator, not a
# second product codec or financial calculation.
def _before_model(value: BaseModel | dict[str, object], expected: type[BaseModel]) -> object:
    if type(value) is dict:
        if set(value) != set(expected.model_fields):
            raise financial.FinancialError("PAPER_FINANCIAL_COMPLETE_CODEC_FIELDS_REQUIRED")
        data = value
    else:
        if type(value) is not expected:
            raise financial.FinancialError("PAPER_FINANCIAL_NATIVE_CODEC_MODEL_REQUIRED")
        data = {name: getattr(value, name) for name in expected.model_fields}
    return {
        name: _before_typed(data[name], field.rebuild_annotation())
        for name, field in expected.model_fields.items()
    }


def _before_typed(value: object, annotation: object) -> object:
    if type(value) is MappingProxyType:
        value = dict(value)
    if not financial._has_proxy(value):
        adapter: TypeAdapter[object] = TypeAdapter(annotation)
        adapter.validate_python(value, strict=True)
        return adapter.dump_python(value, mode="json", warnings="error")
    expected = get_args(annotation)[0] if get_origin(annotation) is Annotated else annotation
    if isinstance(expected, type) and issubclass(expected, BaseModel):
        if not isinstance(value, (BaseModel, dict)):
            raise financial.FinancialError("PAPER_FINANCIAL_NATIVE_CODEC_MODEL_REQUIRED")
        return _before_model(value, expected)
    if isinstance(expected, type) and is_dataclass(expected) and type(value) is expected:
        return {
            item.name: _before_typed(getattr(value, item.name), item.type) for item in fields(value)
        }
    raise financial.FinancialError("PAPER_FINANCIAL_UNSUPPORTED_PROXY_CODEC_SHAPE")


def _before_data(value: object, annotation: object | None = None) -> bytes:
    financial._numbers(value)
    return canonical_bytes(_before_typed(value, type(value) if annotation is None else annotation))


@pytest.mark.parametrize("native", [True, False])
def test_original_declared_proxy_policy_bytes_remain_exact(native: bool) -> None:
    policy = _policy(native=native)
    assert type(policy.steps.venues) is MappingProxyType
    assert financial.encode_financial(policy) == _before_data(policy)


def test_proxy_policy_builds_only_required_final_root_adapter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy = _policy()
    assert type(policy.steps.venues) is MappingProxyType
    expected = _before_data(policy)
    annotations: list[object] = []

    def construct(annotation: object) -> TypeAdapter[object]:
        annotations.append(annotation)
        return TypeAdapter(annotation)

    monkeypatch.setattr(financial, "TypeAdapter", construct)
    assert financial.encode_financial(policy) == expected
    # Root JSON validation is still mandatory on EVERY call. Only already fixed
    # declared field schemas avoid construction; no validated values are cached.
    assert annotations == [financial.PaperFinancialPolicy]


def _outcome(operation: Callable[[], bytes]) -> bytes | tuple[type[Exception], str]:
    try:
        return operation()
    except Exception as error:  # noqa: BLE001 -- Compare the complete original refusal, never hide it.
        return type(error), str(error)


@pytest.mark.parametrize(("field", "value"), [("version", True), ("policy_id", ""), ("pools", ())])
def test_policy_codec_matches_original_bytes_or_refusal(field: str, value: object) -> None:
    invalid = _policy().model_copy(update={field: value})
    expected = _outcome(lambda: _before_data(invalid))
    assert _outcome(lambda: financial._codec_data(invalid)) == expected


@pytest.mark.parametrize("mutation", ["missing", "extra", "unsupported-proxy"])
def test_complete_field_and_unsupported_proxy_refusals_remain_exact(mutation: str) -> None:
    policy = _policy()
    fields_data = {name: getattr(policy, name) for name in type(policy).model_fields}
    data: object = fields_data
    annotation: object = type(policy)
    if mutation == "missing":
        del fields_data["version"]
    elif mutation == "extra":
        fields_data["foreign"] = True
    else:
        data = (MappingProxyType({"x": Decimal(1)}),)
        annotation = tuple[dict[str, Decimal], ...]
    expected = _outcome(lambda: _before_data(data, annotation))
    assert not isinstance(expected, bytes)
    assert _outcome(lambda: financial._codec_data(data, annotation)) == expected


@pytest.mark.parametrize("amount", ["10000.00", "1.0000E+4", "NaN", "Infinity"])
def test_decimal_representation_and_nonfinite_refusals_remain_exact(amount: str) -> None:
    policy = _policy()
    pool = policy.pools[0].model_copy(update={"wallet": Decimal(amount)})
    changed = policy.model_copy(update={"pools": (pool,)})
    assert _outcome(lambda: financial._codec_data(changed)) == _outcome(
        lambda: _before_data(changed)
    )


def test_input_codec_bytes_and_new_values_are_not_cached() -> None:
    inputs = financial.PaperFinancialInputs(
        utc_ns=1,
        source="SCHEMA-PARITY-PUBLIC-DATA",
        prices=(),
        funding=(),
        intents=(),
        reservation_ledger=ReservationLedger(RiskBook.PAPER),
        flows=(),
        day_openings=(),
        registered_authorities={},
    )
    first = financial._codec_data(inputs)
    assert first == _before_data(inputs)
    changed = inputs.model_copy(update={"utc_ns": 2})
    second = financial._codec_data(changed)
    assert second == _before_data(changed)
    assert first != second


def test_model_rebuild_same_class_uses_fresh_original_schema() -> None:
    kind = financial.PaperFinancialPolicy
    names = ("__pydantic_core_schema__", "__pydantic_validator__", "__pydantic_serializer__")
    original = {name: vars(kind)[name] for name in names}
    cached = financial._codec_schema_adapter(kind)
    try:
        kind.model_rebuild(force=True)
        fresh = financial._codec_schema_adapter(kind)
        assert fresh is not cached
        assert fresh.validator is kind.__pydantic_validator__
        policy = _policy()
        assert financial.encode_financial(policy) == _before_data(policy)
    finally:
        for name, value in original.items():
            setattr(kind, name, value)


def test_changed_field_annotation_uses_original_fresh_refusal() -> None:
    policy = _policy()
    field = financial.PaperFinancialPolicy.model_fields["policy_id"]
    original = field.annotation
    try:
        field.annotation = int
        expected = _outcome(lambda: _before_data(policy))
        assert not isinstance(expected, bytes)
        assert _outcome(lambda: financial._codec_data(policy)) == expected
    finally:
        field.annotation = original


def test_mutated_existing_annotation_metadata_cannot_reuse_stale_validator() -> None:
    policy = _policy()
    field = financial.PaperFinancialPolicy.model_fields["pools"]
    constraint = next(item for item in field.metadata if hasattr(item, "min_length"))
    original = constraint.min_length
    try:
        object.__setattr__(constraint, "min_length", 2)
        expected = _outcome(lambda: _before_data(policy))
        assert not isinstance(expected, bytes)
        assert _outcome(lambda: financial._codec_data(policy)) == expected
    finally:
        object.__setattr__(constraint, "min_length", original)


def test_changed_dataclass_declaration_uses_original_fresh_refusal() -> None:
    policy = _policy()
    field = type(policy.steps).__dataclass_fields__["fast"]
    original = field.type
    try:
        field.type = int
        expected = _outcome(lambda: _before_data(policy))
        assert not isinstance(expected, bytes)
        assert _outcome(lambda: financial._codec_data(policy)) == expected
    finally:
        field.type = original


def test_incomplete_declared_metadata_uses_original_fresh_refusal() -> None:
    policy = _policy()
    field = financial.PaperFinancialPolicy.model_fields["pools"]
    constraint = next(item for item in field.metadata if hasattr(item, "min_length"))
    original = constraint.min_length
    try:
        object.__delattr__(constraint, "min_length")
        expected = _outcome(lambda: _before_data(policy))
        assert not isinstance(expected, bytes)
        assert _outcome(lambda: financial._codec_data(policy)) == expected
    finally:
        object.__setattr__(constraint, "min_length", original)


@pytest.mark.parametrize("descriptor", ["classmethod", "staticmethod"])
def test_changed_dependent_model_schema_hook_uses_original_fresh_refusal(
    monkeypatch: pytest.MonkeyPatch,
    descriptor: str,
) -> None:
    policy = _policy()
    kind = financial.PaperPoolGenesis
    names = ("__pydantic_core_schema__", "__pydantic_validator__", "__pydantic_serializer__")
    original = tuple(vars(kind)[name] for name in names)

    def integer_schema(_cls: type, _source: object, _handler: object) -> core_schema.CoreSchema:
        return core_schema.int_schema()

    def static_integer_schema(_source: object, _handler: object) -> core_schema.CoreSchema:
        return core_schema.int_schema()

    replacement: object = (
        classmethod(integer_schema)
        if descriptor == "classmethod"
        else staticmethod(static_integer_schema)
    )
    monkeypatch.setattr(kind, "__get_pydantic_core_schema__", replacement)
    assert all(vars(kind)[name] is value for name, value in zip(names, original, strict=True))
    expected = _outcome(lambda: _before_data(policy))
    assert not isinstance(expected, bytes)
    assert expected[0] is ValidationError
    assert "Input should be a valid integer" in expected[1]
    assert _outcome(lambda: financial._codec_data(policy)) == expected


def test_unknown_mutable_annotation_is_not_registered_or_retained() -> None:
    annotation = Annotated[str, {"foreign": []}]
    before = len(financial._CODEC_SCHEMA_ADAPTERS)
    first = financial._codec_schema_adapter(annotation)
    second = financial._codec_schema_adapter(annotation)
    assert first is not second
    assert first.validate_python("DATA", strict=True) == "DATA"
    assert len(financial._CODEC_SCHEMA_ADAPTERS) == before


def test_original_final_strict_json_validation_runs_for_every_encode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy = _policy()
    observed: list[tuple[bytes, bool]] = []

    class FinalAdapter:
        def __init__(self, annotation: object) -> None:
            assert annotation is financial.PaperFinancialPolicy
            self.original: TypeAdapter[object] = TypeAdapter(annotation)

        def validate_json(self, data: bytes, *, strict: bool) -> object:
            observed.append((data, strict))
            return self.original.validate_json(data, strict=strict)

    monkeypatch.setattr(financial, "TypeAdapter", FinalAdapter)
    first = financial.encode_financial(policy)
    second = financial.encode_financial(
        policy.model_copy(update={"policy_id": "OTHER-PUBLIC-DATA"})
    )
    assert first != second
    assert observed == [(first, True), (second, True)]


def _genesis_derive_args(
    native: bool,
) -> tuple[financial.PaperFinancialPolicy, PaperTransition, financial.PaperFinancialInputs]:
    policy = _policy(native=native)
    now = 1_800_000_000_000_000_000
    clock = ManualClock(now)
    engines = tuple(
        capture_engine(
            VenueCore(
                row.profile,
                clock,
                wallet=row.initial_wallet,
                isolated_collateral=Decimal(0)
                if type(row) is NativeFlatInstrumentGenesis
                else row.isolated_collateral,
                leverage=1 if type(row) is NativeFlatInstrumentGenesis else row.leverage,
                native_flat_pool=type(row) is NativeFlatInstrumentGenesis,
            ),
            book_update_id=None,
            mark_event_ms=None,
            captured_utc_ns=now,
        )
        for row in policy.instruments
    )
    transition = PaperTransition(
        format_version=1,
        scope=policy.instruments[0].profile.capabilities.scope,
        operation_id="GENESIS",
        operation="GENESIS",
        input_digest="a" * 64,
        expected_revision=0,
        utc_ns=now,
        state=PaperState(
            format_version=1,
            fill_model_version=1,
            calibration="UNCALIBRATED",
            scope=policy.instruments[0].profile.capabilities.scope,
            engines=engines,
            contexts=(),
            wire_counter=0,
        ),
        orders=(),
        fills=(),
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )
    inputs = financial.PaperFinancialInputs(
        utc_ns=now,
        source="PUBLIC-SCHEMA-PARITY-DATA",
        prices=tuple(
            financial.PaperPoolPrice(
                venue=pool.venue,
                pool_id=pool.pool_id,
                usd_price=pool.usd_price,
                utc_ns=now,
                source="PUBLIC-DECLARED-INDEX-DATA",
            )
            for pool in policy.pools
        ),
        funding=tuple(
            financial.PaperFundingForecast(
                key=row.profile.key,
                predicted_rate=Decimal(0),
                last_rate=Decimal(0),
                utc_ns=now,
                source="PUBLIC-EXPLICIT-FUNDING-DATA",
            )
            for row in policy.instruments
        ),
        intents=(),
        reservation_ledger=ReservationLedger(RiskBook.PAPER),
        flows=(),
        day_openings=(),
        registered_authorities={},
    )
    return policy, transition, inputs


@pytest.mark.parametrize("native", [True, False])
def test_original_derived_financial_cut_bytes_and_roundtrip_are_exact(native: bool) -> None:
    policy, transition, inputs = _genesis_derive_args(native)
    cut = financial.derive_financial(policy, None, transition, inputs)
    original = _before_data(cut)
    assert financial.encode_financial(cut) == original
    assert financial.encode_financial(financial.decode_financial(original)) == original


def test_derive_encodes_its_own_transition_and_policy_once_per_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """VALIDATE-AT-BOUNDARY-20261121: derive_financial uses the validated policy and transition
    it is given; inside one job each is fully encoded once (RED if derive re-decodes a copy and
    encodes that copy again), and the derived bytes stay those of the original codec."""
    policy, transition, inputs = _genesis_derive_args(native=True)
    transitions: list[PaperTransition] = []
    roots: list[financial.PaperFinancialCut | financial.PaperFinancialPolicy] = []
    full_transition = paper_ports._encode_transition_full
    full_financial = financial._encode_financial_full

    def counted_transition(value: PaperTransition) -> bytes:
        transitions.append(value)
        return full_transition(value)

    def counted_financial(
        value: financial.PaperFinancialCut | financial.PaperFinancialPolicy,
    ) -> bytes:
        roots.append(value)
        return full_financial(value)

    monkeypatch.setattr(paper_ports, "_encode_transition_full", counted_transition)
    monkeypatch.setattr(financial, "_encode_financial_full", counted_financial)
    with financial_job_scope():
        cut = financial.derive_financial(policy, None, transition, inputs)
    assert transitions == [transition]
    policies = [value for value in roots if type(value) is financial.PaperFinancialPolicy]
    assert len(policies) == 1
    assert policies[0] is policy
    assert financial.encode_financial(cut) == _before_data(cut)
