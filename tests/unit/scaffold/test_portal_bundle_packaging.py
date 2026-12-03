"""Frozen real frontend/source bytes through the original wheel/staging boundaries.

Synthetic ZIP/runner controls qualify package bytes with real metadata/RECORD verification;
they do not claim a backend build. The separate offline build control executes the actual Linux
backend when the official Linux gate runs this file. No test is executed on Windows.
"""

from __future__ import annotations

import ast
import base64
import csv
import hashlib
import importlib.metadata
import io
import json
import stat
import subprocess
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import release_manifest as rm
from scripts.deploy import build_bundle as build
from scripts.deploy.portal_assets import project_package_files

from tests.conftest import PROJECT_ROOT

if TYPE_CHECKING:
    from collections.abc import Mapping

_FRONT = "frontend/portal/"
_DIST = _FRONT + "dist/"
_MANIFEST = _DIST + "assets.manifest.json"
_CONSUMER = "src/trader_dash/portal_bundle.py"
_DEST = "trader_dash/static/portal/"
_PRIVATE_SOURCE = "src/trader_dash/private/library.json"
_PRIVATE_RESOURCE = "trader_dash/private/library.json"
_NAME = "trader_desktop-0.0.0.dev0-py3-none-any.whl"
# Original native release target; py3-none-any wheel builds require no ARM execution/emulation.
_TARGET = rm.Target("cp314", "manylinux_2_41_aarch64")
_EPOCH = 1767225600


@pytest.fixture
def held_source() -> dict[str, bytes]:
    """Focused actual project source, captured as honest dirty Snapshot DATA, not a Git head."""
    root = PROJECT_ROOT / "frontend/portal"
    raw = (root / "dist/assets.manifest.json").read_bytes()
    manifest = rm.json_object(raw, rm.MAX_MANIFEST)
    sources = cast("dict[str, str]", manifest["sources"])
    names = {_MANIFEST, _CONSUMER, _PRIVATE_SOURCE, "src/trader_dash/__init__.py", "pyproject.toml"}
    for name in sources:
        rm.zip_path(name)
        names.add(_FRONT + name)
    for path in (root / "dist").rglob("*"):
        assert not path.is_symlink()
        if path.is_file():
            names.add(path.relative_to(PROJECT_ROOT).as_posix())
    result = {}
    for name in names:
        rm.zip_path(name)
        path = PROJECT_ROOT / name
        assert path.resolve(strict=True).is_relative_to(PROJECT_ROOT.resolve(strict=True))
        result[name] = path.read_bytes()
    return result


def expected(files: Mapping[str, bytes]) -> dict[str, bytes]:
    """Independent expected paths: every supplied source package and every actual dist file."""
    result = {}
    for name, content in files.items():
        if name.startswith("src/"):
            package = name.removeprefix("src/")
            top = package.split("/")[0]
            if top == "trader" or top.startswith("trader_"):
                result[package] = content
        elif name.startswith(_DIST):
            result[_DEST + name.removeprefix(_DIST)] = content
    return result


def assert_private_resource(package: Mapping[str, bytes], source: Mapping[str, bytes]) -> None:
    raw = source[_PRIVATE_SOURCE]
    assert package[_PRIVATE_RESOURCE] == raw
    assert not any(name.startswith(_DEST) and content == raw for name, content in package.items())


def rewritten(files: Mapping[str, bytes], manifest: dict[str, object]) -> dict[str, bytes]:
    return {**files, _MANIFEST: (json.dumps(manifest, indent=2) + "\n").encode()}


