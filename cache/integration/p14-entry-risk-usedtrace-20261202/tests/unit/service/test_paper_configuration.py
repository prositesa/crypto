"""Native activation codecs use declared DATA; no DATA record activates an owner."""

import json
from dataclasses import replace
from decimal import Decimal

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
    PaperRiskSelection,
    native_paper_configuration_bytes,
    native_paper_configuration_from_bytes,
    native_paper_risk_selection_from_record,
    native_paper_risk_selection_record,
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


def _risk_selection_leafdiff(  # noqa: C901 -- Finite fixed-field diagnostic whitelist, not a generic object/authority walker.
    original: PaperRiskSelection, decoded: PaperRiskSelection
) -> str:
    """Bounded failed-assertion metadata for fixed declared fields, never authority or payload."""
    differences: list[dict[str, object]] = []
    total = 0

    def note(path: str, left: object, right: object) -> None:
        nonlocal total
        detail: dict[str, object] | None = None
        if isinstance(left, Decimal) and isinstance(right, Decimal):
            if left.as_tuple() != right.as_tuple():
                detail = {
                    "kind": "decimal_tuple",
                    "original": tuple(left.as_tuple()),
                    "decoded": tuple(right.as_tuple()),
                    "equal_value": left == right,
                }
        elif isinstance(left, float) and isinstance(right, float):
            if left.hex() != right.hex():
                detail = {"kind": "float_hex", "original": left.hex(), "decoded": right.hex()}
        elif type(left) is not type(right) or left != right:
            detail = {
                "kind": "other_type_or_value",
                "original_type": type(left).__name__,
                "decoded_type": type(right).__name__,
            }
        if detail is not None:
            total += 1
            if len(differences) < 32:
                differences.append({"path": path, **detail})

    for field in (
        "status",
        "max_risk_per_trade_fraction",
        "initial_risk_fraction",
        "probe_risk_fraction",
        "kelly_fraction",
        "vol_multiplier_floor",
        "max_position_notional_fraction",
        "max_underlying_notional_fraction",
        "max_gross_exposure_fraction",
        "max_net_exposure_fraction",
        "max_coin_collateral_fraction",
        "max_open_risk_fraction",
        "max_cluster_risk_fraction",
        "max_sector_risk_fraction",
        "allowed_families",
        "max_open_positions",
        "max_portfolio_cvar_fraction",
        "max_stress_loss_fraction",
        "max_position_stress_fraction",
        "max_margin_fraction",
        "max_leverage",
        "min_liq_buffer_ratio",
        "min_liq_sigma_multiple",
        "min_liq_distance_fraction",
        "allowed_margin_types",
        "daily_loss_fraction",
        "max_drawdown_fraction",
        "drawdown_breach_action",
        "loss_velocity_fraction",
        "loss_velocity_window_s",
        "max_consecutive_losses",
        "data_outage_trip_s",
        "data_outage_trip_episodes",
        "ai_invalid_trip_count",
        "ai_malformed_trip_count",
        "engine_fault_trip_count",
        "min_time_to_delivery_s",
        "tradfi_closed_session_entries",
        "tradfi_pre_close_cutoff_s",
        "controlled_live_capital_fraction",
        "min_quote_volume_24h",
        "max_notional_share_of_volume_24h",
        "max_notional_share_of_depth",
        "new_listing_cooldown_hours",
    ):
        note(
            "configured_limits." + field,
            getattr(original.configured_limits, field),
            getattr(decoded.configured_limits, field),
        )
    note(
        "configured_limits.families.length",
        len(original.configured_limits.families),
        len(decoded.configured_limits.families),
    )
    for index, (left, right) in enumerate(
        zip(original.configured_limits.families, decoded.configured_limits.families, strict=False)
    ):
        for field in ("family", "max_risk_fraction", "max_leverage", "max_spread_bps"):
            note(
                "configured_limits.families[" + str(index) + "]." + field,
                getattr(left, field),
                getattr(right, field),
            )
    for field in (
        "stats_timeframe",
        "vol_half_life_bars",
        "vol_reference_days",
        "min_1h_bars",
        "max_zero_range_share",
        "sigma_floor_crypto",
        "sigma_floor_tradfi",
        "corr_1h_bars",
        "corr_1h_min_bars",
        "corr_1d_bars",
        "corr_1d_min_bars",
        "cluster_rho",
        "cvar_alpha",
        "cvar_max_days",
        "cvar_min_days",
        "lambda_d",
        "cvar_tail_multiplier",
        "stress_floor_crypto",
        "stress_floor_equity",
        "stress_floor_commodity",
        "stress_floor_fx",
        "stress_floor_premarket",
        "slippage_k",
        "funding_intervals",
        "stop_min_atr_multiple",
        "stop_min_cost_multiple",
        "kelly_n_min",
        "kelly_confidence",
        "kelly_step_up_fraction",
        "kelly_step_up_period_s",
        "kelly_recent_trades",
        "martingale_window_s",
        "verdict_max_age_ms",
        "brake_drawdown_start",
        "brake_drawdown_floor",
        "brake_day_multiplier",
        "brake_day_trigger_share",
        "brake_streak_losses",
        "brake_streak_multiplier",
        "brake_resume_multiplier",
        "brake_resume_trades",
        "brake_session_multiplier",
        "brake_session_window_s",
        "trip_ai_window_s",
        "trip_engine_window_s",
        "ewma_lambda",
    ):
        note("method." + field, getattr(original.method, field), getattr(decoded.method, field))
    for field in (
        "facts_max_age_ns",
        "authority_margin_ns",
        "fence_margin",
        "depth_snapshot_max_age_ns",
        "instrument_max_age_ns",
        "account_max_age_ns",
        "execution_verdict_max_age_ns",
        "intent_ttl_ns",
    ):
        note(
            "controls." + field, getattr(original.controls, field), getattr(decoded.controls, field)
        )
    note("book", original.book, decoded.book)
    note("source_kind", original.source_kind, decoded.source_kind)
    note("origins.length", len(original.origins), len(decoded.origins))
    for index, (origin_left, origin_right) in enumerate(
        zip(original.origins, decoded.origins, strict=False)
    ):
        for field in (
            "key",
            "key_class",
            "type_name",
            "default_kind",
            "registry_source",
            "selected_version",
            "source",
            "selected_history_index",
        ):
            note(
                "origins[" + str(index) + "]." + field,
                getattr(origin_left, field),
                getattr(origin_right, field),
            )
        note(
            "origins[" + str(index) + "].history.length",
            len(origin_left.history),
            len(origin_right.history),
        )
        note(
            "origins[" + str(index) + "].default_value",
            origin_left.default_value,
            origin_right.default_value,
        )
    return json.dumps(
        {
            "format": "trader.test-only.risk-selection-leafdiff.v1",
            "differences": differences,
            "total": total,
            "overflow_unknown": total > 32,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def test_native_activation_roundtrip_retains_original_default_origins_without_virtual_genesis() -> (
    None
):
    original = _activation_data()
    raw = native_paper_configuration_bytes(original)
    decoded = native_paper_configuration_from_bytes(raw)
    assert native_paper_configuration_bytes(decoded) == raw
    assert decoded.selection == original.selection
    assert same_paper_risk_selection(decoded.risk_selection, original.risk_selection), (
        _risk_selection_leafdiff(original.risk_selection, decoded.risk_selection)
    )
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


def test_native_risk_codec_preserves_decimal_representation_not_only_value() -> None:
    original = _activation_data().risk_selection
    record = native_paper_risk_selection_record(original)
    assert same_paper_risk_selection(native_paper_risk_selection_from_record(record), original)
    values = record["values"]
    assert isinstance(values, dict)
    selected = next(
        origin
        for origin in original.origins
        if type(origin.default_value) is Decimal
        and origin.default_value.as_tuple() != origin.default_value.normalize().as_tuple()
        and values[origin.key] == str(origin.default_value)
    )
    exact = selected.default_value
    assert isinstance(exact, Decimal)
    assert values[selected.key] == str(exact)
    origins = record["origins"]
    assert isinstance(origins, list)
    persisted = next(row for row in origins if isinstance(row, dict) and row["key"] == selected.key)
    assert isinstance(persisted, dict)
    assert persisted["default_value"] == str(exact)
    normalized = str(exact.normalize())
    assert Decimal(normalized) == exact
    assert Decimal(normalized).as_tuple() != exact.as_tuple()
    values[selected.key] = normalized
    persisted["default_value"] = normalized
    decoded = native_paper_risk_selection_from_record(record)
    assert not same_paper_risk_selection(decoded, original)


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


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert RiskBook.PAPER.value == "PAPER"
