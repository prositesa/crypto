# Deployment tests retain namespace imports without a package initializer.
# ruff: noqa: INP001
"""Grok npm bundle candidate controls; synthetic npm-shaped tarballs never qualify a release.

No .cache file is read: every size, SHA256, SRI, census and payload pin is monkeypatched to
synthetic bytes, except where the approved literals themselves are asserted. The installer
statements, the launcher shebang, the npm end marker and the unmeasured field names are test
literals measured independently of the builder, so no control draws its rows, its healthy
fixture or its oracle from the constant it guards; the manifest member is read under the
literal name "manifest.json", to which builder.MANIFEST_MEMBER is pinned. Each control names one
mutant of the builder that turns it RED (lesson 81); test_named_mutant_measurement executes the
mutants of the controls whose fixtures used to follow the builder's own constants, the
manifest-member rename and the launcher containment mutant, in memory on the real builder text
(lesson 46).
"""

import ast
import base64
import dataclasses
import functools
import gzip
import hashlib
import io
import json
import sys
import tarfile
from collections.abc import Callable, Mapping
from pathlib import Path, PurePosixPath
from types import CodeType, ModuleType
from typing import Literal

import pytest
from scripts.deploy import build_grok_bundle as builder

import trader_safebox
from trader_domain import brain_specs
from trader_safebox.attestd import spawn_profile

Member = tuple[str, int, bytes]
Mutation = Callable[[list[Member]], list[bytes]]
TarFormat = Literal[0, 1, 2]

PIN_ATTRIBUTES = {"wrapper": "WRAPPER_PIN", "platform": "PLATFORM_PIN"}
INPUT_NAMES = {"wrapper": "grok-1.0.52.tgz", "platform": "grok-linux-arm64-1.0.52.tgz"}
# Synthetic stand-in for package/bin/grok.br: neither brotli nor an ELF.
PAYLOAD = bytes(range(256)) * 7
# Measured 2026-11-12 in memory (stdlib zlib and tarfile.TarInfo.frombuf; nothing extracted, no
# node) from package/bin/postinstall.js (10799 bytes) of the pinned wrapper tarball
# .cache/p8-cli-artifacts/grok-1.0.52/grok-1.0.52.tgz (SHA256 6f257a46...0af98): the installer
# statements of its lines 27, 72, 78, 92 and 196, each occurring there exactly once. The marker
# controls compare builder.VENDOR_CONTRACT_MARKERS with this literal and never iterate it.
POSTINSTALL_MARKERS: tuple[bytes, ...] = (
    b"const CANONICAL_DIR = path.join(GROK_HOME, 'bin');",
    b"zlib.brotliDecompressSync(fs.readFileSync(brotliPath))",
    b"fs.chmodSync(tmp, 0o755)",
    b"const versionedName = `${binName}-${version}${EXE}`;",
    b"`grok${EXE}.br`",
)
# The first line of package/bin/grok (208 bytes, mode 0755) in the same tarball.
NODE_SHEBANG = b"#!/usr/bin/env node\n"
# npm pack ends both pinned tarballs with exactly two zero blocks and no record padding: their
# uncompressed tars (23552 and 48850944 bytes) each end in 1024 zero bytes, measured as above.
NPM_END_MARKER = bytes(2 * tarfile.BLOCKSIZE)
# The record fields only a measured decoded binary could fill, null while it is unmeasured.
# Independent of builder.UNMEASURED_FIELDS: a name dropped there keeps its rows here.
UNMEASURED_NAMES = frozenset(
    {
        "tree_inventory",
        "tree_sha256",
        "candidate_installed_tree_inventory",
        "candidate_installed_tree_sha256",
        "decoded_binary_bytes",
        "decoded_binary_sha256",
        "decoded_elf_header",
    }
)
BASE64_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
CLAUDE_ENVELOPE_KEYS = frozenset(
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
        "vendor_sha256",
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
NPM_KEYS = frozenset(
    {
        "npm_packages",
        "vendor_install_contract",
        "payload_member",
        "payload_encoding",
        "payload_bytes",
        "payload_sha256",
        "decoded_binary_measured",
        "decoded_binary_bytes",
        "decoded_binary_sha256",
        "decoded_elf_header",
        "installable",
        "open_reason",
        "install_plan",
    }
)
# One forged measurement per field only a decoded binary could fill. JSON values, so a build
# whose guard is missing serialises them into a written bundle instead of failing elsewhere.
FORGED_MEASUREMENTS: dict[str, object] = {
    "tree_inventory": [{"path": "bin/grok", "sha256": "b" * 64}],
    "tree_sha256": "b" * 64,
    "candidate_installed_tree_inventory": [{"path": "bin/grok", "sha256": "b" * 64}],
    "candidate_installed_tree_sha256": "b" * 64,
    "decoded_binary_bytes": 1,
    "decoded_binary_sha256": "b" * 64,
    "decoded_elf_header": "7f454c46",
}
# The two unmeasured fields build_bundle copies from the manifest into its report.
REPORT_COPIED_FIELDS = frozenset({"tree_sha256", "candidate_installed_tree_sha256"})
# Captured at import (lesson 38): the two call sites of the one checker are told apart by the
# code objects on the refusal's traceback, from build_bundle down to the raising guard.
ORIGINAL_MANIFEST = builder._manifest
BUILD_CODE = builder.build_bundle.__code__
MANIFEST_CODE = builder._manifest.__code__
GUARD_CODE = builder.require_unmeasured_nulls.__code__


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sri_text(data: bytes) -> str:
    return "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode("ascii")


def _json(value: object) -> bytes:
    return json.dumps(value, indent=2).encode("utf-8")


def _wrapper_package() -> dict[str, object]:
    return {
        "name": "@xai-official/grok",
        "version": "1.0.52",
        "license": "Apache-2.0",
        "bin": {"grok": "bin/grok"},
        "os": ["darwin", "linux", "win32"],
        "cpu": ["arm64", "x64"],
        "dependencies": {"@iarna/toml": "^3.0.0"},
        "optionalDependencies": {
            "@xai-official/grok-linux-arm64": "1.0.52",
            "@xai-official/grok-linux-x64": "1.0.52",
        },
        "scripts": {"postinstall": "node bin/postinstall.js"},
    }


def _platform_package() -> dict[str, object]:
    return {
        "name": "@xai-official/grok-linux-arm64",
        "version": "1.0.52",
        "license": "Apache-2.0",
        "os": ["linux"],
        "cpu": ["arm64"],
    }


def _postinstall(markers: tuple[bytes, ...]) -> bytes:
    return b"// synthetic installer shape\n" + b"\n".join(markers) + b"\n"


def _healthy() -> dict[str, list[Member]]:
    """Synthetic bodies under the approved names and modes, in the approved order.

    The launcher and installer bodies use the measured literals; the census names and modes are
    fixed by test_approved_pins_are_the_measured_literals.
    """
    wrapper = {
        "package/bin/grok": NODE_SHEBANG + b"require('./grok-bootstrap.js');\n",
        "package/bin/grok-bootstrap.js": b"// synthetic bootstrap\n",
        "package/bin/postinstall.js": _postinstall(POSTINSTALL_MARKERS),
        "package/package.json": _json(_wrapper_package()),
        "package/README.md": b"# synthetic wrapper\n",
    }
    platform = {
        "package/bin/grok.br": PAYLOAD,
        "package/package.json": _json(_platform_package()),
        "package/README.md": b"# synthetic platform\n",
        "package/THIRD_PARTY_NOTICES.md": b"synthetic notices\n",
    }
    return {
        "wrapper": [(name, mode, wrapper[name]) for name, mode, _ in builder.WRAPPER_PIN.census],
        "platform": [(name, mode, platform[name]) for name, mode, _ in builder.PLATFORM_PIN.census],
    }


def _entry(
    name: str,
    mode: int,
    data: bytes,
    *,
    tar_format: TarFormat = tarfile.USTAR_FORMAT,
    fields: dict[str, object] | None = None,
) -> bytes:
    """One npm-shaped member: header, content and zero padding (owner 0/0, fixed mtime)."""
    info = tarfile.TarInfo(name)
    info.type = tarfile.REGTYPE
    info.mode = mode
    info.size = len(data)
    info.mtime = builder.MEMBER_MTIME
    info.uid = 0
    info.gid = 0
    info.uname = ""
    info.gname = ""
    for key, value in (fields or {}).items():
        setattr(info, key, value)
    header = info.tobuf(tar_format, "utf-8", "strict")
    return header + data + bytes(-len(data) % tarfile.BLOCKSIZE)


def _entries(members: list[Member]) -> list[bytes]:
    return [_entry(name, mode, data) for name, mode, data in members]


def _tar(entries: list[bytes]) -> bytes:
    """npm pack shape: the members, then exactly two zero blocks and no record padding."""
    return b"".join(entries) + NPM_END_MARKER


def _gz(archive: bytes) -> bytes:
    return gzip.compress(archive, mtime=0)


def _census(members: list[Member]) -> builder.Census:
    return tuple((name, mode, len(data)) for name, mode, data in members)


def _install(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    role: str,
    content: bytes,
    census: builder.Census,
) -> Path:
    """Write one synthetic tarball and pin its size, SHA256 and SRI; the census as given."""
    attribute = PIN_ATTRIBUTES[role]
    pin = getattr(builder, attribute)
    replaced = dataclasses.replace(
        pin, size=len(content), sha256=_sha256(content), integrity=_sri_text(content), census=census
    )
    monkeypatch.setattr(builder, attribute, replaced)
    path = tmp_path / INPUT_NAMES[role]
    path.write_bytes(content)
    return path


def _inputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    members: dict[str, list[Member]] | None = None,
    content: dict[str, bytes] | None = None,
) -> tuple[Path, Path]:
    """The census follows ``members``; ``content`` replaces a tarball's bytes, pins follow it."""
    chosen = _healthy() if members is None else members
    replacements = {} if content is None else content
    monkeypatch.setattr(builder, "PAYLOAD_SHA256", _sha256(PAYLOAD))
    paths: dict[str, Path] = {}
    for role in ("wrapper", "platform"):
        data = replacements.get(role)
        if data is None:
            data = _gz(_tar(_entries(chosen[role])))
        paths[role] = _install(tmp_path, monkeypatch, role, data, _census(chosen[role]))
    return paths["wrapper"], paths["platform"]


