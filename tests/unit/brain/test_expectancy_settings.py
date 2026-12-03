"""Actual HUMAN threshold storage/read contract; no expectancy or PAPER grant."""

import json
import tomllib
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.conftest import PROJECT_ROOT
from tests.unit.brain.test_admin import owners, request, rows, status
from tests.unit.config.support import GOVERNOR, row, valid_bootstrap
from trader.config import ConfigError, build_settings, default_registry
from trader.config.brain_keys import AI_EV_MIN_R
from trader.config.vocab import AiReach, KeyClass
from trader.sys.service import brain_admin as admin
from trader_domain import brain_adminwire as aw
from trader_domain.brain_records import AdminVerb, BrainAdminRecord
from trader_domain.canonical_json import canonical_bytes, canonical_sha256


@pytest.mark.parametrize("literal", ['"0"', '"0.10"', '"1"'])
def test_net_ev_threshold_is_bounded_decimal_human_policy_only(literal: str) -> None:
    registry = default_registry()
    key = registry.resolve("ai.ev_min_r")
    rule = registry.rule_for(key.name)
    assert key.cls is KeyClass.H
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    assert registry.parse_value(key, literal) == Decimal(json.loads(literal))
    assert build_settings(valid_bootstrap()).get(AI_EV_MIN_R) == Decimal("0.10")
    exported = tomllib.loads(
        (PROJECT_ROOT / "config/settings/defaults.export.toml").read_text(encoding="utf-8")
    )
    assert exported["config"]["ai.ev_min_r"] == "0.10"
    with pytest.raises(ConfigError):
        build_settings(valid_bootstrap(), (row(key, literal, actor=GOVERNOR),))


@pytest.mark.parametrize("minimum", ["0", "0.10", "0.25", "1"])
def test_human_threshold_write_reopens_and_reads_current_original_owner(
    tmp_path: Path, minimum: str
) -> None:
    with owners(tmp_path) as (base, _clock, journal, runtime, files, controller):
        applied = controller.handle(
            request(files, changes=(aw.SettingChangeV2(key="ai.ev_min_r", value=minimum),))
        )
        assert type(applied) is aw.AdminStateV2
        assert applied.state == "APPLIED"
        assert applied.storage_revision == applied.settings_revision == 3
        assert files.minimum_net_expectancy_r() == Decimal(minimum)
        assert files.current_paper_origin() is None
        (original,) = rows(journal)
        assert original.actor == "HUMAN"
        assert original.verb is AdminVerb.CYCLE_SET
        body = (tmp_path / "settings.json").read_bytes()
        prefix = tuple(entry.line() for entry in journal.replay())
        files.close()
        restored = admin.SettingsFile(tmp_path, journal, base)
        try:
            assert restored.minimum_net_expectancy_r() == Decimal(minimum)
            assert (tmp_path / "settings.json").read_bytes() == body
            assert tuple(entry.line() for entry in journal.replay()) == prefix
            current = admin.BrainAdmin(base, runtime, restored)
            changed = current.handle(
                request(restored, changes=(aw.SettingChangeV2(key="ai.ev_min_r", value="0.5"),))
            )
            assert type(changed) is aw.AdminStateV2
            assert restored.minimum_net_expectancy_r() == Decimal("0.5")
        finally:
            restored.close()


