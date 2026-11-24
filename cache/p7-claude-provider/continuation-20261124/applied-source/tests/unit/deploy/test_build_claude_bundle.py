# ruff: noqa: INP001 - standalone deploy-test namespace, no new package marker.
"""Offline Claude bundle controls; synthetic bytes never qualify a native release."""

import ast
import gzip
import hashlib
import json
import os
import struct
import tarfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import pytest
from scripts.deploy import build_claude_bundle as builder

import trader_safebox
from trader_domain import brain_specs
from trader_safebox.attestd import spawn_profile


def _elf() -> bytes:
    content = bytearray(128)
    content[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", content, 16, 3, 183, 1)
    struct.pack_into("<H", content, 52, 64)
    return bytes(content)


def _inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    content = _elf()
    digest = hashlib.sha256(content).hexdigest()
    monkeypatch.setattr(builder, "APPROVED_BYTES", len(content))
    monkeypatch.setattr(builder, "APPROVED_SHA256", digest)
    manifest = tmp_path / "vendor.json"
    manifest.write_text(
        json.dumps(
            {
                "version": "2.1.292",
                "platforms": {
                    "linux-arm64": {"binary": "claude", "checksum": digest, "size": len(content)}
                },
            }
        ),
        encoding="utf-8",
    )
    artifact = tmp_path / "claude"
    artifact.write_bytes(content)
    return manifest, artifact


def _read_manifest(bundle: Path) -> dict[str, object]:
    with tarfile.open(bundle, mode="r:gz") as archive:
        names = archive.getnames()
        assert names == ["artifact/claude_linux_arm64", "manifest.json"]
        for member in archive.getmembers():
            assert member.isreg()
            assert (member.uid, member.gid, member.mtime, member.mode) == (0, 0, 0, 0o644)
            assert member.uname == member.gname == ""
        stream = archive.extractfile("manifest.json")
        assert stream is not None
        data = json.loads(stream.read())
    assert type(data) is dict
    return data


def test_approved_pin_is_fixed() -> None:
    assert builder.APPROVED_VERSION == "2.1.292"
    assert builder.APPROVED_BYTES == 250_798_072
    assert (
        builder.APPROVED_SHA256
        == "24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0"
    )


def test_candidate_installed_tree_matches_image_algorithm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest, artifact = _inputs(tmp_path, monkeypatch)
    output = tmp_path / "candidate.tar.gz"
    report = builder.build_bundle(manifest, artifact, output)
    data = _read_manifest(output)
    rows = [
        ["bin", "dir", 493, 0, None],
        ["bin/claude", "file", 365, len(_elf()), hashlib.sha256(_elf()).hexdigest()],
    ]
    # Exact IMAGE brain_root_policy.tree_sha256 shape: no trailing LF, integer modes,
    # directory row included, root omitted. This is candidate DATA, never Root custody.
    canonical = json.dumps(
        ["brain.cli.tree.v1", rows], ensure_ascii=True, separators=(",", ":")
    ).encode("ascii")
    digest = hashlib.sha256(canonical).hexdigest()
    assert data["installed_tree_format"] == report["installed_tree_format"] == "brain.cli.tree.v1"
    assert data["candidate_installed_tree_inventory"] == rows
    assert (
        data["candidate_installed_tree_sha256"]
        == report["candidate_installed_tree_sha256"]
        == digest
    )
    assert data["installed_tree_measured"] is report["installed_tree_measured"] is False
    assert data["tree_sha256"] != digest


def test_two_builds_bind_original_bytes_and_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest, artifact = _inputs(tmp_path, monkeypatch)
    first, second = tmp_path / "first.tar.gz", tmp_path / "second.tar.gz"
    one = builder.build_bundle(manifest, artifact, first)
    two = builder.build_bundle(manifest, artifact, second)
    assert one == two
    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes()[4:8] == b"\0\0\0\0"
    result = _read_manifest(first)
    row = {
        "path": "bin/claude",
        "bytes": len(_elf()),
        "mode": "0555",
        "sha256": hashlib.sha256(_elf()).hexdigest(),
    }
    tree = (
        json.dumps(
            {"format": "trader.cli-tree.v1", "files": [row]},
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("ascii")
    assert result["tree_inventory"] == [row]
    assert result["tree_sha256"] == hashlib.sha256(tree).hexdigest() == one["tree_sha256"]
    assert result["artifact_format"] == "raw-elf"
    assert result["artifact_bytes"] == len(_elf())
    assert result["vendor_sha256"] == hashlib.sha256(_elf()).hexdigest()
    assert result["source_manifest_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest()
    assert result["signature_verified"] is result["executed"] is result["installed"] is False
    assert one["bundle_sha256"] == hashlib.sha256(first.read_bytes()).hexdigest()
    # The encoder-independent identity is the uncompressed tar, hashed by the builder.
    serialised = gzip.decompress(first.read_bytes())
    assert one["tar_bytes"] == len(serialised)
    assert one["tar_sha256"] == hashlib.sha256(serialised).hexdigest() != one["bundle_sha256"]
    with tarfile.open(first, mode="r:gz") as archive:
        stream = archive.extractfile("artifact/claude_linux_arm64")
        assert stream is not None
        assert stream.read() == artifact.read_bytes()


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        (lambda data: data.update(version="2.1.293"), "MANIFEST_VERSION"),
        (lambda data: data.update(platforms=[]), "MANIFEST_PLATFORM"),
        (lambda data: data.update(platforms={}), "MANIFEST_PLATFORM"),
        (lambda data: data["platforms"]["linux-arm64"].update(binary="../claude"), "MANIFEST_PIN"),
        (lambda data: data["platforms"]["linux-arm64"].update(checksum="0" * 64), "MANIFEST_PIN"),
        (lambda data: data["platforms"]["linux-arm64"].update(size=True), "MANIFEST_PIN"),
        (lambda data: data["platforms"]["linux-arm64"].update(size=129), "MANIFEST_PIN"),
    ],
)
def test_vendor_metadata_cannot_select_another_pin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mutation: Callable[[dict[str, object]], None],
    reason: str,
) -> None:
    manifest, artifact = _inputs(tmp_path, monkeypatch)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    mutation(data)
    manifest.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(builder.QualificationError, match=reason):
        builder.build_bundle(manifest, artifact, tmp_path / "out.tar.gz")
    assert not (tmp_path / "out.tar.gz").exists()


@pytest.mark.parametrize(
    "raw",
    [
        b'{"version":"2.1.292","version":"2.1.292"}',
        b'{"version":NaN}',
        b'{"version":Infinity}',
        b'{"unused":' + b"1" * 5000 + b"}",
        b"[" * 2000 + b"]" * 2000,
        b"\xff",
        b"{} trailing",
    ],
)
def test_malformed_manifest_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raw: bytes
) -> None:
    manifest, artifact = _inputs(tmp_path, monkeypatch)
    manifest.write_bytes(raw)
    with pytest.raises(builder.QualificationError, match="MANIFEST_"):
        builder.build_bundle(manifest, artifact, tmp_path / "out.tar.gz")


