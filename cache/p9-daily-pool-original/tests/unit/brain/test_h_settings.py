"""Declared H defaults and HUMAN storage upgrade; no router timing qualification."""

import json
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.brain.test_admin import owners, request, rows, status
from tests.unit.config.support import GOVERNOR, row, valid_bootstrap
from trader.config.brain_keys import (
    CALL_CAP_KEYS,
    MIN_GAP_KEYS,
    MODEL_KEYS,
    PARALLEL_KEYS,
    RAMP_KEYS,
)
from trader.config.errors import ConfigError
from trader.config.keys import PROVIDER_ENABLED_KEYS, default_registry
from trader.config.settings import build_settings
from trader.config.vocab import AiReach, KeyClass
from trader.sys.service import brain_admin as admin
from trader_domain import brain_adminwire as aw
from trader_domain.brain_portal_view import PortalSettingsIdentity
from trader_domain.brain_records import AdminVerb, BrainAdminRecord
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict

H_DEFAULTS: tuple[tuple[str, object, str], ...] = (
    ("ensemble.mode", "DISCUSSION", "enum"),
    ("routing.mode", "CONFIG", "enum"),
    ("ensemble.local.weight_cap", Decimal("0.15"), "decimal"),
    ("ensemble.candidate.min_edge", Decimal("0.15"), "decimal"),
    ("debate.rounds", 2, "int"),
    ("debate.max_per_day", 12, "int"),
    ("debate.dedupe_s", 3600, "int"),
    ("debate.drift_sigma", Decimal("0.25"), "decimal"),
    ("episode.timeout_s.advisor", 150, "int"),
    ("episode.timeout_s.final", 210, "int"),
    ("ensemble.pool.w_clim_initial", Decimal("0.25"), "decimal"),
    ("ensemble.weights.min_n_eff", 150, "int"),
    ("ensemble.weights.shrink_n0", 300, "int"),
    ("ensemble.weights.half_life_days", 30, "int"),
    ("ensemble.weights.step_cap", Decimal("0.10"), "decimal"),
)
H_NAMES = frozenset(name for name, _default, _kind in H_DEFAULTS)
# Historical v2 names are the prior public scalar/tuple configuration contract.
# Existing provider test maps supply their original declared names, never v3's scope.
V2_NAMES = frozenset(
    {
        "ai.early.enabled",
        "ai.early.cadence_s",
        "ai.max_concurrent_calls",
        "ai.early.symbols",
        "ai.early.cycle_offset_s",
        "ai.early.forecast_deadline_s",
        "ai.early.horizons_s",
        "episode.max_repair",
        "ensemble.pool.min_ok",
    }
    | {
        key.name
        for key in (
            *CALL_CAP_KEYS.values(),
            *MIN_GAP_KEYS.values(),
            *PARALLEL_KEYS.values(),
            *RAMP_KEYS.values(),
            *MODEL_KEYS.values(),
            *PROVIDER_ENABLED_KEYS,
        )
    }
)


@pytest.mark.parametrize(("name", "expected", "native_kind"), H_DEFAULTS)
def test_h_defaults_are_registered_native_values_with_no_ai_write_reach(
    name: str, expected: object, native_kind: str
) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    rule = registry.rule_for(name)
    assert key.cls is KeyClass.H
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    settings = build_settings(valid_bootstrap())
    value = settings.get(key)
    assert value == expected
    if native_kind == "enum":
        assert isinstance(value, StrEnum)
        assert value.value == expected
    elif native_kind == "decimal":
        assert type(value) is Decimal
    else:
        assert type(value) is int
    encoded = json.dumps(str(expected)) if type(expected) is Decimal else json.dumps(expected)
    with pytest.raises(ConfigError):
        build_settings(valid_bootstrap(), [row(key, encoded, actor=GOVERNOR)])


@pytest.mark.parametrize(
    ("name", "lower", "upper", "below", "above"),
    [
        ("ensemble.local.weight_cap", '"0"', '"0.3"', '"-0.001"', '"0.301"'),
        ("ensemble.candidate.min_edge", '"0.05"', '"0.5"', '"0.049"', '"0.501"'),
        ("debate.rounds", "1", "2", "0", "3"),
        ("debate.max_per_day", "0", "48", "-1", "49"),
        ("debate.dedupe_s", "0", "86400", "-1", "86401"),
        ("debate.drift_sigma", '"0.05"', '"2"', '"0.049"', '"2.001"'),
        ("episode.timeout_s.advisor", "30", "300", "29", "301"),
        ("episode.timeout_s.final", "30", "300", "29", "301"),
    ],
)
def test_h_numeric_bounds_are_inclusive_without_bool_or_float_coercion(
    name: str, lower: str, upper: str, below: str, above: str
) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    for accepted in (lower, upper):
        value = registry.parse_value(key, accepted)
        assert type(value) is (Decimal if accepted.startswith('"') else int)
    for refused in (below, above, "true", "false", "0.15", '"NaN"', '"Infinity"'):
        with pytest.raises(ConfigError):
            registry.parse_value(key, refused)


