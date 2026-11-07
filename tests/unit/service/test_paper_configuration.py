"""Native activation codecs use declared DATA; no DATA record activates an owner."""

from dataclasses import replace

import pytest
from pydantic import ValidationError

from tests.unit.clock.test_clock_plan import MONO, UTC, _read, _sample, _view
from tests.unit.config.support import valid_bootstrap
from trader.admin.ctl.virtual_account import _NativePaperConfiguration
from trader.store.repos.paper_risk import PaperConfigurationEvent, PaperRiskEvent
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.paper_config import (
    NativePaperConfigActivation,
    NativePaperConfigOrigins,
    PaperConfigFinalTime,
    native_paper_configuration_bytes,
    native_paper_configuration_from_bytes,
    same_paper_risk_selection,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId


def _activation_data() -> NativePaperConfigActivation:
    """Original compiler, explicit mathematical clock/origin DATA, no native issuance."""
    loaded = _NativePaperConfiguration(valid_bootstrap(), (), RiskBook.PAPER)
    assert loaded.stage == "LOADED"
    assert loaded.bundle is None
    assert loaded.account is None
    assert loaded.genesis is None
    return NativePaperConfigActivation(
        format="trader.native-paper-configuration.v1",
        book=RiskBook.PAPER,
        origins=NativePaperConfigOrigins(
            economic_genesis_id="1" * 64,
            risk_genesis_id="2" * 64,
            risk_publication_id="3" * 64,
            risk_audit_sequence=3,
            risk_payload_sha256="4" * 64,
            economic_event_id="5" * 64,
            economic_audit_sequence=2,
            economic_cut_sha256="6" * 64,
            policy_sha256="7" * 64,
            configuration_audit_sequence=0,
            configuration_audit_head="0" * 64,
            prior_configuration_id=None,
        ),
        selection=loaded.selection,
        risk_selection=loaded.risk_selection,
        clock_source=VenueId.BINANCE,
        clock_snapshot=_view(_sample()),
        preparation_read=_read(),
        selected_sample_index=0,
        selected_offset_ns=0,
        final_time=PaperConfigFinalTime(
            monotonic_before_ns=MONO,
            host_utc_ns=UTC,
            monotonic_after_ns=MONO,
            activation_utc_ns=UTC,
            uncertainty_before_ns=0,
            uncertainty_after_ns=0,
            corrected_ms=UTC // NS_PER_MS,
            upper_uncertainty_ms=0,
            usable_membership_stable=True,
        ),
    )


def test_native_activation_roundtrip_retains_original_default_origins_without_virtual_genesis() -> (
    None
):
    original = _activation_data()
    raw = native_paper_configuration_bytes(original)
    decoded = native_paper_configuration_from_bytes(raw)
    assert native_paper_configuration_bytes(decoded) == raw
    assert decoded.selection == original.selection
    assert same_paper_risk_selection(decoded.risk_selection, original.risk_selection)
    assert decoded.selection.maker_origin.selected_version == 0
    assert decoded.selection.taker_origin.history == ()
    assert decoded.origins == original.origins
    assert b"VirtualGenesis" not in raw
    assert b'"genesis_before"' not in raw
    assert b'"ewma_lambda"' not in raw
    assert b'"degraded_fraction_hex"' in raw
    assert (
        decoded.clock_snapshot.policy.degraded_fraction.hex()
        == original.clock_snapshot.policy.degraded_fraction.hex()
    )


@pytest.mark.parametrize(
    "location", ["top", "origins", "selection", "risk_selection", "clock_snapshot", "final_time"]
)
def test_native_activation_refuses_extra_fields_at_each_original_nesting(location: str) -> None:
    parsed = loads_strict(native_paper_configuration_bytes(_activation_data()))
    assert isinstance(parsed, dict)
    nested = parsed if location == "top" else parsed[location]
    assert isinstance(nested, dict)
    nested["not_an_original_field"] = True
    with pytest.raises((ValueError, ValidationError)):
        native_paper_configuration_from_bytes(canonical_bytes(parsed))


def test_native_activation_event_is_distinct_and_cannot_mint_original_risk_step() -> None:
    activation = _activation_data()
    event = PaperConfigurationEvent(
        format="trader.paper-configuration-activation.v1",
        parent_configuration_id=None,
        activation_json=native_paper_configuration_bytes(activation).decode("ascii"),
    )
    assert PaperConfigurationEvent.from_bytes(event.to_bytes()) == event
    assert event.activation().origins == activation.origins
    with pytest.raises(ValidationError):
        PaperRiskEvent.model_validate_json(event.to_bytes(), strict=True)
    with pytest.raises(ValidationError, match="PAPER_CONFIGURATION_PARENT_CHANGED"):
        PaperConfigurationEvent(
            format=event.format,
            parent_configuration_id="a" * 64,
            activation_json=event.activation_json,
        )


@pytest.mark.parametrize("changed", ["book", "selected", "origin", "prior", "sequence"])
def test_native_activation_rejects_foreign_or_incoherent_data(changed: str) -> None:
    original = _activation_data()
    if changed == "book":
        candidate = replace(original, book=RiskBook.LIVE)
    elif changed == "selected":
        candidate = replace(original, selected_sample_index=True)
    elif changed == "origin":
        candidate = replace(original, origins=replace(original.origins, policy_sha256="unknown"))
    elif changed == "prior":
        candidate = replace(
            original, origins=replace(original.origins, prior_configuration_id="bad")
        )
    else:
        candidate = replace(original, origins=replace(original.origins, risk_audit_sequence=True))
    with pytest.raises((ValueError, TypeError, ValidationError)):
        native_paper_configuration_bytes(candidate)


@pytest.mark.parametrize("kind", ["decimal", "enum:DrawdownAction", "list[enum:ContractFamily]"])
def test_native_risk_input_codec_refuses_untagged_or_foreign_leaf_values(kind: str) -> None:
    original = _activation_data()
    origin = next(row for row in original.risk_selection.origins if row.type_name == kind)
    record = loads_strict(native_paper_configuration_bytes(original))
    assert isinstance(record, dict)
    selected = record["risk_selection"]
    assert isinstance(selected, dict)
    values = selected["values"]
    assert isinstance(values, dict)
    values[origin.key] = 0 if kind == "decimal" else "NOT_AN_ORIGINAL_ENUM"
    with pytest.raises((ValueError, TypeError, ValidationError)):
        native_paper_configuration_from_bytes(canonical_bytes(record))