def _read(bundle: Path) -> tuple[list[str], dict[str, object], dict[str, bytes]]:
    """Member names, the parsed manifest and every member's bytes, read in memory."""
    files: dict[str, bytes] = {}
    with tarfile.open(bundle, mode="r:gz") as archive:
        names = archive.getnames()
        for member in archive.getmembers():
            assert member.isreg()
            assert (member.uid, member.gid, member.mtime, member.mode) == (0, 0, 0, 0o644)
            assert member.uname == member.gname == ""
            stream = archive.extractfile(member)
            assert stream is not None
            files[member.name] = stream.read()
    # The manifest is read under the literal name; the builder's constant is pinned to it, so a
    # renamed MANIFEST_MEMBER turns this RED (manifest-member-rename, measured below).
    assert builder.MANIFEST_MEMBER == "manifest.json"
    data = json.loads(files["manifest.json"])
    assert type(data) is dict
    return names, data, files


def _expected_tar(wrapper: bytes, platform: bytes, manifest: dict[str, object]) -> bytes:
    """Independent USTAR serialization of the fixed three-member bundle contract."""
    manifest_bytes = (
        json.dumps(
            manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
        + b"\n"
    )
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, payload in (
            ("artifact/grok-1.0.52.tgz", wrapper),
            ("artifact/grok-linux-arm64-1.0.52.tgz", platform),
            ("manifest.json", manifest_bytes),
        ):
            entry = tarfile.TarInfo(name)
            entry.type = tarfile.REGTYPE
            entry.size = len(payload)
            entry.mode = 0o644
            entry.mtime = 0
            entry.uid = entry.gid = 0
            entry.uname = entry.gname = ""
            archive.addfile(entry, io.BytesIO(payload))
    return output.getvalue()


def _encoding_checks(
    raw: bytes, wrapper: bytes, platform: bytes, manifest: dict[str, object]
) -> tuple[bool, bool]:
    """The determinism control's independent tar and full gzip-header comparisons."""
    return (
        gzip.decompress(raw) == _expected_tar(wrapper, platform, manifest),
        raw[:10] == b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff",
    )


def _built_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    output = tmp_path / "built.tar.gz"
    builder.build_bundle(wrapper, platform, output)
    return _read(output)[1]


def _refused(reason: str, wrapper: Path, platform: Path, output: Path) -> None:
    with pytest.raises(builder.QualificationError) as caught:
        builder.build_bundle(wrapper, platform, output)
    assert str(caught.value) == reason
    assert not output.exists()


def _outcome(wrapper: Path, platform: Path, output: Path) -> str:
    """One build's refusal reason (no output left behind), or BUILT when it wrote the bundle."""
    try:
        builder.build_bundle(wrapper, platform, output)
    except builder.QualificationError as exc:
        assert not output.exists()
        return str(exc)
    assert output.is_file()
    return "BUILT"


def _refusal_path(reason: str, wrapper: Path, platform: Path, output: Path) -> list[CodeType]:
    """Refuse one build like ``_refused``; return the code objects from build_bundle down."""
    with pytest.raises(builder.QualificationError) as caught:
        builder.build_bundle(wrapper, platform, output)
    assert str(caught.value) == reason
    assert not output.exists()
    codes: list[CodeType] = []
    trace = caught.value.__traceback__
    while trace is not None:
        codes.append(trace.tb_frame.f_code)
        trace = trace.tb_next
    return codes[codes.index(BUILD_CODE) :]


def _replace_pin(monkeypatch: pytest.MonkeyPatch, role: str, **changes: object) -> None:
    attribute = PIN_ATTRIBUTES[role]
    monkeypatch.setattr(
        builder, attribute, dataclasses.replace(getattr(builder, attribute), **changes)
    )


# --- approved literals and their consumers ------------------------------------------------


def test_approved_pins_are_the_measured_literals() -> None:
    # Mutant: any edited byte count, digest, SRI, URL, mode or census row turns this RED, and so
    # does launcher-other-interpreter (LAUNCHER_SHEBANG had no literal pin before; the healthy
    # fixture now uses NODE_SHEBANG, so every positive control turns RED under it too).
    assert builder.APPROVED_VERSION == "1.0.52"
    assert builder.LAUNCHER_SHEBANG == NODE_SHEBANG
    wrapper = builder.NpmPin(
        role="wrapper",
        package="@xai-official/grok",
        source_url="https://registry.npmjs.org/@xai-official/grok/-/grok-1.0.52.tgz",
        artifact_member="artifact/grok-1.0.52.tgz",
        size=5507,
        sha256="6f257a462ee318e6beadaf337873c2245f997d491509324afcf327b08770af98",
        integrity="sha512-mWNiJL++3cUoD9QVDWHZmhLdpmRNAu1nHQs1sMT10UNQMczBZflqdtr09XRyuKEKEle61L/1/YWDtxip840b8g==",
        census=(
            ("package/bin/grok", 0o755, 208),
            ("package/bin/grok-bootstrap.js", 0o644, 5245),
            ("package/bin/postinstall.js", 0o644, 10799),
            ("package/package.json", 0o644, 817),
            ("package/README.md", 0o644, 1181),
        ),
    )
    platform = builder.NpmPin(
        role="platform",
        package="@xai-official/grok-linux-arm64",
        source_url=(
            "https://registry.npmjs.org/@xai-official/grok-linux-arm64/-/"
            "grok-linux-arm64-1.0.52.tgz"
        ),
        artifact_member="artifact/grok-linux-arm64-1.0.52.tgz",
        size=48810712,
        sha256="8b8c85cf7439c35e3271ce927e2b92a8d19ca8a24eedde1b834636aefd630a06",
        integrity="sha512-aweQyHPi5r+qMG0BUp1XH22R7RGeQNYhqQMpePlsjyGesd5/v79HQPs9PIkKLjrcX4uz5cFFe8RcnkKu5J5zCA==",
        census=(
            ("package/bin/grok.br", 0o644, 48838260),
            ("package/package.json", 0o644, 383),
            ("package/README.md", 0o644, 377),
            ("package/THIRD_PARTY_NOTICES.md", 0o644, 7995),
        ),
    )
    assert wrapper == builder.WRAPPER_PIN
    assert platform == builder.PLATFORM_PIN
    assert (
        builder.PAYLOAD_SHA256 == "727735de8615b3f96b0499c37d2b4ad9f0b803ff1bc8da71e856955570ec4f1c"
    )
    assert builder.MEMBER_MTIME == 499162500
    assert builder.PAYLOAD_MEMBER == "package/bin/grok.br"
    assert builder.INSTALL_BIN_DIR == "/data/bin/grok_cli/1.0.52/bin"
    assert builder.INSTALL_TARGET == "/data/bin/grok_cli/1.0.52/bin/grok"
    assert builder.INSTALL_MODE == 0o555


def test_census_literals_agree_with_registry_metadata() -> None:
    # Registry dist facts (meta/grok.json, grok-linux-arm64.json): fileCount 5/4 and
    # unpackedSize 18250/48847015. Mutant: a census size typo turns the sums RED.
    wrapper, platform = builder.WRAPPER_PIN.census, builder.PLATFORM_PIN.census
    assert (len(wrapper), sum(size for _, _, size in wrapper)) == (5, 18250)
    assert (len(platform), sum(size for _, _, size in platform)) == (4, 48847015)
    assert {mode for _, mode, _ in (*wrapper, *platform)} == {0o755, 0o644}
    # The strict SRI parser accepts both approved values as 64-byte SHA-512 digests.
    for pin in (builder.WRAPPER_PIN, builder.PLATFORM_PIN):
        assert len(builder._sri(pin.integrity)) == 64


def test_install_plan_matches_b5_grok_spec(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # B5 consumer: the L0 spec renders the started path. Mutant: INSTALL_TARGET or the plan's
    # bin_dir moved to another provider, version or name turns this RED.
    spec = brain_specs.GROK_SPEC
    assert builder.APPROVED_VERSION == brain_specs.GROK_VERSION_PIN == spec.version_pin
    assert spec.provider.value == builder.PROVIDER == "grok_cli"
    assert spec.binary_name == builder.INSTALL_BINARY_NAME == "grok"
    # GROK_SPEC publishes no tree pin, as the decoded binary is unmeasured.
    assert spec.tree_sha256 is None
    plan = _built_manifest(tmp_path, monkeypatch)["install_plan"]
    assert type(plan) is dict
    assert plan["provider"] == spec.provider.value
    assert plan["binary_name"] == spec.binary_name
    assert plan["bin_dir"] == brain_specs.bin_dir(spec) == builder.INSTALL_BIN_DIR
    assert plan["target"] == brain_specs.binary_path(spec) == builder.INSTALL_TARGET
    assert (plan["mode"], plan["sha256"], plan["kind"]) == ("0555", None, "DATA_ONLY")


def test_install_plan_matches_safebox_decider_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # SAFE_BOX consumer: the packaged table parsed by load_profiles. Mutant: a plan target
    # outside /data/bin/grok_cli/<pinned version>/bin turns this RED.
    packaged = Path(trader_safebox.__file__).parent / "attestd/data/deciders.toml"
    table = spawn_profile.load_profiles(packaged.read_bytes())
    profiles = [profile for profile in table.profiles if profile.provider == builder.PROVIDER]
    assert len(profiles) == 1
    profile = profiles[0]
    # Compared before the build: a moved pin must fail here, not as a builder refusal.
    assert profile.version == builder.APPROVED_VERSION
    # The decider table carries no tree pin either while the decoded binary is unmeasured.
    assert profile.tree_sha256 is None
    plan = _built_manifest(tmp_path, monkeypatch)["install_plan"]
    assert type(plan) is dict
    target = plan["target"]
    assert type(target) is str
    assert target == profile.binary
    install_root = PurePosixPath("/data/bin") / profile.provider / profile.version
    member = PurePosixPath(target).relative_to(install_root).as_posix()
    assert member == "bin/" + builder.INSTALL_BINARY_NAME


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


def test_install_mode_is_an_image_admitted_file_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Mutant: INSTALL_MODE 0o755 (the vendor installer's own mode) turns this RED; IMAGE
    # tree_sha256 admits only 0444 and 0555 files.
    admitted = _admitted_tree_file_modes()
    assert admitted == {0o444, 0o555}
    plan = _built_manifest(tmp_path, monkeypatch)["install_plan"]
    assert type(plan) is dict
    mode = plan["mode"]
    assert type(mode) is str
    assert int(mode, 8) == builder.INSTALL_MODE
    assert int(mode, 8) in admitted


# --- determinism, envelope and the unmeasured decoded binary ------------------------------


def test_two_builds_are_identical_and_carry_both_tarballs_verbatim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Mutant: a wall-clock gzip MTIME or tar mtime in the bundle turns the equality RED.
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    first, second = tmp_path / "first.tar.gz", tmp_path / "second.tar.gz"
    one = builder.build_bundle(wrapper, platform, first)
    two = builder.build_bundle(wrapper, platform, second)
    assert one == two
    raw = first.read_bytes()
    assert raw == second.read_bytes()
    assert raw[4:8] == bytes(4)
    serialised = gzip.decompress(raw)
    assert one["tar_bytes"] == len(serialised)
    assert one["tar_sha256"] == _sha256(serialised) != one["bundle_sha256"]
    assert one["bundle_sha256"] == _sha256(raw)
    assert one["status"] == "BUNDLE_CANDIDATE_BUILT_NOT_INSTALLABLE"
    names, data, files = _read(first)
    # GNU-format and compression-level mutants still reproduce themselves. The independent
    # USTAR serialization and full fixed header reject them (executed in the mutant table).
    assert _encoding_checks(raw, wrapper.read_bytes(), platform.read_bytes(), data) == (True, True)
    assert names == [
        "artifact/grok-1.0.52.tgz",
        "artifact/grok-linux-arm64-1.0.52.tgz",
        "manifest.json",
    ]
    assert files["artifact/grok-1.0.52.tgz"] == wrapper.read_bytes()
    assert files["artifact/grok-linux-arm64-1.0.52.tgz"] == platform.read_bytes()
    healthy = _healthy()
    expected_packages = [
        {
            "role": role,
            "package": getattr(builder, PIN_ATTRIBUTES[role]).package,
            "version": "1.0.52",
            "source_url": getattr(builder, PIN_ATTRIBUTES[role]).source_url,
            "artifact_path": "artifact/" + INPUT_NAMES[role],
            "bytes": len(path.read_bytes()),
            "sha256": _sha256(path.read_bytes()),
            "integrity": _sri_text(path.read_bytes()),
            "integrity_verified": True,
            "members": [
                {"path": name, "mode": f"{mode:04o}", "bytes": len(body), "sha256": _sha256(body)}
                for name, mode, body in healthy[role]
            ],
        }
        for role, path in (("wrapper", wrapper), ("platform", platform))
    ]
    assert data["npm_packages"] == expected_packages
    assert data["artifact_path"] == "artifact/grok-linux-arm64-1.0.52.tgz"
    assert data["artifact_format"] == "npm-tgz"
    assert data["artifact_bytes"] == len(platform.read_bytes())
    assert data["artifact_sha256"] == _sha256(platform.read_bytes())
    assert data["source_url"] == builder.PLATFORM_PIN.source_url
    assert (data["payload_bytes"], data["payload_sha256"]) == (len(PAYLOAD), _sha256(PAYLOAD))
    assert data["vendor_install_contract"] == {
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
    }
    assert data["signature_verified"] is data["executed"] is data["installed"] is False


def test_manifest_is_the_claude_envelope_plus_the_npm_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Mutant: dropping or renaming one envelope key (or adding an undeclared one) turns this RED.
    data = _built_manifest(tmp_path, monkeypatch)
    assert set(data) == CLAUDE_ENVELOPE_KEYS | NPM_KEYS
    assert data["format"] == "trader.cli-bundle.v1"
    assert data["provider"] == "grok_cli"
    assert data["platform"] == "linux-arm64"
    assert data["tree_format"] == "trader.cli-tree.v1"
    assert data["installed_tree_format"] == "brain.cli.tree.v1"
    assert data["qualification"] == "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN"
    assert data["source_manifest_sha256"] is data["vendor_sha256"] is None


def test_no_tree_digest_is_reported_while_the_binary_is_unmeasured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Mutant: a guard that skips tree_sha256 accepts the forged record below, turning it RED;
    # a builder that writes any digest into these fields turns the positive half RED.
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    output = tmp_path / "out.tar.gz"
    report = builder.build_bundle(wrapper, platform, output)
    data = _read(output)[1]
    for record in (data, report):
        assert record["decoded_binary_measured"] is False
        assert record["installable"] is False
        assert record["installed_tree_measured"] is False
        assert record["open_reason"] == "DECODED_BINARY_UNPINNED"
        assert record["payload_encoding"] == "brotli"
        assert record["tree_sha256"] is None
        assert record["candidate_installed_tree_sha256"] is None
        builder.require_unmeasured_nulls(record)
    # The literal names, not the builder's tuple: drop-unmeasured-field fails the lookup here.
    assert all(data[name] is None for name in sorted(UNMEASURED_NAMES))
    for name in sorted(UNMEASURED_NAMES):
        forged = {**data, name: "a" * 64}
        with pytest.raises(builder.QualificationError) as caught:
            builder.require_unmeasured_nulls(forged)
        assert str(caught.value) == "DIGEST_WITHOUT_MEASUREMENT"
    plan = data["install_plan"]
    assert type(plan) is dict
    forged_plan = {**data, "install_plan": {**plan, "sha256": "a" * 64}}
    with pytest.raises(builder.QualificationError) as caught:
        builder.require_unmeasured_nulls(forged_plan)
    assert str(caught.value) == "DIGEST_WITHOUT_MEASUREMENT"
    for name, value in (("decoded_binary_measured", True), ("installable", True)):
        with pytest.raises(builder.QualificationError) as caught:
            builder.require_unmeasured_nulls({**data, name: value})
        assert str(caught.value) == "DECODED_BINARY_STATE"


def test_unmeasured_fields_are_the_decoded_binary_fields() -> None:
    # Mutant drop-unmeasured-field (decoded_elf_header removed from UNMEASURED_FIELDS) turns
    # this RED, and so does an added or a repeated name. The forged rows cover the same names.
    assert set(FORGED_MEASUREMENTS) == UNMEASURED_NAMES
    assert len(builder.UNMEASURED_FIELDS) == len(UNMEASURED_NAMES)
    assert set(builder.UNMEASURED_FIELDS) == UNMEASURED_NAMES


def _forge_unmeasured(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """Hand _manifest one forged measurement among the literal null fields."""
    forged = {**dict.fromkeys(sorted(UNMEASURED_NAMES)), name: FORGED_MEASUREMENTS[name]}
    monkeypatch.setattr(builder, "_unmeasured_fields", lambda: dict(forged))


def _manifest_digest_outcome(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> str:
    """The outcome of a build whose _manifest receives one forged measurement."""
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    _forge_unmeasured(monkeypatch, name)
    return _outcome(wrapper, platform, tmp_path / "out.tar.gz")


@pytest.mark.parametrize("name", sorted(UNMEASURED_NAMES))
def test_build_refuses_a_digest_that_reaches_the_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    # Mutant: deleting require_unmeasured_nulls(record) at the end of _manifest turns every
    # row RED. The five fields the report does not copy then reach a written bundle with no
    # refusal. tree_sha256 and candidate_installed_tree_sha256 are copied into the report and
    # its own guard still refuses them (lesson 46), so on those two rows only the asserted
    # path through _manifest turns RED: the refusal then comes from build_bundle directly.
    # The rows are the literal names: under drop-unmeasured-field the decoded_elf_header row
    # stays and its forged value reaches a written bundle (test_named_mutant_measurement).
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    _forge_unmeasured(monkeypatch, name)
    path = _refusal_path("DIGEST_WITHOUT_MEASUREMENT", wrapper, platform, tmp_path / "out.tar.gz")
    assert path == [BUILD_CODE, MANIFEST_CODE, GUARD_CODE]


@pytest.mark.parametrize("name", sorted(REPORT_COPIED_FIELDS))
def test_build_refuses_a_digest_that_reaches_the_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    # Mutant: deleting require_unmeasured_nulls(report) in build_bundle writes the bundle with
    # the forged digest, turning this RED. The manifest is forged only after its own guard ran
    # on the genuine record, so the report guard is the one left before the output.
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    healthy = builder.build_bundle(wrapper, platform, tmp_path / "healthy.tar.gz")
    copied = {field for field in UNMEASURED_NAMES if field in healthy}
    assert copied == REPORT_COPIED_FIELDS

    def forged_manifest(
        wrapper_qualified: builder._Qualified, platform_qualified: builder._Qualified
    ) -> dict[str, object]:
        record = ORIGINAL_MANIFEST(wrapper_qualified, platform_qualified)
        record[name] = FORGED_MEASUREMENTS[name]
        return record

    monkeypatch.setattr(builder, "_manifest", forged_manifest)
    path = _refusal_path("DIGEST_WITHOUT_MEASUREMENT", wrapper, platform, tmp_path / "out.tar.gz")
    assert path == [BUILD_CODE, GUARD_CODE]


# --- SRI, size and SHA256 pins -------------------------------------------------------------


@pytest.mark.parametrize("role", ["wrapper", "platform"])
def test_sri_mismatch_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, role: str
) -> None:
    # Mutant: dropping the SHA-512 comparison accepts a size/SHA256 match with a foreign SRI.
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    _replace_pin(monkeypatch, role, integrity=_sri_text(b"another tarball"))
    _refused("SRI_MISMATCH", wrapper, platform, tmp_path / "out.tar.gz")


def _noncanonical_sri() -> str:
    """Same 64 digest bytes, but nonzero unused bits in the last base64 symbol."""
    encoded = base64.b64encode(hashlib.sha512(b"x").digest()).decode("ascii")
    assert encoded.endswith("==")
    symbol = BASE64_ALPHABET.index(encoded[-3])
    return "sha512-" + encoded[:-3] + BASE64_ALPHABET[symbol + 1] + "=="


@pytest.mark.parametrize(
    "integrity",
    [
        # Mutant: any algorithm prefix accepted.
        "sha256-" + base64.b64encode(hashlib.sha256(b"x").digest()).decode("ascii"),
        "SHA512-" + base64.b64encode(hashlib.sha512(b"x").digest()).decode("ascii"),
        "",
        # Mutant: base64 decoded without validate=True (non-alphabet symbols dropped).
        "sha512-!!!!",
        _sri_text(b"x") + " ",
        _sri_text(b"x") + "?opt",
        # Mutant: no 64-byte length check.
        "sha512-" + base64.b64encode(bytes(63)).decode("ascii"),
        _sri_text(b"x")[:-2],
        # Mutant: no canonical re-encoding comparison (with validate=False).
        _noncanonical_sri(),
    ],
)
def test_malformed_sri_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, integrity: str
) -> None:
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    _replace_pin(monkeypatch, "wrapper", integrity=integrity)
    _refused("SRI_FORMAT", wrapper, platform, tmp_path / "out.tar.gz")


@pytest.mark.parametrize("role", ["wrapper", "platform"])
@pytest.mark.parametrize(
    ("change", "reason"),
    [
        # Mutant: the snapshot bound is not the approved size.
        (lambda pin: {"size": pin.size - 1}, "INPUT_SIZE"),
        # Mutant: no exact length comparison after the bounded read.
        (lambda pin: {"size": pin.size + 1}, "ARTIFACT_SIZE"),
        # Mutant: no SHA256 comparison.
        (lambda _pin: {"sha256": "0" * 64}, "ARTIFACT_SHA256"),
    ],
)
def test_size_and_sha256_pins_are_enforced(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    role: str,
    change: Callable[[builder.NpmPin], dict[str, object]],
    reason: str,
) -> None:
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    _replace_pin(monkeypatch, role, **change(getattr(builder, PIN_ATTRIBUTES[role])))
    _refused(reason, wrapper, platform, tmp_path / "out.tar.gz")


# --- strict tar census ---------------------------------------------------------------------


def _first_changed(
    members: list[Member], *, tar_format: TarFormat = tarfile.USTAR_FORMAT, **fields: object
) -> list[bytes]:
    name, mode, data = members[0]
    changed = _entry(name, mode, data, tar_format=tar_format, fields=fields)
    return [changed, *_entries(members[1:])]


def _renamed_last(members: list[Member]) -> list[bytes]:
    name, mode, data = members[-1]
    return [*_entries(members[:-1]), _entry(name.replace("package/", "package/x-"), mode, data)]


def _mode_changed(members: list[Member]) -> list[bytes]:
    name, mode, data = members[0]
    return [_entry(name, mode | 0o020, data), *_entries(members[1:])]


def _size_changed(members: list[Member]) -> list[bytes]:
    name, mode, data = members[0]
    return [_entry(name, mode, data + b"\n"), *_entries(members[1:])]


CENSUS_CASES: list[tuple[str, Mutation, str]] = [
    # Mutant: the census loop stops at the archive's end marker instead of the census.
    ("missing_last", lambda members: _entries(members[:-1]), "TAR_MEMBER_MISSING"),
    # Mutant: names compared as a set rather than in order (also the two cases below).
    ("missing_middle", lambda members: _entries([members[0], *members[2:]]), "TAR_MEMBER_NAME"),
    ("renamed", _renamed_last, "TAR_MEMBER_NAME"),
    (
        "reordered",
        lambda members: _entries([members[1], members[0], *members[2:]]),
        "TAR_MEMBER_NAME",
    ),
    # Mutant: the trailer accepts any further member.
    (
        "extra",
        lambda members: [*_entries(members), _entry("package/extra.txt", 0o644, b"extra\n")],
        "TAR_MEMBER_EXTRA",
    ),
    # Mutant: no mode comparison.
    ("mode", _mode_changed, "TAR_MEMBER_MODE"),
    # Mutant: no size comparison against the census.
    ("size", _size_changed, "TAR_MEMBER_SIZE"),
    # Mutant: owner, mtime or user names not compared.
    ("uid", lambda members: _first_changed(members, uid=1000), "TAR_MEMBER_METADATA"),
    ("gid", lambda members: _first_changed(members, gid=1000), "TAR_MEMBER_METADATA"),
    ("mtime", lambda members: _first_changed(members, mtime=0), "TAR_MEMBER_METADATA"),
    ("uname", lambda members: _first_changed(members, uname="root"), "TAR_MEMBER_METADATA"),
]


@pytest.mark.parametrize("role", ["wrapper", "platform"])
@pytest.mark.parametrize(
    ("mutation", "reason"),
    [case[1:] for case in CENSUS_CASES],
    ids=[case[0] for case in CENSUS_CASES],
)
def test_member_census_is_exact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, role: str, mutation: Mutation, reason: str
) -> None:
    healthy = _healthy()
    content = _gz(_tar(mutation(healthy[role])))
    wrapper, platform = _inputs(tmp_path, monkeypatch, content={role: content})
    _refused(reason, wrapper, platform, tmp_path / "out.tar.gz")


def _typed(name: str, mode: int, data: bytes, kind: bytes, linkname: str = "") -> bytes:
    return _entry(name, mode, data, fields={"type": kind, "linkname": linkname})


def _symlink() -> bytes:
    return _typed("package/bin/grok", 0o777, b"", tarfile.SYMTYPE, "grok.br")


KIND_CASES: list[tuple[str, Mutation, str]] = [
    # Mutant: link types not refused (a link reaches the name check or is accepted).
    ("symlink", lambda members: [_symlink(), *_entries(members)], "TAR_LINK"),
    (
        "hardlink",
        lambda members: [
            _typed("package/bin/grok", 0o644, b"", tarfile.LNKTYPE, "package/x"),
            *_entries(members),
        ],
        "TAR_LINK",
    ),
    # Mutant: the trailer accepts a trailing link without its own diagnostic.
    ("trailing_symlink", lambda members: [*_entries(members), _symlink()], "TAR_LINK"),
    # Mutant: pax headers not refused (tarfile would merge them into the next member).
    (
        "pax",
        lambda members: [
            _typed("PaxHeader/grok", 0o644, b"25 path=package/bin/grok\n", tarfile.XHDTYPE),
            *_entries(members),
        ],
        "TAR_PAX",
    ),
    (
        "pax_global",
        lambda members: [
            _typed("GlobalHead", 0o644, b"21 comment=synthetic\n", tarfile.XGLTYPE),
            *_entries(members),
        ],
        "TAR_PAX",
    ),
    # Mutant: directory entries accepted.
    (
        "directory",
        lambda members: [
            _typed("package/bin", 0o755, b"", tarfile.DIRTYPE),
            *_entries(members),
        ],
        "TAR_DIRECTORY",
    ),
    # Mutant: any non-link, non-pax, non-directory type accepted as a file.
    (
        "gnu_longname",
        lambda members: [
            _typed("././@LongLink", 0o644, b"package/bin/grok\0", tarfile.GNUTYPE_LONGNAME),
            *_entries(members),
        ],
        "TAR_ENTRY_TYPE",
    ),
    ("aregtype", lambda members: _first_changed(members, type=tarfile.AREGTYPE), "TAR_ENTRY_TYPE"),
    # Mutant: no USTAR magic comparison (GNU magic accepted).
    (
        "gnu_magic",
        lambda members: _first_changed(members, tar_format=tarfile.GNU_FORMAT),
        "TAR_NOT_USTAR",
    ),
    # Mutant: the USTAR prefix field ignored (a split long name reaches the name check).
    (
        "prefix",
        lambda members: [
            _entry("package/" + "d" * 100 + "/grok", 0o644, b"x"),
            *_entries(members),
        ],
        "TAR_PREFIX",
    ),
]


@pytest.mark.parametrize("role", ["wrapper", "platform"])
@pytest.mark.parametrize(
    ("mutation", "reason"),
    [case[1:] for case in KIND_CASES],
    ids=[case[0] for case in KIND_CASES],
)
def test_only_ustar_regular_files_are_admitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, role: str, mutation: Mutation, reason: str
) -> None:
    healthy = _healthy()
    content = _gz(_tar(mutation(healthy[role])))
    wrapper, platform = _inputs(tmp_path, monkeypatch, content={role: content})
    _refused(reason, wrapper, platform, tmp_path / "out.tar.gz")


def _dirty_padding(members: list[Member]) -> bytes:
    first = bytearray(_entries(members[:1])[0])
    assert first[-1] == 0
    first[-1] = 1
    return _tar([bytes(first), *_entries(members[1:])])


FRAME_CASES: list[tuple[str, Callable[[list[Member]], bytes], str]] = [
    # Mutant: member padding not checked for zero bytes.
    ("padding", _dirty_padding, "TAR_PADDING"),
    # Mutant: the end marker accepted with any number of zero blocks (npm writes exactly two).
    ("three_end_blocks", lambda members: _tar(_entries(members)) + bytes(512), "TAR_TRAILER"),
    ("one_end_block", lambda members: _tar(_entries(members))[:-512], "TAR_TRAILER"),
    ("no_end_blocks", lambda members: b"".join(_entries(members)), "TAR_TRAILER"),
    # Mutant: a short member read accepted.
    ("truncated_member", lambda members: _tar(_entries(members))[: 512 + 10], "TAR_TRUNCATED"),
    ("truncated_header", lambda members: _tar(_entries(members))[:100], "TAR_TRUNCATED"),
]


@pytest.mark.parametrize(
    ("frame", "reason"),
    [case[1:] for case in FRAME_CASES],
    ids=[case[0] for case in FRAME_CASES],
)
def test_tar_padding_and_end_marker_are_exact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    frame: Callable[[list[Member]], bytes],
    reason: str,
) -> None:
    content = _gz(frame(_healthy()["wrapper"]))
    wrapper, platform = _inputs(tmp_path, monkeypatch, content={"wrapper": content})
    _refused(reason, wrapper, platform, tmp_path / "out.tar.gz")


