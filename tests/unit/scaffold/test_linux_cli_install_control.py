"""Pure refusal/grammar tests; native installer qualification remains separate."""

import ast
import hashlib
import io
import os
import zipfile
from copy import deepcopy
from pathlib import Path

import pytest
from scripts import linux_cli_install_control as control
from scripts import linux_gate as gate


def _source() -> dict[str, bytes]:
    root = Path(__file__).resolve().parents[3]
    return {name: (root / name).read_bytes() for name in control.SOURCE_PINS}


def _result() -> tuple[dict[str, object], dict[str, object], dict[str, str]]:
    inputs = {"head": "a" * 40, "source_sha256": "b" * 64, "source_files": 11}
    pins = {
        "linux_gate.py": "c" * 64,
        "linux_si9_root_control.py": "d" * 64,
        "linux_cli_install_control.py": "e" * 64,
    }
    report = {
        "format": "linux-gate.root-control.cli-installed.v1",
        "case": "cli-installed",
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": 7,
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": inputs["head"],
        "source_sha256": inputs["source_sha256"],
        "source_files": 11,
        "payload_files": 5,
        "fixture_sha256": "92d87bb25dab8b9f9ec0ac10893185e33889ed9ac9503f972e06179ac98d0ade",
        "controls": [
            "actual_bin_root_0711_refused_for_install_and_list",
            "actual_provider_directory_0711_refused",
            "actual_intermediate_ancestor_0775_refused_for_install_and_list",
            "actual_intermediate_ancestor_uid1000_refused_for_install_and_list",
            "actual_intermediate_ancestor_symlink_refused_for_install_and_list",
            "actual_intermediate_ancestor_0711_admitted_for_list",
            "actual_bin_root_regular_file_refused_for_install_and_list",
            "actual_provider_regular_file_refused",
            "actual_bin_root_0775_refused",
            "actual_bin_root_symlink_refused_for_install_and_list",
            "actual_bin_root_missing_refused",
            "actual_provider_directory_foreign_owner_refused",
            "actual_provider_directory_symlink_refused",
            "actual_root_install_positive",
            "actual_installed_modes_owners_single_link",
            "actual_tree_sha256_equals_builder_candidate_pin",
            "actual_no_staging_residue",
            "actual_listing_absent_then_installed",
            "actual_rerun_equal_digest_idempotent_same_inodes",
            "actual_changed_target_never_overwritten",
            "actual_foreign_owned_target_never_overwritten",
            "actual_listing_differs_and_refused",
            "actual_concurrent_installer_busy_without_effect",
            "actual_staged_digest_mismatch_cleans_staging",
            "actual_staged_tree_measured_once_before_rename",
            "actual_planted_empty_target_never_replaced",
            "actual_partial_provider_creation_removed_again",
            "actual_unremovable_partial_provider_reported_as_residue",
            "actual_io_failure_removes_own_staging_and_keeps_created_provider",
            "actual_foreign_staging_entry_never_removed_and_reported_as_residue",
            "actual_cancellation_identity_preserved",
            "actual_cancellation_cleanup_debt_visible",
            "actual_postrename_cancellation_keeps_published_tree",
            "actual_unrelated_final_preserved",
            "actual_failed_close_keeps_original_and_retires_all_descriptors",
            "actual_clean_reinstall_after_refusals",
            "actual_intake_intermediate_ancestor_0775_refused",
            "actual_intake_releases_foreign_owner_refused",
            "actual_intake_version_directory_0755_refused",
            "actual_intake_directory_symlink_refused",
            "actual_intake_version_missing_refused",
            "actual_intake_bundle_mode_0644_refused",
            "actual_intake_bundle_second_link_refused",
            "actual_intake_bundle_symlink_refused",
            "actual_intake_bundle_fifo_refused_without_blocking",
            "actual_intake_record_missing_refused",
            "actual_intake_bundle_over_bound_refused",
            "actual_intake_bundle_changed_bytes_refused",
            "actual_intake_record_other_state_refused",
            "actual_intake_bundle_changed_while_read_refused",
            "actual_intake_read_failure_refused",
            "actual_intake_record_over_bound_refused",
            "actual_intake_producer_bytes_installed_and_measured",
            "actual_intake_never_written_by_the_reader",
            "actual_intake_rerun_idempotent",
        ],
        "oracle_wait_status": 0,
        "source_before_after_held": True,
        "cleanup": "COMPLETE",
        "removed_prefix": "/run/brain-cli-install-fixture-1234abcd",
        "created_identity": [9, 10],
        "production_release_accepted": False,
        "tree_pin_published": False,
        "activated": False,
        "executed": False,
        "phase_accepted": False,
    }
    result = {
        "root_control": report,
        "complete": True,
        "machine": "aarch64",
        "root_control_source": pins,
        "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
    }
    return result, inputs, pins