@pytest.mark.parametrize("mode", ["SINGLE", "MULTI", "DISCUSSION"])
def test_ensemble_enum_accepts_only_its_exact_declared_text(mode: str) -> None:
    registry = default_registry()
    value = registry.parse_value(registry.resolve("ensemble.mode"), json.dumps(mode))
    assert isinstance(value, StrEnum)
    assert value.value == mode


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ensemble.mode", '"discussion"'),
        ("ensemble.mode", '"UNKNOWN"'),
        ("ensemble.mode", "true"),
        ("routing.mode", '"AUTO"'),
        ("routing.mode", '"config"'),
        ("routing.mode", "1"),
    ],
)
def test_h_enum_input_cannot_activate_future_or_coerced_modes(name: str, value: str) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), value)


def test_human_cycle_set_roundtrips_decimal_text_through_actual_file_and_journal(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (base, _clock, journal, runtime, files, controller):
        before = status(controller)
        assert type(before) is aw.AdminStateV2
        assert before.settings_revision == 3
        changes = (
            aw.SettingChangeV2(key="ensemble.mode", value="MULTI"),
            aw.SettingChangeV2(key="routing.mode", value="CONFIG"),
            aw.SettingChangeV2(key="ensemble.local.weight_cap", value="0.2"),
            aw.SettingChangeV2(key="ensemble.candidate.min_edge", value="0.25"),
            aw.SettingChangeV2(key="debate.rounds", value=1),
            aw.SettingChangeV2(key="debate.max_per_day", value=8),
            aw.SettingChangeV2(key="debate.dedupe_s", value=1800),
            aw.SettingChangeV2(key="debate.drift_sigma", value="0.5"),
            aw.SettingChangeV2(key="episode.timeout_s.advisor", value=120),
            aw.SettingChangeV2(key="episode.timeout_s.final", value=180),
            aw.SettingChangeV2(key="ensemble.pool.w_clim_initial", value="0.3"),
            aw.SettingChangeV2(key="ensemble.weights.min_n_eff", value=200),
            aw.SettingChangeV2(key="ensemble.weights.shrink_n0", value=500),
            aw.SettingChangeV2(key="ensemble.weights.half_life_days", value=60),
            aw.SettingChangeV2(key="ensemble.weights.step_cap", value="0.05"),
        )
        wire = request(files, changes=changes)
        assert aw.decode_request(aw.encode_request(wire)) == wire
        applied = controller.handle(wire)
        assert type(applied) is aw.AdminStateV2
        assert applied.state == "APPLIED"
        assert applied.dispatch_capability == "UNVERIFIED"
        assert applied.storage_revision == 3
        assert applied.settings_revision == 3
        assert aw.decode_reply(aw.encode_reply(applied)) == applied
        actual = {value.key: value.value for value in applied.values}
        for change in changes:
            assert actual[change.key] == change.value
        assert type(actual["ensemble.local.weight_cap"]) is str
        assert type(actual["debate.drift_sigma"]) is str
        assert type(actual["ensemble.pool.w_clim_initial"]) is str
        assert type(actual["ensemble.weights.step_cap"]) is str
        (record,) = rows(journal)
        assert type(record) is BrainAdminRecord
        assert record.actor == "HUMAN"
        assert record.verb is AdminVerb.CYCLE_SET
        assert record.before_sha256 == before.settings_sha256
        assert record.after_sha256 == applied.settings_sha256
        body = (tmp_path / "settings.json").read_bytes()
        stored = loads_strict(body)
        assert type(stored) is dict
        assert stored["v"] == 3
        assert stored["record_hash"] == applied.journal_hash
        prefix = tuple(entry.line() for entry in journal.replay())
        files.close()
        restored = admin.SettingsFile(tmp_path, journal, base)
        try:
            current = status(admin.BrainAdmin(base, runtime, restored))
            assert type(current) is aw.AdminStateV2
            assert current.settings_sha256 == applied.settings_sha256
            assert current.values == applied.values
            assert restored.storage_revision == 3
            assert (tmp_path / "settings.json").read_bytes() == body
            assert tuple(entry.line() for entry in journal.replay()) == prefix
        finally:
            restored.close()


@pytest.mark.parametrize(("supplied", "expected"), [("0.0000001", "0.0000001"), ("0.2000", "0.2")])
def test_valid_plain_decimal_weights_keep_plain_canonical_text_after_human_write(
    tmp_path: Path, supplied: str, expected: str
) -> None:
    with owners(tmp_path) as (base, _clock, journal, runtime, files, controller):
        applied = controller.handle(
            request(
                files,
                changes=(aw.SettingChangeV2(key="ensemble.local.weight_cap", value=supplied),),
            )
        )
        assert type(applied) is aw.AdminStateV2
        actual = {value.key: value.value for value in applied.values}
        assert actual["ensemble.local.weight_cap"] == expected
        body = (tmp_path / "settings.json").read_bytes()
        files.close()
        restored = admin.SettingsFile(tmp_path, journal, base)
        try:
            current = status(admin.BrainAdmin(base, runtime, restored))
            assert type(current) is aw.AdminStateV2
            assert current.values == applied.values
            assert current.settings_sha256 == applied.settings_sha256
            assert (tmp_path / "settings.json").read_bytes() == body
        finally:
            restored.close()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ensemble.mode", "UNKNOWN"),
        ("routing.mode", "AUTO"),
        ("ensemble.local.weight_cap", "0.31"),
        ("ensemble.candidate.min_edge", "0.01"),
        ("debate.rounds", True),
        ("debate.max_per_day", 49),
        ("debate.dedupe_s", -1),
        ("debate.drift_sigma", "NaN"),
        ("episode.timeout_s.advisor", 29),
        ("episode.timeout_s.final", 301),
        ("ensemble.pool.w_clim_initial", "0.501"),
        ("ensemble.weights.min_n_eff", 49),
        ("ensemble.weights.shrink_n0", 5001),
        ("ensemble.weights.half_life_days", 366),
        ("ensemble.weights.step_cap", "0.009"),
    ],
)
def test_invalid_human_h_value_has_no_journal_file_or_runtime_effect(
    tmp_path: Path, name: str, value: aw.SettingValueV2
) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, files, controller):
        before = status(controller)
        prefix = tuple(entry.line() for entry in journal.replay())
        budget = runtime.budget
        result = controller.handle(
            request(files, changes=(aw.SettingChangeV2(key=name, value=value),))
        )
        assert type(result) is aw.AdminRefusedV2
        assert result.code == "SETTINGS_REFUSED"
        assert status(controller) == before
        assert tuple(entry.line() for entry in journal.replay()) == prefix
        assert runtime.budget is budget
        assert runtime.available
        assert not (tmp_path / "settings.json").exists()


