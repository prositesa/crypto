# ruff: noqa: INP001 - deployment tests retain their existing namespace.
"""Read-only Grok candidate verification, using independently packed synthetic npm bytes.

The healthy archive and manifest below are built from literals and hashlib, without a call
to either production manifest or envelope serializer. The real builder must match that
archive before the reader is tested. Mutations exercise the reader's real input, and two
source mutants prove the canonical-header and unknown-decoded-binary controls bite.
No vendor program executes and no real artifact or credential is read.
"""

import ast
import base64
import copy
import dataclasses
import gzip
import hashlib
import io
import json
import os
import sys
import tarfile
from pathlib import Path
from types import ModuleType
from typing import Final, NamedTuple

import pytest
from scripts.deploy import build_grok_bundle as builder
from scripts.deploy import verify_grok_bundle as verifier
from scripts.deploy.build_grok_bundle import QualificationError

WRAPPER: Final = "artifact/grok-1.0.52.tgz"
PLATFORM: Final = "artifact/grok-linux-arm64-1.0.52.tgz"
MANIFEST: Final = "manifest.json"
HEADER: Final = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
PAYLOAD: Final = b"synthetic compressed payload, never executable"
MARKERS: Final = (
    b"const CANONICAL_DIR = path.join(GROK_HOME, 'bin');",
    b"zlib.brotliDecompressSync(fs.readFileSync(brotliPath))",
    b"fs.chmodSync(tmp, 0o755)",
    b"const versionedName = `${binName}-${version}${EXE}`;",
    b"`grok${EXE}.br`",
)
UNKNOWN: Final = (
    "tree_inventory",
    "tree_sha256",
    "candidate_installed_tree_inventory",
    "candidate_installed_tree_sha256",
    "decoded_binary_bytes",
    "decoded_binary_sha256",
    "decoded_elf_header",
)
Member = tuple[str, int, bytes]


class Built(NamedTuple):
    root: Path
    path: Path
    bundle: bytes
    archive: bytes
    manifest: dict[str, object]
    wrapper: bytes
    platform: bytes


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode() + b"\n"
    )


def _package_members() -> tuple[list[Member], list[Member]]:
    wrapper = [
        ("package/bin/grok", 0o755, b"#!/usr/bin/env node\n// synthetic launcher\n"),
        ("package/bin/grok-bootstrap.js", 0o644, b"// synthetic\n"),
        ("package/bin/postinstall.js", 0o644, b"\n".join(MARKERS) + b"\n"),
        (
            "package/package.json",
            0o644,
            _json(
                {
                    "name": "@xai-official/grok",
                    "version": "1.0.52",
                    "os": ["darwin", "linux", "win32"],
                    "cpu": ["arm64", "x64"],
                    "bin": {"grok": "bin/grok"},
                    "optionalDependencies": {"@xai-official/grok-linux-arm64": "1.0.52"},
                    "scripts": {"postinstall": "node bin/postinstall.js"},
                }
            ),
        ),
        ("package/README.md", 0o644, b"synthetic wrapper\n"),
    ]
    platform = [
        ("package/bin/grok.br", 0o644, PAYLOAD),
        (
            "package/package.json",
            0o644,
            _json(
                {
                    "name": "@xai-official/grok-linux-arm64",
                    "version": "1.0.52",
                    "os": ["linux"],
                    "cpu": ["arm64"],
                }
            ),
        ),
        ("package/README.md", 0o644, b"synthetic platform\n"),
        ("package/THIRD_PARTY_NOTICES.md", 0o644, b"synthetic notices\n"),
    ]
    return wrapper, platform


def _entry(name: str, mode: int, payload: bytes, mtime: int) -> bytes:
    entry = tarfile.TarInfo(name)
    entry.mode = mode
    entry.size = len(payload)
    entry.mtime = mtime
    return entry.tobuf(tarfile.USTAR_FORMAT) + payload + bytes(-len(payload) % 512)


def _npm(members: list[Member]) -> bytes:
    tar = b"".join(_entry(name, mode, data, 499162500) for name, mode, data in members)
    return _gz(tar + bytes(1024))


def _gz(data: bytes) -> bytes:
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb", filename="", mtime=0, compresslevel=9) as stream:
        stream.write(data)
    return out.getvalue()


def _archive(wrapper: bytes, platform: bytes, manifest: bytes) -> bytes:
    rows = [(WRAPPER, wrapper), (PLATFORM, platform), (MANIFEST, manifest)]
    result = b"".join(_entry(name, 0o644, payload, 0) for name, payload in rows) + bytes(1024)
    return result + bytes(-len(result) % 10240)


