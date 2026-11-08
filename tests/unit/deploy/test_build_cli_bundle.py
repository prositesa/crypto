# Deployment tests retain namespace imports without a package initializer.
# ruff: noqa: INP001
"""Deterministic agy CLI bundles reuse strict qualification and make no runtime claim."""

import gzip
import hashlib
import io
import json
import struct
import tarfile
from pathlib import Path

import pytest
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
from scripts.qualify_agy_artifact import QualificationError

VERSION = "9.9.9"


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
    assert bundle_manifest["archive_sha256"] == hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert bundle_manifest["archive_bytes"] == artifact.stat().st_size
    assert bundle_manifest["executed"] is False
    assert bundle_manifest["installed"] is False
    assert bundled_artifact == artifact.read_bytes()
    inventory = bundle_manifest["tree_inventory"]
    assert bundle_manifest["tree_format"] == TREE_FORMAT
    assert bundle_manifest["tree_sha256"] == tree_sha256(inventory)
    assert second_report["tree_sha256"] == bundle_manifest["tree_sha256"]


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
    assert metadata["installed_tree_inventory"] == [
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
    assert metadata["installed_tree_sha256"] == report["installed_tree_sha256"] == expected
    assert installed_tree_sha256(metadata["tree_inventory"]) == expected
    assert metadata["tree_sha256"] != expected
    assert metadata["tree_format"] == "trader.cli-tree.v1"
    assert metadata["installed"] is False
    assert metadata["executed"] is False
    assert bundled == artifact.read_bytes()


@pytest.mark.parametrize("change", ["path", "mode", "additional_file"])
def test_installation_candidate_refuses_a_layout_not_produced_by_qualify(change: str) -> None:
    rows: list[dict[str, object]] = [
        {"path": "bin/agy", "bytes": 64, "mode": "0755", "sha256": "a" * 64}
    ]
    if change == "path":
        rows[0]["path"] = "bin/other"
    elif change == "mode":
        rows[0]["mode"] = "0644"
    else:
        rows.append({**rows[0], "path": "bin/extra"})
    with pytest.raises(QualificationError, match="INSTALLED_TREE_LAYOUT"):
        installed_tree_sha256(rows)
