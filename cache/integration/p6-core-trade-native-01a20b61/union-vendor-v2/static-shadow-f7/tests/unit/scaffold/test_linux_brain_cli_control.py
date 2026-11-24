"""Pure preparation contracts, never native Root or production approval evidence."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from scripts import linux_si9_root_control as control

if TYPE_CHECKING:
    from collections.abc import Mapping

ROOT = Path(__file__).resolve().parents[3]


def test_fixture_approval_replaces_only_the_original_data_value() -> None:
    original = (ROOT / "deploy/router/brain_cli_install.py").read_bytes()
    report = {
        "tar_bytes": 2048,
        "tar_sha256": "a" * 64,
        "candidate_installed_tree_sha256": "b" * 64,
    }
    derived = control._brain_cli_installer_data(original, report, "c" * 64)
    before, after = ast.parse(original), ast.parse(derived)
    changed = []
    assert len(before.body) == len(after.body)
    for old, new in zip(before.body, after.body, strict=True):
        if ast.dump(old, include_attributes=False) != ast.dump(new, include_attributes=False):
            assert isinstance(old, ast.AnnAssign)
            assert isinstance(new, ast.AnnAssign)
            assert isinstance(old.target, ast.Name)
            assert old.target.id == "_APPROVED"
            assert ast.dump(old.target) == ast.dump(new.target)
            assert ast.dump(old.annotation) == ast.dump(new.annotation)
            changed.append(new.value)
    assert len(changed) == 1
    assert isinstance(changed[0], ast.Call)
    table = changed[0].args[0]
    assert isinstance(table, ast.Dict)
    assert len(table.keys) == 1
    key = table.keys[0]
    assert key is not None
    assert ast.literal_eval(key) == ("claude_cli", "2.1.292")
    row = table.values[0]
    assert isinstance(row, ast.Call)
    fields = {item.arg: ast.literal_eval(item.value) for item in row.keywords}
    assert fields == {
        "artifact_member": "artifact/claude_linux_arm64",
        "binary_name": "claude",
        "artifact_bytes": 128,
        "artifact_sha256": "c" * 64,
        "tar_bytes": 2048,
        "tar_sha256": "a" * 64,
        "installed_tree_sha256": "b" * 64,
    }


@pytest.mark.parametrize(
    "original", [b"other = 1\n", b"_APPROVED: object = {}\n_APPROVED: object = {}\n"]
)
def test_fixture_preparation_refuses_missing_or_ambiguous_approval_data(original: bytes) -> None:
    # Mutant: derive from the first matching row; a second authority-bearing row survives.
    with pytest.raises(control.ControlError):
        control._brain_cli_installer_data(original, {}, "c" * 64)


def test_fixture_uses_actual_image_modes_including_the_executable_accounts_helper() -> None:
    dockerfile = (ROOT / "deploy/router/Dockerfile").read_text(encoding="utf-8")
    assert "COPY --chown=0:0 --chmod=0555 brain_account_homes.py brain_clock_probe.py" in dockerfile
    assert (
        "COPY --chmod=0644 brain_spawn_helper.py brain_root_policy.py brain_release.py"
        in dockerfile
    )
    assert control.BRAIN_CLI_LIBRARY_MODES == {
        "supervisor.py": 0o644,
        "supervisor_image.py": 0o644,
        "trader_release.py": 0o644,
        "release_manifest.py": 0o644,
        "brain_cli_install.py": 0o644,
        "brain_root_policy.py": 0o644,
        "brain_spawn_helper.py": 0o644,
        "brain_account_homes.py": 0o555,
    }


def test_native_brain_case_has_a_real_root_caps_and_foreign_prefix_declaration() -> None:
    assert dict(control.ROLE_PRECONDITIONS["brain-cli-installed"]) == {
        "caps_drop": ("PRESENT",),
        "caps_required": ("PRESENT",),
        "container": ("TRADER_TEST",),
        "credentials": ("ROOT",),
        "prefix_parents": ("ROOT_SAFE",),
        "prefixes": ("ABSENT",),
    }
    assert "release-native-observe-hold" not in control.ROLE_PRECONDITIONS


@pytest.mark.parametrize("case", ["other", "brain-cli-installed-extra", ""])
def test_release_recipe_parent_refuses_a_nonclosed_case_before_decoding(case: str) -> None:
    with pytest.raises(control.ControlError):
        control._release_payload(b"{}", case=case)


def test_optional_resource_failure_is_metadata_and_never_admission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable(_path: Path, **_options: object) -> str:
        raise OSError("synthetic missing public metadata")

    monkeypatch.setattr(Path, "read_text", unavailable)
    result: Mapping[str, Any] = control._brain_cli_resources(None)
    assert result == {
        "utc_before": None,
        "utc_after": None,
        "loadavg": None,
        "mem_available_kib": None,
        "error_kind": "OSError",
    }
    assert json.loads(json.dumps(result)) == result