def wheel(snapshot: build.Snapshot, package: Mapping[str, bytes]) -> bytes:
    """A test archive with actual parsed project metadata and independent valid RECORD rows."""
    project = build.project_of(snapshot)
    directory = "trader_desktop-0.0.0.dev0.dist-info/"
    metadata = [
        "Metadata-Version: 2.4",
        "Name: " + project.name,
        "Version: " + project.version,
        "Requires-Python: " + ",".join(sorted(project.requires_python)),
    ]
    metadata.extend("Provides-Extra: " + name for name in sorted(project.extras))
    for name, version, extra in sorted(
        project.requirements, key=lambda row: (row[0], row[1], row[2] or "")
    ):
        requirement = "Requires-Dist: " + name + "==" + version
        metadata.append(
            requirement if extra is None else requirement + '; extra == "' + extra + '"'
        )
    files = dict(package)
    files[directory + "METADATA"] = ("\n".join(metadata) + "\n\n").encode()
    files[directory + "WHEEL"] = (
        b"Wheel-Version: 1.0\nGenerator: synthetic-portal-packaging-control\n"
        b"Root-Is-Purelib: true\nTag: py3-none-any\n"
    )
    if project.entry_points:
        files[directory + "entry_points.txt"] = "\n".join(
            "[" + group + "]\n" + "\n".join(name + " = " + value for name, value in entries)
            for group, entries in project.entry_points
        ).encode()
    record = io.StringIO(newline="")
    writer = csv.writer(record, lineterminator="\n")
    for path, content in sorted(files.items()):
        digest = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b"=").decode()
        writer.writerow((path, "sha256=" + digest, str(len(content))))
    writer.writerow((directory + "RECORD", "", ""))
    files[directory + "RECORD"] = record.getvalue().encode()
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for path, content in sorted(files.items()):
            info = zipfile.ZipInfo(path, (2026, 1, 1, 0, 0, 0))
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(info, content)
    return stream.getvalue()


def test_real_held_manifest_maps_all_payloads_and_preserves_source_identity(
    held_source: dict[str, bytes],
) -> None:
    snapshot = build.snapshot_of(held_source, None, dirty=True)
    identity, original = snapshot.identity, dict(snapshot.files)
    package = project_package_files(dict(snapshot.files))
    assert package == expected(held_source)
    assert_private_resource(package, held_source)
    manifest = rm.json_object(held_source[_MANIFEST], rm.MAX_MANIFEST)
    assert (
        len([name for name in package if name.startswith(_DEST)])
        == len(cast("list[object]", manifest["files"])) + 1
    )
    assert package[_DEST + "assets.manifest.json"] == held_source[_MANIFEST]
    assert snapshot.identity == identity
    assert dict(snapshot.files) == original


def test_actual_runtime_catalog_pin_matches_its_same_held_frontend_manifest(
    held_source: dict[str, bytes],
) -> None:
    source = ast.parse(held_source[_CONSUMER].decode())
    values = {
        node.target.id: ast.literal_eval(node.value)
        for node in source.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.value is not None
        and node.target.id in {"BUNDLE_MANIFEST_SHA256", "BUNDLE_MANIFEST_BYTES"}
    }
    assert values["BUNDLE_MANIFEST_SHA256"] == rm.digest(held_source[_MANIFEST])
    assert values["BUNDLE_MANIFEST_BYTES"] == len(held_source[_MANIFEST])


def test_held_payload_metadata_matches_exact_current_http_cache_contract(
    held_source: dict[str, bytes],
) -> None:
    contract = rm.json_object(held_source[_FRONT + "header-contract.json"], rm.MAX_MANIFEST)
    assert contract["hashed_asset_cache_control"] == "max-age=31536000, immutable"
    assert contract["index_cache_control"] == "no-store"
    manifest = rm.json_object(held_source[_MANIFEST], rm.MAX_MANIFEST)
    for row in cast("list[dict[str, str]]", manifest["files"]):
        key = (
            "hashed_asset_cache_control"
            if row["path"].startswith(("assets/", "fonts/"))
            else "index_cache_control"
        )
        assert row["cache"] == contract[key]