def _pin(role: str, content: bytes, members: list[Member]) -> builder.NpmPin:
    package = "@xai-official/grok" + ("-linux-arm64" if role == "platform" else "")
    basename = "grok-linux-arm64" if role == "platform" else "grok"
    return builder.NpmPin(
        role=role,
        package=package,
        source_url=f"https://registry.npmjs.org/{package}/-/{basename}-1.0.52.tgz",
        artifact_member=PLATFORM if role == "platform" else WRAPPER,
        size=len(content),
        sha256=_hash(content),
        integrity="sha512-" + base64.b64encode(hashlib.sha512(content).digest()).decode(),
        census=tuple((name, mode, len(data)) for name, mode, data in members),
    )


def _package_row(pin: builder.NpmPin, members: list[Member]) -> dict[str, object]:
    return {
        "role": pin.role,
        "package": pin.package,
        "version": "1.0.52",
        "source_url": pin.source_url,
        "artifact_path": pin.artifact_member,
        "bytes": pin.size,
        "sha256": pin.sha256,
        "integrity": pin.integrity,
        "integrity_verified": True,
        "members": [
            {"path": name, "mode": f"{mode:04o}", "bytes": len(data), "sha256": _hash(data)}
            for name, mode, data in members
        ],
    }


def _manifest(
    wpin: builder.NpmPin, ppin: builder.NpmPin, wm: list[Member], pm: list[Member]
) -> dict[str, object]:
    payload = pm[0][2]
    value: dict[str, object] = {
        "format": "trader.cli-bundle.v1",
        "provider": "grok_cli",
        "version": "1.0.52",
        "platform": "linux-arm64",
        "source_url": ppin.source_url,
        "source_manifest_sha256": None,
        "artifact_path": PLATFORM,
        "artifact_format": "npm-tgz",
        "artifact_bytes": ppin.size,
        "artifact_sha256": ppin.sha256,
        "vendor_sha256": None,
        "tree_format": "trader.cli-tree.v1",
        "installed_tree_format": "brain.cli.tree.v1",
        "installed_tree_measured": False,
        "qualification": "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN",
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "npm_packages": [_package_row(wpin, wm), _package_row(ppin, pm)],
        "vendor_install_contract": {
            "lifecycle_script": "postinstall",
            "command": "node bin/postinstall.js",
            "script_member": "package/bin/postinstall.js",
            "payload_member": "package/bin/grok.br",
            "payload_encoding": "brotli",
            "decoder": "node zlib.brotliDecompressSync",
            "destination": "GROK_HOME/bin/grok-1.0.52",
            "destination_mode": "0755",
            "decoded_binary_in_tarballs": False,
            "wrapper_launcher": "package/bin/grok",
            "wrapper_launcher_kind": "node",
            "wrapper_launcher_used": False,
        },
        "payload_member": "package/bin/grok.br",
        "payload_encoding": "brotli",
        "payload_bytes": len(payload),
        "payload_sha256": _hash(payload),
        "decoded_binary_measured": False,
        "installable": False,
        "open_reason": "DECODED_BINARY_UNPINNED",
        "install_plan": {
            "kind": "DATA_ONLY",
            "provider": "grok_cli",
            "binary_name": "grok",
            "bin_dir": "/data/bin/grok_cli/1.0.52/bin",
            "target": "/data/bin/grok_cli/1.0.52/bin/grok",
            "mode": "0555",
            "source": "decoded package/bin/grok.br",
            "sha256": None,
        },
    }
    value.update(dict.fromkeys(UNKNOWN))
    return value


