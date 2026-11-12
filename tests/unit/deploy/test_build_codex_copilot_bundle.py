# ruff: noqa: INP001 - standalone deploy-test namespace, no new package marker.
"""Offline Codex/Copilot bundle controls; synthetic archives never qualify a native release.

Every archive here is synthetic (a 128-byte fake AArch64 ELF member in a gzip tar) and the
provider pin row is replaced with monkeypatch.setitem; the real vendor archives are never
read. Each refusal control names the one-line mutant of the subject that turns it RED.
"""

import ast
import dataclasses
import gzip
import hashlib
import io
import json
import os
import struct
import tarfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import pytest
from scripts.deploy import build_codex_copilot_bundle as builder

import trader_safebox
from trader_domain import brain_specs
from trader_domain.brain_catalog import ProviderId
from trader_safebox.attestd import spawn_profile

PROVIDER_IDS = ("codex_cli", "copilot_cli")
GZIP_HEADER = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
APPROVED = {
    "codex_cli": builder.ProviderPin(
        version="0.162.1",
        archive_name="codex-aarch64-unknown-linux-musl.tar.gz",
        archive_bytes=103_595_962,
        archive_sha256="bf3ca2719f1143b1440fbd85c149379e696c782c50ad7991f8bfcec60b2600c1",
        source_url=(
            "https://github.com/openai/codex/releases/download/rust-v0.162.1/"
            "codex-aarch64-unknown-linux-musl.tar.gz"
        ),
        member_name="codex-aarch64-unknown-linux-musl",
        member_bytes=254_866_040,
        member_sha256="071cbe8d821cf1b02b6d8ba6c8b7991b228fcb8519dcb68a37d31222bb8cabe5",
        binary_name="codex",
    ),
    "copilot_cli": builder.ProviderPin(
        version="1.0.95",
        archive_name="copilot-linux-arm64.tar.gz",
        archive_bytes=115_973_697,
        archive_sha256="4cae94d3abd15699d6a479103a9a39fb3c1dcd85a6ce191882f1902340f10f44",
        source_url=(
            "https://github.com/github/copilot-cli/releases/download/v1.0.95/"
            "copilot-linux-arm64.tar.gz"
        ),
        member_name="copilot",
        member_bytes=180_095_744,
        member_sha256="6403d0ba6c55f888dc7c745597373da690f041c94e4691b3894ce70fa27cde7a",
        binary_name="copilot",
    ),
}


def _elf(kind: int = 2) -> bytes:
    content = bytearray(128)
    content[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", content, 16, kind, 183, 1)
    struct.pack_into("<H", content, 52, 64)
    return bytes(content)


def _sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _entry(
    name: str, payload: bytes = b"", kind: bytes = tarfile.REGTYPE, linkname: str = ""
) -> tuple[tarfile.TarInfo, bytes]:
    info = tarfile.TarInfo(name)
    info.type = kind
    info.size = len(payload)
    info.mode = 0o755
    info.linkname = linkname
    return info, payload


def _tar(*entries: tuple[tarfile.TarInfo, bytes], tar_format: int = tarfile.USTAR_FORMAT) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tar_format) as archive:
        for info, payload in entries:
            archive.addfile(info, io.BytesIO(payload) if payload else None)
    return output.getvalue()


def _gz(serialised: bytes) -> bytes:
    return gzip.compress(serialised, compresslevel=9, mtime=0)


def _name(provider: str) -> str:
    return builder.PROVIDERS[provider].member_name


def _member_tar(provider: str, member: bytes | None = None) -> bytes:
    return _tar(_entry(_name(provider), _elf() if member is None else member))


def _poke(data: bytes, offset: int, value: bytes) -> bytes:
    changed = bytearray(data)
    changed[offset : offset + len(value)] = value
    return bytes(changed)


def _with_header(serialised: bytes, offset: int, value: bytes, *, checksum: bool) -> bytes:
    """Change the first tar header; recompute its checksum the way tarfile writes it."""
    block = bytearray(_poke(serialised[:512], offset, value))
    if checksum:
        block[148:156] = b" " * 8
        block[148:155] = b"%06o\x00" % sum(block)
    return bytes(block) + serialised[512:]


def _write(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    archive: bytes,
    member: bytes | None = None,
) -> Path:
    """Write one synthetic archive and point the provider's pin row at it and its member."""
    content = _elf() if member is None else member
    pin = dataclasses.replace(
        builder.PROVIDERS[provider],
        archive_bytes=len(archive),
        archive_sha256=_sha(archive),
        member_bytes=len(content),
        member_sha256=_sha(content),
    )
    monkeypatch.setitem(builder.PROVIDERS, provider, pin)
    path = tmp_path / pin.archive_name
    path.write_bytes(archive)
    return path


def _artifact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str) -> Path:
    return _write(tmp_path, monkeypatch, provider, _gz(_member_tar(provider)))