@pytest.mark.parametrize(
    ("kind", "old_cache"),
    [("assets/", "public, max-age=31536000, immutable"), ("index.html", "no-cache")],
)
def test_old_cache_metadata_is_refused_without_widening_current_contract(
    held_source: dict[str, bytes], kind: str, old_cache: str
) -> None:
    manifest = rm.json_object(held_source[_MANIFEST], rm.MAX_MANIFEST)
    rows = cast("list[dict[str, object]]", manifest["files"])
    changed = next(row for row in rows if cast("str", row["path"]).startswith(kind))
    changed["cache"] = old_cache
    with pytest.raises(rm.BundleError, match="cache provenance refused"):
        project_package_files(rewritten(held_source, manifest))


def test_old_snapshot_without_portal_consumer_keeps_original_package_bytes() -> None:
    files = {
        "src/trader/__init__.py": b"original package",
        "src/trader_dash/static/app.js": b"original private portal",
        "frontend/portal/dist/unrelated.bin": b"unpackaged legacy frontend",
        "unknown-existing-file.txt": b"retained in source staging",
    }
    assert project_package_files(files) == {
        "trader/__init__.py": b"original package",
        "trader_dash/static/app.js": b"original private portal",
    }


@pytest.mark.parametrize("absence", ["manifest", "payload", "source", "licence"])
def test_consumer_requires_complete_manifest_payload_source_and_licence(
    held_source: dict[str, bytes], absence: str
) -> None:
    files = dict(held_source)
    if absence == "manifest":
        del files[_MANIFEST]
    elif absence == "payload":
        del files[_DIST + "index.html"]
    elif absence == "source":
        del files[_FRONT + "src/main.tsx"]
    else:
        del files[_FRONT + "public/licenses/lightweight-charts.NOTICE"]
    with pytest.raises(rm.BundleError):
        project_package_files(files)


@pytest.mark.parametrize(
    "bad_path", ["../escape.js", "/absolute.js", "assets\\escape.js", "assets/a/../../escape.js"]
)
def test_manifest_cannot_escape_closed_destination(
    held_source: dict[str, bytes], bad_path: str
) -> None:
    manifest = rm.json_object(held_source[_MANIFEST], rm.MAX_MANIFEST)
    rows = cast("list[dict[str, object]]", manifest["files"])
    rows[0]["path"] = bad_path
    with pytest.raises(rm.BundleError):
        project_package_files(rewritten(held_source, manifest))


@pytest.mark.parametrize(
    "fault",
    ["hash", "bytes", "bool_size", "duplicate", "owner", "schema", "unknown_schema", "too_many"],
)
def test_manifest_hash_sizes_unique_owner_and_schema_are_checked(
    held_source: dict[str, bytes], fault: str
) -> None:
    manifest = rm.json_object(held_source[_MANIFEST], rm.MAX_MANIFEST)
    rows = cast("list[dict[str, object]]", manifest["files"])
    if fault == "hash":
        rows[0]["sha256"] = "0" * 64
    elif fault == "bytes":
        rows[0]["bytes"] = 134_217_729  # One byte beyond the independent 128 MiB member bound.
    elif fault == "bool_size":
        rows[0]["bytes"] = True
    elif fault == "duplicate":
        rows.append(dict(rows[0]))
    elif fault == "owner":
        manifest["owner"] = "foreign bundle"
    elif fault == "schema":
        manifest["schema"] = True
    elif fault == "unknown_schema":
        manifest["unknown"] = "not silently discarded"
    else:
        manifest["files"] = [dict(rows[0]) for _ in range(256)]
    with pytest.raises(rm.BundleError):
        project_package_files(rewritten(held_source, manifest))


@pytest.mark.parametrize(
    "fault",
    [
        "changed_payload",
        "extra_dist",
        "staged_collision",
        "missing_licence_output",
        "duplicate_json",
    ],
)
def test_frozen_output_changes_and_collisions_are_not_hidden(
    held_source: dict[str, bytes], fault: str
) -> None:
    files = dict(held_source)
    if fault == "changed_payload":
        files[_DIST + "index.html"] += b"changed"
    elif fault == "extra_dist":
        files[_DIST + "undeclared.txt"] = b"do not drop"
    elif fault == "staged_collision":
        files["src/" + _DEST + "unknown.txt"] = b"existing source must survive"
    elif fault == "duplicate_json":
        files[_MANIFEST] = b'{"schema":1,"schema":1}'
    else:
        manifest = rm.json_object(files[_MANIFEST], rm.MAX_MANIFEST)
        rows = cast("list[dict[str, object]]", manifest["files"])
        manifest["files"] = [row for row in rows if row["path"] != "licenses/react.txt"]
        del files[_DIST + "licenses/react.txt"]
        files = rewritten(files, manifest)
    with pytest.raises(rm.BundleError):
        project_package_files(files)


