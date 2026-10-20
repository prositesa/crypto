"""OS-common inspection/copy controls; no native configuration authority is fabricated.

CACHE CANDIDATE ONLY. Root adoption is required before tracked creation/execution.
The generic ManualClock bootstrap below proves lookup absence, never ACTIVE custody.
"""

from dataclasses import fields, replace
from decimal import Decimal
from inspect import Parameter, signature
from typing import Any, Final, Literal, cast

import pytest

from tests.unit.ctl.virtual_account_support import pending_world
from tests.unit.risk.support import REGISTRY_VALUES, make_limits, make_method
from trader.config.keys import PHASE_4_KEYS
from trader.risk import paper_config as custody
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.risk.virtual_account import _OwnedVirtual
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.paper_config import (
    PAPER_RISK_CONTROL_KEYS,
    PAPER_RISK_KEYS,
    PaperConfigActivationPayload,
    PaperConfigCoordinate,
    PaperConfigFinalTime,
    PaperConfigKeyOrigin,
    PaperConfigRowOrigin,
    PaperFeeSelection,
    PaperRiskControls,
    PaperRiskKeyOrigin,
    PaperRiskRowOrigin,
    PaperRiskSelection,
    PaperRiskValue,
    copy_paper_config_coordinate,
    copy_paper_config_final_time,
    copy_paper_config_key_origin,
    copy_paper_config_row,
    copy_paper_fee_selection,
    copy_paper_risk_controls,
    copy_paper_risk_key_origin,
    copy_paper_risk_row,
    copy_paper_risk_selection,
    same_paper_risk_selection,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import LIMIT_KEYS, METHOD_KEYS, LimitSetStatus

D = Decimal
MAKER: Final = "paper.fee.maker_rate"
TAKER: Final = "paper.fee.taker_rate"
BAD_GRAPH = (TypeError, ValueError, AttributeError)


def _origin(
    key: Literal["paper.fee.maker_rate", "paper.fee.taker_rate"], default: Decimal
) -> PaperConfigKeyOrigin:
    return PaperConfigKeyOrigin(
        key=key,
        key_class="H",
        type_name="decimal",
        default_kind="VALUE",
        default_value=default,
        registry_source="inspection metadata; not authenticated loader authority",
        selected_version=0,
        source="REGISTRY_DEFAULT",
        history=(),
        selected_history_index=None,
    )


def _selection() -> PaperFeeSelection:
    return PaperFeeSelection(
        book=RiskBook.PAPER,
        source_kind="PAPER_CONFIGURED_MODEL",
        maker_rate=D("0.0002"),
        taker_rate=D("0.0005"),
        maker_origin=_origin(MAKER, D("0.0002")),
        taker_origin=_origin(TAKER, D("0.0005")),
    )


def _row(*, version: int, value: str) -> PaperConfigRowOrigin:
    return PaperConfigRowOrigin(
        key=MAKER,
        key_class="H",
        type_name="decimal",
        value_json=value,
        version=version,
        ts_utc_ns=version,
        actor_kind="HUMAN",
        actor_role=None,
        actor_episode_id=None,
        rationale="  preserve original whitespace  ",
        evidence_refs=("original:one", "original:two"),
    )


def test_selection_copies_detach_and_keep_independent_native_decimal_shapes() -> None:
    original = _selection()
    copied = copy_paper_fee_selection(original)
    assert copied == original
    assert copied is not original
    assert copied.maker_origin is not original.maker_origin
    assert copied.taker_origin is not original.taker_origin
    object.__setattr__(copied.maker_origin, "registry_source", "outward mutation")
    assert original.maker_origin.registry_source != "outward mutation"
    assert copied.maker_rate.as_tuple() == D("0.0002").as_tuple()
    assert copied.taker_rate.as_tuple() == D("0.0005").as_tuple()


@pytest.mark.parametrize("bad", [True, 0.01, "0.01", D("NaN"), D("Infinity"), D("-0.1"), D("1.1")])
def test_rate_copy_refuses_non_native_nonfinite_or_outside_registry_range(bad: Any) -> None:
    with pytest.raises(BAD_GRAPH):
        copy_paper_fee_selection(replace(_selection(), maker_rate=bad))


def test_native_inclusive_rate_endpoints_do_not_get_quantized_or_inferred() -> None:
    original = replace(
        _selection(),
        maker_rate=D("0.000"),
        taker_rate=D("1.000"),
        maker_origin=_origin(MAKER, D("0.000")),
        taker_origin=_origin(TAKER, D("1.000")),
    )
    copied = copy_paper_fee_selection(original)
    assert copied.maker_rate.as_tuple() == D("0.000").as_tuple()
    assert copied.taker_rate.as_tuple() == D("1.000").as_tuple()


def test_origins_keep_original_history_order_and_old_json_without_reparsing() -> None:
    older = _row(version=1, value="  not current JSON: preserve these bytes  ")
    latest = replace(_row(version=2, value='"0.0012500"'), actor_kind="SYSTEM")
    original = replace(
        _origin(MAKER, D("0.0002")),
        selected_version=2,
        source="CONFIG_ROW",
        history=(latest, older),
        selected_history_index=0,
    )
    copied = copy_paper_config_key_origin(original)
    assert copied == original
    assert copied.history is not original.history
    assert copied.history[0] is not latest
    assert copied.history[1] is not older
    assert copied.history[1].value_json == older.value_json
    assert copied.history[0].actor_kind == "SYSTEM"
    object.__setattr__(copied.history[1], "value_json", "outward mutation")
    assert older.value_json != "outward mutation"


@pytest.mark.parametrize(
    "attack", ["wrong-key", "default-history", "gap", "duplicate", "wrong-selected-index"]
)
def test_origin_copy_refuses_inconsistent_selection_history(attack: str) -> None:
    original = _origin(MAKER, D("0.0002"))
    first = _row(version=1, value='"0.001"')
    latest = _row(version=2, value='"0.002"')
    if attack == "wrong-key":
        updates = {
            "source": "CONFIG_ROW",
            "selected_version": 1,
            "history": (replace(first, key=TAKER),),
            "selected_history_index": 0,
        }
    elif attack == "default-history":
        updates = {"history": (first,)}
    elif attack == "gap":
        updates = {
            "source": "CONFIG_ROW",
            "selected_version": 2,
            "history": (latest,),
            "selected_history_index": 0,
        }
    elif attack == "duplicate":
        updates = {
            "source": "CONFIG_ROW",
            "selected_version": 1,
            "history": (first, first),
            "selected_history_index": 0,
        }
    else:
        updates = {
            "source": "CONFIG_ROW",
            "selected_version": 2,
            "history": (first, latest),
            "selected_history_index": 0,
        }
    for name, value in updates.items():
        object.__setattr__(original, name, value)
    with pytest.raises(BAD_GRAPH):
        copy_paper_config_key_origin(original)


def test_every_required_original_selection_field_is_checked_before_reconstruction() -> None:
    for field in fields(PaperFeeSelection):
        original = _selection()
        object.__delattr__(original, field.name)
        with pytest.raises(BAD_GRAPH):
            copy_paper_fee_selection(original)
    assert all(
        value.default is Parameter.empty
        for value in signature(PaperFeeSelection).parameters.values()
    )


def test_row_actor_metadata_is_strict_but_never_claims_authenticated_human_authority() -> None:
    original = _row(version=1, value="old non-JSON is permitted inspection history")
    assert copy_paper_config_row(original).actor_kind == "HUMAN"
    with pytest.raises(BAD_GRAPH):
        copy_paper_config_row(
            replace(
                cast("Any", original),
                actor_kind="AI",
                actor_role="RISK_GOVERNOR",
                actor_episode_id="ep",
            )
        )
    with pytest.raises(BAD_GRAPH):
        copy_paper_config_row(replace(cast("Any", original), evidence_refs=["not-a-native-tuple"]))


def test_coordinate_requires_native_book_revision_and_lowercase_sha256() -> None:
    original = PaperConfigCoordinate(book=RiskBook.PAPER, revision=0, audit_head="a" * 64)
    assert copy_paper_config_coordinate(original) == original
    for bad in (replace(original, revision=True), replace(original, audit_head="A" * 64)):
        with pytest.raises(BAD_GRAPH):
            copy_paper_config_coordinate(bad)


def test_final_leaf_copy_keeps_inspection_scalars_and_refuses_missing_field() -> None:
    original = PaperConfigFinalTime(
        monotonic_before_ns=10,
        host_utc_ns=2_000_000,
        monotonic_after_ns=20,
        activation_utc_ns=2_000_000,
        uncertainty_before_ns=999_998,
        uncertainty_after_ns=999_999,
        corrected_ms=2,
        upper_uncertainty_ms=1,
        usable_membership_stable=True,
    )
    copied = copy_paper_config_final_time(original)
    assert copied == original
    assert copied is not original
    object.__delattr__(original, "host_utc_ns")
    with pytest.raises(BAD_GRAPH):
        copy_paper_config_final_time(original)


def test_generic_pending_and_genesis_have_no_registered_configuration_owner() -> None:
    world = pending_world()
    assert world.repo.paper_configuration(RiskBook.PAPER) is None
    world.initialize()
    assert world.repo.paper_configuration(RiskBook.PAPER) is None
    assert world.repo.paper_configuration(RiskBook.LIVE) is None


def test_direct_risk_registration_rejects_fake_bound_native_producer_before_callback() -> None:
    """Valid neutral plumbing cannot turn generic ManualClock genesis into source custody."""
    world = pending_world()
    genesis = world.initialize()
    repository = world.repo
    base = repository._capture_root()
    actual_virtual = base.books[RiskBook.PAPER].virtual
    assert isinstance(actual_virtual, _OwnedVirtual)
    fixed_owner = repository._paper_configurations[RiskBook.PAPER]
    called = []

    class FakeProducer:
        def __init__(self) -> None:
            self.invocation = object()
            self.terminal = object()
            self._binding: object | None = None

        def validate(self) -> None:
            # Returning normally makes this a regression discriminator: callback-
            # only plumbing would accept it; sealed native ownership must not.
            called.append(True)

    producer = FakeProducer()
    storage = vars(producer)
    load = custody._NativePaperConfigLoad(
        composition=custody._NativeCompositionSeal(
            producer_type=FakeProducer,
            validate=vars(FakeProducer)["validate"],
            dict_descriptor=vars(FakeProducer)["__dict__"],
        ),
        producer=producer,
        invocation=producer.invocation,
        terminal=producer.terminal,
        loader_result=object(),
        genesis=actual_virtual.receipt,
        selection=_selection(),
        risk_selection=_risk_selection(),
        clock=repository._clock_controller._clock,
        validate=producer.validate,
        identity_links=(
            custody._NativeIdentityLink(
                storage=storage, name="invocation", expected=producer.invocation
            ),
            custody._NativeIdentityLink(
                storage=storage, name="terminal", expected=producer.terminal
            ),
        ),
        identity_storages=(
            custody._NativeStorage(
                owner=producer,
                kind=FakeProducer,
                descriptor=vars(FakeProducer)["__dict__"],
                storage=storage,
            ),
        ),
    )
    producer._binding = load
    assert repository.paper_configuration(RiskBook.PAPER) is None
    with pytest.raises((TypeError, PaperConfigurationUnavailable)):
        fixed_owner._register_native(load)
    assert called == []
    assert repository._capture_root() is base
    assert repository.paper_configuration(RiskBook.PAPER) is None
    assert world.owner.capture() == genesis.receipt


def _risk_selection() -> PaperRiskSelection:
    """Existing registry value fixtures are neutral values, never native-loader custody."""
    keys = {key.name: key for key in PHASE_4_KEYS}
    values = REGISTRY_VALUES
    return PaperRiskSelection(
        book=RiskBook.PAPER,
        source_kind="PAPER_CONFIGURED_MODEL",
        configured_limits=make_limits(),
        method=make_method(),
        controls=PaperRiskControls(
            facts_max_age_ns=cast("int", values["risk.guard.facts_max_age_ms"]) * NS_PER_MS,
            authority_margin_ns=cast("int", values["risk.guard.authority_margin_ms"]) * NS_PER_MS,
            fence_margin=cast("Decimal", values["risk.guard.fence_margin"]),
            depth_snapshot_max_age_ns=cast("int", values["data.max_age_ms.depth_snapshot"])
            * NS_PER_MS,
            instrument_max_age_ns=cast("int", values["data.max_age_ms.instrument_spec"])
            * NS_PER_MS,
            account_max_age_ns=cast("int", values["recon.account_max_age_ms"]) * NS_PER_MS,
            execution_verdict_max_age_ns=cast("int", values["exec.risk.max_verdict_age_ms"])
            * NS_PER_MS,
            intent_ttl_ns=cast("int", values["exec.intent.ttl_s"]) * NS_PER_S,
        ),
        origins=tuple(
            PaperRiskKeyOrigin(
                key=name,
                key_class=cast('Literal["H", "C"]', keys[name].cls.value),
                type_name=keys[name].type_name,
                default_kind="VALUE",
                default_value=cast("PaperRiskValue", keys[name].default.value),
                registry_source=keys[name].source,
                selected_version=0,
                source="REGISTRY_DEFAULT",
                history=(),
                selected_history_index=None,
            )
            for name in PAPER_RISK_KEYS
        ),
    )


def _risk_row(
    key: str, *, version: int, text: str, actor: Literal["HUMAN", "SYSTEM"] = "HUMAN"
) -> PaperRiskRowOrigin:
    kind = next(origin.type_name for origin in _risk_selection().origins if origin.key == key)
    return PaperRiskRowOrigin(
        key=key,
        key_class="H",
        type_name=kind,
        value_json=text,
        version=version,
        ts_utc_ns=version,
        actor_kind=actor,
        actor_role=None,
        actor_episode_id=None,
        rationale="original declared metadata only",
        evidence_refs=("fixture:original",),
    )


def test_risk_record_and_payload_fields_are_required_without_fee_only_fallback() -> None:
    for kind in (
        PaperRiskRowOrigin,
        PaperRiskKeyOrigin,
        PaperRiskControls,
        PaperRiskSelection,
        PaperConfigActivationPayload,
    ):
        assert all(
            value.default is Parameter.empty for value in signature(kind).parameters.values()
        )
    assert "risk_selection" in signature(PaperConfigActivationPayload).parameters
    assert tuple(origin.key for origin in _risk_selection().origins) == (
        *LIMIT_KEYS,
        *METHOD_KEYS,
        *PAPER_RISK_CONTROL_KEYS,
    )


def test_risk_copy_detaches_models_families_controls_and_keeps_exact_native_leaves() -> None:
    original = _risk_selection()
    copied = copy_paper_risk_selection(original)
    assert same_paper_risk_selection(copied, original)
    assert copied is not original
    assert copied.configured_limits is not original.configured_limits
    assert vars(copied.configured_limits) is not vars(original.configured_limits)
    assert copied.method is not original.method
    assert copied.controls is not original.controls
    for mine, theirs in zip(
        copied.configured_limits.families, original.configured_limits.families, strict=True
    ):
        assert mine is not theirs
        assert vars(mine) is not vars(theirs)
        assert mine.max_risk_fraction.as_tuple() == theirs.max_risk_fraction.as_tuple()
    assert copied.method.ewma_lambda.hex() == original.method.ewma_lambda.hex()
    assert (
        copied.controls.execution_verdict_max_age_ns
        == cast("int", REGISTRY_VALUES["exec.risk.max_verdict_age_ms"]) * NS_PER_MS
    )
    assert copied.method.verdict_max_age_ms == REGISTRY_VALUES["risk.inv.verdict_max_age_ms"]
    before = original.configured_limits.max_risk_per_trade_fraction.as_tuple()
    object.__setattr__(copied.configured_limits, "max_risk_per_trade_fraction", D("1"))
    object.__setattr__(copied.controls, "fence_margin", D("0"))
    assert original.configured_limits.max_risk_per_trade_fraction.as_tuple() == before
    assert (
        original.controls.fence_margin.as_tuple()
        == cast("Decimal", REGISTRY_VALUES["risk.guard.fence_margin"]).as_tuple()
    )


@pytest.mark.parametrize(
    "attack",
    [
        "bool-count",
        "float-decimal",
        "text-decimal",
        "list-families",
        "text-enum",
        "family-dict",
        "int-ewma",
        "nan-ewma",
        "live-status",
        "missing-field",
        "extra-field",
        "invalid-ordering",
    ],
)
def test_risk_copy_rejects_raw_model_coercion_or_incomplete_native_storage(attack: str) -> None:
    original = _risk_selection()
    limits = vars(original.configured_limits)
    method = vars(original.method)
    if attack == "bool-count":
        limits["max_open_positions"] = True
    elif attack == "float-decimal":
        limits["max_risk_per_trade_fraction"] = 0.01
    elif attack == "text-decimal":
        limits["max_risk_per_trade_fraction"] = "0.01"
    elif attack == "list-families":
        limits["allowed_families"] = list(original.configured_limits.allowed_families)
    elif attack == "text-enum":
        limits["drawdown_breach_action"] = original.configured_limits.drawdown_breach_action.value
    elif attack == "family-dict":
        limits["families"] = (
            vars(original.configured_limits.families[0]),
            *original.configured_limits.families[1:],
        )
    elif attack == "int-ewma":
        method["ewma_lambda"] = 1
    elif attack == "nan-ewma":
        method["ewma_lambda"] = float("nan")
    elif attack == "live-status":
        limits["status"] = LimitSetStatus.LIVE_CONFIRMED
    elif attack == "invalid-ordering":
        limits["initial_risk_fraction"] = D("1")
    elif attack == "missing-field":
        del limits["max_open_positions"]
    else:
        limits["unregistered"] = 1
    with pytest.raises(BAD_GRAPH):
        copy_paper_risk_selection(original)


def test_risk_comparator_distinguishes_equal_decimal_values_with_different_exponents() -> None:
    left = _risk_selection()
    right = copy_paper_risk_selection(left)
    value = right.configured_limits.max_risk_per_trade_fraction
    parts = value.as_tuple()
    assert type(parts.exponent) is int
    represented = D((parts.sign, (*parts.digits, 0), parts.exponent - 1))
    object.__setattr__(right.configured_limits, "max_risk_per_trade_fraction", represented)
    key = "risk.limits.max_risk_per_trade_fraction"
    object.__setattr__(
        right,
        "origins",
        tuple(
            replace(origin, default_value=represented) if origin.key == key else origin
            for origin in right.origins
        ),
    )
    assert (
        right.configured_limits == left.configured_limits
    )  # BaseModel equality erases this distinction.
    assert not same_paper_risk_selection(left, right)
    assert represented.as_tuple() != value.as_tuple()


def test_risk_selected_equal_default_row_keeps_user_status_and_original_history_text() -> None:
    original = _risk_selection()
    key = "risk.limits.max_risk_per_trade_fraction"
    older = _risk_row(key, version=1, text=" old malformed JSON stays literal ")
    latest = _risk_row(key, version=2, text='"' + str(REGISTRY_VALUES[key]) + '"')
    original = replace(
        original,
        configured_limits=make_limits(status=LimitSetStatus.USER_SET),
        origins=tuple(
            replace(
                origin,
                source="CONFIG_ROW",
                selected_version=2,
                history=(latest, older),
                selected_history_index=0,
            )
            if origin.key == key
            else origin
            for origin in original.origins
        ),
    )
    copied = copy_paper_risk_selection(original)
    selected = next(origin for origin in copied.origins if origin.key == key)
    assert copied.configured_limits.status is LimitSetStatus.USER_SET
    assert selected.history[1].value_json == older.value_json
    assert selected.history[0].value_json == latest.value_json
    assert selected.selected_history_index == 0
    assert selected.history[0] is not latest


@pytest.mark.parametrize(
    "attack",
    [
        "limit-system",
        "guard-system",
        "method-row",
        "unknown-key",
        "missing-key",
        "duplicate-key",
        "default-kind",
        "type-label",
        "class-label",
    ],
)
def test_risk_origins_require_finite_classes_history_and_truthful_actor_labels(attack: str) -> None:
    original = _risk_selection()
    origins = list(original.origins)
    if attack in ("limit-system", "guard-system", "method-row"):
        key = (
            LIMIT_KEYS[0]
            if attack == "limit-system"
            else PAPER_RISK_CONTROL_KEYS[0]
            if attack == "guard-system"
            else next(iter(METHOD_KEYS))
        )
        index = next(i for i, origin in enumerate(origins) if origin.key == key)
        actor: Literal["HUMAN", "SYSTEM"] = "HUMAN" if attack == "method-row" else "SYSTEM"
        row = _risk_row(key, version=1, text="inspection only", actor=actor)
        origins[index] = replace(
            origins[index],
            source="CONFIG_ROW",
            selected_version=1,
            history=(row,),
            selected_history_index=0,
        )
    elif attack == "unknown-key":
        origins[0] = replace(origins[0], key="risk.limits.unregistered")
    elif attack == "missing-key":
        origins.pop()
    elif attack == "duplicate-key":
        origins[-1] = origins[0]
    elif attack == "default-kind":
        origins[0] = replace(cast("Any", origins[0]), default_kind="OPTIONAL_UNSET")
    elif attack == "type-label":
        origins[0] = replace(origins[0], type_name="str")
    else:
        origins[0] = replace(origins[0], key_class="C")
    with pytest.raises(BAD_GRAPH):
        copy_paper_risk_selection(replace(original, origins=tuple(origins)))


@pytest.mark.parametrize(
    "attack", ["bool", "fractional-unit", "negative-margin", "unit-margin", "contradiction"]
)
def test_risk_controls_preserve_native_units_ranges_and_existing_consistency(attack: str) -> None:
    controls = _risk_selection().controls
    if attack == "bool":
        controls = replace(controls, facts_max_age_ns=True)
    elif attack == "fractional-unit":
        controls = replace(controls, facts_max_age_ns=controls.facts_max_age_ns + 1)
    elif attack == "negative-margin":
        controls = replace(controls, fence_margin=D("-0.01"))
    elif attack == "unit-margin":
        controls = replace(controls, fence_margin=D("1"))
    else:
        controls = replace(
            controls, depth_snapshot_max_age_ns=controls.execution_verdict_max_age_ns + NS_PER_MS
        )
    with pytest.raises(BAD_GRAPH):
        copy_paper_risk_controls(controls)


def test_every_new_original_risk_record_field_is_checked_before_reconstruction() -> None:
    original = _risk_selection()
    cases = (
        (original, copy_paper_risk_selection),
        (original.controls, copy_paper_risk_controls),
        (original.origins[0], copy_paper_risk_key_origin),
        (_risk_row(LIMIT_KEYS[0], version=1, text="retained"), copy_paper_risk_row),
    )
    for sample, copier in cases:
        for field in fields(sample):
            broken = replace(sample)
            object.__delattr__(broken, field.name)
            with pytest.raises(BAD_GRAPH):
                cast("Any", copier)(broken)


@pytest.mark.parametrize(
    ("key", "actor"),
    [("risk.guard.facts_max_age_ms", "HUMAN"), ("data.max_age_ms.depth_snapshot", "SYSTEM")],
)
def test_risk_control_rows_do_not_change_configured_limit_status_or_authenticate_actor(
    key: str, actor: Literal["HUMAN", "SYSTEM"]
) -> None:
    original = _risk_selection()
    row = _risk_row(key, version=1, text=str(REGISTRY_VALUES[key]), actor=actor)
    origins = tuple(
        replace(
            origin,
            source="CONFIG_ROW",
            selected_version=1,
            history=(row,),
            selected_history_index=0,
        )
        if origin.key == key
        else origin
        for origin in original.origins
    )
    copied = copy_paper_risk_selection(replace(original, origins=origins))
    assert copied.configured_limits.status is LimitSetStatus.REGISTRY_DEFAULT
    origin = next(origin for origin in copied.origins if origin.key == key)
    assert origin.history[0].actor_kind == actor
    assert origin.selected_version == 1
