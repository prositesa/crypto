# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""Synthetic wheel-format DATA and local files; no package approval/build/install.

Only the in-process test fixture substitutes the approved lock digest. The real
isolated CLI has no override and must reject this synthetic lock and wheelhouse.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import release_manifest as rm
from deploy.router.seccomp_profiles import NativeProfiles
from scripts.deploy import build_image_context as build
from scripts.deploy.build_sbox_bootstrap import WHEEL_NAME, release_distribution
from tests.conftest import PROJECT_ROOT
from tests.unit.deploy.test_bundle import wheel

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

HEAD = "a" * 40
TARGET = rm.Target("cp314", "manylinux_2_41_aarch64")
WHEEL_NAMES = (
    "cffi-2.1.1-cp314-cp314-manylinux_2_17_aarch64.whl",
    "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl",
    "pycparser-3.0-py3-none-any.whl",
    "websockets-17.2-cp314-cp314-manylinux_2_28_aarch64.whl",
)
REFUSALS = (build.ContextError, rm.BundleError)
# Serialization/materialization DATA only; these bytes are not a kernel filter witness.
NATIVE_PROFILES = NativeProfiles(
    "aarch64",
    (),
    (),
    tuple(
        (f"{profile}-aarch64.bpf", b"synthetic public profile DATA\n") for profile in ("svc", "ai")
    ),
)


@dataclass(frozen=True)
class SyntheticData:
    source: dict[str, bytes]
    wheels: dict[str, bytes]


@dataclass(frozen=True)
class FrozenPaths:
    source: Path
    inventory: Path
    wheelhouse: Path

    def produce(self, destination: Path) -> Path:
        return build.build_context(
            self.source,
            self.inventory,
            self.wheelhouse,
            destination,
            TARGET,
            native_profiles=NATIVE_PROFILES,
        )


def synthetic_lock(wheels: Mapping[str, bytes]) -> bytes:
    lines = ["--only-binary=:all:", "--require-hashes"]
    for name, content in sorted(wheels.items()):
        distribution, version = name.split("-")[:2]
        lines.extend(
            (distribution + "==" + version + " \\", "    --hash=sha256:" + rm.digest(content))
        )
    return ("\n".join(lines) + "\n").encode("ascii")


def bootstrap_manifest(source: Mapping[str, bytes]) -> bytes:
    """Synthetic manifest DATA, including its lock rows; never update real source."""
    lines = ["format = 1"]
    names = {
        name
        for name in source
        if name.startswith("src/trader_safebox/")
        and name != "src/trader_safebox/data/MANIFEST.toml"
    } | {build.SAFEBOX_LOCK}
    for name in sorted(names):
        lines.extend(
            (
                "",
                "[[file]]",
                "path = " + json.dumps(name),
                'kind = "FILE"',
                "sha256 = " + json.dumps(rm.digest(source[name])),
            )
        )
    for row in rm.parse_lock(source[build.SAFEBOX_LOCK]):
        lines.extend(
            (
                "",
                "[[lock]]",
                "name = " + json.dumps(row.name),
                "version = " + json.dumps(row.version),
                "sha256 = " + json.dumps(sorted(row.hashes)),
            )
        )
    return ("\n".join(lines) + "\n").encode("ascii")


@pytest.fixture
def synthetic(monkeypatch: pytest.MonkeyPatch) -> SyntheticData:
    wheels = {
        name: wheel(name, payload={"synthetic.data": b"not an approved package\n"})
        for name in WHEEL_NAMES
    }
    lock = synthetic_lock(wheels)
    source = {
        "deploy/router/" + name: ("synthetic " + name + "\n").encode("ascii")
        for name in build.ROUTER_FILES
    }
    source["deploy/router/Dockerfile"] = b'LABEL org.opencontainers.image.version="0.2.1"\n'
    source["scripts/deploy/build_sbox_bootstrap.py"] = b"# synthetic builder DATA\n"
    source.update(
        {
            "src/trader_safebox/" + name: b"# synthetic package DATA\n"
            for name in ("__init__.py", "bootstrap.py", "sbx.py", "data/MANIFEST.toml")
        }
    )
    source[build.SAFEBOX_LOCK] = lock
    source["src/trader_safebox/attestd/data/deciders.toml"] = b"# synthetic table DATA\n"
    source["src/trader_safebox/data/MANIFEST.toml"] = bootstrap_manifest(source)
    for path in build.CORE_TABLES.values():
        source[path] = (PROJECT_ROOT / path).read_bytes()
    source["docs/synthetic-tracked-file.md"] = b"tracked DATA, excluded from context\n"
    monkeypatch.setattr(build, "SAFEBOX_LOCK_SHA256", rm.digest(lock))
    return SyntheticData(source, wheels)


def materialize(tmp_path: Path, synthetic: SyntheticData) -> FrozenPaths:
    source, wheelhouse = tmp_path / "frozen", tmp_path / "wheels"
    source.mkdir()
    wheelhouse.mkdir()
    for name, content in synthetic.source.items():
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    for name, content in synthetic.wheels.items():
        (wheelhouse / name).write_bytes(content)
    inventory = tmp_path / "inventory.json"
    inventory.write_bytes(
        json.dumps(
            {
                "head": HEAD,
                "files": {name: rm.digest(data) for name, data in synthetic.source.items()},
            },
            sort_keys=True,
        ).encode("ascii")
    )
    return FrozenPaths(source, inventory, wheelhouse)


def file_bytes(directory: Path) -> dict[str, bytes]:
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }


def test_pure_context_has_only_reviewed_router_and_exact_locked_arm_wheels(
    synthetic: SyntheticData,
) -> None:
    output = build.context_files(
        synthetic.source,
        synthetic.wheels,
        TARGET,
        source_head=HEAD,
        native_profiles=NATIVE_PROFILES,
    )
    expected = (
        set(build.ROUTER_FILES)
        | {
            build.MANIFEST,
            "safe-box-wheels/safebox.lock",
            "sbox-bootstrap/" + WHEEL_NAME,
            "sbox-bootstrap/source.json",
            "sbox-bootstrap/release.tar",
            "sbox-bootstrap/MANIFEST.toml",
            "sbox-bootstrap/release.json",
            build.CORE_SUBSETS,
        }
        | {"safe-box-wheels/" + name for name in WHEEL_NAMES}
        | {"seccomp/" + name for name in build.NATIVE_PROFILE_FILES}
    )
    assert set(output) == expected
    for name in build.ROUTER_FILES:
        assert output[name] == synthetic.source["deploy/router/" + name]
    assert output["safe-box-wheels/safebox.lock"] == synthetic.source[build.SAFEBOX_LOCK]
    document = json.loads(output[build.MANIFEST])
    assert document["format"] == "trader.image-context.v1"
    assert document["target"] == {"python": "cp314", "platform": "manylinux_2_41_aarch64"}
    assert document["source"]["head"] == HEAD
    assert document["source"]["files"] == len(synthetic.source)
    pins = {name: rm.digest(data) for name, data in synthetic.source.items()}
    pinned = (json.dumps(pins, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    assert document["source"]["inventory_sha256"] == rm.digest(pinned)
    assert document["lock_sha256"] == rm.digest(synthetic.source[build.SAFEBOX_LOCK])
    assert document["files"] == {
        name: {"sha256": rm.digest(data), "size": len(data)}
        for name, data in output.items()
        if name != build.MANIFEST
    }
    assert not any(
        part in {".git", ".cache", "docs", "home", "keys", "transcripts"}
        for name in output
        for part in name.split("/")
    )


def test_account_modules_enter_closed_context_with_original_pins_and_wheels(
    synthetic: SyntheticData,
) -> None:
    pins = {
        "brain_account_homes.py": (
            "1764b7a80251c7f4c377bcf7128c2201ee29dfbf349fc2fe5c4cd714a9aac9e8"
        ),
        "brain_account_operations.py": (
            "fa50336be2ffec5de45458143d67af06946b4c3033f6bb9544eef315b3045459"
        ),
        "brain_clock_probe.py": "591f89c453aaae165759a8f8b759b02efd4d6304f7db64e1a61c22ed996787b1",
    }
    source = dict(synthetic.source)
    for name, expected in pins.items():
        data = (PROJECT_ROOT / "deploy/router" / name).read_bytes()
        assert rm.digest(data) == expected
        source["deploy/router/" + name] = data
    output = build.context_files(
        source, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
    )
    router = {
        ".dockerignore",
        "Dockerfile",
        "bootstrap.example.toml",
        "brain_account_homes.py",
        "brain_account_operations.py",
        "brain_cli_install.py",
        "brain_clock_probe.py",
        "brain_release.py",
        "brain_root_policy.py",
        "brain_runtime_policy.py",
        "brain_spawn_helper.py",
        "brain_startup.py",
        "brain_startup_coordinator.py",
        "entrypoint.sh",
        "health.sh",
        "portal_tls.py",
        "profile.sh",
        "release_manifest.py",
        "safebox_state.py",
        "safebox_tls.py",
        "safebox_web.py",
        "sbox_release.py",
        "sbox_tls_control.py",
        "sbox_health.py",
        "sshd_config",
        "supervisor.py",
        "supervisor_image.py",
        "trader_release.py",
        "wrappers.sh",
    }
    assert set(build.ROUTER_FILES) == router
    assert len(router) == 29
    assert set(output) == router | {
        build.MANIFEST,
        "safe-box-wheels/safebox.lock",
        "sbox-bootstrap/" + WHEEL_NAME,
        "sbox-bootstrap/source.json",
        "sbox-bootstrap/release.tar",
        "sbox-bootstrap/MANIFEST.toml",
        "sbox-bootstrap/release.json",
        build.CORE_SUBSETS,
    } | {"safe-box-wheels/" + name for name in WHEEL_NAMES}
    assert len(output) == 41
    document = json.loads(output[build.MANIFEST])
    for name, expected in pins.items():
        assert output[name] == source["deploy/router/" + name]
        assert document["files"][name] == {"sha256": expected, "size": len(output[name])}
    assert {name: output["safe-box-wheels/" + name] for name in WHEEL_NAMES} == synthetic.wheels
    assert output["safe-box-wheels/safebox.lock"] == synthetic.source[build.SAFEBOX_LOCK]


@pytest.mark.parametrize(
    "name", ["brain_account_homes.py", "brain_account_operations.py", "brain_clock_probe.py"]
)
def test_account_factory_module_cannot_be_missing_from_frozen_context(
    synthetic: SyntheticData,
    name: str,
) -> None:
    source = dict(synthetic.source)
    del source["deploy/router/" + name]
    with pytest.raises(build.ContextError, match="missing"):
        build.context_files(
            source, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )


def test_cli_installer_module_is_a_required_router_context_input(
    synthetic: SyntheticData,
) -> None:
    """B10 census: the root CLI installer enters the context, and its absence refuses.

    Synthetic bytes only, never the reviewed module, an image build or a native install.
    Mutant: drop "brain_cli_install.py" from ROUTER_FILES; the complete context then has
    no such entry (KeyError) and the reduced source assembles without ContextError.
    """
    name = "deploy/router/brain_cli_install.py"
    source = dict(synthetic.source)
    source[name] = b"synthetic installer DATA\n"
    output = build.context_files(
        source, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
    )
    assert output["brain_cli_install.py"] == source[name]
    del source[name]
    with pytest.raises(build.ContextError, match="missing"):
        build.context_files(
            source, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )


def test_reordering_inputs_and_two_real_directory_copies_have_identical_bytes(
    tmp_path: Path, synthetic: SyntheticData
) -> None:
    original = build.context_files(
        synthetic.source,
        synthetic.wheels,
        TARGET,
        source_head=HEAD,
        native_profiles=NATIVE_PROFILES,
    )
    reordered = build.context_files(
        dict(reversed(tuple(synthetic.source.items()))),
        dict(reversed(tuple(synthetic.wheels.items()))),
        TARGET,
        source_head=HEAD,
        native_profiles=NATIVE_PROFILES,
    )
    assert original == reordered
    paths = materialize(tmp_path, synthetic)
    first, second = paths.produce(tmp_path / "first"), paths.produce(tmp_path / "second")
    assert file_bytes(first) == file_bytes(second) == original
    assert not (first / ".git").exists()
    assert not list(tmp_path.glob(".*.stage-*"))


@pytest.mark.parametrize("head", ["", "a" * 39, "G" * 40, "a" * 41])
def test_source_identity_is_explicit_and_closed(synthetic: SyntheticData, head: str) -> None:
    with pytest.raises(build.ContextError, match="identity"):
        build.context_files(
            synthetic.source,
            synthetic.wheels,
            TARGET,
            source_head=head,
            native_profiles=NATIVE_PROFILES,
        )


@pytest.mark.parametrize(
    "name",
    ["../escape", "/absolute", "bad\\path", ".git/config", ".cache/data", "x/.env", "a/../b"],
)
def test_pure_source_rejects_unsafe_or_private_inventory_names(
    synthetic: SyntheticData, name: str
) -> None:
    source = dict(synthetic.source)
    source[name] = b"synthetic"
    with pytest.raises(REFUSALS):
        build.context_files(
            source, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )


@pytest.mark.parametrize("name", ["deploy/router/brain_startup.py", build.SAFEBOX_LOCK])
def test_missing_required_tracked_input_is_refused(synthetic: SyntheticData, name: str) -> None:
    source = dict(synthetic.source)
    del source[name]
    with pytest.raises(build.ContextError, match="missing"):
        build.context_files(
            source, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )


def test_changed_approved_lock_is_refused_before_wheel_selection(synthetic: SyntheticData) -> None:
    source = dict(synthetic.source)
    source[build.SAFEBOX_LOCK] += b"# changed lock\n"
    with pytest.raises(build.ContextError, match="unapproved SafeBox lock"):
        build.context_files(
            source, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )


@pytest.mark.parametrize("change", ["missing", "extra", "hash", "duplicate"])
def test_exact_four_locked_wheel_closure_is_required(synthetic: SyntheticData, change: str) -> None:
    wheels = dict(synthetic.wheels)
    if change == "missing":
        del wheels[WHEEL_NAMES[0]]
    elif change == "extra":
        wheels["extra-1.0-py3-none-any.whl"] = wheel("extra-1.0-py3-none-any.whl")
    elif change == "hash":
        wheels[WHEEL_NAMES[0]] = wheel(
            WHEEL_NAMES[0], payload={"synthetic.data": b"modified valid ZIP"}
        )
    else:
        del wheels[WHEEL_NAMES[0]]
        wheels["pycparser-3.0-1-py3-none-any.whl"] = wheel("pycparser-3.0-1-py3-none-any.whl")
    with pytest.raises(REFUSALS):
        build.context_files(
            synthetic.source, wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )


@pytest.mark.parametrize(
    "wrong",
    [
        "cffi-2.1.1-cp314-cp314-manylinux_2_17_x86_64.whl",
        "cffi-2.1.1-cp313-cp313-manylinux_2_17_aarch64.whl",
        "unapproved-2.1.1-py3-none-any.whl",
        "cffi-2.1.2-py3-none-any.whl",
    ],
)
def test_wrong_platform_python_project_or_version_remains_refused_even_with_matching_synthetic_hash(
    synthetic: SyntheticData, monkeypatch: pytest.MonkeyPatch, wrong: str
) -> None:
    wheels = dict(synthetic.wheels)
    del wheels[WHEEL_NAMES[0]]
    wheels[wrong] = wheel(wrong)
    source = dict(synthetic.source)
    source[build.SAFEBOX_LOCK] = synthetic_lock(wheels)
    monkeypatch.setattr(build, "SAFEBOX_LOCK_SHA256", rm.digest(source[build.SAFEBOX_LOCK]))
    with pytest.raises(REFUSALS):
        build.context_files(
            source, wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )


def test_product_target_does_not_expand_l10_or_allow_another_arm_baseline(
    synthetic: SyntheticData,
) -> None:
    with pytest.raises(build.ContextError, match="CCR2116 ARM"):
        build.context_files(
            synthetic.source,
            synthetic.wheels,
            rm.Target("cp314", "manylinux_2_34_aarch64"),
            source_head=HEAD,
            native_profiles=NATIVE_PROFILES,
        )
    with pytest.raises(rm.BundleError):
        rm.Target("cp314", "manylinux_2_41_x86_64")


def test_record_verification_is_required_in_addition_to_a_matching_lock(
    synthetic: SyntheticData, monkeypatch: pytest.MonkeyPatch
) -> None:
    stream = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(synthetic.wheels[WHEEL_NAMES[0]])) as original,
        zipfile.ZipFile(stream, "w") as modified,
    ):
        for info in original.infolist():
            content = (
                b"changed without RECORD update"
                if info.filename == "synthetic.data"
                else original.read(info)
            )
            modified.writestr(info, content)
    wheels = dict(synthetic.wheels)
    wheels[WHEEL_NAMES[0]] = stream.getvalue()
    source = dict(synthetic.source)
    source[build.SAFEBOX_LOCK] = synthetic_lock(wheels)
    monkeypatch.setattr(build, "SAFEBOX_LOCK_SHA256", rm.digest(source[build.SAFEBOX_LOCK]))
    with pytest.raises(rm.BundleError):
        build.context_files(
            source, wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )


