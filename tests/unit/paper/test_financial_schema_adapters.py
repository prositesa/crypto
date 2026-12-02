"""Declared schema reuse, with every original financial value check retained.

Fixtures are public synthetic DATA. These controls confer no native financial,
Source, actor or runtime authority, and host runs never qualify Linux throughput.
"""

from collections.abc import Callable
from dataclasses import fields, is_dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Annotated, Literal, get_args, get_origin

import pytest
from pydantic import BaseModel, TypeAdapter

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
from trader_domain.risk_ceilings import PaperSteps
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


# Original c48006bc typed codec and PaperSteps member set, with recursive helper
# names and module references made explicit. Later optional members do not belong
# to this old-wire comparator or create another product financial calculation.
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
        members = fields(value)
        if type(value) is PaperSteps:
            assert not value.fast_by_venue
            members = tuple(
                item for item in members if item.name in {"venues", "fast", "pending", "b3"}
            )
        return {item.name: _before_typed(getattr(value, item.name), item.type) for item in members}
    raise financial.FinancialError("PAPER_FINANCIAL_UNSUPPORTED_PROXY_CODEC_SHAPE")


def _before_data(value: object, annotation: object | None = None) -> bytes:
    financial._numbers(value)
    return canonical_bytes(_before_typed(value, type(value) if annotation is None else annotation))


@pytest.mark.parametrize("native", [True, False])
def test_original_declared_proxy_policy_bytes_remain_exact(native: bool) -> None:
    policy = _policy(native=native)
    assert type(policy.steps.venues) is MappingProxyType
    assert financial.encode_financial(policy) == _before_data(policy)
    other = financial.PaperFinancialPolicy(
        version=policy.version,
        policy_id="OTHER-PUBLIC-DATA",
        pools=policy.pools,
        instruments=policy.instruments,
        ceilings=policy.ceilings,
        steps=policy.steps,
    )
    assert financial.encode_financial(other) != financial.encode_financial(policy)
    assert financial.encode_financial(other) == _before_data(other)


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


def test_unknown_mutable_annotation_is_not_registered_or_retained() -> None:
    annotation = Annotated[str, {"foreign": []}]
    before = len(financial._CODEC_SCHEMA_ADAPTERS)
    first = financial._codec_schema_adapter(annotation)
    second = financial._codec_schema_adapter(annotation)
    assert first is not second
    assert first.validate_python("DATA", strict=True) == "DATA"
    assert len(financial._CODEC_SCHEMA_ADAPTERS) == before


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
    canonical: list[BaseModel] = []
    json_reads: list[tuple[object, bool]] = []
    pool_pairs: list[tuple[object, object]] = []

    class ObservedAdapter:
        def __init__(self, annotation: object, original: TypeAdapter[object] | None = None) -> None:
            self.annotation = annotation
            self.original: TypeAdapter[object] = (
                TypeAdapter(annotation) if original is None else original
            )

        def validate_json(self, data: bytes, *, strict: bool) -> object:
            json_reads.append((self.annotation, strict))
            return self.original.validate_json(data, strict=strict)

        def validate_python(self, value: object, *, strict: bool) -> object:
            validated = self.original.validate_python(value, strict=strict)
            if isinstance(value, tuple) and isinstance(validated, tuple):
                pool_pairs.extend(
                    (original, checked)
                    for original, checked in zip(value, validated, strict=False)
                    if type(original) is financial.PaperPoolLedger
                )
            return validated

        def dump_python(
            self, value: object, *, mode: Literal["json"], warnings: Literal["error"]
        ) -> object:
            return self.original.dump_python(value, mode=mode, warnings=warnings)

    full_transition = paper_ports._encode_transition_full
    full_financial = financial._encode_financial_full
    original_canonical = paper_ports._canonical_model
    original_schema_adapter = financial._codec_schema_adapter

    def observed_schema_adapter(annotation: object) -> ObservedAdapter:
        return ObservedAdapter(annotation, original_schema_adapter(annotation))

    def counted_canonical(value: BaseModel) -> bytes:
        canonical.append(value)
        return original_canonical(value)

    def counted_transition(value: PaperTransition) -> bytes:
        transitions.append(value)
        return full_transition(value)

    def counted_financial(
        value: financial.PaperFinancialCut | financial.PaperFinancialPolicy,
    ) -> bytes:
        roots.append(value)
        return full_financial(value)

    monkeypatch.setattr(financial, "TypeAdapter", ObservedAdapter)
    monkeypatch.setattr(financial, "_codec_schema_adapter", observed_schema_adapter)
    monkeypatch.setattr(paper_ports, "_canonical_model", counted_canonical)
    monkeypatch.setattr(paper_ports, "_encode_transition_full", counted_transition)
    monkeypatch.setattr(financial, "_encode_financial_full", counted_financial)
    with financial_job_scope():
        cut = financial.derive_financial(policy, None, transition, inputs)
        saved = paper_ports.PaperSaved(
            transition=transition, revision=1, sequence=1, audit_sequence=1, event_id="a" * 64
        )
        # Wrapping actual typed facts in saved coordinates must retain the job's encoding.
        assert saved.transition is transition
        assert paper_ports.encode_transition(saved.transition) == paper_ports.encode_transition(
            transition
        )
        raw = financial.encode_financial(cut)
        assert financial.encode_financial(cut) == raw
    # The actual cached adapter still validates; its discarded result reuses only
    # the exact already-constructed immutable ledger, not a fresh Cut constructor.
    pool_reuses = tuple(original is checked for original, checked in pool_pairs)
    assert pool_reuses, "the original derive must reach a real pools-tuple validation"
    assert all(pool_reuses), pool_reuses
    assert transitions == [transition]
    assert canonical == [transition]
    policies = [value for value in roots if type(value) is financial.PaperFinancialPolicy]
    assert len(policies) == 1
    assert policies[0] is policy
    assert sum(type(value) is financial.PaperFinancialCut for value in roots) == 1
    assert financial.encode_financial(cut) == _before_data(cut)
    # Own serialization does not reparse its output. Real incoming bytes still do.
    assert json_reads == []
    assert financial.encode_financial(financial.decode_financial(raw)) == raw
    assert json_reads == [(financial.PaperFinancialCut, True)]
    with pytest.raises(
        financial.FinancialError, match=r"^PAPER_FINANCIAL_CANONICAL_BYTES_REQUIRED$"
    ):
        financial.decode_financial(raw + b" ")
