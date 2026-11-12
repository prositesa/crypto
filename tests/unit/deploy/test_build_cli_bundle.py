# Deployment tests retain namespace imports without a package initializer.
# ruff: noqa: INP001
"""Deterministic agy CLI bundles reuse strict qualification and make no runtime claim.

Each control below names the mutant of its subject that turns it RED (AGENTS lesson 81);
the tar-identity and installed-mode controls also execute that mutant of the builder source.
"""

import ast
import gzip
import hashlib
import io
import json
import struct
import tarfile
import types
from pathlib import Path

import pytest
from scripts.deploy import build_cli_bundle as builder
from scripts.deploy.build_cli_bundle import (
    ARTIFACT_MEMBER,
    BUNDLE_FORMAT,
    INSTALLED_TREE_FORMAT,
    MANIFEST_MEMBER,
    TREE_FORMAT,
    build_bundle,
    installed_tree_sha256,
    main,
    tree_sha256,
)
from scripts.qualify_agy_artifact import QualificationError, qualify

VERSION = "9.9.9"
# The common trader.cli-bundle.v1 envelope of the Phase 7 Claude bundle, with the agy
# vendor checksum (vendor_sha512) in place of Claude's vendor_sha256.
ENVELOPE_KEYS = frozenset(
    {
        "format",
        "provider",
        "version",
        "platform",
        "source_url",
        "source_manifest_sha256",
        "artifact_path",
        "artifact_format",
        "artifact_bytes",
        "artifact_sha256",
        "vendor_sha512",
        "tree_format",
        "tree_inventory",
        "tree_sha256",
        "installed_tree_format",
        "candidate_installed_tree_inventory",
        "candidate_installed_tree_sha256",
        "installed_tree_measured",
        "qualification",
        "signature_verified",
        "executed",
        "installed",
    }
)
ROUND1_KEYS = frozenset(
    {"archive_bytes", "archive_sha256", "installed_tree_inventory", "installed_tree_sha256"}
)
REPORT_KEYS = frozenset(
    {
        "status",
        "format",
        "provider",
        "version",
        "bundle_bytes",
        "bundle_sha256",
        "tar_bytes",
        "tar_sha256",
        "tree_sha256",
        "installed_tree_format",
        "candidate_installed_tree_sha256",
        "installed_tree_measured",
        "signature_verified",
        "executed",
        "installed",
    }
)