def _reason(provider: str, artifact: Path, output: Path) -> str:
    with pytest.raises(builder.QualificationError) as caught:
        builder.build_bundle(provider, artifact, output)
    return str(caught.value)


def _read(bundle: Path, artifact_path: str) -> tuple[bytes, bytes]:
    """Manifest and artifact payloads of a bundle, after checking its canonical members."""
    serialised = gzip.decompress(bundle.read_bytes())
    assert serialised[257:265] == b"ustar\x0000"
    with tarfile.open(fileobj=io.BytesIO(serialised), mode="r:") as archive:
        members = archive.getmembers()
        assert [member.name for member in members] == [artifact_path, "manifest.json"]
        payloads: list[bytes] = []
        for member in members:
            assert member.type == tarfile.REGTYPE
            assert (member.uid, member.gid, member.mtime, member.mode) == (0, 0, 0, 0o644)
            assert member.uname == member.gname == ""
            stream = archive.extractfile(member)
            assert stream is not None
            payloads.append(stream.read())
    return payloads[1], payloads[0]


def _artifact_path(provider: str) -> str:
    return "artifact/" + APPROVED[provider].archive_name


def _built_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> dict[str, object]:
    output = tmp_path / "bundle.tar.gz"
    builder.build_bundle(provider, _artifact(tmp_path, monkeypatch, provider), output)
    raw, _archive = _read(output, _artifact_path(provider))
    data = json.loads(raw)
    assert type(data) is dict
    return data


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _installed_rows(provider: str, member: bytes) -> list[list[object]]:
    return [
        ["bin", "dir", 0o755, 0, None],
        ["bin/" + APPROVED[provider].binary_name, "file", 0o555, len(member), _sha(member)],
    ]


def _image_tree_sha256(rows: list[list[object]]) -> str:
    # Exact IMAGE brain_root_policy.tree_sha256 shape: no trailing LF, integer modes, the
    # directory row included, the root omitted. Candidate DATA, never Root custody.
    canonical = json.dumps(["brain.cli.tree.v1", rows], ensure_ascii=True, separators=(",", ":"))
    return _sha(canonical.encode("ascii"))


def _expected_manifest(provider: str, archive: bytes, member: bytes) -> dict[str, object]:
    pin = APPROVED[provider]
    inventory = [
        {
            "path": "bin/" + pin.binary_name,
            "bytes": len(member),
            "mode": "0555",
            "sha256": _sha(member),
        }
    ]
    rows = _installed_rows(provider, member)
    return {
        "format": "trader.cli-bundle.v1",
        "provider": provider,
        "version": pin.version,
        "platform": "linux-arm64",
        "source_url": pin.source_url,
        "artifact_path": _artifact_path(provider),
        "artifact_format": "tar.gz-single-elf",
        "artifact_bytes": len(archive),
        "artifact_sha256": _sha(archive),
        "member_name": pin.member_name,
        "member_bytes": len(member),
        "member_sha256": _sha(member),
        "tree_format": "trader.cli-tree.v1",
        "tree_inventory": inventory,
        "tree_sha256": _sha(_canonical({"format": "trader.cli-tree.v1", "files": inventory})),
        "installed_tree_format": "brain.cli.tree.v1",
        "candidate_installed_tree_inventory": rows,
        "candidate_installed_tree_sha256": _image_tree_sha256(rows),
        "installed_tree_measured": False,
        "qualification": "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN",
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }


def _packaged_profiles() -> spawn_profile.ProfileTable:
    # The packaged table attestd/runtime.py reads as <package>/attestd/data/deciders.toml.
    packaged = Path(trader_safebox.__file__).parent / "attestd/data/deciders.toml"
    return spawn_profile.load_profiles(packaged.read_bytes())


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


# --- pins and positive behaviour -----------------------------------------------------------------


def test_provider_pins_are_the_approved_literals() -> None:
    # Mutant: change any digit, name or URL of a PROVIDERS row.
    assert builder.PROVIDERS == APPROVED
    assert list(builder.PROVIDERS) == list(PROVIDER_IDS)
    for pin in builder.PROVIDERS.values():
        assert type(pin) is builder.ProviderPin
        assert type(pin.archive_bytes) is int
        assert type(pin.member_bytes) is int
    assert builder.PLATFORM == "linux-arm64"
    assert builder.BUNDLE_FORMAT == "trader.cli-bundle.v1"
    assert builder.TREE_FORMAT == "trader.cli-tree.v1"
    assert builder.INSTALLED_TREE_FORMAT == "brain.cli.tree.v1"
    assert builder.ARTIFACT_FORMAT == "tar.gz-single-elf"
    assert builder.QUALIFICATION == "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN"
    assert builder.INSTALLED_FILE_MODE == 0o555