@pytest.mark.parametrize("change", ["extra", "empty-directory", "missing", "digest"])
def test_frozen_directory_must_match_every_inventory_entry(
    tmp_path: Path, synthetic: SyntheticData, change: str
) -> None:
    paths = materialize(tmp_path, synthetic)
    tracked = paths.source / "deploy/router/brain_startup.py"
    if change == "extra":
        (paths.source / "unexpected").write_bytes(b"not tracked")
    elif change == "empty-directory":
        (paths.source / "unexpected").mkdir()
    elif change == "missing":
        tracked.unlink()
    else:
        tracked.write_bytes(b"changed tracked bytes")
    with pytest.raises(build.ContextError):
        paths.produce(tmp_path / "output")
    assert not (tmp_path / "output").exists()
    assert not list(tmp_path.glob(".*.stage-*"))


@pytest.mark.parametrize("change", ["extra", "missing", "directory", "not-wheel"])
def test_disk_wheelhouse_is_flat_exact_and_complete(
    tmp_path: Path, synthetic: SyntheticData, change: str
) -> None:
    paths = materialize(tmp_path, synthetic)
    if change == "extra":
        (paths.wheelhouse / "extra.whl").write_bytes(b"extra")
    elif change == "missing":
        (paths.wheelhouse / WHEEL_NAMES[0]).unlink()
    elif change == "directory":
        (paths.wheelhouse / "extra").mkdir()
    else:
        (paths.wheelhouse / WHEEL_NAMES[0]).rename(paths.wheelhouse / "other.data")
    with pytest.raises(build.ContextError):
        paths.produce(tmp_path / "output")