def test_real_wheel_qualification_requires_every_original_and_generated_byte(
    held_source: dict[str, bytes],
) -> None:
    snapshot = build.snapshot_of(held_source, None, dirty=True)
    package = expected(held_source)
    valid = wheel(snapshot, package)
    assert build.qualify_project(snapshot, _NAME, valid, _TARGET) == build.project_of(snapshot)
    contents = rm.wheel_contents(valid)
    assert contents[_DEST + "assets.manifest.json"] == held_source[_MANIFEST]
    assert_private_resource(contents, held_source)
    for changed in (
        {name: content for name, content in package.items() if name != _DEST + "index.html"},
        {**package, _DEST + "index.html": b"changed wheel payload with valid new RECORD"},
        {name: content for name, content in package.items() if name != _PRIVATE_RESOURCE},
        {**package, _PRIVATE_RESOURCE: b"changed private resource with valid new RECORD"},
        {**package, _DEST + "library.json": held_source[_PRIVATE_SOURCE]},
        {**package, "trader_dash/unexpected.txt": b"undeclared package addition"},
    ):
        with pytest.raises(rm.BundleError, match="package bytes differ"):
            build.qualify_project(snapshot, _NAME, wheel(snapshot, changed), _TARGET)


def test_offline_boundary_stages_same_map_and_keeps_all_unknown_source_files(
    held_source: dict[str, bytes], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = {**held_source, "unknown-existing-file.txt": b"retained frozen source"}
    snapshot = build.snapshot_of(source, None, dirty=True)
    package = expected(source)
    archive = wheel(snapshot, package)
    captured: list[dict[str, bytes]] = []
    backend = build.project_of(snapshot).backend_pin.split("==")[1]
    monkeypatch.setattr(importlib.metadata, "version", lambda _name: backend)

    def pip(command: tuple[str, ...], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        stage = cast("Path", kwargs["cwd"])
        contents = {
            path.relative_to(stage).as_posix(): path.read_bytes()
            for path in stage.rglob("*")
            if path.is_file()
        }
        independently_expected = {
            **source,
            **{"src/" + name: data for name, data in package.items()},
        }
        assert contents == independently_expected
        assert_private_resource(
            {
                name.removeprefix("src/"): data
                for name, data in contents.items()
                if name.startswith("src/")
            },
            source,
        )
        captured.append(contents)
        output = Path(command[command.index("--wheel-dir") + 1])
        (output / _NAME).write_bytes(archive)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", pip)
    result = build.offline_project_wheel(snapshot, _TARGET, tmp_path / "wheel-output", _EPOCH)
    assert result.read_bytes() == archive
    assert len(captured) == 1
    assert dict(snapshot.files) == source


def test_actual_offline_linux_wheel_contains_held_portal_package_resources(
    held_source: dict[str, bytes], tmp_path: Path
) -> None:
    """Actual backend build; Linux/runtime/pinned-backend checks remain original and unpatched."""
    snapshot = build.snapshot_of(held_source, None, dirty=True)
    path = build.offline_project_wheel(snapshot, _TARGET, tmp_path / "actual-wheel", _EPOCH)
    contents = rm.wheel_contents(path.read_bytes())
    assert_private_resource(contents, held_source)
    for name, content in expected(held_source).items():
        assert contents[name] == content
    assert build.qualify_project(
        snapshot, path.name, path.read_bytes(), _TARGET
    ) == build.project_of(snapshot)
