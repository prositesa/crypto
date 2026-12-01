"""Closed policy metadata only; no execution row or observed installation is created."""

import json
from dataclasses import replace

import pytest

from trader_safebox.attestd import spawn_profile as profiles


def _profile(provider: str, version: str) -> profiles.LaunchProfile:
    uid = 1106 if provider == "kimi_cli" else 1105
    return profiles.LaunchProfile(
        provider,
        uid + 30,
        uid,
        f"/data/bin/{provider}/{version}/bin/fixture",
        version,
        ("-p", "{prompt}"),
        (("HOME", "{home}"),),
        "ARGV",
        "PROMPT",
        ".*",
    )


@pytest.mark.parametrize(
    ("tag", "provider", "version"),
    [("kimi.pre-call.v1", "kimi_cli", "2.1.1"), ("copilot.pre-call.v1", "copilot_cli", "1.0.95")],
)
def test_closed_readonly_policy_binds_its_provider_and_version(
    tag: str, provider: str, version: str
) -> None:
    row = profiles._settings({"policy": tag})
    assert isinstance(row, profiles.ReadonlySettingsPolicy)
    admitted = replace(_profile(provider, version), settings=row)
    assert admitted.settings == row
    with pytest.raises(profiles.ProfileHeldError):
        admitted.require_ready()  # the tag supplies neither tree nor timeout
    with pytest.raises(profiles.ProfileError):
        replace(_profile(provider, "foreign"), settings=row)
    other = "copilot_cli" if provider == "kimi_cli" else "kimi_cli"
    with pytest.raises(profiles.ProfileError):
        replace(_profile(other, version), settings=row)


@pytest.mark.parametrize(
    "value",
    [
        {"policy": "unknown"},
        {"policy": "kimi.pre-call.v1", "path": "/foreign"},
        {"policy": "copilot.pre-call.v1", "overrides": {"autoUpdate": False}},
        {"policy": "kimi.pre-call.v1", "approved": True},
    ],
)
def test_policy_tag_never_accepts_paths_overrides_or_claims(value: object) -> None:
    with pytest.raises(profiles.ProfileError):
        profiles._settings(value)


def test_legacy_agy_settings_wire_and_constructor_stay_unchanged() -> None:
    value = {
        "path": ".gemini/antigravity-cli/settings.json",
        "overrides": {
            "enableTelemetry": False,
            "toolPermission": "strict",
            "useG1Credits": False,
        },
    }
    before = json.dumps(value, sort_keys=True, separators=(",", ":"))
    row = profiles._settings(value)
    assert row == profiles.SettingsRow(
        ".gemini/antigravity-cli/settings.json",
        (
            ("enableTelemetry", False),
            ("toolPermission", "strict"),
            ("useG1Credits", False),
        ),
    )
    assert json.dumps(value, sort_keys=True, separators=(",", ":")) == before
    with pytest.raises(profiles.ProfileError):
        replace(_profile("kimi_cli", "2.1.1"), settings=row)