def test_cli_job_has_one_selector_one_leg_and_no_caller_arguments() -> None:
    assert (
        gate.RouterJob("pytest", "B", root_control="cli-installed").step
        == "root-control-cli-installed"
    )
    with pytest.raises(gate.UsageError):
        gate.RouterJob("pytest", "A", root_control="cli-installed")
    with pytest.raises(gate.UsageError):
        gate.RouterJob("pytest", "B", ("tests/unit",), "cli-installed")
    with pytest.raises(gate.UsageError):
        gate.RouterJob("legs", root_control="cli-installed")


def test_original_fixture_and_import_closure_are_full_byte_pins() -> None:
    source = _source()
    control.validate_source(source)
    assert len(control.CONTROLS) == len(set(control.CONTROLS)) == 55
    tree = ast.parse(source[control.FIXTURE].decode("utf-8"))
    assert any(
        isinstance(n, ast.FunctionDef) and n.name == "_native_cli_install_main" for n in tree.body
    )
    for name in control.SOURCE_PINS:
        changed = dict(source)
        changed[name] += b"\n"
        with pytest.raises(RuntimeError, match="CLI_NATIVE_CONTROL_REFUSED"):
            control.validate_source(changed)


def test_missing_or_modified_wheel_refuses_before_import() -> None:
    for name in control.WHEELS:
        with pytest.raises(RuntimeError, match="CLI_NATIVE_CONTROL_REFUSED"):
            control.validate_wheel(name, b"changed")
    with pytest.raises(RuntimeError, match="CLI_NATIVE_CONTROL_REFUSED"):
        control.validate_wheel("pytest-user.whl", b"changed")


def _wheel_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict[str, bytes], bytes]:
    """Declared wheel DATA; source pins and the real ZIP/hash validator still run."""
    name = "pytest-9.1.1-py3-none-any.whl"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as wheel:
        wheel.writestr(
            "pytest-9.1.1.dist-info/WHEEL",
            b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        )
    data = buffer.getvalue()
    monkeypatch.setattr(control, "WHEELS", {name: hashlib.sha256(data).hexdigest()})
    directory = tmp_path / "p7-claude-provider/continuation-20261117/native-control/wheels"
    directory.mkdir(parents=True)
    path = directory / name
    path.write_bytes(data)
    path.chmod(0o644)
    return path, _source(), data


def test_fresh_artifacts_accepts_only_access_time_movement_from_actual_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, source, data = _wheel_cache(tmp_path, monkeypatch)
    info = path.lstat()
    os.utime(path, ns=(1, info.st_mtime_ns))  # Force a real Linux relatime update on the read.
    before = path.lstat()
    assert control.fresh_artifacts(source, tmp_path) == {path.name: data}
    after = path.lstat()
    assert after.st_atime_ns != before.st_atime_ns
    assert (
        after.st_dev,
        after.st_ino,
        after.st_mode,
        after.st_nlink,
        after.st_uid,
        after.st_gid,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ) == (
        before.st_dev,
        before.st_ino,
        before.st_mode,
        before.st_nlink,
        before.st_uid,
        before.st_gid,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    )


@pytest.mark.parametrize("change", ["inode", "mode", "content"])
def test_fresh_artifacts_refuses_actual_file_change_during_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    path, source, _data = _wheel_cache(tmp_path, monkeypatch)
    read_bytes = Path.read_bytes

    def changed_read(current: Path) -> bytes:
        data = read_bytes(current)
        if current == path:
            if change == "inode":
                replacement = path.with_suffix(".replacement")
                replacement.write_bytes(data)
                replacement.chmod(path.lstat().st_mode & 0o777)
                replacement.replace(path)
            elif change == "mode":
                path.chmod(0o600)
            else:
                path.write_bytes(data + b"changed")
        return data

    monkeypatch.setattr(Path, "read_bytes", changed_read)
    with pytest.raises(RuntimeError, match="CLI_NATIVE_CONTROL_REFUSED"):
        control.fresh_artifacts(source, tmp_path)


def test_fresh_artifacts_keeps_actual_wheel_content_hash_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, source, data = _wheel_cache(tmp_path, monkeypatch)
    path.write_bytes(data + b"changed")
    with pytest.raises(RuntimeError, match="CLI_NATIVE_CONTROL_REFUSED"):
        control.fresh_artifacts(source, tmp_path)