@pytest.mark.parametrize("provider", PROVIDER_IDS)
def test_two_builds_are_byte_identical(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    artifact = _artifact(tmp_path, monkeypatch, provider)
    archive = artifact.read_bytes()
    first, second = tmp_path / "first.tar.gz", tmp_path / "second.tar.gz"
    one = builder.build_bundle(provider, artifact, first)
    two = builder.build_bundle(provider, artifact, second)
    assert one == two
    raw = first.read_bytes()
    assert raw == second.read_bytes()
    assert raw[:10] == GZIP_HEADER
    # The encoder-independent identity is the uncompressed tar, hashed by the builder.
    serialised = gzip.decompress(raw)
    assert one["bundle_bytes"] == len(raw)
    assert one["bundle_sha256"] == _sha(raw)
    assert one["tar_bytes"] == len(serialised)
    assert one["tar_sha256"] == _sha(serialised) != one["bundle_sha256"]
    assert artifact.read_bytes() == archive


@pytest.mark.parametrize("provider", PROVIDER_IDS)
def test_bundle_keeps_the_original_archive_and_its_member_pins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    artifact = _artifact(tmp_path, monkeypatch, provider)
    archive = artifact.read_bytes()
    output = tmp_path / "bundle.tar.gz"
    report = builder.build_bundle(provider, artifact, output)
    raw, payload = _read(output, _artifact_path(provider))
    expected = _expected_manifest(provider, archive, _elf())
    # Byte-exact canonical JSON: false is never 0 and every field is closed.
    assert raw == _canonical(expected)
    assert payload == archive
    assert report == {
        "status": "BUNDLE_BUILT_RUNTIME_OPEN",
        "format": "trader.cli-bundle.v1",
        "provider": provider,
        "version": APPROVED[provider].version,
        "bundle_bytes": len(output.read_bytes()),
        "bundle_sha256": _sha(output.read_bytes()),
        "tar_bytes": len(gzip.decompress(output.read_bytes())),
        "tar_sha256": _sha(gzip.decompress(output.read_bytes())),
        "artifact_sha256": _sha(archive),
        "member_sha256": _sha(_elf()),
        "tree_sha256": expected["tree_sha256"],
        "installed_tree_format": "brain.cli.tree.v1",
        "candidate_installed_tree_sha256": expected["candidate_installed_tree_sha256"],
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }
    for flag in ("installed_tree_measured", "signature_verified", "executed", "installed"):
        assert report[flag] is False


@pytest.mark.parametrize("provider", PROVIDER_IDS)
def test_candidate_installed_tree_is_the_image_algorithm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    data = _built_manifest(tmp_path, monkeypatch, provider)
    rows = _installed_rows(provider, _elf())
    digest = _image_tree_sha256(rows)
    assert data["installed_tree_format"] == "brain.cli.tree.v1"
    assert data["candidate_installed_tree_inventory"] == rows
    assert data["candidate_installed_tree_sha256"] == digest
    assert data["installed_tree_measured"] is False
    assert data["tree_sha256"] != digest


@pytest.mark.parametrize("provider", PROVIDER_IDS)
def test_logical_inventory_mode_is_the_installed_admitted_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # trader.cli-tree.v1 file modes mean the mode after installation, which must be one the
    # IMAGE tree measurement accepts (claude r2 rule).
    admitted = _admitted_tree_file_modes()
    assert admitted == {0o444, 0o555}
    data = _built_manifest(tmp_path, monkeypatch, provider)
    inventory = data["tree_inventory"]
    candidate = data["candidate_installed_tree_inventory"]
    assert type(inventory) is list
    assert type(candidate) is list
    files = [row for row in candidate if type(row) is list and row[1] == "file"]
    binary = "bin/" + APPROVED[provider].binary_name
    assert [row["path"] for row in inventory] == [row[0] for row in files] == [binary]
    modes = [int(row["mode"], 8) for row in inventory]
    assert modes == [row[2] for row in files] == [builder.INSTALLED_FILE_MODE] == [0o555]
    assert set(modes) <= admitted


@pytest.mark.parametrize("provider", PROVIDER_IDS)
def test_qualify_reports_static_facts_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    artifact = _artifact(tmp_path, monkeypatch, provider)
    before = sorted(path.name for path in tmp_path.iterdir())
    report = builder.qualify(provider, artifact)
    pin = APPROVED[provider]
    assert report == {
        "status": "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN",
        "provider": provider,
        "version": pin.version,
        "platform": "linux-arm64",
        "source_url": pin.source_url,
        "archive_name": pin.archive_name,
        "archive_bytes": len(artifact.read_bytes()),
        "archive_sha256": _sha(artifact.read_bytes()),
        "member_name": pin.member_name,
        "member_bytes": len(_elf()),
        "member_sha256": _sha(_elf()),
        "elf": "ELF64 little-endian AArch64",
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }
    for flag in ("signature_verified", "executed", "installed"):
        assert report[flag] is False
    assert sorted(path.name for path in tmp_path.iterdir()) == before


@pytest.mark.parametrize("provider", PROVIDER_IDS)
@pytest.mark.parametrize("form", ["gnu-header", "old-regular-type", "elf-dyn"])
def test_accepted_member_forms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str, form: str
) -> None:
    # GNU tar writes the "ustar  " magic by default; typeflag NUL is the old regular file;
    # ET_DYN (3) is admitted beside ET_EXEC (2), as for the Claude binary.
    member = _elf(kind=3) if form == "elf-dyn" else _elf()
    tar_format = tarfile.GNU_FORMAT if form == "gnu-header" else tarfile.USTAR_FORMAT
    serialised = _tar(_entry(_name(provider), member), tar_format=tar_format)
    if form == "old-regular-type":
        serialised = _with_header(serialised, 156, b"\x00", checksum=True)
        assert serialised[156:157] == tarfile.AREGTYPE
    if form == "gnu-header":
        assert serialised[257:265] == b"ustar  \x00"
    artifact = _write(tmp_path, monkeypatch, provider, _gz(serialised), member)
    report = builder.qualify(provider, artifact)
    assert report["status"] == "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN"
    assert report["member_sha256"] == _sha(member)