@pytest.mark.parametrize("which", ["manifest", "artifact"])
def test_nonregular_and_oversized_inputs_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    manifest, artifact = _inputs(tmp_path, monkeypatch)
    selected = manifest if which == "manifest" else artifact
    selected.unlink()
    selected.mkdir()
    with pytest.raises(builder.QualificationError, match="INPUT_NOT_REGULAR"):
        builder.build_bundle(manifest, artifact, tmp_path / "out.tar.gz")
    selected.rmdir()
    maximum = builder.MAX_MANIFEST_BYTES if which == "manifest" else builder.APPROVED_BYTES
    selected.write_bytes(b"x" * (maximum + 1))
    with pytest.raises(builder.QualificationError, match="INPUT_SIZE"):
        builder.build_bundle(manifest, artifact, tmp_path / "out.tar.gz")


def test_changed_artifact_is_not_authenticated_by_original_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest, artifact = _inputs(tmp_path, monkeypatch)
    altered = bytearray(artifact.read_bytes())
    altered[-1] = 1
    artifact.write_bytes(altered)
    with pytest.raises(builder.QualificationError, match="ARTIFACT_PIN"):
        builder.build_bundle(manifest, artifact, tmp_path / "out.tar.gz")


@pytest.mark.parametrize("which", ["manifest", "artifact"])
def test_symlink_inputs_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    manifest, artifact = _inputs(tmp_path, monkeypatch)
    selected = manifest if which == "manifest" else artifact
    original = selected.with_suffix(".original")
    selected.rename(original)
    selected.symlink_to(original)
    with pytest.raises(builder.QualificationError, match="INPUT_NOT_REGULAR"):
        builder.build_bundle(manifest, artifact, tmp_path / "out.tar.gz")