@pytest.mark.parametrize("changed", ["source", "inventory", "wheel", "written-output"])
def test_change_during_copy_refuses_publication_and_cleans_only_owned_staging(
    tmp_path: Path, synthetic: SyntheticData, monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    paths = materialize(tmp_path, synthetic)
    sibling = tmp_path / ".output.stage-unrelated"
    sibling.mkdir()
    (sibling / "retained").write_bytes(b"belongs to someone else")
    original = build._write

    def write_and_change(stage: Path, files: Mapping[str, bytes]) -> None:
        original(stage, files)
        if changed == "source":
            (paths.source / "deploy/router/brain_startup.py").write_bytes(b"changed")
        elif changed == "inventory":
            paths.inventory.write_bytes(b"{}")
        elif changed == "wheel":
            (paths.wheelhouse / WHEEL_NAMES[0]).write_bytes(b"changed")
        else:
            (stage / "brain_startup.py").write_bytes(b"changed")

    monkeypatch.setattr(build, "_write", write_and_change)
    with pytest.raises(REFUSALS):
        paths.produce(tmp_path / "output")
    assert not (tmp_path / "output").exists()
    assert list(tmp_path.glob(".output.stage-*")) == [sibling]
    assert (sibling / "retained").read_bytes() == b"belongs to someone else"


@pytest.mark.parametrize("kind", ["file", "directory", "race"])
def test_existing_destination_is_never_replaced(
    tmp_path: Path, synthetic: SyntheticData, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    paths = materialize(tmp_path, synthetic)
    output = tmp_path / "output"
    if kind == "file":
        output.write_bytes(b"existing")
    elif kind == "directory":
        output.mkdir()
    else:
        original = build._rename_new

        def create_destination(stage: Path, destination: Path) -> None:
            destination.mkdir()
            original(stage, destination)

        monkeypatch.setattr(build, "_rename_new", create_destination)
    with pytest.raises((build.ContextError, OSError)):
        paths.produce(output)
    if kind == "file":
        assert output.read_bytes() == b"existing"
    else:
        assert output.is_dir()
        assert not list(output.iterdir())
    assert not list(tmp_path.glob(".output.stage-*"))


def test_output_must_not_modify_frozen_input_directories(
    tmp_path: Path, synthetic: SyntheticData
) -> None:
    paths = materialize(tmp_path, synthetic)
    for destination in (paths.source / "output", paths.wheelhouse / "output"):
        with pytest.raises(build.ContextError, match="outside frozen inputs"):
            paths.produce(destination)


@pytest.mark.parametrize("kind", ["source-symlink", "parent-symlink", "hardlink", "output-symlink"])
def test_links_cannot_redirect_inputs_or_output(
    tmp_path: Path, synthetic: SyntheticData, kind: str
) -> None:
    paths = materialize(tmp_path, synthetic)
    tracked = paths.source / "deploy/router/brain_startup.py"
    foreign = tmp_path / "foreign"
    foreign.write_bytes(b"retained")
    destination = tmp_path / "output"
    try:
        if kind == "source-symlink":
            tracked.unlink()
            tracked.symlink_to(foreign)
        elif kind == "hardlink":
            tracked.unlink()
            os.link(foreign, tracked)
        elif kind == "parent-symlink":
            parent = tmp_path / "linked-parent"
            parent.symlink_to(paths.wheelhouse, target_is_directory=True)
            destination = parent / "output"
        else:
            destination.symlink_to(foreign)
    except OSError:
        pytest.skip("host does not permit creating this synthetic link")
    with pytest.raises((build.ContextError, OSError)):
        paths.produce(destination)
    assert foreign.read_bytes() == b"retained"


def test_isolated_cli_imports_known_self_repository_and_refuses_synthetic_lock(
    tmp_path: Path, synthetic: SyntheticData
) -> None:
    paths = materialize(tmp_path, synthetic)
    script = PROJECT_ROOT / "scripts/deploy/build_image_context.py"
    help_result = subprocess.run(  # guard-ok: offline CLI help; no child process
        [sys.executable, "-I", "-B", str(script), "--help"],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=20,
    )
    assert help_result.returncode == 0
    assert b"manylinux_2_41_aarch64" in help_result.stdout
    arguments = [
        sys.executable,
        "-I",
        "-B",
        str(script),
        "--source",
        str(paths.source),
        "--inventory",
        str(paths.inventory),
        "--wheelhouse",
        str(paths.wheelhouse),
        "--output",
        str(tmp_path / "output"),
        "--platform",
        TARGET.platform,
    ]
    result = subprocess.run(  # guard-ok: offline lock refusal; no child process
        arguments, cwd=tmp_path, capture_output=True, check=False, timeout=20
    )
    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr.splitlines() == [b"image context refused"]
    assert not (tmp_path / "output").exists()


@dataclass(frozen=True)
class CachedDirectoryEntry:
    """Synthetic cached DirEntry metadata; path names refer to actual local files."""

    path: str
    snapshot: os.stat_result
    calls: list[str]

    def stat(self, *, follow_symlinks: bool = True) -> os.stat_result:
        assert not follow_symlinks
        self.calls.append(self.path)
        return self.snapshot


def cached_directory_metadata(
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
    *,
    incomplete: bool,
    mutate: Callable[[], None] | None = None,
) -> list[str]:
    """Freeze metadata before a real path mutation; scans must use the actual path."""
    original = os.scandir
    calls: list[str] = []

    @contextlib.contextmanager
    def cached(directory: Path) -> Iterator[Iterator[CachedDirectoryEntry]]:
        held: list[CachedDirectoryEntry] = []
        with original(directory) as entries:
            for entry in entries:
                snapshot = Path(entry.path).lstat()
                if incomplete:
                    fields = list(snapshot)
                    fields[3] = 0  # Actual Windows DirEntry omission, not a valid single link.
                    snapshot = os.stat_result(fields)
                held.append(CachedDirectoryEntry(entry.path, snapshot, calls))
        if directory == root and mutate is not None:
            mutate()
        yield iter(held)

    monkeypatch.setattr(os, "scandir", cached)
    return calls


def test_scan_uses_complete_actual_stat_when_cached_direntry_omits_link_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = tmp_path / "payload"
    payload.write_bytes(b"synthetic regular file")
    assert payload.lstat().st_nlink == 1
    calls = cached_directory_metadata(monkeypatch, tmp_path, incomplete=True)
    assert build._scan(tmp_path) == ({"payload"}, set())
    assert calls == []
    assert payload.read_bytes() == b"synthetic regular file"


@pytest.mark.parametrize("mutation_kind", ["hardlink", "file-symlink", "directory-symlink"])
def test_scan_refuses_actual_link_replacing_cached_regular_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation_kind: str
) -> None:
    root = tmp_path / "input"
    root.mkdir()
    payload = root / "payload"
    payload.write_bytes(b"original regular bytes")
    foreign = tmp_path / "foreign"
    if mutation_kind == "directory-symlink":
        foreign.mkdir()
        retained = foreign / "retained"
    else:
        retained = foreign
    retained.write_bytes(b"retained foreign bytes")

    def mutate() -> None:
        payload.unlink()
        try:
            if mutation_kind == "hardlink":
                os.link(foreign, payload)
            else:
                payload.symlink_to(foreign, target_is_directory=foreign.is_dir())
        except OSError:
            pytest.skip("host does not permit creating this synthetic link")

    calls = cached_directory_metadata(monkeypatch, root, incomplete=False, mutate=mutate)
    with pytest.raises(build.ContextError, match=r"input (link|special file) refused"):
        build._scan(root)
    assert calls == []
    assert retained.read_bytes() == b"retained foreign bytes"


WINDOWS_BASIC: build.WindowsBasic = (
    116_444_736_000_010_000,
    116_444_736_000_020_000,
    116_444_736_000_030_000,
    32,
)


def windows_stat_data(*, ctime: int) -> SimpleNamespace:
    """Synthetic complete Windows metadata DATA, never a native observation."""
    return SimpleNamespace(
        st_dev=5,
        st_ino=7,
        st_mode=0o100666,
        st_nlink=1,
        st_size=24,
        st_mtime_ns=2_000_000,
        st_ctime_ns=ctime,
        st_birthtime_ns=1_000_000,
        st_file_attributes=32,
        st_reparse_tag=0,
    )


def test_windows_native_birth_and_change_bind_despite_python_ctime_disagreement() -> None:
    path_info = cast("os.stat_result", windows_stat_data(ctime=1_000_000))
    fd_info = cast("os.stat_result", windows_stat_data(ctime=3_000_000))
    assert build._identity(path_info) != build._identity(fd_info)
    path_identity = build._windows_metadata(path_info, WINDOWS_BASIC, 24)
    fd_identity = build._windows_metadata(fd_info, WINDOWS_BASIC, 24)
    assert path_identity == fd_identity
    assert path_identity[1] == WINDOWS_BASIC
    assert path_identity[0][-3:] == (1_000_000, 32, 0)


@pytest.mark.parametrize(
    "bad_field",
    [
        "missing-birth",
        "missing-attributes",
        "missing-tag",
        "hardlink",
        "reparse",
        "directory",
        "size",
        "birth",
        "write",
        "attributes",
        "native-creation",
        "native-change",
    ],
)
def test_windows_full_metadata_and_native_timestamp_correlation_are_required(
    bad_field: str,
) -> None:
    info = windows_stat_data(ctime=3_000_000)
    basic = WINDOWS_BASIC
    if bad_field == "missing-birth":
        del info.st_birthtime_ns
    elif bad_field == "missing-attributes":
        del info.st_file_attributes
    elif bad_field == "missing-tag":
        del info.st_reparse_tag
    elif bad_field == "hardlink":
        info.st_nlink = 2
    elif bad_field == "reparse":
        info.st_file_attributes |= 0x400
        info.st_reparse_tag = 1
    elif bad_field == "directory":
        info.st_mode = 0o040777
    elif bad_field == "size":
        info.st_size = 25
    elif bad_field == "birth":
        info.st_birthtime_ns += 1
    elif bad_field == "write":
        info.st_mtime_ns += 1
    elif bad_field == "attributes":
        info.st_file_attributes = 1
    elif bad_field == "native-creation":
        basic = (0, basic[1], basic[2], basic[3])
    else:
        basic = (basic[0], basic[1], 0, basic[3])
    with pytest.raises(build.ContextError):
        build._windows_metadata(cast("os.stat_result", info), basic, 24)


@pytest.mark.parametrize("native_slot", [0, 1, 2, 3])
def test_windows_reader_refuses_changed_native_birth_write_change_or_attributes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, native_slot: int
) -> None:
    payload = tmp_path / "payload"
    payload.write_bytes(b"synthetic read bytes....")
    metadata = build._windows_metadata(
        cast("os.stat_result", windows_stat_data(ctime=3_000_000)), WINDOWS_BASIC, 24
    )
    changed_values = list(WINDOWS_BASIC)
    changed_values[native_slot] += 1
    changed: build.WindowsIdentity = metadata[0], cast("build.WindowsBasic", tuple(changed_values))
    calls = 0
    original_open = build._open_read
    opened: list[int] = []

    def opening(path: Path) -> int:
        descriptor = original_open(path)
        opened.append(descriptor)
        return descriptor

    def path_identity(path: Path, maximum: int) -> build.WindowsIdentity:
        assert path == payload
        assert maximum == 24
        assert len(opened) == 1
        assert os.fstat(opened[0]).st_size == 24
        return metadata

    def path_stat(info: os.stat_result, maximum: int) -> tuple[int, ...]:
        assert info.st_size == 24
        assert maximum == 24
        return metadata[0]

    def handle_identity(descriptor: int, maximum: int) -> build.WindowsIdentity:
        nonlocal calls
        assert os.fstat(descriptor).st_size == len(b"synthetic read bytes....")
        assert maximum == 24
        calls += 1
        return metadata if calls == 1 else changed

    monkeypatch.setattr(build, "_windows_path_identity", path_identity)
    monkeypatch.setattr(build, "_windows_stat", path_stat)
    monkeypatch.setattr(build, "_windows_identity", handle_identity)
    monkeypatch.setattr(build, "_open_read", opening)
    with pytest.raises(build.ContextError, match="changed while reading"):
        build._read_windows(payload, 24)
    assert calls == 2
    assert len(opened) == 1
    with pytest.raises(OSError, match=r"\[Errno 9\]"):
        os.fstat(opened[0])