def test_default_threshold_read_does_not_publish_or_change_original_settings(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (base, _clock, journal, _runtime, files, controller):
        before = status(controller)
        digest = files.current_digest
        assert files.minimum_net_expectancy_r() == Decimal("0.10")
        assert files.current_digest == digest
        assert status(controller) == before
        assert not (tmp_path / "settings.json").exists()
        assert not journal.replay()
        applied = controller.handle(request(files))
        assert type(applied) is aw.AdminStateV2
        assert "ai.ev_min_r" not in {value.key for value in applied.values}
        body = (tmp_path / "settings.json").read_bytes()
        prefix = tuple(entry.line() for entry in journal.replay())
        files.close()
        restored = admin.SettingsFile(tmp_path, journal, base)
        try:
            assert restored.minimum_net_expectancy_r() == Decimal("0.10")
            assert restored.current_digest == applied.settings_sha256
            assert (tmp_path / "settings.json").read_bytes() == body
            assert tuple(entry.line() for entry in journal.replay()) == prefix
        finally:
            restored.close()


def test_threshold_read_requires_current_settings_owner(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, _clock, _journal, _runtime, files, _controller):
        assert files.minimum_net_expectancy_r() == Decimal("0.10")
        files.close()
        with pytest.raises(admin.SettingsRefusedError):
            files.minimum_net_expectancy_r()


@pytest.mark.parametrize("supplied", ["-0.001", "1.001", "NaN", "Infinity", "1e-1", True, 1])
def test_invalid_human_threshold_does_not_append_or_materialize(
    tmp_path: Path, supplied: aw.SettingValueV2
) -> None:
    with owners(tmp_path) as (_base, _clock, journal, _runtime, files, controller):
        before = status(controller)
        result = controller.handle(
            request(files, changes=(aw.SettingChangeV2(key="ai.ev_min_r", value=supplied),))
        )
        assert type(result) is aw.AdminRefusedV2
        assert result.code == "SETTINGS_REFUSED"
        assert status(controller) == before
        assert not journal.replay()
        assert not (tmp_path / "settings.json").exists()


@pytest.mark.parametrize("supplied", [Decimal("0.1"), 0.1])
def test_threshold_wire_refuses_native_decimal_and_float(supplied: object) -> None:
    with pytest.raises(ValidationError):
        aw.SettingChangeV2.model_validate({"key": "ai.ev_min_r", "value": supplied}, strict=True)


@pytest.mark.parametrize("revision", [1, 2])
def test_original_settings_bytes_keep_legacy_scope_and_unset_threshold(
    tmp_path: Path, revision: int
) -> None:
    with owners(tmp_path) as (base, clock, journal, _runtime, files, _controller):
        assert "ai.ev_min_r" not in admin._scope(revision)
        with pytest.raises(admin.SettingsRefusedError):
            admin._overrides(
                (aw.SettingChangeV2(key="ai.ev_min_r", value="0.3"),),
                registry=default_registry(),
                revision=revision,
            )
        original_base = admin._effective(base, (), registry=default_registry(), revision=revision)
        after = {**original_base, "ai.early.cadence_s": 1200}
        published = journal.append(
            BrainAdminRecord(
                at_utc_ns=clock.now_utc_ns(),
                verb=AdminVerb.CYCLE_SET,
                actor="HUMAN",
                device_id="original-settings-device",
                provider_id=None,
                account_id=None,
                before_sha256=canonical_sha256(original_base),
                after_sha256=canonical_sha256(after),
                terms_status=None,
                switch_reason=None,
                code_chars=None,
            )
        )
        document: dict[str, object] = {
            "v": revision,
            "generation": 1,
            "record_hash": published.record_hash,
            "base_sha256": canonical_sha256(original_base),
            "values": ({"key": "ai.early.cadence_s", "value": 1200},),
        }
        if revision == 2:
            document["journal_base_revision"] = 2
        payload = canonical_bytes(document)
        files.close()
        path = tmp_path / "settings.json"
        path.write_bytes(payload)
        path.chmod(0o600)
        prefix = tuple(entry.line() for entry in journal.replay())
        restored = admin.SettingsFile(tmp_path, journal, base)
        try:
            assert restored.storage_revision == revision
            assert restored.minimum_net_expectancy_r() == Decimal("0.10")
            assert restored.digest == canonical_sha256(after)
            assert path.read_bytes() == payload
            assert tuple(entry.line() for entry in journal.replay()) == prefix
        finally:
            restored.close()


def test_threshold_reader_uses_actual_core_value_and_current_human_override(tmp_path: Path) -> None:
    base = build_settings(valid_bootstrap(), (row(AI_EV_MIN_R, '"0.35"'),))
    with owners(tmp_path, base) as (_base, _clock, _journal, _runtime, files, controller):
        assert files.minimum_net_expectancy_r() == Decimal("0.35")
        applied = controller.handle(
            request(files, changes=(aw.SettingChangeV2(key="ai.ev_min_r", value="0.45"),))
        )
        assert type(applied) is aw.AdminStateV2
        assert applied.state == "APPLIED"
        assert files.minimum_net_expectancy_r() == Decimal("0.45")
        assert base.get(AI_EV_MIN_R) == Decimal("0.35")