# --- consumers: Codex is bound, Copilot stays OPEN ------------------------------------------------


def test_codex_pin_binds_to_b5_spec_and_decider_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Compared before the build: a pin moved on one side only must fail here, not as a builder
    # refusal. B5 consumer: the L0 provider spec that renders the started path.
    pin = builder.PROVIDERS["codex_cli"]
    spec = brain_specs.CODEX_SPEC
    assert spec.provider is ProviderId.CODEX_CLI
    assert pin.version == brain_specs.CODEX_VERSION_PIN == spec.version_pin
    assert pin.binary_name == spec.binary_name == "codex"
    assert brain_specs.bin_dir(spec) == f"/data/bin/codex_cli/{pin.version}/bin"
    assert brain_specs.binary_path(spec) == f"/data/bin/codex_cli/{pin.version}/bin/codex"
    # SAFE_BOX consumer (brain AMENDMENT 6); its unpublished tree pin is not asserted here.
    profiles = [row for row in _packaged_profiles().profiles if row.provider == "codex_cli"]
    assert len(profiles) == 1
    profile = profiles[0]
    assert profile.version == pin.version
    assert profile.binary == brain_specs.binary_path(spec)
    data = _built_manifest(tmp_path, monkeypatch, "codex_cli")
    assert data["provider"] == profile.provider == spec.provider.value
    assert data["version"] == profile.version
    install_root = PurePosixPath("/data/bin") / profile.provider / profile.version
    member = PurePosixPath(profile.binary).relative_to(install_root).as_posix()
    rows = data["candidate_installed_tree_inventory"]
    assert type(rows) is list
    files = [row for row in rows if type(row) is list and row[1] == "file"]
    assert [row[0] for row in files] == [member] == ["bin/codex"]
    assert str(install_root / member) == brain_specs.binary_path(spec)


def test_copilot_binding_stays_open_until_reviewed() -> None:
    # No B5 spec row and no decider profile exist for Copilot yet (B13 adds them). This test
    # fails on purpose when either appears: a review must then bind its version, binary name
    # and install path to builder.PROVIDERS["copilot_cli"], as the Codex test does.
    assert ProviderId.COPILOT_CLI.value == "copilot_cli"
    assert ProviderId.COPILOT_CLI not in brain_specs.SPECS
    with pytest.raises(ValueError, match="no provider spec for copilot_cli"):
        brain_specs.spec_of(ProviderId.COPILOT_CLI)
    assert not hasattr(brain_specs, "COPILOT_SPEC")
    assert not hasattr(brain_specs, "COPILOT_VERSION_PIN")
    assert "copilot_cli" not in [row.provider for row in _packaged_profiles().profiles]
    assert builder.PROVIDERS["copilot_cli"].binary_name == "copilot"


# --- refusal controls ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "provider", ["claude_cli", "grok_cli", "agy_cli", "kimi_cli", "", "CODEX_CLI", "codex_cli "]
)
def test_unknown_provider_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # Mutant: `pin = PROVIDERS.get(provider) or PROVIDERS["codex_cli"]` (this codex input
    # would then qualify under any name).
    artifact = _artifact(tmp_path, monkeypatch, "codex_cli")
    output = tmp_path / "out.tar.gz"
    assert _reason(provider, artifact, output) == "UNKNOWN_PROVIDER"
    with pytest.raises(builder.QualificationError) as caught:
        builder.qualify(provider, artifact)
    assert str(caught.value) == "UNKNOWN_PROVIDER"
    assert not output.exists()


@pytest.mark.parametrize("provider", PROVIDER_IDS)
def test_archive_size_must_equal_the_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    artifact = _artifact(tmp_path, monkeypatch, provider)
    archive = artifact.read_bytes()
    output = tmp_path / "out.tar.gz"
    # Mutant: `_snapshot(artifact, pin.archive_bytes + 1)` (then ARCHIVE_SIZE, not INPUT_SIZE).
    artifact.write_bytes(archive + b"\x00")
    assert _reason(provider, artifact, output) == "INPUT_SIZE"
    # Mutant: delete `if len(archive) != pin.archive_bytes: raise` (then ARCHIVE_SHA256).
    artifact.write_bytes(archive[:-1])
    assert _reason(provider, artifact, output) == "ARCHIVE_SIZE"
    assert not output.exists()