def _named_gzip(archive: bytes) -> bytes:
    output = io.BytesIO()
    with gzip.GzipFile(filename="grok.tar", mode="wb", fileobj=output, mtime=0) as zipped:
        zipped.write(archive)
    return output.getvalue()


def _bad_crc(archive: bytes) -> bytes:
    content = bytearray(_gz(archive))
    content[-8] ^= 0xFF
    return bytes(content)


GZIP_CASES: list[tuple[str, Callable[[bytes], bytes], str]] = [
    # Mutant: unused data after the first member ignored (tarfile and gzip both would read on).
    ("second_member", lambda tar: _gz(tar) + gzip.compress(b"x", mtime=0), "GZIP_MULTIPLE_MEMBERS"),
    ("trailing_zero", lambda tar: _gz(tar) + b"\0", "GZIP_TRAILING"),
    ("trailing_text", lambda tar: _gz(tar) + b"junk", "GZIP_TRAILING"),
    # Mutant: the inflate loop returns without reaching the gzip end of stream.
    ("truncated", lambda tar: _gz(tar)[:-8], "GZIP_TRUNCATED"),
    # Mutant: optional gzip header fields (FNAME) accepted.
    ("fname", _named_gzip, "GZIP_HEADER"),
    ("not_gzip", lambda tar: tar, "GZIP_HEADER"),
    # Mutant: zlib errors (CRC check) escape as an unclosed exception or are ignored.
    ("bad_crc", _bad_crc, "GZIP_FORMAT"),
    # Mutant: no inflate bound (2 MiB of zeros beyond census plus slack).
    ("bound", lambda tar: _gz(tar + bytes(2 * 1024 * 1024)), "TAR_SIZE"),
]


