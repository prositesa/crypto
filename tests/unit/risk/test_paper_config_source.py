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
from trader.risk import paper_config as custody
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.risk.virtual_account import _OwnedVirtual
from trader_domain.paper_config import (
    PaperConfigCoordinate,
    PaperConfigFinalTime,
    PaperConfigKeyOrigin,
    PaperConfigRowOrigin,
    PaperFeeSelection,
    copy_paper_config_coordinate,
    copy_paper_config_final_time,
    copy_paper_config_key_origin,
    copy_paper_config_row,
    copy_paper_fee_selection,
)
from trader_domain.risk_intent import RiskBook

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