@pytest.mark.parametrize("provider", PROVIDER_IDS)
def test_archive_sha256_must_equal_the_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # Same size, still a valid gzip of the same tar: only the gzip MTIME byte differs.
    # Mutant: delete `if archive_sha256 != pin.archive_sha256: raise` (then it qualifies).
    artifact = _artifact(tmp_path, monkeypatch, provider)
    changed = _poke(artifact.read_bytes(), 4, b"\x01")
    assert gzip.decompress(changed) == _member_tar(provider)
    artifact.write_bytes(changed)
    output = tmp_path / "out.tar.gz"
    assert _reason(provider, artifact, output) == "ARCHIVE_SHA256"
    assert not output.exists()


@pytest.mark.parametrize("provider", PROVIDER_IDS)
def test_archive_sha256_is_checked_before_any_parsing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # Same size as the pinned archive, but neither the pin nor a gzip stream: all zero bytes.
    # Mutant: in _qualify, move `size, digest, head = _member(archive, pin)` above
    # `if archive_sha256 != pin.archive_sha256: raise` (then ARCHIVE_GZIP and one parser call).
    # Parsing before the size check is refused by the archive[:-1] row of the size control.
    artifact = _artifact(tmp_path, monkeypatch, provider)
    zeros = bytes(len(artifact.read_bytes()))
    original_member = builder._member
    calls: list[int] = []

    def counted_member(archive: bytes, pin: builder.ProviderPin) -> tuple[int, str, bytes]:
        calls.append(len(archive))
        return original_member(archive, pin)

    monkeypatch.setattr(builder, "_member", counted_member)
    artifact.write_bytes(zeros)
    output = tmp_path / "out.tar.gz"
    assert _reason(provider, artifact, output) == "ARCHIVE_SHA256"
    assert calls == []
    assert not output.exists()
    # The same bytes with the pin moved onto them do reach the counted parser, which refuses
    # them with the mutant's reason: the input fails the structure as well as the pin.
    _write(tmp_path, monkeypatch, provider, zeros)
    assert _reason(provider, artifact, output) == "ARCHIVE_GZIP"
    assert calls == [len(zeros)]
    assert not output.exists()


@pytest.mark.parametrize("provider", PROVIDER_IDS)
def test_member_pins_must_equal_the_measured_pins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    artifact = _artifact(tmp_path, monkeypatch, provider)
    pin = builder.PROVIDERS[provider]
    output = tmp_path / "out.tar.gz"
    # Mutant: delete `if info.size != pin.member_bytes: raise` (then it qualifies).
    monkeypatch.setitem(
        builder.PROVIDERS, provider, dataclasses.replace(pin, member_bytes=pin.member_bytes + 1)
    )
    assert _reason(provider, artifact, output) == "MEMBER_SIZE"
    # Mutant: delete `if digest != pin.member_sha256: raise` (then it qualifies).
    monkeypatch.setitem(
        builder.PROVIDERS, provider, dataclasses.replace(pin, member_sha256=_sha(b"other"))
    )
    assert _reason(provider, artifact, output) == "MEMBER_SHA256"
    assert not output.exists()


def _pax_tar(name: str) -> bytes:
    info, payload = _entry(name, _elf())
    info.pax_headers = {"comment": "fixture"}
    return _tar((info, payload), tar_format=tarfile.PAX_FORMAT)