@pytest.mark.parametrize(
    ("frame", "reason"),
    [case[1:] for case in GZIP_CASES],
    ids=[case[0] for case in GZIP_CASES],
)
def test_gzip_is_exactly_one_plain_member(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, frame: Callable[[bytes], bytes], reason: str
) -> None:
    content = frame(_tar(_entries(_healthy()["wrapper"])))
    wrapper, platform = _inputs(tmp_path, monkeypatch, content={"wrapper": content})
    _refused(reason, wrapper, platform, tmp_path / "out.tar.gz")


# --- package.json facts and the vendor installer contract ---------------------------------


PACKAGE_CASES: list[tuple[str, bytes | dict[str, object], str]] = [
    # Mutant: json.loads without the duplicate-key hook (last value wins).
    (
        "wrapper",
        b'{"name":"@xai-official/grok","name":"@xai-official/grok"}',
        "PACKAGE_DUPLICATE_KEY",
    ),
    ("platform", b'{"version":"1.0.52","version":"1.0.52"}', "PACKAGE_DUPLICATE_KEY"),
    # Mutant: json.loads without parse_constant / parse_float refusing non-finite numbers.
    ("wrapper", b'{"version":NaN}', "PACKAGE_NONFINITE"),
    ("wrapper", b'{"version":Infinity}', "PACKAGE_NONFINITE"),
    ("wrapper", b'{"version":-Infinity}', "PACKAGE_NONFINITE"),
    ("wrapper", b'{"size":1e999}', "PACKAGE_NONFINITE"),
    ("platform", b'{"size":-1e999}', "PACKAGE_NONFINITE"),
    # Mutant: a non-object document or undecodable bytes reach the fact checks.
    ("wrapper", b"[]", "PACKAGE_JSON"),
    ("wrapper", b"\xff", "PACKAGE_JSON"),
    ("wrapper", b'{"name":"x"} trailing', "PACKAGE_JSON"),
    # Mutant: one closed fact not compared (one row each).
    ("wrapper", {"name": "@xai-official/grok-cli"}, "PACKAGE_NAME"),
    ("wrapper", {"version": "1.0.53"}, "PACKAGE_VERSION"),
    ("wrapper", {"os": ["linux"]}, "PACKAGE_PLATFORM"),
    ("wrapper", {"cpu": ["arm64"]}, "PACKAGE_PLATFORM"),
    ("wrapper", {"bin": {"grok": "bin/grok-bootstrap.js"}}, "PACKAGE_BIN"),
    (
        "wrapper",
        {"optionalDependencies": {"@xai-official/grok-linux-arm64": "1.0.51"}},
        "PACKAGE_OPTIONAL_DEPENDENCY",
    ),
    (
        "wrapper",
        {"optionalDependencies": {"@xai-official/grok-linux-x64": "1.0.52"}},
        "PACKAGE_OPTIONAL_DEPENDENCY",
    ),
    (
        "wrapper",
        {"optionalDependencies": ["@xai-official/grok-linux-arm64"]},
        "PACKAGE_OPTIONAL_DEPENDENCY",
    ),
    (
        "wrapper",
        {"scripts": {"postinstall": "node bin/postinstall.js", "preinstall": "node x.js"}},
        "PACKAGE_SCRIPTS",
    ),
    ("wrapper", {"scripts": {"postinstall": "node bin/other.js"}}, "PACKAGE_SCRIPTS"),
    ("platform", {"name": "@xai-official/grok-linux-x64"}, "PACKAGE_NAME"),
    ("platform", {"version": "1.0.53"}, "PACKAGE_VERSION"),
    ("platform", {"cpu": ["x64"]}, "PACKAGE_PLATFORM"),
    ("platform", {"bin": {"grok": "bin/grok"}}, "PACKAGE_BIN"),
    ("platform", {"scripts": {"postinstall": "node x.js"}}, "PACKAGE_SCRIPTS"),
]