def test_image_manifest_binds_original_declared_version_target_and_receiver_bytes(
    synthetic: SyntheticData,
) -> None:
    output = build.context_files(
        synthetic.source,
        synthetic.wheels,
        TARGET,
        source_head=HEAD,
        native_profiles=NATIVE_PROFILES,
    )
    document = json.loads(output[build.MANIFEST])
    assert document["image"] == {"version": "0.2.1"}
    assert document["target"] == {"python": "cp314", "platform": "manylinux_2_41_aarch64"}
    assert set(document) == {"format", "image", "target", "source", "lock_sha256", "files"}
    receiver = synthetic.source["deploy/router/trader_release.py"]
    assert output["trader_release.py"] == receiver
    assert document["files"]["trader_release.py"] == {
        "sha256": rm.digest(receiver),
        "size": len(receiver),
    }
    changed = dict(synthetic.source)
    changed["deploy/router/trader_release.py"] = receiver + b"# changed receiver DATA\n"
    altered = build.context_files(
        changed, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
    )
    altered_document = json.loads(altered[build.MANIFEST])
    assert altered_document["image"] == document["image"]
    assert altered_document["files"]["trader_release.py"] != document["files"]["trader_release.py"]
    assert altered_document["source"]["inventory_sha256"] != document["source"]["inventory_sha256"]