ARCHIVE_CASES = [
    # Mutant: in _end, `if block.strip(b"\0"):` -> `if False:`.
    pytest.param(
        lambda p: _gz(_tar(_entry(_name(p), _elf()), _entry("extra", b"x" * 10))),
        "ARCHIVE_SECOND_MEMBER",
        id="second-member",
    ),
    # Same mutant; a reader with ignore_zeros would find this member after the end blocks.
    pytest.param(
        lambda p: _gz(_member_tar(p) + _tar(_entry("extra", b"x"))),
        "ARCHIVE_SECOND_MEMBER",
        id="member-after-end-blocks",
    ),
    # Mutant: delete `if info.name != pin.member_name: raise`.
    pytest.param(
        lambda p: _gz(_tar(_entry("./" + _name(p), _elf()))),
        "ARCHIVE_MEMBER_NAME",
        id="dot-slash-name",
    ),
    pytest.param(
        lambda p: _gz(_tar(_entry("bin/" + _name(p), _elf()))),
        "ARCHIVE_MEMBER_NAME",
        id="nested-name",
    ),
    pytest.param(
        lambda p: _gz(_tar(_entry(_name(p).upper(), _elf()))),
        "ARCHIVE_MEMBER_NAME",
        id="other-name",
    ),
    # Mutant: delete the whole `if info.type in _LINK_TYPES or info.linkname: raise` line
    # (then ARCHIVE_MEMBER_TYPE).
    pytest.param(
        lambda p: _gz(_tar(_entry(_name(p), kind=tarfile.SYMTYPE, linkname="/bin/sh"))),
        "ARCHIVE_LINK",
        id="symlink-member",
    ),
    pytest.param(
        lambda p: _gz(_tar(_entry(_name(p), kind=tarfile.LNKTYPE, linkname="other"))),
        "ARCHIVE_LINK",
        id="hardlink-member",
    ),
    # Mutant: `_LINK_TYPES = frozenset()` (an empty link target then reaches
    # ARCHIVE_MEMBER_TYPE; the linkname clause cannot catch these two rows).
    pytest.param(
        lambda p: _gz(_tar(_entry(_name(p), kind=tarfile.SYMTYPE))),
        "ARCHIVE_LINK",
        id="symlink-without-target",
    ),
    pytest.param(
        lambda p: _gz(_tar(_entry(_name(p), kind=tarfile.LNKTYPE))),
        "ARCHIVE_LINK",
        id="hardlink-without-target",
    ),
    # Mutant: delete `or info.linkname` (then it qualifies).
    pytest.param(
        lambda p: _gz(_tar(_entry(_name(p), _elf(), linkname="other"))),
        "ARCHIVE_LINK",
        id="regular-with-linkname",
    ),
    # Mutant: delete `if info.type == tarfile.DIRTYPE: raise` (then ARCHIVE_MEMBER_TYPE).
    pytest.param(
        lambda p: _gz(_tar(_entry(_name(p), kind=tarfile.DIRTYPE))),
        "ARCHIVE_DIRECTORY",
        id="directory-member",
    ),
    # Mutant: `_DEVICE_TYPES = frozenset()` (then ARCHIVE_MEMBER_TYPE).
    pytest.param(
        lambda p: _gz(_tar(_entry(_name(p), kind=tarfile.CHRTYPE))),
        "ARCHIVE_DEVICE",
        id="char-device-member",
    ),
    pytest.param(
        lambda p: _gz(_tar(_entry(_name(p), kind=tarfile.BLKTYPE))),
        "ARCHIVE_DEVICE",
        id="block-device-member",
    ),
    pytest.param(
        lambda p: _gz(_tar(_entry(_name(p), kind=tarfile.FIFOTYPE))),
        "ARCHIVE_DEVICE",
        id="fifo-member",
    ),
    # Mutant: `_REGULAR_TYPES = frozenset({..., tarfile.CONTTYPE})` (then it qualifies).
    pytest.param(
        lambda p: _gz(_tar(_entry(_name(p), _elf(), kind=tarfile.CONTTYPE))),
        "ARCHIVE_MEMBER_TYPE",
        id="contiguous-member",
    ),
    # Mutant: `if info.type not in _REGULAR_TYPES:` -> `if False:` (then ARCHIVE_MEMBER_NAME).
    pytest.param(
        lambda p: _gz(_pax_tar(_name(p))),
        "ARCHIVE_MEMBER_TYPE",
        id="pax-extended-header",
    ),
    pytest.param(
        lambda p: _gz(_tar(_entry("d" * 120 + _name(p), _elf()), tar_format=tarfile.GNU_FORMAT)),
        "ARCHIVE_MEMBER_TYPE",
        id="gnu-long-name-header",
    ),
    # Mutant: delete `if not header.strip(b"\0"): raise` (then ARCHIVE_HEADER).
    pytest.param(lambda _p: _gz(_tar()), "ARCHIVE_EMPTY", id="empty-tar"),
    # Mutant: `except (tarfile.TarError, UnicodeError)` -> `except UnicodeError` (escapes).
    pytest.param(
        lambda p: _gz(_with_header(_member_tar(p), 265, b"x", checksum=False)),
        "ARCHIVE_HEADER",
        id="bad-header-checksum",
    ),
    # Mutant: frombuf errors "strict" -> "surrogateescape" (then ARCHIVE_MEMBER_NAME).
    pytest.param(
        lambda p: _gz(_with_header(_member_tar(p), 0, b"\xff", checksum=True)),
        "ARCHIVE_HEADER",
        id="non-utf8-name",
    ),
    # Mutant: delete the short-header check in _member (then ARCHIVE_HEADER from frombuf).
    pytest.param(
        lambda p: _gz(_member_tar(p)[:100]), "ARCHIVE_HEADER_TRUNCATED", id="short-header"
    ),
    pytest.param(lambda _p: _gz(b""), "ARCHIVE_HEADER_TRUNCATED", id="empty-gzip"),
    # Mutant: delete `if len(chunk) != wanted: raise` in _content (then
    # ARCHIVE_PADDING_TRUNCATED).
    pytest.param(lambda p: _gz(_member_tar(p)[: 512 + 64]), "MEMBER_TRUNCATED", id="short-content"),
    # Mutant: delete `if len(padding) != padding_bytes: raise` (then ARCHIVE_TRUNCATED).
    pytest.param(
        lambda p: _gz(_member_tar(p)[: 512 + 128 + 100]),
        "ARCHIVE_PADDING_TRUNCATED",
        id="short-padding",
    ),
    # Mutant: delete `if zero_blocks < TAR_END_BLOCKS: raise` (then it qualifies).
    pytest.param(lambda p: _gz(_member_tar(p)[:1024]), "ARCHIVE_TRUNCATED", id="no-end-blocks"),
    # Mutant: `TAR_END_BLOCKS = 1` (then it qualifies).
    pytest.param(lambda p: _gz(_member_tar(p)[:1536]), "ARCHIVE_TRUNCATED", id="one-end-block"),
    # Mutant: delete `if len(block) != TAR_BLOCK_BYTES: raise` in _end (then it qualifies).
    pytest.param(
        lambda p: _gz(_member_tar(p)[: 2048 + 100]), "ARCHIVE_TRUNCATED", id="partial-end-block"
    ),
    # Mutant: delete `if padding.strip(b"\0"): raise` (then it qualifies).
    pytest.param(
        lambda p: _gz(_poke(_member_tar(p), 512 + 128, b"\x01")),
        "ARCHIVE_PADDING",
        id="nonzero-padding",
    ),
    # Mutant: delete `if self._total > self._limit: raise` (then the zero tail is accepted or
    # zlib refuses a non-positive max_length with ValueError).
    pytest.param(
        lambda p: _gz(_member_tar(p) + bytes(builder.TAR_SLACK_BYTES)),
        "ARCHIVE_TAR_SIZE",
        id="decompression-bound",
    ),
    # Mutant: delete the `except zlib.error` conversion in _Inflater.read (zlib.error escapes).
    pytest.param(_member_tar, "ARCHIVE_GZIP", id="not-gzip"),
    pytest.param(
        lambda p: _poke(_gz(_member_tar(p)), -8, b"\x00\x00\x00\x00"),
        "ARCHIVE_GZIP",
        id="bad-crc32",
    ),
    # Mutant: delete `if not self._engine.eof: raise` in finish (then it qualifies).
    pytest.param(lambda p: _gz(_member_tar(p))[:-8], "ARCHIVE_GZIP", id="missing-gzip-trailer"),
    # Mutant: in finish, `self._engine.unused_data` -> `b""` (then these qualify).
    pytest.param(
        lambda p: _gz(_member_tar(p)) + b"junk", "ARCHIVE_GZIP_TRAILING", id="trailing-bytes"
    ),
    pytest.param(
        lambda p: _gz(_member_tar(p)) + bytes(8), "ARCHIVE_GZIP_TRAILING", id="trailing-zeros"
    ),
    pytest.param(
        lambda p: _gz(_member_tar(p)) + _gz(b""),
        "ARCHIVE_GZIP_TRAILING",
        id="second-gzip-member",
    ),
]


