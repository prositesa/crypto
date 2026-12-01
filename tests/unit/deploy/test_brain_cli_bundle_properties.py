# ruff: noqa: INP001 - standalone deploy-test namespace, no new package marker.
"""Bounded byte properties for the IMAGE verifier; synthetic approvals only.

No binary is installed or executed. Codec assertions use an independent stdlib
decoder and the exact approved synthetic USTAR bytes.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import struct
import tarfile
import zlib
from dataclasses import replace
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple

import pytest
from deploy.router import brain_cli_install as install
from hypothesis import given, settings
from hypothesis import strategies as st
from scripts.deploy import build_pinned_cli_bundle as builder

if TYPE_CHECKING:
    from pathlib import Path

_ROOT_REFUSALS = frozenset(
    {
        "BUNDLE_INPUT",
        "BUNDLE_NOT_APPROVED",
        "BUNDLE_SIZE",
        "GZIP_ENVELOPE",
        "GZIP_INVALID",
        "GZIP_TRUNCATED",
        "GZIP_SECOND_MEMBER",
        "GZIP_TRAILING_BYTES",
        "TAR_SIZE",
        "TAR_DIGEST",
        "TAR_TRUNCATED",
        "TAR_HEADER",
        "TAR_NOT_USTAR",
        "TAR_MEMBER_TYPE",
        "TAR_MEMBER_META",
        "TAR_MEMBER_SET",
        "TAR_TRAILING_DATA",
        "ARTIFACT_SIZE",
        "ARTIFACT_DIGEST",
        "ELF_HEADER",
        "ELF_TARGET",
        "MANIFEST_INVALID",
        "MANIFEST_BINDING",
    }
)

PROVIDER = "claude_cli"
VERSION = "2.1.292"


class Bundle(NamedTuple):
    data: bytes
    archive: bytes
    content: bytes
    path: Path
    row: install.ApprovedBundle


@pytest.fixture
def bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bundle:
    content = bytearray(128)
    content[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", content, 16, 3, 183, 1)
    struct.pack_into("<H", content, 52, 64)
    artifact = bytes(content)
    digest = hashlib.sha256(artifact).hexdigest()
    monkeypatch.setattr(builder, "CLAUDE_ARTIFACT_BYTES", len(artifact))
    monkeypatch.setattr(builder, "CLAUDE_ARTIFACT_SHA256", digest)
    vendor = tmp_path / "vendor.json"
    vendor.write_text(
        json.dumps(
            {
                "version": VERSION,
                "platforms": {
                    "linux-arm64": {"binary": "claude", "checksum": digest, "size": len(artifact)}
                },
            }
        ),
        encoding="utf-8",
    )
    binary = tmp_path / "claude"
    binary.write_bytes(artifact)
    path = tmp_path / "bundle.tar.gz"
    report = builder.build_bundle(PROVIDER, binary, path, source_manifest=vendor)
    size, tar_digest, tree = (
        report[key] for key in ("tar_bytes", "tar_sha256", "candidate_installed_tree_sha256")
    )
    assert type(size) is int
    assert type(tar_digest) is str
    assert type(tree) is str
    row = install.ApprovedBundle(
        builder.CLAUDE_ARTIFACT_MEMBER, "claude", len(artifact), digest, size, tar_digest, tree
    )
    monkeypatch.setattr(install, "_APPROVED", MappingProxyType({(PROVIDER, VERSION): row}))
    data = path.read_bytes()
    return Bundle(data, gzip.decompress(data), artifact, path, row)


def _root_outcome(data: bytes) -> tuple[str, object]:
    try:
        result = install.verify_bundle(data, PROVIDER, VERSION)
    except install.CliInstallError as exc:
        code, arguments, residue = str(exc), exc.args, exc.residue
    else:
        assert type(result) is install.VerifiedBundle
        return "VERIFIED", result
    assert code in _ROOT_REFUSALS
    assert code in install.REFUSALS
    assert arguments == (code,)
    assert residue == ()
    return "REFUSED", code


def _is_exact_gzip_tar(data: bytes, approved_tar: bytes) -> bool:
    if not data.startswith(b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"):
        return False
    member = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        actual = member.decompress(data, len(approved_tar) + 1)
    except zlib.error:
        return False
    return (
        member.eof
        and not member.unused_data
        and not member.unconsumed_tail
        and actual == approved_tar
    )


def _encode(archive: bytes, level: int) -> bytes:
    compressor = zlib.compressobj(level, zlib.DEFLATED, -zlib.MAX_WBITS)
    payload = compressor.compress(archive) + compressor.flush()
    return install.GZIP_HEADER + payload + struct.pack("<II", zlib.crc32(archive), len(archive))


def _manifest_archive(bundle: Bundle, raw: bytes) -> bytes:
    output = io.BytesIO()
    with (
        tarfile.open(fileobj=io.BytesIO(bundle.archive), mode="r:") as source,
        tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as target,
    ):
        for entry in source.getmembers():
            stream = source.extractfile(entry)
            assert stream is not None
            content = stream.read()
            if entry.name == builder.MANIFEST_MEMBER:
                content = raw
                entry.size = len(content)
            target.addfile(entry, io.BytesIO(content))
    return output.getvalue()


def test_property_root_untrusted_bytes_are_closed_and_deterministic(bundle: Bundle) -> None:
    @settings(max_examples=150, deadline=None)
    @given(raw=st.one_of(st.binary(max_size=4096), st.just(bundle.data)))
    def check(raw: bytes) -> None:
        first = _root_outcome(raw)
        assert _root_outcome(raw) == first
        if first[0] == "VERIFIED":
            assert first[1] == install.VerifiedBundle(
                PROVIDER, VERSION, bundle.row.tar_sha256, bundle.content
            )

    check()


def test_property_root_arbitrary_tar_has_closed_outcomes_under_a_synthetic_pin(
    bundle: Bundle, monkeypatch: pytest.MonkeyPatch
) -> None:
    @settings(max_examples=150, deadline=None)
    @given(archive=st.binary(max_size=4096))
    def check(archive: bytes) -> None:
        row = replace(
            bundle.row, tar_bytes=len(archive), tar_sha256=hashlib.sha256(archive).hexdigest()
        )
        with monkeypatch.context() as patch:
            patch.setattr(install, "_APPROVED", MappingProxyType({(PROVIDER, VERSION): row}))
            payload = _encode(archive, 9)
            first = _root_outcome(payload)
            assert _root_outcome(payload) == first

    check()


def test_property_root_arbitrary_manifest_reaches_json_with_synthetic_pin(
    bundle: Bundle, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The IMAGE pin is deliberately a per-example synthetic pin to reach _binding.
    # This property proves parser totality only, never authorization or offline parity.
    @settings(max_examples=150, deadline=None)
    @given(raw=st.binary(max_size=4096))
    def check(raw: bytes) -> None:
        archive = _manifest_archive(bundle, raw)
        row = replace(
            bundle.row, tar_bytes=len(archive), tar_sha256=hashlib.sha256(archive).hexdigest()
        )
        with monkeypatch.context() as patch:
            patch.setattr(install, "_APPROVED", MappingProxyType({(PROVIDER, VERSION): row}))
            payload = _encode(archive, 9)
            first = _root_outcome(payload)
            assert _root_outcome(payload) == first

    check()


def test_property_root_accepts_the_same_approved_tar_without_suffix(bundle: Bundle) -> None:
    @settings(max_examples=40, deadline=None)
    @given(level=st.integers(min_value=0, max_value=9), suffix=st.binary(max_size=80))
    def check(level: int, suffix: bytes) -> None:
        payload = _encode(bundle.archive, level) + suffix
        path = bundle.path.with_name("differential.tar.gz")
        path.write_bytes(payload)
        names = sorted(item.name for item in path.parent.iterdir())
        root = _root_outcome(payload)
        assert (
            (root[0] == "VERIFIED") == _is_exact_gzip_tar(payload, bundle.archive) == (not suffix)
        )
        assert _root_outcome(payload) == root
        assert path.read_bytes() == payload
        assert sorted(item.name for item in path.parent.iterdir()) == names

    check()


def test_property_root_accepts_edits_only_for_the_same_approved_tar(bundle: Bundle) -> None:
    @settings(max_examples=150, deadline=None)
    @given(index=st.integers(min_value=0), mask=st.integers(min_value=1, max_value=255))
    def check(index: int, mask: int) -> None:
        changed = bytearray(bundle.data)
        changed[index % len(changed)] ^= mask
        payload = bytes(changed)
        path = bundle.path.with_name("edited.tar.gz")
        path.write_bytes(payload)
        root = _root_outcome(payload)
        assert _root_outcome(payload) == root
        # Deflate changes may preserve the exact tar; compare the approved bytes rather
        # than assuming every compressed bit is semantically significant.
        assert (root[0] == "VERIFIED") == _is_exact_gzip_tar(payload, bundle.archive)
        assert path.read_bytes() == payload

    check()


def test_original_contract_constants_are_literal_pinned() -> None:
    """Keep fixture values independent of the subject code under test."""
    assert builder.CLAUDE_ARTIFACT_MEMBER == "artifact/claude_linux_arm64"
    assert builder.MANIFEST_MEMBER == "manifest.json"
    assert (
        frozenset(
            {
                "MANIFEST_BINDING",
                "TAR_TRUNCATED",
                "ELF_TARGET",
                "INTAKE_FILE",
                "TAR_TRAILING_DATA",
                "INTAKE_SIZE",
                "INTAKE_CHANGED",
                "TAR_HEADER",
                "INTAKE_IO",
                "TAR_MEMBER_META",
                "LIST_PARENT",
                "INSTALL_BUSY",
                "INSTALL_IO",
                "INTAKE_PARENT",
                "TAR_SIZE",
                "INSTALL_TARGET_DIFFERS",
                "BUNDLE_INPUT",
                "ARTIFACT_SIZE",
                "INTAKE_DIGEST",
                "GZIP_TRUNCATED",
                "INSTALL_NOT_ROOT",
                "BUNDLE_SIZE",
                "TAR_DIGEST",
                "ELF_HEADER",
                "INSTALL_TARGET_RACE",
                "TAR_MEMBER_SET",
                "ARTIFACT_DIGEST",
                "GZIP_INVALID",
                "INSTALL_TREE_DIGEST",
                "GZIP_SECOND_MEMBER",
                "INSTALL_PARENT",
                "GZIP_TRAILING_BYTES",
                "MANIFEST_INVALID",
                "INTAKE_RECORD",
                "TAR_MEMBER_TYPE",
                "INTAKE_BYTES",
                "BUNDLE_NOT_APPROVED",
                "GZIP_ENVELOPE",
                "TAR_NOT_USTAR",
            }
        )
        == install.REFUSALS
    )