def test_input_replacement_between_path_check_and_open_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest, artifact = _inputs(tmp_path, monkeypatch)
    replacement = tmp_path / "replacement"
    replacement.write_bytes(artifact.read_bytes())
    original_open = os.open

    def replace_before_open(path: Path, flags: int) -> int:
        if path == artifact:
            Path(replacement).replace(artifact)
        return original_open(path, flags)

    monkeypatch.setattr(os, "open", replace_before_open)
    with pytest.raises(builder.QualificationError, match="INPUT_CHANGED"):
        builder.build_bundle(manifest, artifact, tmp_path / "out.tar.gz")


@pytest.mark.parametrize(
    ("offset", "replacement", "reason"),
    [
        (0, b"BAD!", "ELF_HEADER"),
        (4, b"\x01", "ELF_HEADER"),
        (5, b"\x02", "ELF_HEADER"),
        (16, b"\x01\0", "ELF_TARGET"),
        (18, b"\x3e\0", "ELF_TARGET"),
        (20, b"\x02\0\0\0", "ELF_TARGET"),
        (52, b"\x20\0", "ELF_TARGET"),
    ],
)
def test_header_controls_even_for_matching_supplied_pin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    offset: int,
    replacement: bytes,
    reason: str,
) -> None:
    manifest, artifact = _inputs(tmp_path, monkeypatch)
    content = bytearray(artifact.read_bytes())
    content[offset : offset + len(replacement)] = replacement
    artifact.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    monkeypatch.setattr(builder, "APPROVED_SHA256", digest)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["platforms"]["linux-arm64"]["checksum"] = digest
    manifest.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(builder.QualificationError, match=reason):
        builder.build_bundle(manifest, artifact, tmp_path / "out.tar.gz")


def test_no_overwrite_and_main_has_data_free_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest, artifact = _inputs(tmp_path, monkeypatch)
    output = tmp_path / "out.tar.gz"
    args = ["--manifest", str(manifest), "--artifact", str(artifact), "--output", str(output)]
    assert builder.main(args) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "BUNDLE_BUILT_RUNTIME_OPEN"
    before = output.read_bytes()
    assert builder.main(args) == 1
    assert output.read_bytes() == before
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "INPUT_INVALID"}
    manifest.write_text('{"secret-marker":NaN}', encoding="utf-8")
    assert builder.main(args) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "MANIFEST_JSON"}


def _candidate_rows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[str, list[object]]:
    """Provider and candidate installed rows the real builder wrote for the fixture inputs."""
    manifest, artifact = _inputs(tmp_path, monkeypatch)
    output = tmp_path / "binding.tar.gz"
    builder.build_bundle(manifest, artifact, output)
    data = _read_manifest(output)
    provider, rows = data["provider"], data["candidate_installed_tree_inventory"]
    assert type(provider) is str
    assert type(rows) is list
    return provider, rows