@pytest.fixture
def built(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Built:
    wm, pm = _package_members()
    wrapper, platform = _npm(wm), _npm(pm)
    wpin, ppin = _pin("wrapper", wrapper, wm), _pin("platform", platform, pm)
    monkeypatch.setattr(builder, "WRAPPER_PIN", wpin)
    monkeypatch.setattr(builder, "PLATFORM_PIN", ppin)
    monkeypatch.setattr(builder, "PAYLOAD_SHA256", _hash(PAYLOAD))
    manifest = _manifest(wpin, ppin, wm, pm)
    archive = _archive(wrapper, platform, _json(manifest))
    bundle = _gz(archive)
    path = tmp_path / "independent.bundle"
    path.write_bytes(bundle)
    return Built(tmp_path, path, bundle, archive, manifest, wrapper, platform)


def _write(built: Built, content: bytes) -> Path:
    path = built.root / "mutated.bundle"
    path.write_bytes(content)
    return path


def _refused(path: Path, reason: str) -> None:
    with pytest.raises(QualificationError, match=f"^{reason}$"):
        verifier.verify_bundle(path)


def test_independent_fixture_matches_real_builder_and_verifies(built: Built) -> None:
    """Mutant: GNU tar producer or nonzero gzip mtime disagrees with these independent bytes."""
    wpath, ppath = built.root / "wrapper.tgz", built.root / "platform.tgz"
    wpath.write_bytes(built.wrapper)
    ppath.write_bytes(built.platform)
    produced = built.root / "produced.bundle"
    builder.build_bundle(wpath, ppath, produced)
    assert produced.read_bytes() == built.bundle
    before = {p.name: p.read_bytes() for p in built.root.iterdir()}
    report = verifier.verify_bundle(built.path)
    assert report == {
        "status": "BUNDLE_CANDIDATE_VERIFIED_NOT_INSTALLABLE",
        "format": "trader.cli-bundle.v1",
        "provider": "grok_cli",
        "version": "1.0.52",
        "bundle_bytes": len(built.bundle),
        "bundle_sha256": _hash(built.bundle),
        "tar_bytes": len(built.archive),
        "tar_sha256": _hash(built.archive),
        "artifact_bytes": len(built.platform),
        "artifact_sha256": _hash(built.platform),
        "payload_bytes": len(PAYLOAD),
        "payload_sha256": _hash(PAYLOAD),
        "payload_encoding": "brotli",
        "tree_sha256": None,
        "candidate_installed_tree_sha256": None,
        "installed_tree_format": "brain.cli.tree.v1",
        "installed_tree_measured": False,
        "decoded_binary_measured": False,
        "installable": False,
        "open_reason": "DECODED_BINARY_UNPINNED",
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "install_plan": built.manifest["install_plan"],
    }
    assert {p.name: p.read_bytes() for p in built.root.iterdir()} == before
    assert verifier.STATUS == "BUNDLE_CANDIDATE_VERIFIED_NOT_INSTALLABLE"
    assert verifier.GZIP_HEADER == HEADER
    assert verifier.MANIFEST_NAME == MANIFEST
    assert verifier.MANIFEST_BYTES == 65536
    assert verifier.BLOCK == 512
    assert verifier.RECORD == 10240
    assert verifier.BUNDLE_MARGIN == 1048576
    assert verifier.NAME_BYTES == 100
    assert verifier._tar_limit() == len(built.wrapper) + len(built.platform) + 65536 + 20480


@pytest.mark.parametrize("index", range(10))
def test_fixed_gzip_header_every_byte(built: Built, index: int) -> None:
    """Mutant: ignoring the fixed gzip header accepts this byte change."""
    changed = bytearray(built.bundle)
    changed[index] ^= 1
    _refused(_write(built, bytes(changed)), "GZIP_ENVELOPE")


@pytest.mark.parametrize(
    ("kind", "reason"),
    [
        ("truncated", "GZIP_TRUNCATED"),
        ("crc", "GZIP_INVALID"),
        ("trailing", "GZIP_TRAILING_BYTES"),
        ("second", "GZIP_TRAILING_BYTES"),
    ],
)
def test_gzip_integrity_and_single_member(built: Built, kind: str, reason: str) -> None:
    """Mutant: ignoring decoder EOF, CRC or unused_data admits the corresponding input."""
    if kind == "truncated":
        changed = built.bundle[:-5]
    elif kind == "crc":
        changed = built.bundle[:-8] + bytes([built.bundle[-8] ^ 1]) + built.bundle[-7:]
    elif kind == "trailing":
        changed = built.bundle + b"tail"
    else:
        changed = built.bundle + _gz(b"second")
    _refused(_write(built, changed), reason)


def _checksum(archive: bytearray, offset: int = 0) -> None:
    archive[offset + 148 : offset + 156] = b"        "
    checksum = sum(archive[offset : offset + 512])
    archive[offset + 148 : offset + 156] = f"{checksum:06o}\0 ".encode()


@pytest.mark.parametrize(
    ("offset", "value"),
    [
        (0, b"../outside"),
        (100, b"0000755\0"),
        (108, b"0000001\0"),
        (116, b"0000001\0"),
        (136, b"00000000001\0"),
        (156, b"2"),
        (156, b"x"),
        (156, b"5"),
        (157, b"target"),
        (257, b"ustar  \0"),
        (265, b"root"),
        (329, b"0000001\0"),
        (345, b"prefix"),
        (500, b"x"),
    ],
)
def test_every_tar_metadata_field_is_canonical(built: Built, offset: int, value: bytes) -> None:
    """Mutant: removing canonical-header equality accepts well-checksummed metadata changes."""
    changed = bytearray(built.archive)
    changed[offset : offset + len(value)] = value
    _checksum(changed)
    _refused(_write(built, _gz(bytes(changed))), "TAR_CANONICAL_HEADER")


def test_padding_is_zero(built: Built) -> None:
    """Mutant: removing the padding check accepts bytes the vendor archive never contains."""
    changed = bytearray(built.archive)
    changed[512 + len(built.wrapper)] = 1
    _refused(_write(built, _gz(bytes(changed))), "TAR_PADDING")


@pytest.mark.parametrize(
    ("kind", "reason"),
    [
        ("missing-block", "TAR_RECORD"),
        ("extra-record", "TAR_TRAILER"),
        ("nonzero-tail", "TAR_TRAILER"),
        ("duplicate-member", "TAR_CANONICAL_HEADER"),
    ],
)
def test_exact_tar_extent_and_members(built: Built, kind: str, reason: str) -> None:
    """Mutant: lenient tar readers accept extra members, arbitrary zero tails or partial records."""
    changed = built.archive
    if kind == "missing-block":
        changed = changed[:-512]
    elif kind == "extra-record":
        changed += bytes(10240)
    elif kind == "nonzero-tail":
        changed = changed[:-1] + b"x"
    else:
        data = bytearray(changed)
        second = 512 + len(built.wrapper) + (-len(built.wrapper) % 512)
        data[second : second + 100] = WRAPPER.encode().ljust(100, b"\0")
        _checksum(data, second)
        changed = bytes(data)
    _refused(_write(built, _gz(changed)), reason)


def _manifest_input(built: Built, value: object) -> Path:
    raw = value if isinstance(value, bytes) else _json(value)
    return _write(built, _gz(_archive(built.wrapper, built.platform, raw)))


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("provider", "claude_cli", "MANIFEST_MISMATCH"),
        ("version", "1.0.53", "MANIFEST_MISMATCH"),
        ("artifact_bytes", 1, "MANIFEST_MISMATCH"),
        ("artifact_sha256", "0" * 64, "MANIFEST_MISMATCH"),
        ("payload_sha256", "0" * 64, "MANIFEST_MISMATCH"),
        ("source_url", "https://invalid.invalid/grok", "MANIFEST_MISMATCH"),
        ("executed", 0, "MANIFEST_MISMATCH"),
        ("installed", True, "MANIFEST_MISMATCH"),
        ("installable", True, "DECODED_BINARY_STATE"),
        ("decoded_binary_measured", 0, "DECODED_BINARY_STATE"),
        ("installed_tree_measured", True, "DECODED_BINARY_STATE"),
        ("open_reason", None, "MANIFEST_MISMATCH"),
    ],
)
def test_manifest_does_not_supply_its_own_trust(
    built: Built, field: str, value: object, reason: str
) -> None:
    """Mutant: trusting carried fields or Python == lets a false pin or JSON type through."""
    changed = copy.deepcopy(built.manifest)
    changed[field] = value
    _refused(_manifest_input(built, changed), reason)