@pytest.mark.parametrize(
    "dockerfile",
    [
        b"# no declared image version\n",
        (
            b'LABEL org.opencontainers.image.version="0.2.1"\n'
            b'LABEL org.opencontainers.image.version="0.2.1"\n'
        ),
        b'LABEL org.opencontainers.image.version="0.2.0"\n',
        b'LABEL org.opencontainers.image.version="0.2.1" extra="foreign"\n',
        b"LABEL org.opencontainers.image.version='0.2.1'\n",
        b'# org.opencontainers.image.version="0.2.1"\n',
        b'RUN echo org.opencontainers.image.version="0.2.1"\n',
        b'LABEL org.opencontainers.image.version="0.2.1 "\n',
    ],
)
def test_image_version_fault_refuses_before_context_identity_can_be_published(
    synthetic: SyntheticData, dockerfile: bytes
) -> None:
    healthy = build.context_files(
        synthetic.source,
        synthetic.wheels,
        TARGET,
        source_head=HEAD,
        native_profiles=NATIVE_PROFILES,
    )
    assert json.loads(healthy[build.MANIFEST])["image"] == {"version": "0.2.1"}
    source = dict(synthetic.source)
    source["deploy/router/Dockerfile"] = dockerfile
    with pytest.raises(build.ContextError, match="image version declaration"):
        build.context_files(
            source, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )
    restored = build.context_files(
        synthetic.source,
        synthetic.wheels,
        TARGET,
        source_head=HEAD,
        native_profiles=NATIVE_PROFILES,
    )
    assert restored == healthy