def test_approved_pin_matches_b5_claude_spec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # B5 consumer: the L0 provider spec that renders the started path. A pin moved on one
    # side only would build a bundle the brain never starts.
    spec = brain_specs.CLAUDE_SPEC
    assert builder.APPROVED_VERSION == brain_specs.CLAUDE_VERSION_PIN == spec.version_pin
    assert (
        brain_specs.bin_dir(spec)
        == f"/data/bin/{spec.provider.value}/{builder.APPROVED_VERSION}/bin"
        == f"/data/bin/claude_cli/{builder.APPROVED_VERSION}/bin"
    )
    provider, rows = _candidate_rows(tmp_path, monkeypatch)
    assert provider == spec.provider.value
    files = [row for row in rows if type(row) is list and row[1] == "file"]
    assert [row[0] for row in files] == ["bin/" + spec.binary_name]
    install_root = PurePosixPath(brain_specs.bin_dir(spec)).parent
    assert brain_specs.binary_path(spec) == str(install_root / str(files[0][0]))


def test_candidate_install_matches_safebox_decider_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # SAFE_BOX consumer (brain AMENDMENT 6): the packaged table attestd/runtime.py reads
    # as <package>/attestd/data/deciders.toml and parses with load_profiles. The unpublished
    # tree pin is deliberately not asserted here.
    packaged = Path(trader_safebox.__file__).parent / "attestd/data/deciders.toml"
    table = spawn_profile.load_profiles(packaged.read_bytes())
    profiles = [profile for profile in table.profiles if profile.provider == "claude_cli"]
    assert len(profiles) == 1
    profile = profiles[0]
    # Compared before the build: a moved pin must fail here, not as a builder refusal.
    assert profile.version == builder.APPROVED_VERSION
    provider, rows = _candidate_rows(tmp_path, monkeypatch)
    assert provider == profile.provider
    install_root = PurePosixPath("/data/bin") / profile.provider / profile.version
    member = PurePosixPath(profile.binary).relative_to(install_root).as_posix()
    assert rows == [
        ["bin", "dir", 0o755, 0, None],
        [member, "file", 0o555, len(_elf()), hashlib.sha256(_elf()).hexdigest()],
    ]


def _admitted_tree_file_modes() -> frozenset[int]:
    """File modes IMAGE brain_root_policy.tree_sha256 admits, read from its source (no import:
    the module needs fcntl). The one ``mode in {...}`` set literal of that function."""
    source = Path(__file__).resolve().parents[3] / "deploy/router/brain_root_policy.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    functions = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "tree_sha256"
    ]
    assert len(functions) == 1
    sets = [
        node.comparators[0]
        for node in ast.walk(functions[0])
        if isinstance(node, ast.Compare)
        and isinstance(node.left, ast.Name)
        and node.left.id == "mode"
        and isinstance(node.ops[0], ast.In)
        and isinstance(node.comparators[0], ast.Set)
    ]
    assert len(sets) == 1
    modes = frozenset(ast.literal_eval(sets[0]))
    assert all(type(mode) is int for mode in modes)
    return modes


def test_logical_inventory_mode_is_the_installed_admitted_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # trader.cli-tree.v1 has no consumer outside builder/verifier; its file mode means the
    # mode after installation, which must be one the IMAGE tree measurement accepts.
    admitted = _admitted_tree_file_modes()
    assert admitted == {0o444, 0o555}
    manifest, artifact = _inputs(tmp_path, monkeypatch)
    output = tmp_path / "modes.tar.gz"
    builder.build_bundle(manifest, artifact, output)
    data = _read_manifest(output)
    inventory = data["tree_inventory"]
    candidate = data["candidate_installed_tree_inventory"]
    assert type(inventory) is list
    assert type(candidate) is list
    files = [row for row in candidate if type(row) is list and row[1] == "file"]
    assert [row["path"] for row in inventory] == [row[0] for row in files] == ["bin/claude"]
    modes = [int(row["mode"], 8) for row in inventory]
    assert modes == [row[2] for row in files] == [builder.INSTALLED_FILE_MODE] == [0o555]
    assert set(modes) <= admitted