@pytest.mark.parametrize("provider", PROVIDER_IDS)
@pytest.mark.parametrize(("make", "reason"), ARCHIVE_CASES)
def test_archive_structure_controls(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    make: Callable[[str], bytes],
    reason: str,
) -> None:
    # The archive pin is moved onto this exact synthetic archive, so only the structure guard
    # under test can refuse it.
    artifact = _write(tmp_path, monkeypatch, provider, make(provider))
    output = tmp_path / "out.tar.gz"
    assert _reason(provider, artifact, output) == reason
    assert not output.exists()


@pytest.mark.parametrize("provider", PROVIDER_IDS)
@pytest.mark.parametrize(
    ("offset", "replacement", "reason"),
    [
        # Mutant: compare only `content[:4] != b"\x7fELF"` (the class/data/version rows
        # qualify); deleting the whole magic comparison qualifies "BAD!" too.
        (0, b"BAD!", "ELF_HEADER"),
        (4, b"\x01", "ELF_HEADER"),
        (5, b"\x02", "ELF_HEADER"),
        (6, b"\x00", "ELF_HEADER"),
        # Mutant: `ELF_EXECUTABLE_TYPES = frozenset({1, 2, 3})`.
        (16, b"\x01\x00", "ELF_TARGET"),
        # Mutant: delete `or machine != ELF_MACHINE_AARCH64` (x86-64 then qualifies).
        (18, b"\x3e\x00", "ELF_TARGET"),
        # Mutant: delete `or version != 1`.
        (20, b"\x02\x00\x00\x00", "ELF_TARGET"),
        # Mutant: delete `or header_size != ELF_HEADER_BYTES`.
        (52, b"\x20\x00", "ELF_TARGET"),
    ],
)
def test_elf_header_controls_even_for_matching_member_pins(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    offset: int,
    replacement: bytes,
    reason: str,
) -> None:
    member = _poke(_elf(), offset, replacement)
    artifact = _write(tmp_path, monkeypatch, provider, _gz(_member_tar(provider, member)), member)
    output = tmp_path / "out.tar.gz"
    assert _reason(provider, artifact, output) == reason
    assert not output.exists()