@pytest.mark.parametrize("dockerfile", ["0.2.1", bytearray(b"0.2.1"), None])
def test_image_version_requires_original_native_bytes(dockerfile: object) -> None:
    assert build._image_version(b'LABEL org.opencontainers.image.version="0.2.1"\n') == "0.2.1"
    with pytest.raises(build.ContextError, match="Dockerfile bytes"):
        build._image_version(cast("bytes", dockerfile))


def test_release_receiver_cannot_be_omitted_from_image_context(synthetic: SyntheticData) -> None:
    healthy = build.context_files(
        synthetic.source,
        synthetic.wheels,
        TARGET,
        source_head=HEAD,
        native_profiles=NATIVE_PROFILES,
    )
    assert "trader_release.py" in healthy
    missing = dict(synthetic.source)
    del missing["deploy/router/trader_release.py"]
    with pytest.raises(build.ContextError, match="missing"):
        build.context_files(
            missing, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )
    assert (
        build.context_files(
            synthetic.source,
            synthetic.wheels,
            TARGET,
            source_head=HEAD,
            native_profiles=NATIVE_PROFILES,
        )
        == healthy
    )


def test_context_retains_exact_original_release_and_frozen_source_identity(
    synthetic: SyntheticData,
) -> None:
    archive, manifest, identity = release_distribution(synthetic.source, HEAD)
    output = build.context_files(
        synthetic.source,
        synthetic.wheels,
        TARGET,
        source_head=HEAD,
        native_profiles=NATIVE_PROFILES,
    )
    assert output["sbox-bootstrap/release.tar"] == archive
    assert output["sbox-bootstrap/MANIFEST.toml"] == manifest
    assert output["sbox-bootstrap/release.json"] == identity
    assert manifest == synthetic.source["src/trader_safebox/data/MANIFEST.toml"]
    context = json.loads(output[build.MANIFEST])
    release = json.loads(identity)
    assert release["source_head"] == context["source"]["head"]
    assert release["source_sha256"] == context["source"]["inventory_sha256"]
    assert release["sv"] == HEAD
    assert release["archive_sha256"] == rm.digest(archive)
    assert release["manifest_sha256"] == rm.digest(manifest)


@pytest.mark.parametrize("fault", ["changed-source", "missing-invariant", "stale-manifest"])
def test_invalid_original_release_prevents_context_publication(
    tmp_path: Path, synthetic: SyntheticData, fault: str
) -> None:
    source = dict(synthetic.source)
    if fault == "changed-source":
        source["src/trader_safebox/sbx.py"] += b"# changed after freeze\n"
    elif fault == "missing-invariant":
        name = "tests/invariants/frozen-release.py"
        source[name] = b"# frozen test DATA\n"
        # Include this independently frozen row, then remove the required original byte.
        manifest = source["src/trader_safebox/data/MANIFEST.toml"]
        row = (
            '\n[[file]]\npath = "'
            + name
            + '"\nkind = "INVARIANT"\nsha256 = "'
            + rm.digest(source[name])
            + '"\n'
        ).encode("ascii")
        source["src/trader_safebox/data/MANIFEST.toml"] = manifest + row
        del source[name]
    else:
        source["src/trader_safebox/data/MANIFEST.toml"] = b"format = 1\n"
    with pytest.raises(build.ContextError, match="SafeBox bootstrap release"):
        build.context_files(
            source, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )
    paths = materialize(tmp_path, SyntheticData(source, synthetic.wheels))
    destination = tmp_path / "refused-context"
    with pytest.raises(build.ContextError, match="SafeBox bootstrap release"):
        paths.produce(destination)
    assert not destination.exists()
    assert not list(tmp_path.glob(".*.stage-*"))