def _with_member(role: str, name: str, body: bytes) -> dict[str, list[Member]]:
    """Healthy members with one body replaced; the census follows the new size."""
    members = _healthy()
    members[role] = [
        (member, mode, body if member == name else data) for member, mode, data in members[role]
    ]
    return members


@pytest.mark.parametrize(("role", "change", "reason"), PACKAGE_CASES)
def test_package_json_facts_are_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    role: str,
    change: bytes | dict[str, object],
    reason: str,
) -> None:
    if isinstance(change, bytes):
        body = change
    else:
        package = _wrapper_package() if role == "wrapper" else _platform_package()
        package.update(change)
        body = _json(package)
    members = _with_member(role, "package/package.json", body)
    wrapper, platform = _inputs(tmp_path, monkeypatch, members=members)
    _refused(reason, wrapper, platform, tmp_path / "out.tar.gz")


def test_installer_contract_markers_are_the_measured_statements() -> None:
    # Mutant drop-marker-<i> (one statement dropped from VENDOR_CONTRACT_MARKERS) turns this
    # RED, and so does an edited, added or reordered statement.
    assert builder.VENDOR_CONTRACT_MARKERS == POSTINSTALL_MARKERS


def _marker_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, markers: tuple[bytes, ...], label: str
) -> str:
    body = _postinstall(markers)
    members = _with_member("wrapper", "package/bin/postinstall.js", body)
    wrapper, platform = _inputs(tmp_path, monkeypatch, members=members)
    return _outcome(wrapper, platform, tmp_path / f"{label}.tar.gz")