def test_original_v2_file_reads_unchanged_then_explicit_human_v3_upgrade_keeps_prefix(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (base, clock, journal, runtime, files, _controller):
        assert set(admin._scope(2)) == V2_NAMES
        assert H_NAMES.isdisjoint(admin._scope(2))
        assert set(admin._scope(3)) == V2_NAMES | H_NAMES
        old_base = {
            name: value for name, value in files.effective_values(()).items() if name in V2_NAMES
        }
        assert set(old_base) == V2_NAMES
        old_after = {**old_base, "ai.early.cadence_s": 1200}
        event = journal.append(
            BrainAdminRecord(
                at_utc_ns=clock.now_utc_ns(),
                verb=AdminVerb.CYCLE_SET,
                actor="HUMAN",
                device_id="synthetic-portal-device",
                provider_id=None,
                account_id=None,
                before_sha256=canonical_sha256(old_base),
                after_sha256=canonical_sha256(old_after),
                terms_status=None,
                switch_reason=None,
                code_chars=None,
            )
        )
        payload = canonical_bytes(
            {
                "v": 2,
                "generation": 1,
                "record_hash": event.record_hash,
                "base_sha256": canonical_sha256(old_base),
                "journal_base_revision": 2,
                "values": ({"key": "ai.early.cadence_s", "value": 1200},),
            }
        )
        files.close()
        path = tmp_path / "settings.json"
        path.write_bytes(payload)
        path.chmod(0o600)
        prefix = tuple(entry.line() for entry in journal.replay())
        restored = admin.SettingsFile(tmp_path, journal, base)
        try:
            controller = admin.BrainAdmin(base, runtime, restored)
            current = status(controller)
            assert type(current) is aw.AdminStateV2
            assert current.storage_revision == 2
            assert current.settings_revision == 3
            assert restored.digest == canonical_sha256(old_after)
            assert path.read_bytes() == payload
            assert tuple(entry.line() for entry in journal.replay()) == prefix
            upgraded = controller.handle(
                request(
                    restored,
                    changes=(aw.SettingChangeV2(key="debate.drift_sigma", value="0.5"),),
                )
            )
            assert type(upgraded) is aw.AdminStateV2
            assert upgraded.state == "APPLIED"
            assert upgraded.storage_revision == 3
            assert upgraded.settings_revision == 3
            assert rows(journal)[-1].before_sha256 == canonical_sha256(old_after)
            assert tuple(entry.line() for entry in journal.replay())[: len(prefix)] == prefix
            body = path.read_bytes()
            stored = loads_strict(body)
            assert type(stored) is dict
            assert stored["v"] == 3
            assert stored["journal_base_revision"] == 2
        finally:
            restored.close()
        reopened = admin.SettingsFile(tmp_path, journal, base)
        try:
            assert reopened.storage_revision == 3
            assert reopened.generation == 2
            assert reopened.current_digest == upgraded.settings_sha256
            assert path.read_bytes() == body
            assert tuple(entry.line() for entry in journal.replay())[: len(prefix)] == prefix
        finally:
            reopened.close()


@pytest.mark.parametrize("value", [Decimal("0.2"), 0.2])
def test_private_wire_accepts_decimal_text_only_not_native_decimal_or_float(value: object) -> None:
    with pytest.raises(ValidationError):
        aw.SettingChangeV2.model_validate(
            {"key": "ensemble.local.weight_cap", "value": value}, strict=True
        )


def historical_reply() -> dict[str, object]:
    """Closed original private-v2 reply DATA, independent of the new settings scope."""
    return {
        "v": 2,
        "request_id": "retained-reply",
        "verb": "brain.reply",
        "state": "CURRENT",
        "generation": 1,
        "settings_sha256": "a" * 64,
        "journal_hash": "b" * 64,
        "values": ({"key": "ai.early.cadence_s", "value": 1200},),
        "dispatch_capability": "UNVERIFIED",
        "storage_revision": 2,
        "settings_revision": 2,
    }


def test_historical_v2_reply_keeps_exact_original_bytes_and_default_settings_revision() -> None:
    original = historical_reply()
    payload = canonical_bytes(original)
    frame = len(payload).to_bytes(4, "big") + payload
    restored = aw.decode_reply(frame)
    assert type(restored) is aw.AdminStateV2
    assert restored.storage_revision == 2
    assert restored.settings_revision == 2
    assert aw.encode_reply(restored) == frame
    original.pop("settings_revision")
    defaulted = aw.AdminStateV2.model_validate(original, strict=True)
    assert defaulted.settings_revision == 2
    assert aw.encode_reply(defaulted) == frame


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("storage_revision", True),
        ("storage_revision", "3"),
        ("storage_revision", 0),
        ("storage_revision", 4),
        ("settings_revision", True),
        ("settings_revision", "3"),
        ("settings_revision", 1),
        ("settings_revision", 4),
    ],
)
def test_private_revision_metadata_stays_native_and_closed(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        aw.AdminStateV2.model_validate({**historical_reply(), field: value}, strict=True)


@pytest.mark.parametrize("revision", [1, 2, 3])
def test_private_portal_settings_identity_keeps_exact_bytes_for_declared_revisions(
    revision: int,
) -> None:
    original = {
        "generation": 1,
        "sha256": "a" * 64,
        "record_hash": "b" * 64,
        "storage_revision": revision,
    }
    encoded = canonical_bytes(original)
    identity = PortalSettingsIdentity.model_validate_json(encoded, strict=True)
    assert identity.storage_revision == revision
    assert canonical_bytes(identity.model_dump(mode="python")) == encoded


@pytest.mark.parametrize("revision", [True, "3", 0, 4])
def test_private_portal_storage_revision_is_native_and_closed(revision: object) -> None:
    with pytest.raises(ValidationError):
        PortalSettingsIdentity.model_validate_json(
            canonical_bytes(
                {
                    "generation": 1,
                    "sha256": "a" * 64,
                    "record_hash": "b" * 64,
                    "storage_revision": revision,
                }
            ),
            strict=True,
        )
