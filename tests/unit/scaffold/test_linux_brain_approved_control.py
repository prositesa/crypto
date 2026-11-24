"""Approved input/preparation contracts; never a Root/native installation assertion."""

from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path

import pytest
from scripts import linux_si9_root_control as control

ROOT = Path(__file__).resolve().parents[3]


def test_vendor_constants_match_the_original_production_approval_without_a_replacement() -> None:
    tree = ast.parse((ROOT / "deploy/router/brain_cli_install.py").read_bytes())
    table = next(
        node.value
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "_APPROVED"
    )
    assert isinstance(table, ast.Call)
    mapping = table.args[0]
    assert isinstance(mapping, ast.Dict)
    assert len(mapping.values) == 1
    key = mapping.keys[0]
    assert key is not None
    assert ast.literal_eval(key) == ("claude_cli", "2.1.292")
    row = mapping.values[0]
    assert isinstance(row, ast.Call)
    values = {keyword.arg: ast.literal_eval(keyword.value) for keyword in row.keywords}
    assert values == {
        "artifact_member": "artifact/claude_linux_arm64",
        "binary_name": "claude",
        "artifact_bytes": control.BRAIN_APPROVED_ARTIFACT_BYTES,
        "artifact_sha256": control.BRAIN_APPROVED_ARTIFACT_SHA256,
        "tar_bytes": control.BRAIN_APPROVED_TAR_BYTES,
        "tar_sha256": control.BRAIN_APPROVED_TAR_SHA256,
        "installed_tree_sha256": control.BRAIN_APPROVED_TREE_SHA256,
    }


def test_context_copies_original_approval_bytes_and_real_modes_without_an_artifact_fixture() -> (
    None
):
    source = {
        "deploy/router/" + name: (ROOT / "deploy/router" / name).read_bytes()
        for name in control.BRAIN_CLI_LIBRARY_MODES
    }
    source["deps/locks/safebox.lock"] = (ROOT / "deps/locks/safebox.lock").read_bytes()
    files = control._brain_cli_approved_context(source, "a" * 40)
    assert files["brain_cli_install.py"] == source["deploy/router/brain_cli_install.py"]
    assert set(files) == {*control.BRAIN_CLI_LIBRARY_MODES, "context-manifest.json"}
    document = json.loads(files["context-manifest.json"])
    assert document["source"] == {"head": "a" * 40, "files": len(control.BRAIN_CLI_LIBRARY_MODES)}
    for name in control.BRAIN_CLI_LIBRARY_MODES:
        assert files[name] == source["deploy/router/" + name]
        assert document["files"][name] == {
            "sha256": hashlib.sha256(files[name]).hexdigest(),
            "size": len(files[name]),
        }
    assert control.BRAIN_CLI_LIBRARY_MODES["brain_account_homes.py"] == 0o555


def payload(case: str) -> dict[str, object]:
    pins = {"scripts/linux_gate.py": "f" * 64}
    source = json.dumps(pins, sort_keys=True, separators=(",", ":")).encode("ascii")
    return {
        "format": "linux-gate.release-native-payload.v1",
        "case": case,
        "head": "a" * 40,
        "source_archive_sha256": "b" * 64,
        "source_files": pins,
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "artifacts": {
            "release-inputs.json": {"sha256": "c" * 64, "size": 128},
            control.BRAIN_APPROVED_BUNDLE_NAME: {
                "sha256": control.BRAIN_APPROVED_BUNDLE_SHA256,
                "size": control.BRAIN_APPROVED_BUNDLE_BYTES,
            },
        },
    }


def test_large_bundle_payload_is_exact_metadata_for_only_the_approved_closed_case() -> None:
    expected = payload(control.BRAIN_APPROVED_CASE)
    raw = json.dumps(expected, sort_keys=True, separators=(",", ":")).encode("ascii")
    assert control._release_payload(raw, case=control.BRAIN_APPROVED_CASE) == expected
    # No110MB allocation or synthetic approval: these are only the courier's closed metadata.
    for other in (control.BRAIN_CLI_CASE, control.RELEASE_CASE):
        changed = {**expected, "case": other}
        raw = json.dumps(changed, sort_keys=True, separators=(",", ":")).encode("ascii")
        with pytest.raises(control.ControlError):
            control._release_payload(raw, case=other)


@pytest.mark.parametrize("fault", ["name", "size", "hash", "extra"])
def test_approved_payload_refuses_every_unpinned_large_file_variant(fault: str) -> None:
    expected = payload(control.BRAIN_APPROVED_CASE)
    artifacts = expected["artifacts"]
    assert isinstance(artifacts, dict)
    row = artifacts[control.BRAIN_APPROVED_BUNDLE_NAME]
    if fault == "name":
        artifacts["other.tar.gz"] = artifacts.pop(control.BRAIN_APPROVED_BUNDLE_NAME)
    elif fault == "size":
        row["size"] -= 1
    elif fault == "hash":
        row["sha256"] = "0" * 64
    else:
        artifacts["extra.tar.gz"] = dict(row)
    raw = json.dumps(expected, sort_keys=True, separators=(",", ":")).encode("ascii")
    with pytest.raises(control.ControlError):
        control._release_payload(raw, case=control.BRAIN_APPROVED_CASE)


@pytest.mark.parametrize(
    ("prefix", "purpose", "relative", "size", "digest"),
    [
        (
            "releases",
            "releases",
            "cli-intake/claude_cli/2.1.292/bundle.tar.gz",
            control.BRAIN_APPROVED_BUNDLE_BYTES,
            control.BRAIN_APPROVED_BUNDLE_SHA256,
        ),
        (
            "bin",
            "other",
            "claude_cli/2.1.292/bin/claude",
            control.BRAIN_APPROVED_ARTIFACT_BYTES,
            control.BRAIN_APPROVED_ARTIFACT_SHA256,
        ),
    ],
)
def test_only_new_case_pinned_intake_and_elf_leave_the_default_32mib_census_bound(
    tmp_path: Path,
    prefix: str,
    purpose: str,
    relative: str,
    size: int,
    digest: str,
) -> None:
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    original = control._ReleasePrefix(fd, prefix, purpose)
    approved = control._ReleasePrefix(fd, prefix, purpose, approved_vendor=True)
    try:
        assert original.file_limit(relative) == control.ROLE_ARTIFACT_LIMIT
        with pytest.raises(control.ControlError):
            original.check_size(relative, size)
        assert approved.artifacts == {relative: (size, digest)}
        approved.check_size(relative, size)
        assert approved.file_limit("unlisted") == control.ROLE_ARTIFACT_LIMIT
        with pytest.raises(control.ControlError):
            approved.check_size("unlisted", size)
    finally:
        try:
            original.close()
        finally:
            try:
                approved.close()
            finally:
                os.close(fd)