def _marker_outcomes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, index: int
) -> tuple[str, str]:
    """Build with literal statement ``index`` missing, then duplicated; both build outcomes."""
    missing = POSTINSTALL_MARKERS[:index] + POSTINSTALL_MARKERS[index + 1 :]
    duplicated = (*POSTINSTALL_MARKERS, POSTINSTALL_MARKERS[index])
    return (
        _marker_build(tmp_path, monkeypatch, missing, "missing"),
        _marker_build(tmp_path, monkeypatch, duplicated, "duplicated"),
    )


@pytest.mark.parametrize("index", range(len(POSTINSTALL_MARKERS)))
def test_each_installer_contract_marker_is_required_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, index: int
) -> None:
    # The rows and both bodies come from the measured literal, and the healthy fixture carries
    # each literal statement once, so nothing here follows the builder's tuple. Mutants, executed
    # by test_named_mutant_measurement: drop-marker-<index> builds both halves of its row, and
    # count-to-presence (the count check weakened to a presence check) builds the duplicated
    # half of every row.
    outcomes = _marker_outcomes(tmp_path, monkeypatch, index)
    assert outcomes == ("VENDOR_CONTRACT", "VENDOR_CONTRACT")


def _launcher_outcome(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: bytes) -> str:
    """The outcome of a build whose package/bin/grok is ``body``; the census follows its size."""
    members = _with_member("wrapper", "package/bin/grok", body)
    wrapper, platform = _inputs(tmp_path, monkeypatch, members=members)
    return _outcome(wrapper, platform, tmp_path / "out.tar.gz")


# A shell launcher with no node shebang at all.
SHELL_LAUNCHER = b"#!/bin/sh\nexec ./grok-native\n"
# The exact node shebang, but on the second line: a shell launcher still runs first.
EMBEDDED_LAUNCHER = b"#!/bin/sh\n" + NODE_SHEBANG + b"require('./grok-bootstrap.js');\n"


@pytest.mark.parametrize(
    "body",
    [
        # Mutant: no launcher shebang check records a node launcher that was never seen.
        pytest.param(SHELL_LAUNCHER, id="shell-launcher"),
        # Mutant launcher-containment (startswith(LAUNCHER_SHEBANG) weakened to a containment
        # check) builds this body; test_named_mutant_measurement executes it on this runner.
        pytest.param(EMBEDDED_LAUNCHER, id="node-shebang-not-at-offset-0"),
    ],
)
def test_wrapper_launcher_must_be_the_node_launcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: bytes
) -> None:
    # Fixture qualification: the second body holds the exact shebang once, not at offset 0.
    assert EMBEDDED_LAUNCHER.count(NODE_SHEBANG) == 1
    assert not EMBEDDED_LAUNCHER.startswith(NODE_SHEBANG)
    assert _launcher_outcome(tmp_path, monkeypatch, body) == "VENDOR_CONTRACT"


def test_payload_member_is_pinned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Mutant: no PAYLOAD_SHA256 comparison of package/bin/grok.br.
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    monkeypatch.setattr(builder, "PAYLOAD_SHA256", _sha256(PAYLOAD + b"\0"))
    _refused("PAYLOAD_PIN", wrapper, platform, tmp_path / "out.tar.gz")


# --- input custody and exclusive output ---------------------------------------------------


@pytest.mark.parametrize("which", ["wrapper", "platform"])
@pytest.mark.parametrize("kind", ["symlink", "directory"])
def test_symlink_and_nonregular_inputs_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str, kind: str
) -> None:
    # Mutant: stat() instead of lstat() follows the substituted symlink to the pinned bytes.
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    selected = wrapper if which == "wrapper" else platform
    original = selected.with_suffix(".original")
    selected.rename(original)
    if kind == "symlink":
        selected.symlink_to(original)
    else:
        selected.mkdir()
    _refused("INPUT_NOT_REGULAR", wrapper, platform, tmp_path / "out.tar.gz")


@pytest.mark.parametrize("kind", ["file", "symlink"])
def test_existing_output_is_never_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    # Mutant: opening the output with "wb" replaces the existing bytes, turning this RED.
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    output = tmp_path / "out.tar.gz"
    kept = tmp_path / "kept.bin"
    kept.write_bytes(b"keep")
    if kind == "file":
        output.write_bytes(b"keep")
    else:
        output.symlink_to(kept)
    with pytest.raises(builder.QualificationError) as caught:
        builder.build_bundle(wrapper, platform, output)
    assert str(caught.value) == "OUTPUT_EXISTS"
    assert output.is_symlink() is (kind == "symlink")
    assert output.read_bytes() == kept.read_bytes() == b"keep"


def test_main_prints_closed_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Mutant: main printing exception text instead of the fixed reason turns this RED.
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    output = tmp_path / "out.tar.gz"
    args = ["--wrapper", str(wrapper), "--platform", str(platform), "--output", str(output)]
    assert builder.main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "BUNDLE_CANDIDATE_BUILT_NOT_INSTALLABLE"
    assert report["tree_sha256"] is report["candidate_installed_tree_sha256"] is None
    before = output.read_bytes()
    assert builder.main(args) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "OUTPUT_EXISTS"}
    assert output.read_bytes() == before
    absent = tmp_path / "absent.tgz"
    missing = ["--wrapper", str(absent), "--platform", str(platform), "--output", str(output)]
    assert builder.main(missing) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "INPUT_INVALID"}