def test_strict_result_accepts_exact_native_component_data_only() -> None:
    result, inputs, pins = _result()
    assert control.findings(result, inputs, pins) == []
    # Reports cannot grant product acceptance, omit a control or borrow another machine.
    changed_reports: list[dict[str, object]] = [
        {"activated": True},
        {"executed": 0},
        {"phase_accepted": True},
        {"controls": list(control.CONTROLS[:-1])},
        {"oracle_wait_status": False},
        {"source_before_after_held": 1},
        {"machine": "x86_64"},
        {"root_uid": [1000, 1000, 1000]},
        {"removed_prefix": "/data/bin"},
        {"cleanup": "UNKNOWN"},
        {"unknown": "extra"},
    ]
    for fields in changed_reports:
        changed = deepcopy(result)
        report = changed["root_control"]
        assert isinstance(report, dict)
        report.update(fields)
        assert control.findings(changed, inputs, pins)
    for key, value in (
        ("complete", 1),
        ("root_control_source", {}),
        ("steps", {"snapshot": {"exit": 0}}),
    ):
        changed = deepcopy(result)
        changed[key] = value
        assert control.findings(changed, inputs, pins)


def test_project_imports_do_not_expose_conftest_or_other_project_modules() -> None:
    finder = control._ProjectImports(Path("/unused"))
    for name in ("tests.conftest", "scripts.sync_state", "deploy.router.brain_account_operations"):
        with pytest.raises(ModuleNotFoundError, match="closed native fixture import refused"):
            finder.find_spec(name)


def test_payload_manifest_rejects_ambiguous_or_unbound_data() -> None:
    sources = dict(control.SOURCE_PINS)
    body = {
        "format": control.PAYLOAD_FORMAT,
        "head": "a" * 40,
        "source_archive_sha256": "b" * 64,
        "source_files": sources,
        "source_sha256": hashlib.sha256(control.canonical(sources)).hexdigest(),
        "artifacts": {name: {"sha256": pin, "size": 1} for name, pin in control.WHEELS.items()},
    }
    assert control.payload_document(control.canonical(body)) == body
    extras: tuple[dict[str, object], ...] = (
        {"unknown": True},
        {"source_sha256": "c" * 64},
        {"source_files": {}},
        {"artifacts": {}},
    )
    for extra in extras:
        changed = {**body, **extra}
        with pytest.raises(RuntimeError, match="CLI_NATIVE_CONTROL_REFUSED"):
            control.payload_document(control.canonical(changed))
    duplicated = control.canonical(body).replace(b'"format":', b'"format":"duplicate","format":', 1)
    with pytest.raises(RuntimeError, match="CLI_NATIVE_CONTROL_REFUSED"):
        control.payload_document(duplicated)