@pytest.mark.parametrize("field", UNKNOWN)
def test_every_unmeasured_field_stays_null(built: Built, field: str) -> None:
    """Mutant: skipping the decoded-state guard and comparison admits invented measurements."""
    changed = copy.deepcopy(built.manifest)
    changed[field] = "0" * 64
    _refused(_manifest_input(built, changed), "DIGEST_WITHOUT_MEASUREMENT")


@pytest.mark.parametrize(
    ("kind", "reason"),
    [
        ("duplicate", "MANIFEST_DUPLICATE_KEY"),
        ("pretty", "MANIFEST_NOT_CANONICAL"),
        ("nan", "MANIFEST_NONFINITE"),
        ("overflow", "MANIFEST_JSON"),
        ("array", "MANIFEST_SHAPE"),
        ("unknown", "MANIFEST_FIELDS"),
        ("missing", "MANIFEST_FIELDS"),
        ("invalid", "MANIFEST_JSON"),
        ("oversized", "TAR_MEMBER_SIZE"),
    ],
)
def test_manifest_closed_json_contract(built: Built, kind: str, reason: str) -> None:
    """Mutant: lenient JSON or manifest sizing bypasses the named rejection."""
    if kind == "duplicate":
        raw = b'{"provider":"grok_cli",' + _json(built.manifest)[1:]
    elif kind == "pretty":
        raw = json.dumps(built.manifest, indent=2).encode()
    elif kind in {"nan", "overflow"}:
        raw = b'{"x":' + (b"NaN" if kind == "nan" else b"1e99999") + b"}"
    elif kind == "array":
        raw = b"[]\n"
    elif kind in {"unknown", "missing"}:
        changed = copy.deepcopy(built.manifest)
        if kind == "unknown":
            changed["extra"] = False
        else:
            del changed["executed"]
        raw = _json(changed)
    elif kind == "invalid":
        raw = b"\xff"
    else:
        raw = bytes(65537)
    _refused(_manifest_input(built, raw), reason)