# --- named mutants of the controls that followed the builder's own constants or could not -----
# --- tell its prefix check from a containment check -------------------------------------------

Runner = Callable[[Path, pytest.MonkeyPatch], object]


def _mutants() -> dict[str, tuple[tuple[str, str], ...]]:
    """In-memory edits of the real builder text: (exact unique original, replacement)."""
    mutants: dict[str, tuple[tuple[str, str], ...]] = {
        "count-to-presence": (
            (
                "script.count(marker) != 1 for marker in VENDOR_CONTRACT_MARKERS",
                "marker not in script for marker in VENDOR_CONTRACT_MARKERS",
            ),
        ),
        "drop-unmeasured-field": (('    "decoded_elf_header",\n', ""),),
        "launcher-other-interpreter": (
            (
                'LAUNCHER_SHEBANG: Final = b"#!/usr/bin/env node',
                'LAUNCHER_SHEBANG: Final = b"#!/usr/bin/env python3',
            ),
        ),
        # The launcher check of _vendor_contract weakened from a prefix to a containment check.
        "launcher-containment": (
            (
                "not wrapper[WRAPPER_LAUNCHER].startswith(LAUNCHER_SHEBANG)",
                "LAUNCHER_SHEBANG not in wrapper[WRAPPER_LAUNCHER]",
            ),
        ),
        "manifest-member-rename": (
            (
                'MANIFEST_MEMBER: Final = "manifest.json"',
                'MANIFEST_MEMBER: Final = "bundle.json"',
            ),
        ),
        "bundle-gnu-format": (
            (
                'mode="w", format=tarfile.USTAR_FORMAT) as archive:',
                'mode="w", format=tarfile.GNU_FORMAT) as archive:',
            ),
        ),
        "gzip-level-one": (
            (
                'mode="wb", filename="", mtime=0) as zipped:',
                'mode="wb", filename="", mtime=0, compresslevel=1) as zipped:',
            ),
        ),
        "three-block-end-marker": (
            (
                "TAR_END_BYTES: Final = 2 * TAR_BLOCK_BYTES",
                "TAR_END_BYTES: Final = 3 * TAR_BLOCK_BYTES",
            ),
        ),
    }
    for index, marker in enumerate(POSTINSTALL_MARKERS):
        # The builder's own source line of this statement inside VENDOR_CONTRACT_MARKERS.
        line = '    b"' + marker.decode("ascii") + '",\n'
        mutants[f"drop-marker-{index}"] = ((line, ""),)
    return mutants


def _healthy_outcome(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """What every positive control relies on: the synthetic healthy inputs build."""
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    return _outcome(wrapper, platform, tmp_path / "out.tar.gz")


def _bundle_member_names(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[str, ...]:
    """The member names of one healthy build, read without any manifest name: what the
    determinism control and _read compare with the literal "manifest.json"."""
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    output = tmp_path / "names.tar.gz"
    assert _outcome(wrapper, platform, output) == "BUILT"
    with tarfile.open(output, mode="r:gz") as archive:
        return tuple(archive.getnames())


def _bundle_encoding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[bool, bool]:
    """Run the determinism control's two encoding comparisons on one real build."""
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    output = tmp_path / "encoding.tar.gz"
    assert _outcome(wrapper, platform, output) == "BUILT"
    manifest = _read(output)[1]
    return _encoding_checks(
        output.read_bytes(), wrapper.read_bytes(), platform.read_bytes(), manifest
    )


def _cases() -> dict[str, tuple[Runner, object]]:
    """Each measured control's runner and its outcome on the real builder."""
    cases: dict[str, tuple[Runner, object]] = {
        "manifest-decoded_elf_header": (
            functools.partial(_manifest_digest_outcome, name="decoded_elf_header"),
            "DIGEST_WITHOUT_MEASUREMENT",
        ),
        "healthy-build": (_healthy_outcome, "BUILT"),
        "bundle-encoding": (_bundle_encoding, (True, True)),
        # The launcher control's own runner on its second body.
        "launcher-embedded": (
            functools.partial(_launcher_outcome, body=EMBEDDED_LAUNCHER),
            "VENDOR_CONTRACT",
        ),
        "bundle-member-names": (
            _bundle_member_names,
            ("artifact/grok-1.0.52.tgz", "artifact/grok-linux-arm64-1.0.52.tgz", "manifest.json"),
        ),
    }
    for index in range(len(POSTINSTALL_MARKERS)):
        runner = functools.partial(_marker_outcomes, index=index)
        cases[f"marker-{index}"] = (runner, ("VENDOR_CONTRACT", "VENDOR_CONTRACT"))
    return cases


MUTANTS: Mapping[str, tuple[tuple[str, str], ...]] = _mutants()
CASES: Mapping[str, tuple[Runner, object]] = _cases()
# (control, mutant, the control's outcome under that mutant). Every row bites: its outcome
# differs from the control's outcome on the real builder, given in CASES.
MEASURED: tuple[tuple[str, str, object], ...] = (
    ("marker-0", "drop-marker-0", ("BUILT", "BUILT")),
    ("marker-1", "drop-marker-1", ("BUILT", "BUILT")),
    ("marker-2", "drop-marker-2", ("BUILT", "BUILT")),
    ("marker-3", "drop-marker-3", ("BUILT", "BUILT")),
    ("marker-4", "drop-marker-4", ("BUILT", "BUILT")),
    # The presence check still refuses the missing half; only the duplicated half builds.
    ("marker-0", "count-to-presence", ("VENDOR_CONTRACT", "BUILT")),
    ("marker-1", "count-to-presence", ("VENDOR_CONTRACT", "BUILT")),
    ("marker-2", "count-to-presence", ("VENDOR_CONTRACT", "BUILT")),
    ("marker-3", "count-to-presence", ("VENDOR_CONTRACT", "BUILT")),
    ("marker-4", "count-to-presence", ("VENDOR_CONTRACT", "BUILT")),
    ("manifest-decoded_elf_header", "drop-unmeasured-field", "BUILT"),
    ("healthy-build", "launcher-other-interpreter", "VENDOR_CONTRACT"),
    ("healthy-build", "three-block-end-marker", "TAR_TRAILER"),
    ("bundle-encoding", "bundle-gnu-format", (False, True)),
    ("bundle-encoding", "gzip-level-one", (True, False)),
    # The containment check finds the node shebang on the second line, so the body builds.
    ("launcher-embedded", "launcher-containment", "BUILT"),
    # The renamed member sorts after both artifacts; _read's literal lookup then fails.
    (
        "bundle-member-names",
        "manifest-member-rename",
        ("artifact/grok-1.0.52.tgz", "artifact/grok-linux-arm64-1.0.52.tgz", "bundle.json"),
    ),
)


def _mutant_module(monkeypatch: pytest.MonkeyPatch, mutant: str) -> ModuleType:
    """An executed copy of the real builder text with one named mutant applied in memory."""
    filename = builder.__file__
    source = Path(filename).read_text(encoding="utf-8")
    for old, new in MUTANTS[mutant]:
        assert source.count(old) == 1, (mutant, old)
        source = source.replace(old, new)
    name = builder.__name__ + "_mutant"
    module = ModuleType(name)
    module.__file__ = filename
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source, filename, "exec"), module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


def test_every_named_mutant_and_control_is_measured() -> None:
    assert len({(case, mutant) for case, mutant, _ in MEASURED}) == len(MEASURED)
    assert {mutant for _, mutant, _ in MEASURED} == set(MUTANTS)
    assert {case for case, _, _ in MEASURED} == set(CASES)
    assert all(outcome != CASES[case][1] for case, _, outcome in MEASURED)


@pytest.mark.parametrize(
    ("case", "mutant", "outcome"),
    [pytest.param(*row, id=f"{row[0]}:{row[1]}") for row in MEASURED],
)
def test_named_mutant_measurement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str, mutant: str, outcome: object
) -> None:
    # Lessons 46 and 81: each row's runner gives its outcome on the real builder first, then the
    # stated outcome on the mutant with the same inputs. The marker and launcher-embedded rows
    # and bundle-encoding rows run the control's own runner and comparison. The
    # manifest-decoded_elf_header,
    # bundle-member-names and healthy-build rows are outcome proxies: their changed outcome
    # implies that the control turns RED (its pytest.raises or code-path oracle, its literal
    # member names, every positive control), but they do not run that control itself. The
    # equality pins of the measured literals are not executed under their mutants.
    run, expected = CASES[case]
    healthy, changed = tmp_path / "healthy", tmp_path / "mutant"
    healthy.mkdir()
    changed.mkdir()
    assert run(healthy, monkeypatch) == expected
    mutated = _mutant_module(monkeypatch, mutant)
    # The helpers resolve ``builder`` when called, so the same runner now builds with the mutant.
    monkeypatch.setitem(globals(), "builder", mutated)
    assert run(changed, monkeypatch) == outcome