@pytest.mark.parametrize("provider", PROVIDER_IDS)
def test_short_member_is_not_an_elf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # Mutant: delete `len(content) < ELF_HEADER_BYTES or` (struct.error escapes instead).
    member = _elf()[:32]
    artifact = _write(tmp_path, monkeypatch, provider, _gz(_member_tar(provider, member)), member)
    assert _reason(provider, artifact, tmp_path / "out.tar.gz") == "ELF_HEADER"


@pytest.mark.parametrize("provider", PROVIDER_IDS)
def test_symlink_input_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # Mutant: `before = path.stat()` in _snapshot (the symlink is followed and qualifies).
    artifact = _artifact(tmp_path, monkeypatch, provider)
    original = tmp_path / "original.tar.gz"
    artifact.rename(original)
    artifact.symlink_to(original)
    output = tmp_path / "out.tar.gz"
    assert _reason(provider, artifact, output) == "INPUT_NOT_REGULAR"
    assert not output.exists()


@pytest.mark.parametrize("provider", PROVIDER_IDS)
@pytest.mark.parametrize("kind", ["directory", "fifo"])
def test_non_regular_input_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str, kind: str
) -> None:
    # Mutant: delete `if not stat.S_ISREG(before.st_mode): raise` in _snapshot (then
    # INPUT_SIZE, or INPUT_CHANGED for a directory no larger than the synthetic pin).
    artifact = _artifact(tmp_path, monkeypatch, provider)
    artifact.unlink()
    if kind == "directory":
        artifact.mkdir()
    else:
        os.mkfifo(artifact)
    output = tmp_path / "out.tar.gz"
    assert _reason(provider, artifact, output) == "INPUT_NOT_REGULAR"
    assert not output.exists()


def test_input_replacement_between_path_check_and_open_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Mutant: `_identity` returns only `(info.st_mode, info.st_size)` (the same-bytes
    # replacement then qualifies).
    artifact = _artifact(tmp_path, monkeypatch, "codex_cli")
    replacement = tmp_path / "replacement"
    replacement.write_bytes(artifact.read_bytes())
    original_open = os.open

    def replace_before_open(path: Path, flags: int) -> int:
        if path == artifact:
            replacement.replace(artifact)
        return original_open(path, flags)

    monkeypatch.setattr(os, "open", replace_before_open)
    assert _reason("codex_cli", artifact, tmp_path / "out.tar.gz") == "INPUT_CHANGED"


@pytest.mark.parametrize("provider", PROVIDER_IDS)
@pytest.mark.parametrize("kind", ["file", "symlink", "directory"])
def test_existing_output_is_never_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str, kind: str
) -> None:
    # Mutant: `output.open("wb")` in build_bundle (the file and the symlink target are
    # overwritten; the directory raises IsADirectoryError instead of OUTPUT_EXISTS).
    artifact = _artifact(tmp_path, monkeypatch, provider)
    target = tmp_path / "target"
    target.write_bytes(b"keep")
    output = tmp_path / "out.tar.gz"
    if kind == "file":
        output.write_bytes(b"keep")
    elif kind == "symlink":
        output.symlink_to(target)
    else:
        output.mkdir()
    assert _reason(provider, artifact, output) == "OUTPUT_EXISTS"
    assert target.read_bytes() == b"keep"
    if kind == "file":
        assert output.read_bytes() == b"keep"
    if kind == "symlink":
        assert output.is_symlink()
        assert output.readlink() == target


def test_main_reports_fixed_reasons_without_untrusted_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    artifact = _artifact(tmp_path, monkeypatch, "codex_cli")
    output = tmp_path / "out.tar.gz"
    args = ["--provider", "codex_cli", "--artifact", str(artifact), "--output", str(output)]
    assert builder.main(args) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "BUNDLE_BUILT_RUNTIME_OPEN"
    before = output.read_bytes()
    assert builder.main(args) == 1
    assert output.read_bytes() == before
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "OUTPUT_EXISTS"}
    marker = "secret-marker-provider"
    fresh = tmp_path / "fresh.tar.gz"
    refused = ["--provider", marker, "--artifact", str(artifact), "--output", str(fresh)]
    assert builder.main(refused) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"status": "REFUSED", "reason": "UNKNOWN_PROVIDER"}
    assert marker not in captured.out + captured.err
    missing = tmp_path / "secret-marker-missing.tar.gz"
    absent = ["--provider", "codex_cli", "--artifact", str(missing), "--output", str(fresh)]
    assert builder.main(absent) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"status": "REFUSED", "reason": "INPUT_INVALID"}
    assert "secret-marker" not in captured.out + captured.err
    assert not fresh.exists()