def test_closed_contract_constants_are_literal_pinned() -> None:
    assert control.CASE == "cli-installed"
    assert control.FORMAT == "linux-gate.root-control.cli-installed.v1"
    assert control.PAYLOAD_FORMAT == "linux-gate.cli-installed-payload.v1"
    assert control.FIXTURE == "tests/unit/deploy/test_brain_cli_install.py"
    assert control.SOURCE_PINS == {
        "tests/unit/deploy/test_brain_cli_install.py": (
            "92d87bb25dab8b9f9ec0ac10893185e33889ed9ac9503f972e06179ac98d0ade"
        ),
        "deploy/router/brain_cli_install.py": (
            "54b9cc696d01f53487be59bedb65e79aee30adc9bd79c22b6e185ac28e2e5326"
        ),
        "deploy/router/brain_root_policy.py": (
            "d767df33e093fedd70660a5eacad77f2ef79f5e374dfa4beebb5dc2c2362087c"
        ),
        "deploy/router/brain_spawn_helper.py": (
            "dcd65b336a05a743b04a49bf26120e6c4677eaf475b716b66a711d7d7dec50e1"
        ),
        "deploy/router/trader_release.py": (
            "afb5555b2070dcd58c91a1072931a44142350df3453719068aa0afe5155b37bd"
        ),
        "deploy/router/brain_account_homes.py": (
            "1764b7a80251c7f4c377bcf7128c2201ee29dfbf349fc2fe5c4cd714a9aac9e8"
        ),
        "deploy/router/release_manifest.py": (
            "6cda1dd2ead52f852dfda20119e8307bddb205f0b1cdda5cb6bfc227be4d10bb"
        ),
        "scripts/deploy/build_claude_bundle.py": (
            "bc758690a3ecc75e810e8436bd288501e59a83c6d6b0ec2ebd7d86a269d318ef"
        ),
        "scripts/deploy/verify_claude_bundle.py": (
            "7df1eac3f6ffe53c398053ec51b0b9a34b5bc867dbaef2b442d4edb8a41a5a1a"
        ),
        "scripts/__init__.py": ("b708347552eaa646de67072dc9a3eaf1a09eb0e7c0126f6df12729bc02fcca67"),
        "scripts/deploy/__init__.py": (
            "892eddaa42539ae499ab91404b3048b823b2a1a1262fbd6ea768072b1c51ad85"
        ),
    }
    assert control.WHEELS == {
        "pytest-9.1.1-py3-none-any.whl": (
            "37a86b45efb9a47a61a36449063e8e18d0cab3161329fc099eb21783169c4f0c"
        ),
        "iniconfig-2.3.0-py3-none-any.whl": (
            "f631c04d2c48c52b84d0d0549c99ff3859c98df65b3101406327ecc7d53fbf12"
        ),
        "packaging-26.3-py3-none-any.whl": (
            "d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c"
        ),
        "pluggy-1.6.0-py3-none-any.whl": (
            "e920276dd6813095e9377c0bc5566d94c932c33b27a3e3945d8389c374dd4746"
        ),
        "pygments-2.21.0-py3-none-any.whl": (
            "2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9"
        ),
    }
    assert control.CONTROLS == (
        "actual_bin_root_0711_refused_for_install_and_list",
        "actual_provider_directory_0711_refused",
        "actual_intermediate_ancestor_0775_refused_for_install_and_list",
        "actual_intermediate_ancestor_uid1000_refused_for_install_and_list",
        "actual_intermediate_ancestor_symlink_refused_for_install_and_list",
        "actual_intermediate_ancestor_0711_admitted_for_list",
        "actual_bin_root_regular_file_refused_for_install_and_list",
        "actual_provider_regular_file_refused",
        "actual_bin_root_0775_refused",
        "actual_bin_root_symlink_refused_for_install_and_list",
        "actual_bin_root_missing_refused",
        "actual_provider_directory_foreign_owner_refused",
        "actual_provider_directory_symlink_refused",
        "actual_root_install_positive",
        "actual_installed_modes_owners_single_link",
        "actual_tree_sha256_equals_builder_candidate_pin",
        "actual_no_staging_residue",
        "actual_listing_absent_then_installed",
        "actual_rerun_equal_digest_idempotent_same_inodes",
        "actual_changed_target_never_overwritten",
        "actual_foreign_owned_target_never_overwritten",
        "actual_listing_differs_and_refused",
        "actual_concurrent_installer_busy_without_effect",
        "actual_staged_digest_mismatch_cleans_staging",
        "actual_staged_tree_measured_once_before_rename",
        "actual_planted_empty_target_never_replaced",
        "actual_partial_provider_creation_removed_again",
        "actual_unremovable_partial_provider_reported_as_residue",
        "actual_io_failure_removes_own_staging_and_keeps_created_provider",
        "actual_foreign_staging_entry_never_removed_and_reported_as_residue",
        "actual_cancellation_identity_preserved",
        "actual_cancellation_cleanup_debt_visible",
        "actual_postrename_cancellation_keeps_published_tree",
        "actual_unrelated_final_preserved",
        "actual_failed_close_keeps_original_and_retires_all_descriptors",
        "actual_clean_reinstall_after_refusals",
        "actual_intake_intermediate_ancestor_0775_refused",
        "actual_intake_releases_foreign_owner_refused",
        "actual_intake_version_directory_0755_refused",
        "actual_intake_directory_symlink_refused",
        "actual_intake_version_missing_refused",
        "actual_intake_bundle_mode_0644_refused",
        "actual_intake_bundle_second_link_refused",
        "actual_intake_bundle_symlink_refused",
        "actual_intake_bundle_fifo_refused_without_blocking",
        "actual_intake_record_missing_refused",
        "actual_intake_bundle_over_bound_refused",
        "actual_intake_bundle_changed_bytes_refused",
        "actual_intake_record_other_state_refused",
        "actual_intake_bundle_changed_while_read_refused",
        "actual_intake_read_failure_refused",
        "actual_intake_record_over_bound_refused",
        "actual_intake_producer_bytes_installed_and_measured",
        "actual_intake_never_written_by_the_reader",
        "actual_intake_rerun_idempotent",
    )