# DATA-only HOST measurement pins (HOST_DATA_MEASUREMENT.json, 2026-11-17). The tiny
# fixture shares the literal measured header but has no executable body; its complete
# bytes/digest below are independent inputs, never copied from builder constants.
DECODED_TEST_HEADER = bytes.fromhex(
    "7f454c460201010000000000000000000200b70001000000006b3a020000000040000000"
    "00000000a89f93090000000000000000400038000a00400015001400"
)
DECODED_TEST_BYTES = DECODED_TEST_HEADER + b"synthetic decoded fixture: no executable body\n"
DECODED_TEST_SHA256 = "77f8ac8947dc284498acd45b4cd255ec7543973f72ce15bc166dbc079cd45d14"


def _decoded_input(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    assert len(DECODED_TEST_BYTES) == 110
    assert hashlib.sha256(DECODED_TEST_BYTES).hexdigest() == DECODED_TEST_SHA256
    monkeypatch.setattr(builder, "DECODED_BYTES", 110)
    monkeypatch.setattr(builder, "DECODED_SHA256", DECODED_TEST_SHA256)
    path = tmp_path / "decoded.data"
    path.write_bytes(DECODED_TEST_BYTES)
    return path


def test_host_data_measurement_pins_are_exact_literals() -> None:
    assert builder.DECODED_BYTES == 160670952
    assert builder.DECODED_SHA256 == (
        "fc32410b6883c15a39b9f33ec04a6bfb7d070b383e5dbad7efbc48c787e5050d"
    )
    assert builder.DECODED_HEADER == (
        b"\x7fELF\x02\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00"
        b"\x02\x00\xb7\x00\x01\x00\x00\x00\x00k:\x02\x00\x00\x00\x00"
        b"@\x00\x00\x00\x00\x00\x00\x00\xa8\x9f\x93\x09\x00\x00\x00\x00"
        b"\x00\x00\x00\x00@\x008\x00\x0a\x00@\x00\x15\x00\x14\x00"
    )
    assert builder.DECODED_MEMBER == "artifact/grok-linux-arm64.elf"
    assert builder.DECODED_STATUS == "BUNDLE_BUILT_RUNTIME_OPEN"
    assert builder.DECODED_OPEN_REASON == "INSTALLATION_AND_RUNTIME_OPEN"
    assert builder.DECODED_PROVENANCE == "HOST_DATA_ONLY_UNQUALIFIED_FOR_LINUX"


def test_optional_decoded_build_is_deterministic_and_still_runtime_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    decoded = _decoded_input(tmp_path, monkeypatch)
    first, second = tmp_path / "first.bundle", tmp_path / "second.bundle"
    report = builder.build_bundle(wrapper, platform, first, decoded_binary=decoded)
    builder.build_bundle(wrapper, platform, second, decoded_binary=decoded)
    assert first.read_bytes() == second.read_bytes()
    names, manifest, payloads = _read(first)
    assert names == [
        "artifact/grok-1.0.52.tgz",
        "artifact/grok-linux-arm64-1.0.52.tgz",
        "artifact/grok-linux-arm64.elf",
        "manifest.json",
    ]
    assert payloads["artifact/grok-1.0.52.tgz"] == wrapper.read_bytes()
    assert payloads["artifact/grok-linux-arm64-1.0.52.tgz"] == platform.read_bytes()
    assert payloads["artifact/grok-linux-arm64.elf"] == DECODED_TEST_BYTES
    assert set(manifest) == CLAUDE_ENVELOPE_KEYS | NPM_KEYS | {
        "decoded_binary_path",
        "decoded_provenance",
        "artifact_preparation_complete",
    }
    assert manifest["decoded_binary_path"] == "artifact/grok-linux-arm64.elf"
    assert manifest["tree_inventory"] == [
        {"path": "bin/grok", "bytes": 110, "mode": "0555", "sha256": DECODED_TEST_SHA256}
    ]
    assert manifest["candidate_installed_tree_inventory"] == [
        ["bin", "dir", 493, 0, None],
        ["bin/grok", "file", 365, 110, DECODED_TEST_SHA256],
    ]
    assert manifest["install_plan"] == {
        "kind": "DATA_ONLY",
        "provider": "grok_cli",
        "binary_name": "grok",
        "bin_dir": "/data/bin/grok_cli/1.0.52/bin",
        "target": "/data/bin/grok_cli/1.0.52/bin/grok",
        "mode": "0555",
        "source": "artifact/grok-linux-arm64.elf",
        "sha256": DECODED_TEST_SHA256,
    }
    assert report["status"] == "BUNDLE_BUILT_RUNTIME_OPEN"
    for record in (manifest, report):
        assert record["tree_sha256"] == (
            "f162f30c7fee265426f0eaa5328f845582f84bea6c0d461d93510a2441449232"
        )
        assert record["candidate_installed_tree_sha256"] == (
            "319d3be63eb00ff7d74e79053e6d8ca28622aa86dbdcb6bddc14a65510871eba"
        )
        assert record["decoded_binary_measured"] is True
        assert record["artifact_preparation_complete"] is True
        assert record["decoded_binary_bytes"] == 110
        assert record["decoded_binary_sha256"] == DECODED_TEST_SHA256
        assert record["decoded_elf_header"] == DECODED_TEST_HEADER.hex()
        assert record["decoded_provenance"] == "HOST_DATA_ONLY_UNQUALIFIED_FOR_LINUX"
        assert record["open_reason"] == "INSTALLATION_AND_RUNTIME_OPEN"
        for flag in (
            "installable",
            "installed_tree_measured",
            "installed",
            "executed",
            "signature_verified",
        ):
            assert record[flag] is False


@pytest.mark.parametrize(
    ("kind", "reason"),
    [
        ("short", "DECODED_SIZE"),
        ("long", "INPUT_SIZE"),
        ("digest", "DECODED_SHA256"),
        ("header", "DECODED_ELF"),
        ("machine", "DECODED_ELF"),
        ("version", "DECODED_ELF"),
        ("link", "INPUT_NOT_REGULAR"),
    ],
)
def test_decoded_input_is_pinned_before_output_creation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str, reason: str
) -> None:
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    decoded = _decoded_input(tmp_path, monkeypatch)
    changed = bytearray(DECODED_TEST_BYTES)
    if kind == "short":
        changed = changed[:-1]
    elif kind == "long":
        changed += b"x"
    elif kind == "digest":
        changed[-1] ^= 1
    elif kind == "link":
        link = tmp_path / "decoded-link"
        link.symlink_to(decoded)
        decoded = link
    else:
        offset = {"header": 0, "machine": 18, "version": 20}[kind]
        changed[offset] ^= 1
        monkeypatch.setattr(builder, "DECODED_SHA256", hashlib.sha256(changed).hexdigest())
    if kind != "link":
        decoded.write_bytes(changed)
    output = tmp_path / "refused.bundle"
    with pytest.raises(builder.QualificationError, match=f"^{reason}$"):
        builder.build_bundle(wrapper, platform, output, decoded_binary=decoded)
    assert not output.exists()


def test_decoded_digest_source_mutant_admits_the_corrupted_fixture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    decoded = _decoded_input(tmp_path, monkeypatch)
    changed = DECODED_TEST_BYTES[:-1] + b"!"
    decoded.write_bytes(changed)
    output = tmp_path / "mutant.bundle"
    with pytest.raises(builder.QualificationError, match=r"^DECODED_SHA256$"):
        builder.build_bundle(wrapper, platform, output, decoded_binary=decoded)
    source = Path(builder.__file__).read_text(encoding="utf-8")
    old = "if digest != DECODED_SHA256:"
    assert source.count(old) == 1
    name = "scripts.deploy._decoded_digest_mutant"
    module = ModuleType(name)
    module.__file__ = builder.__file__
    module.__package__ = "scripts.deploy"
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source.replace(old, "if False:"), builder.__file__, "exec"), module.__dict__)  # noqa: S102
    for field in (
        "WRAPPER_PIN",
        "PLATFORM_PIN",
        "PAYLOAD_SHA256",
        "DECODED_BYTES",
        "DECODED_SHA256",
    ):
        monkeypatch.setattr(module, field, getattr(builder, field))
    report = module.build_bundle(wrapper, platform, output, decoded_binary=decoded)
    assert report["decoded_binary_sha256"] == hashlib.sha256(changed).hexdigest()
    assert output.exists()


def test_decoded_cli_requires_no_decoder_or_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    wrapper, platform = _inputs(tmp_path, monkeypatch)
    decoded = _decoded_input(tmp_path, monkeypatch)
    assert (
        builder.main(
            [
                "--wrapper",
                str(wrapper),
                "--platform",
                str(platform),
                "--output",
                str(tmp_path / "cli.bundle"),
                "--decoded-binary",
                str(decoded),
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "BUNDLE_BUILT_RUNTIME_OPEN"
    assert report["installable"] is False