def _input(root: Path) -> tuple[Path, Path]:
    header = bytearray(64)
    header[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", header, 16, 3, 183, 1)
    tar = io.BytesIO()
    with tarfile.open(fileobj=tar, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        entry = tarfile.TarInfo("antigravity")
        entry.size = len(header)
        entry.mode = 0o755
        archive.addfile(entry, io.BytesIO(header))
    compressed = io.BytesIO()
    with gzip.GzipFile(fileobj=compressed, mode="wb", filename="", mtime=0) as zipped:
        zipped.write(tar.getvalue())
    artifact_bytes = compressed.getvalue()
    artifact = root / "artifact.tar.gz"
    artifact.write_bytes(artifact_bytes)
    manifest = root / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "version": VERSION,
                "url": (
                    "https://storage.googleapis.com/antigravity-public/antigravity-cli/"
                    "9.9.9-test/linux-arm/cli_linux_arm64.tar.gz"
                ),
                "sha512": hashlib.sha512(artifact_bytes).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    return manifest, artifact


def _read_bundle(path: Path) -> tuple[dict[str, object], bytes]:
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        assert [member.name for member in members] == [ARTIFACT_MEMBER, MANIFEST_MEMBER]
        assert all(
            member.isfile()
            and member.mode == 0o644
            and member.mtime == 0
            and member.uid == member.gid == 0
            and member.uname == member.gname == ""
            for member in members
        )
        manifest_file = archive.extractfile(MANIFEST_MEMBER)
        artifact_file = archive.extractfile(ARTIFACT_MEMBER)
        assert manifest_file is not None
        assert artifact_file is not None
        manifest = json.loads(manifest_file.read())
        assert isinstance(manifest, dict)
        return manifest, artifact_file.read()


def _mutant_builder(original: str, replacement: str) -> types.ModuleType:
    """The repository's own builder source with exactly one literal mutation."""
    source = Path(builder.__file__).read_text(encoding="utf-8")
    assert source.count(original) == 1
    mutant = types.ModuleType("mutant_build_cli_bundle")
    exec(  # noqa: S102 - the repository's own builder source with one literal mutation.
        compile(source.replace(original, replacement), builder.__file__, "exec"),
        mutant.__dict__,
    )
    return mutant


def test_bundle_is_reproducible_and_binds_the_qualified_snapshot(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest, artifact = _input(tmp_path)
    first = tmp_path / "first.tar.gz"
    second = tmp_path / "second.tar.gz"
    assert (
        main(["--manifest", str(manifest), "--artifact", str(artifact), "--output", str(first)])
        == 0
    )
    cli_report = json.loads(capsys.readouterr().out)
    second_report = build_bundle(manifest, artifact, second)
    assert cli_report == second_report
    assert first.read_bytes() == second.read_bytes()
    assert second_report["status"] == "BUNDLE_BUILT_RUNTIME_OPEN"
    assert second_report["bundle_bytes"] == len(second.read_bytes())
    assert second_report["bundle_sha256"] == hashlib.sha256(second.read_bytes()).hexdigest()
    bundle_manifest, bundled_artifact = _read_bundle(second)
    assert bundle_manifest["format"] == BUNDLE_FORMAT
    assert bundle_manifest["provider"] == "agy_cli"
    assert bundle_manifest["version"] == VERSION
    assert bundle_manifest["vendor_sha512"] == hashlib.sha512(artifact.read_bytes()).hexdigest()
    assert bundle_manifest["artifact_sha256"] == hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert bundle_manifest["artifact_bytes"] == artifact.stat().st_size
    assert bundle_manifest["executed"] is False
    assert bundle_manifest["installed"] is False
    assert bundled_artifact == artifact.read_bytes()
    inventory = bundle_manifest["tree_inventory"]
    assert bundle_manifest["tree_format"] == TREE_FORMAT
    assert bundle_manifest["tree_sha256"] == tree_sha256(inventory)
    assert second_report["tree_sha256"] == bundle_manifest["tree_sha256"]
    # Common envelope fields of the Claude bundle; no signature or measured tree is claimed.
    assert bundle_manifest["artifact_path"] == ARTIFACT_MEMBER
    assert bundle_manifest["artifact_format"] == "tar-gz"
    assert bundle_manifest["signature_verified"] is second_report["signature_verified"] is False
    assert (
        bundle_manifest["installed_tree_measured"]
        is second_report["installed_tree_measured"]
        is False
    )
    # The two builds share the encoder-independent tar identity as well as the file bytes.
    assert cli_report["tar_sha256"] == second_report["tar_sha256"]
    assert (
        second_report["tar_sha256"]
        == hashlib.sha256(gzip.decompress(first.read_bytes())).hexdigest()
    )


def test_tree_digest_is_ordered_and_covers_every_file_field() -> None:
    rows = [
        {
            "path": "bin/agy",
            "bytes": 64,
            "mode": "0755",
            "sha256": hashlib.sha256(b"a").hexdigest(),
        },
        {
            "path": "lib/data",
            "bytes": 3,
            "mode": "0644",
            "sha256": hashlib.sha256(b"b").hexdigest(),
        },
    ]
    expected = tree_sha256(rows)
    assert tree_sha256(list(reversed(rows))) == expected
    for field in ("path", "bytes", "mode", "sha256"):
        changed = [dict(row) for row in rows]
        if field == "bytes":
            changed[0][field] = 65
        elif field == "path":
            changed[0][field] = "bin/other"
        elif field == "mode":
            changed[0][field] = "0644"
        else:
            changed[0][field] = hashlib.sha256(b"changed").hexdigest()
        assert tree_sha256(changed) != expected
    with pytest.raises(QualificationError, match="TREE_DUPLICATE_PATH"):
        tree_sha256([rows[0], rows[0]])
    with pytest.raises(QualificationError, match="TREE_ROW"):
        tree_sha256([{**rows[0], "path": "../agy"}])


def test_vendor_hash_mismatch_creates_no_bundle(tmp_path: Path) -> None:
    manifest, artifact = _input(tmp_path)
    artifact.write_bytes(artifact.read_bytes() + b"changed")
    output = tmp_path / "refused.tar.gz"
    with pytest.raises(QualificationError, match="VENDOR_HASH_MISMATCH"):
        build_bundle(manifest, artifact, output)
    assert not output.exists()


def test_an_existing_output_is_never_overwritten(tmp_path: Path) -> None:
    manifest, artifact = _input(tmp_path)
    output = tmp_path / "existing.tar.gz"
    output.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        build_bundle(manifest, artifact, output)
    assert output.read_bytes() == b"keep"


def test_bundle_has_a_separate_original_image_installation_candidate(tmp_path: Path) -> None:
    manifest, artifact = _input(tmp_path)
    output = tmp_path / "candidate.tar.gz"
    report = build_bundle(manifest, artifact, output)
    metadata, bundled = _read_bundle(output)
    assert metadata["installed_tree_format"] == INSTALLED_TREE_FORMAT == "brain.cli.tree.v1"
    assert metadata["candidate_installed_tree_inventory"] == [
        ["bin", "dir", 493, 0, None],
        [
            "bin/agy",
            "file",
            365,
            64,
            "921fd062ebe283675d4563a782931a7af3b08b48261e9a8c1ff6a0192e4ecbeb",
        ],
    ]
    # Golden of the consumed IMAGE algorithm: sorted rows, integer modes, NO trailing LF.
    expected = "8f4d752c7d481d7ffb413a4fa89cbeadb51cdaaa64b29d71dfb12afc6a91fbb6"
    assert (
        metadata["candidate_installed_tree_sha256"]
        == report["candidate_installed_tree_sha256"]
        == expected
    )
    assert installed_tree_sha256(metadata["tree_inventory"]) == expected
    assert metadata["tree_sha256"] != expected
    assert metadata["tree_format"] == "trader.cli-tree.v1"
    assert metadata["installed"] is False
    assert metadata["executed"] is False
    assert metadata["installed_tree_measured"] is report["installed_tree_measured"] is False
    assert report["installed_tree_format"] == INSTALLED_TREE_FORMAT
    assert bundled == artifact.read_bytes()


# The valid installed row: the builder's trader.cli-tree.v1 row for the qualified bin/agy.
INSTALLED_ROW: dict[str, object] = {
    "path": "bin/agy",
    "bytes": 64,
    "mode": "0555",
    "sha256": "a" * 64,
}


def test_installation_candidate_accepts_the_unchanged_installed_row() -> None:
    # Positive control of the refusal table below: the base row reaches the IMAGE digest.
    # Mutant: an _installed_inventory still requiring the archive mode 0755 refuses it (RED).
    rows = [["bin", "dir", 0o755, 0, None], ["bin/agy", "file", 0o555, 64, "a" * 64]]
    canonical = json.dumps(
        ["brain.cli.tree.v1", rows], ensure_ascii=True, separators=(",", ":")
    ).encode("ascii")
    assert installed_tree_sha256([dict(INSTALLED_ROW)]) == hashlib.sha256(canonical).hexdigest()


@pytest.mark.parametrize("change", ["path", "mode", "additional_file", "archive_mode"])
def test_installation_candidate_refuses_a_layout_not_produced_by_qualify(change: str) -> None:
    # Mutant: an _installed_inventory without the layout check accepts each changed row (RED).
    rows: list[dict[str, object]] = [dict(INSTALLED_ROW)]
    if change == "path":
        rows[0]["path"] = "bin/other"
    elif change == "mode":
        rows[0]["mode"] = "0644"
    elif change == "archive_mode":
        # The vendor archive mode is never an installed tree mode.
        rows[0]["mode"] = "0755"
    else:
        rows.append({**rows[0], "path": "bin/extra"})
    with pytest.raises(QualificationError, match="INSTALLED_TREE_LAYOUT"):
        installed_tree_sha256(rows)


@pytest.mark.parametrize("change", ["path", "installed_mode", "other_mode", "additional_file"])
def test_logical_inventory_maps_only_the_qualified_archive_row(change: str) -> None:
    archive_row: dict[str, object] = {
        "path": "bin/agy",
        "bytes": 64,
        "mode": "0755",
        "sha256": "a" * 64,
    }
    # Positive control: the qualifier's archive row maps to its installed mode, all else equal.
    # Mutant: the round-1 mapping that keeps the archive mode 0755 (this assertion RED).
    assert builder._logical_inventory([archive_row]) == [{**archive_row, "mode": "0555"}]
    rows: list[dict[str, object]] = [dict(archive_row)]
    if change == "path":
        rows[0]["path"] = "bin/other"
    elif change == "installed_mode":
        # qualify never reports 0555, so an already-mapped row is not a qualifier row.
        rows[0]["mode"] = "0555"
    elif change == "other_mode":
        rows[0]["mode"] = "0644"
    else:
        rows.append({**archive_row, "path": "bin/extra"})
    # Mutant: _logical_inventory without its layout check maps each changed row (RED).
    with pytest.raises(QualificationError, match="INSTALLED_TREE_LAYOUT"):
        builder._logical_inventory(rows)


def test_mapping_input_is_the_actual_qualifier_archive_row(tmp_path: Path) -> None:
    # The builder maps exactly what the original qualify() reports for the vendor archive.
    # Mutant: an ARCHIVE_FILE_MODE other than the qualifier's 0755 refuses every build (RED).
    manifest, artifact = _input(tmp_path)
    candidate = qualify(manifest, artifact)["candidate_inventory"]
    assert type(candidate) is list
    assert [row["mode"] for row in candidate] == [builder.ARCHIVE_FILE_MODE] == ["0755"]
    output = tmp_path / "mapped.tar.gz"
    build_bundle(manifest, artifact, output)
    metadata, _bundled = _read_bundle(output)
    assert metadata["tree_inventory"] == [{**candidate[0], "mode": "0555"}]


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


def _mode_violations(metadata: dict[str, object], admitted: frozenset[int]) -> list[str]:
    """Logical tree rows whose mode IMAGE refuses or that differ from the candidate row."""
    inventory = metadata["tree_inventory"]
    candidate = metadata["candidate_installed_tree_inventory"]
    assert type(inventory) is list
    assert type(candidate) is list
    files = {row[0]: row[2] for row in candidate if type(row) is list and row[1] == "file"}
    assert [row["path"] for row in inventory] == list(files) == ["bin/agy"]
    return [
        str(row["path"])
        for row in inventory
        if int(row["mode"], 8) not in admitted or int(row["mode"], 8) != files[row["path"]]
    ]


def test_logical_inventory_mode_is_the_installed_admitted_mode(tmp_path: Path) -> None:
    # trader.cli-tree.v1 has no consumer outside builder/verifier; its file mode means the
    # mode after installation, which must be one the IMAGE tree measurement accepts.
    admitted = _admitted_tree_file_modes()
    assert admitted == {0o444, 0o555}
    manifest, artifact = _input(tmp_path)
    output = tmp_path / "modes.tar.gz"
    build_bundle(manifest, artifact, output)
    metadata, _bundled = _read_bundle(output)
    assert _mode_violations(metadata, admitted) == []
    inventory = metadata["tree_inventory"]
    assert type(inventory) is list
    modes = [int(row["mode"], 8) for row in inventory]
    assert modes == [builder.INSTALLED_FILE_MODE] == [0o555]
    assert set(modes) <= admitted


def test_installed_mode_0755_mutant_fails_the_admitted_mode_control(tmp_path: Path) -> None:
    # Lesson 81 mutant of the producer: the builder installs bin/agy with the archive mode.
    mutant = _mutant_builder(
        "INSTALLED_FILE_MODE: Final = 0o555", "INSTALLED_FILE_MODE: Final = 0o755"
    )
    manifest, artifact = _input(tmp_path)
    output = tmp_path / "mutant.tar.gz"
    mutant.build_bundle(manifest, artifact, output)
    metadata, _bundled = _read_bundle(output)
    assert _mode_violations(metadata, _admitted_tree_file_modes()) == ["bin/agy"]


def test_report_carries_the_encoder_independent_tar_identity(tmp_path: Path) -> None:
    manifest, artifact = _input(tmp_path)
    output = tmp_path / "tar.tar.gz"
    report = build_bundle(manifest, artifact, output)
    bundle = output.read_bytes()
    archive = gzip.decompress(bundle)
    assert report["tar_bytes"] == len(archive)
    assert report["tar_sha256"] == hashlib.sha256(archive).hexdigest()
    assert report["tar_sha256"] != report["bundle_sha256"]
    # The tar is the builder's own canonical serialisation of the embedded members, and the
    # bundle is that tar inside the builder's fixed gzip envelope.
    metadata, bundled = _read_bundle(output)
    assert builder._tar_bytes(metadata, bundled) == archive
    assert builder._gzip(archive) == bundle
    assert builder._bundle_bytes(metadata, bundled) == bundle
    assert bundle[:10] == b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"


def test_builder_hashing_the_gzip_bytes_breaks_the_tar_identity(tmp_path: Path) -> None:
    # Lesson 81 mutant of the producer: the builder hashes the gzip file instead of the tar.
    mutant = _mutant_builder(
        '"tar_sha256": hashlib.sha256(archive).hexdigest(),',
        '"tar_sha256": hashlib.sha256(bundle).hexdigest(),',
    )
    manifest, artifact = _input(tmp_path)
    genuine, mutated = tmp_path / "genuine.tar.gz", tmp_path / "mutant.tar.gz"
    genuine_report = build_bundle(manifest, artifact, genuine)
    mutant_report = mutant.build_bundle(manifest, artifact, mutated)
    assert mutated.read_bytes() == genuine.read_bytes()
    archive_digest = hashlib.sha256(gzip.decompress(mutated.read_bytes())).hexdigest()
    assert genuine_report["tar_sha256"] == archive_digest
    assert mutant_report["tar_sha256"] != archive_digest


def test_manifest_and_report_use_the_common_envelope_keys(tmp_path: Path) -> None:
    # Mutant: a builder still writing a round-1 key (archive_sha256, installed_tree_sha256)
    # or omitting a common key (signature_verified) makes these set equalities RED.
    manifest, artifact = _input(tmp_path)
    output = tmp_path / "envelope.tar.gz"
    report = build_bundle(manifest, artifact, output)
    metadata, _bundled = _read_bundle(output)
    assert set(metadata) == ENVELOPE_KEYS
    assert not set(metadata) & ROUND1_KEYS
    assert set(report) == REPORT_KEYS
    assert not set(report) & ROUND1_KEYS
    for flag in ("installed_tree_measured", "signature_verified", "executed", "installed"):
        assert metadata[flag] is report[flag] is False
    assert metadata["vendor_sha512"] == hashlib.sha512(artifact.read_bytes()).hexdigest()
    assert metadata["source_manifest_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest()
    assert metadata["source_url"] == json.loads(manifest.read_text(encoding="utf-8"))["url"]