def test_nested_plan_and_package_inventory_are_bound(built: Built) -> None:
    """Mutant: top-level-only comparison admits a changed installation target or member pin."""
    changed = copy.deepcopy(built.manifest)
    plan = changed["install_plan"]
    assert isinstance(plan, dict)
    plan["target"] = "/data/bin/elsewhere"
    _refused(_manifest_input(built, changed), "MANIFEST_MISMATCH")
    changed = copy.deepcopy(built.manifest)
    packages = changed["npm_packages"]
    assert isinstance(packages, list)
    packages[0]["members"][0]["sha256"] = "0" * 64
    _refused(_manifest_input(built, changed), "MANIFEST_MISMATCH")


def test_embedded_artifact_bytes_and_vendor_sri_are_rechecked(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutant: omitting either hash lets corrupted or incorrectly pinned vendor bytes pass."""
    changed = bytearray(built.wrapper)
    changed[-9] ^= 1
    path = _write(built, _gz(_archive(bytes(changed), built.platform, _json(built.manifest))))
    _refused(path, "ARTIFACT_SHA256")
    monkeypatch.setattr(
        builder,
        "WRAPPER_PIN",
        dataclasses.replace(
            builder.WRAPPER_PIN, integrity="sha512-" + base64.b64encode(bytes(64)).decode()
        ),
    )
    _refused(built.path, "SRI_MISMATCH")


def test_requalified_vendor_archive_rejects_bad_package_facts(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutant: skipping the wrapper package validation accepts a correctly repinned bad bin."""
    wm, pm = _package_members()
    package = json.loads(wm[3][2])
    package["bin"] = {"grok": "bin/other"}
    wm[3] = ("package/package.json", 0o644, _json(package))
    changed = _npm(wm)
    wpin = _pin("wrapper", changed, wm)
    monkeypatch.setattr(builder, "WRAPPER_PIN", wpin)
    manifest = _manifest(wpin, builder.PLATFORM_PIN, wm, pm)
    path = _write(built, _gz(_archive(changed, built.platform, _json(manifest))))
    _refused(path, "PACKAGE_BIN")


def test_payload_pin_is_checked_after_vendor_envelope(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutant: skipping the vendor contract admits a payload despite a false trusted pin."""
    monkeypatch.setattr(builder, "PAYLOAD_SHA256", "0" * 64)
    _refused(built.path, "PAYLOAD_PIN")


def test_input_shapes_never_block_or_follow_links(built: Built) -> None:
    """Mutant: opening before rejecting input shape can block on FIFO or follow a symlink."""
    link = built.root / "link"
    link.symlink_to(built.path)
    fifo = built.root / "fifo"
    os.mkfifo(fifo)
    for path in (link, fifo, built.root):
        _refused(path, "INPUT_NOT_REGULAR")
    empty = built.root / "empty"
    empty.write_bytes(b"")
    _refused(empty, "INPUT_SIZE")
    large = built.root / "large"
    with large.open("wb") as stream:
        stream.truncate(len(built.wrapper) + len(built.platform) + 65536 + 20480 + 1048576 + 4096)
    _refused(large, "INPUT_SIZE")


def test_opened_inode_must_be_the_original(built: Built, monkeypatch: pytest.MonkeyPatch) -> None:
    """Mutant: ignoring descriptor/path identity accepts a replacement after lstat."""
    original_open = os.open
    replacement = built.root / "replacement"
    replacement.write_bytes(built.bundle)

    def replaced(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        replacement.replace(built.path)
        return original_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", replaced)
    _refused(built.path, "INPUT_CHANGED")


def test_input_changed_during_read_is_refused(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutant: ignoring final descriptor size and path rejects no in-place append."""
    original_fstat = os.fstat
    calls = 0

    def appended(fd: int) -> os.stat_result:
        nonlocal calls
        calls += 1
        if calls == 2:
            with built.path.open("ab") as stream:
                stream.write(b"changed")
        return original_fstat(fd)

    monkeypatch.setattr(os, "fstat", appended)
    _refused(built.path, "INPUT_CHANGED")


def test_inflated_input_bound_is_enforced(built: Built) -> None:
    """Mutant: omitting the decompressed bound accepts a highly compressible oversized tar."""
    limit = len(built.wrapper) + len(built.platform) + 65536 + 20480
    _refused(_write(built, _gz(bytes(limit + 1))), "TAR_SIZE")


def _mutant(source: str, name: str) -> ModuleType:
    module = ModuleType(name)
    module.__file__ = verifier.__file__
    module.__package__ = "scripts.deploy"
    sys.modules[name] = module
    exec(compile(ast.parse(source), verifier.__file__, "exec"), module.__dict__)  # noqa: S102
    return module


@pytest.mark.parametrize("kind", ["header", "manifest"])
def test_real_source_mutants_defeat_the_named_controls(built: Built, kind: str) -> None:
    source = Path(verifier.__file__).read_text(encoding="utf-8")
    if kind == "header":
        old = "if block != _canonical_header(name, size):"
        new = "if False:"
        changed = bytearray(built.archive)
        changed[100:108] = b"0000755\0"
        _checksum(changed)
        path = _write(built, _gz(bytes(changed)))
        reason = "TAR_CANONICAL_HEADER"
    else:
        old = "if raw != _canonical(expected):"
        new = "if False:"
        changed_manifest = copy.deepcopy(built.manifest)
        changed_manifest["executed"] = True
        path = _manifest_input(built, changed_manifest)
        reason = "MANIFEST_MISMATCH"
    assert source.count(old) == 1
    _refused(path, reason)
    name = "scripts.deploy._grok_verifier_mutant"
    module = _mutant(source.replace(old, new), name)
    try:
        result = module.verify_bundle(path)
        assert result["status"] == "BUNDLE_CANDIDATE_VERIFIED_NOT_INSTALLABLE"
    finally:
        del sys.modules[name]


def test_bundle_limit_exact_boundary_and_divisor_mutant(built: Built) -> None:
    """A doubled compressed allowance admits the first byte beyond the independent bound."""
    tar_bound = len(built.wrapper) + len(built.platform) + 65536 + 20480
    bundle_bound = tar_bound + tar_bound // 512 + 1048576
    assert verifier._bundle_limit() == bundle_bound
    boundary = built.root / "at-bound.bundle"
    too_large = built.root / "beyond-bound.bundle"
    boundary.write_bytes(bytes(bundle_bound))
    too_large.write_bytes(bytes(bundle_bound + 1))
    # An exact-bound regular file reaches the next validator; it is not a valid gzip.
    _refused(boundary, "GZIP_ENVELOPE")
    _refused(too_large, "INPUT_SIZE")
    source = Path(verifier.__file__).read_text(encoding="utf-8")
    old = "return limit + limit // BLOCK + BUNDLE_MARGIN"
    new = "return limit + limit // (BLOCK // 2) + BUNDLE_MARGIN"
    assert source.count(old) == 1
    name = "scripts.deploy._grok_verifier_bound_mutant"
    module = _mutant(source.replace(old, new), name)
    try:
        # This is the same +1 file; the increased allowance wrongly lets it reach gzip.
        with pytest.raises(QualificationError, match=r"^GZIP_ENVELOPE$"):
            module.verify_bundle(too_large)
    finally:
        del sys.modules[name]


def test_cli_success_and_failure_are_data_only(
    built: Built, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mutant: success on invalid input or echoing the path breaks the fixed refusal contract."""
    assert verifier.main(["--bundle", str(built.path)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["installable"] is False
    assert report["status"] == "BUNDLE_CANDIDATE_VERIFIED_NOT_INSTALLABLE"
    missing = built.root / "private-name-that-must-not-be-echoed"
    assert verifier.main(["--bundle", str(missing)]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "INPUT_INVALID"}