def test_safebox_web_module_is_a_required_original_image_context_input(
    synthetic: SyntheticData,
) -> None:
    output = build.context_files(
        synthetic.source,
        synthetic.wheels,
        TARGET,
        source_head=HEAD,
        native_profiles=NATIVE_PROFILES,
    )
    name = "deploy/router/safebox_web.py"
    assert output["safebox_web.py"] == synthetic.source[name]
    source = dict(synthetic.source)
    del source[name]
    with pytest.raises(build.ContextError, match="missing"):
        build.context_files(
            source, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )


def test_portal_tls_owner_is_required_by_original_context_and_image(
    synthetic: SyntheticData,
) -> None:
    output = build.context_files(
        synthetic.source,
        synthetic.wheels,
        TARGET,
        source_head=HEAD,
        native_profiles=NATIVE_PROFILES,
    )
    name = "deploy/router/portal_tls.py"
    assert output["portal_tls.py"] == synthetic.source[name]
    source = dict(synthetic.source)
    del source[name]
    with pytest.raises(build.ContextError, match="missing"):
        build.context_files(
            source, synthetic.wheels, TARGET, source_head=HEAD, native_profiles=NATIVE_PROFILES
        )
    dockerfile = (PROJECT_ROOT / "deploy/router/Dockerfile").read_text(encoding="utf-8")
    assert "COPY --chmod=0644 portal_tls.py safebox_state.py" in dockerfile


def test_original_docker_image_installs_context_identity_and_isolated_receiver_namespace() -> None:
    dockerfile = (PROJECT_ROOT / "deploy/router/Dockerfile").read_bytes()
    assert build._image_version(dockerfile) == "0.2.1"
    text = dockerfile.decode("utf-8")
    assert (
        "COPY --chown=0:0 --chmod=0444 context-manifest.json /opt/trader/context-manifest.json"
        in text
    )
    assert (
        "COPY --chown=0:0 --chmod=0644 trader_release.py release_manifest.py "
        "/usr/local/lib/trader-vps/" in text
    )
    assert (
        "COPY --chown=0:0 --chmod=0644 trader_release.py release_manifest.py "
        "/usr/local/lib/python3.14/site-packages/deploy/router/" in text
    )
    assert "COPY --chown=0:0 --chmod=0755 trader_release.py /usr/local/sbin/trader-release" in text
    assert "COPY --chmod=0755 supervisor_image.py /usr/local/sbin/trader-release" not in text


def test_native_profile_data_is_materialized_with_the_original_context_manifest(
    tmp_path: Path,
    synthetic: SyntheticData,
) -> None:
    """Copied NativeProfiles DATA uses the same artifact/hash path, no object-origin predicate."""
    profiles = NativeProfiles(
        NATIVE_PROFILES.architecture,
        tuple(NATIVE_PROFILES.syscalls),
        tuple(NATIVE_PROFILES.absent_alternatives),
        tuple((name, bytes(bytearray(raw))) for name, raw in NATIVE_PROFILES.files),
    )
    frozen = materialize(tmp_path, synthetic)
    output = build.build_context(
        frozen.source,
        frozen.inventory,
        frozen.wheelhouse,
        tmp_path / "profile-context",
        TARGET,
        native_profiles=profiles,
    )
    for name, raw in profiles.files:
        assert (output / "seccomp" / name).read_bytes() == raw
    assert (output / "seccomp/manifest.json").read_bytes() == profiles.manifest_bytes()
    restored = build.read_native_profiles(output / "seccomp")
    assert restored == profiles
    document = json.loads((output / build.MANIFEST).read_bytes())
    for name in build.NATIVE_PROFILE_FILES:
        raw = (output / "seccomp" / name).read_bytes()
        assert document["files"]["seccomp/" + name] == {"sha256": rm.digest(raw), "size": len(raw)}


@pytest.mark.parametrize("fault", ["missing", "changed", "duplicate", "extra"])
def test_public_native_profile_reader_refuses_missing_or_mismatched_artifacts(fault: str) -> None:
    files = {"seccomp/" + name: raw for name, raw in NATIVE_PROFILES.files}
    files["seccomp/manifest.json"] = NATIVE_PROFILES.manifest_bytes()
    if fault == "missing":
        del files["seccomp/manifest.json"]
    elif fault == "changed":
        files["seccomp/svc-aarch64.bpf"] += b"changed"
    elif fault == "duplicate":
        files["seccomp/manifest.json"] = (
            b'{"architecture":"aarch64",' + files["seccomp/manifest.json"][1:]
        )
    else:
        files["seccomp/extra.bpf"] = b"extra"
    with pytest.raises(build.ContextError):
        build.native_profiles_of(files)


def test_other_architecture_cannot_be_published_as_the_arm_product(
    synthetic: SyntheticData,
) -> None:
    profiles = NativeProfiles(
        "x86_64",
        (),
        (),
        tuple((f"{profile}-x86_64.bpf", b"synthetic public DATA") for profile in ("svc", "ai")),
    )
    with pytest.raises(build.ContextError, match="ARM seccomp"):
        build.context_files(
            synthetic.source,
            synthetic.wheels,
            TARGET,
            source_head=HEAD,
            native_profiles=profiles,
        )


def test_missing_profiles_do_not_create_a_context(tmp_path: Path) -> None:
    destination = tmp_path / "not-created"
    with pytest.raises(build.ContextError, match="profiles unavailable"):
        build.build_context(
            tmp_path / "missing-source",
            tmp_path / "missing-inventory",
            tmp_path / "missing-wheels",
            destination,
            TARGET,
            native_profiles=None,
        )
    assert not destination.exists()
