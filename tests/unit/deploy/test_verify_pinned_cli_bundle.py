# ruff: noqa: INP001 - standalone deploy-test namespace, no new package marker.
"""Offline pinned CLI bundle verifier controls; synthetic archives never qualify a release.

Every bundle here is produced by the real single producer build_pinned_cli_bundle.py from
synthetic single-member vendor archives (GNU-ustar and USTAR member headers), with the closed
pin table monkeypatched to their bytes; no vendor artifact is opened. Every refusal control is
one row of CASES: it changes exactly one property of a genuine bundle, or one row of the pin
table the verifier reads at call time, and names the verifier mutant that turns it RED.
test_refusal_control_and_its_named_mutant runs the control on the real verifier, then executes
that mutant of the real verifier text in memory on the same input (AGENTS lessons 46 and 81).
Where guards overlap, OVERLAPS records each single mutant that the overlap leaves GREEN beside
the combined mutant that bites. Every oracle is a literal or an independent hashlib
recomputation, never one of the verifier's own constants or functions.
"""

import ast
import copy
import dataclasses
import gzip
import hashlib
import io
import json
import os
import struct
import tarfile
import zlib
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Final, Literal, NamedTuple

import pytest
from scripts.deploy import build_pinned_cli_bundle as builder
from scripts.deploy import verify_pinned_cli_bundle as verifier
from scripts.deploy.build_pinned_cli_bundle import QualificationError

PROVIDERS: Final = ("kimi_cli", "codex_cli", "copilot_cli")
STATUS: Final = "BUNDLE_VERIFIED_RUNTIME_OPEN"
BLOCK: Final = 512
ELF_SIZE: Final = 128
ZERO_DIGEST: Final = "0" * 64
MEMBERS: Final[Mapping[str, str]] = MappingProxyType(
    {"kimi_cli": "kimi", "codex_cli": "codex-aarch64-unknown-linux-musl", "copilot_cli": "copilot"}
)
BINARIES: Final[Mapping[str, str]] = MappingProxyType(
    {"kimi_cli": "kimi", "codex_cli": "codex", "copilot_cli": "copilot"}
)
ARTIFACT_PATHS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "kimi_cli": "artifact/kimi-code-linux-arm64.tar.gz",
        "codex_cli": "artifact/codex-aarch64-unknown-linux-musl.tar.gz",
        "copilot_cli": "artifact/copilot-linux-arm64.tar.gz",
    }
)
VERSIONS: Final[Mapping[str, str]] = MappingProxyType(
    {"kimi_cli": "2.1.1", "codex_cli": "0.162.1", "copilot_cli": "1.0.95"}
)
SOURCE_URLS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "kimi_cli": "https://code.kimi.ai/kimi-code/binaries/2.1.1/kimi-code-linux-arm64.tar.gz",
        "codex_cli": (
            "https://github.com/openai/codex/releases/download/rust-v0.162.1/"
            "codex-aarch64-unknown-linux-musl.tar.gz"
        ),
        "copilot_cli": (
            "https://github.com/github/copilot-cli/releases/download/v1.0.95/"
            "copilot-linux-arm64.tar.gz"
        ),
    }
)
TARGET_ROOTS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "kimi_cli": "/data/bin/kimi_cli/2.1.1",
        "codex_cli": "/data/bin/codex_cli/0.162.1",
        "copilot_cli": "/data/bin/copilot_cli/1.0.95",
    }
)
# The largest approved archive pin (install-ai-tools.sh COPILOT_SIZE) and the verifier's stated
# bounds: 64 KiB of manifest, four tar records of overhead and 1 MiB of gzip margin.
LARGEST_APPROVED_ARCHIVE: Final = 115_973_697
MANIFEST_BOUND: Final = 64 * 1024
TAR_OVERHEAD: Final = 4 * 10_240
BUNDLE_MARGIN: Final = 1024 * 1024
# A gzip member header with no file name (FLG 0), MTIME 0, level 9 (XFL 2) and OS 255.
GZIP_HEADER: Final = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
POSIX_TAR_MAGIC: Final = b"ustar\x0000"
GNU_TAR_MAGIC: Final = b"ustar  \x00"
TAR_MAGIC: Final = slice(257, 265)
TAR_TYPEFLAG: Final = slice(156, 157)
# The member header form of each synthetic vendor archive: the pinned vendor archives carry the
# GNU magic (measured, commit ad4c6d189); Codex uses the POSIX form so both forms are verified.
FORMS: Final[Mapping[str, Literal[0, 1]]] = MappingProxyType(
    {
        "kimi_cli": tarfile.GNU_FORMAT,
        "codex_cli": tarfile.USTAR_FORMAT,
        "copilot_cli": tarfile.GNU_FORMAT,
    }
)
FLAGS: Final = ("installed_tree_measured", "signature_verified", "executed", "installed")
ENVELOPE_KEYS: Final = frozenset(
    {
        "format",
        "provider",
        "version",
        "platform",
        "source_url",
        "artifact_path",
        "artifact_format",
        "artifact_bytes",
        "artifact_sha256",
        "member_name",
        "binary_bytes",
        "binary_sha256",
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
# Every refusal code the verifier source raises itself; each is the verdict of a CASES row.
VERIFIER_CODES: Final = frozenset(
    {
        "INPUT_NOT_REGULAR",
        "INPUT_SIZE",
        "INPUT_CHANGED",
        "GZIP_INVALID",
        "TAR_SIZE",
        "GZIP_TRUNCATED",
        "GZIP_SECOND_MEMBER",
        "GZIP_TRAILING_BYTES",
        "GZIP_ENVELOPE",
        "TAR_HEADER",
        "TAR_NOT_USTAR",
        "TAR_PAX_HEADER",
        "TAR_LINK",
        "TAR_DEVICE",
        "TAR_MEMBER_TYPE",
        "TAR_MEMBER_NAME",
        "TAR_TRUNCATED",
        "TAR_TRAILING_DATA",
        "TAR_DUPLICATE_MEMBER",
        "TAR_MEMBER_SET",
        "TAR_MEMBER_ORDER",
        "TAR_MEMBER_MODE",
        "TAR_MEMBER_OWNER",
        "TAR_MEMBER_OWNER_NAME",
        "TAR_MEMBER_MTIME",
        "MANIFEST_SIZE",
        "MANIFEST_JSON",
        "MANIFEST_DUPLICATE_KEY",
        "MANIFEST_NONFINITE",
        "MANIFEST_SHAPE",
        "MANIFEST_NOT_CANONICAL",
        "MANIFEST_PROVIDER",
        "MANIFEST_FIELDS",
        "MANIFEST_FLAG",
        "MANIFEST_TREE_DIGEST",
        "MANIFEST_INSTALLED_TREE_DIGEST",
        "MANIFEST_MISMATCH",
        "BUNDLE_NOT_CANONICAL",
    }
)

Entries = list[tuple[tarfile.TarInfo, bytes]]


class Built(NamedTuple):
    root: Path
    provider: str
    path: Path
    report: dict[str, object]
    bundle: bytes
    archive: bytes


type Bundles = Mapping[str, Built]
type Runner = Callable[[Bundles, Path, ModuleType, pytest.MonkeyPatch], str]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _elf() -> bytes:
    """A synthetic ELF64 LE AArch64 ET_EXEC header followed by a nonzero body."""
    content = bytearray(ELF_SIZE)
    content[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", content, 16, 2, 183, 1)
    struct.pack_into("<H", content, 52, 64)
    content[64:] = bytes(range(1, ELF_SIZE - 63))
    return bytes(content)


ELF = _elf()
# Another valid binary of the same size: only its last body byte differs.
OTHER_ELF = ELF[:-1] + b"\xff"


def _vendor_archive(provider: str, tar_format: Literal[0, 1], binary: bytes = ELF) -> bytes:
    """One synthetic vendor archive: a single 0755 member shaped like the pinned vendor members
    (uid/gid 1001, mtime 0), its zero padding and two zero end blocks."""
    info = tarfile.TarInfo(MEMBERS[provider])
    info.size = len(binary)
    info.mode = 0o755
    info.type = tarfile.REGTYPE
    info.uid = info.gid = 1001
    info.mtime = 0
    header = info.tobuf(tar_format, "utf-8", "strict")
    body = binary + bytes(-len(binary) % BLOCK) + bytes(2 * BLOCK)
    return gzip.compress(header + body, mtime=0)


def _pin_all(monkeypatch: pytest.MonkeyPatch, archives: Mapping[str, bytes]) -> None:
    """Pin every row of the builder's table to its synthetic archive. Names, URLs and versions
    stay the approved ones; only Kimi keeps a binary pin, as in the approved table."""
    rows = {
        provider: dataclasses.replace(
            builder.PINS[provider],
            archive_bytes=len(archives[provider]),
            archive_sha256=_sha(archives[provider]),
            binary_bytes=ELF_SIZE if builder.PINS[provider].binary_bytes is not None else None,
            binary_sha256=_sha(ELF) if builder.PINS[provider].binary_sha256 is not None else None,
        )
        for provider in PROVIDERS
    }
    monkeypatch.setattr(builder, "PINS", MappingProxyType(rows))


def _build_all(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    forms: Mapping[str, Literal[0, 1]] = FORMS,
) -> dict[str, Built]:
    """Build one bundle per provider with the real builder, from freshly made archives."""
    archives = {provider: _vendor_archive(provider, forms[provider]) for provider in PROVIDERS}
    _pin_all(monkeypatch, archives)
    built: dict[str, Built] = {}
    for provider in PROVIDERS:
        source = root / f"{provider}.vendor.tar.gz"
        source.write_bytes(archives[provider])
        path = root / f"{provider}.bundle.tar.gz"
        report = builder.build_bundle(provider, source, path)
        built[provider] = Built(root, provider, path, report, path.read_bytes(), archives[provider])
    return built


@pytest.fixture
def bundles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Built]:
    root = tmp_path / "built"
    root.mkdir()
    return _build_all(root, monkeypatch)


def _gz(archive: bytes) -> bytes:
    output = io.BytesIO()
    with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0, compresslevel=9) as zipped:
        zipped.write(archive)
    return output.getvalue()


def _reencoded(
    archive: bytes,
    *,
    level: int = 9,
    split: bool = False,
    header: bytes = GZIP_HEADER,
    optional: bytes = b"",
) -> bytes:
    """One gzip member built by hand: any deflate encoding, any header bytes."""
    raw = zlib.compressobj(level, zlib.DEFLATED, -zlib.MAX_WBITS)
    half = len(archive) // 2 if split else len(archive)
    body = raw.compress(archive[:half]) + raw.flush(zlib.Z_FULL_FLUSH if split else zlib.Z_NO_FLUSH)
    body += raw.compress(archive[half:]) + raw.flush()
    return header + optional + body + struct.pack("<II", zlib.crc32(archive), len(archive))


def _gzip_header(*, flg: int = 0, mtime: int = 0, xfl: int = 2, system: int = 255) -> bytes:
    return b"\x1f\x8b\x08" + bytes([flg]) + struct.pack("<I", mtime) + bytes([xfl, system])


def _unpack(archive: bytes) -> Entries:
    entries: Entries = []
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as source:
        for member in source.getmembers():
            stream = source.extractfile(member)
            assert stream is not None
            entries.append((member, stream.read()))
    return entries


def _pack(entries: Entries, tar_format: Literal[0, 1, 2] = tarfile.USTAR_FORMAT) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tar_format) as archive:
        for entry, payload in entries:
            archive.addfile(entry, io.BytesIO(payload) if entry.isreg() else None)
    return output.getvalue()


def _entry(name: str, payload: bytes) -> tuple[tarfile.TarInfo, bytes]:
    entry = tarfile.TarInfo(name)
    entry.type = tarfile.REGTYPE
    entry.size = len(payload)
    entry.mode = 0o644
    return entry, payload


def _canonical(data: object) -> bytes:
    return (
        json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        + b"\n"
    )


def _padded(size: int) -> int:
    return size + (-size % BLOCK)


def _flip(data: bytes, index: int) -> bytes:
    changed = bytearray(data)
    changed[index] ^= 1
    return bytes(changed)


def _tree_sha256(provider: str) -> str:
    """trader.cli-tree.v1 of the one installed file, recomputed from the synthetic binary."""
    inventory = [
        {
            "path": "bin/" + BINARIES[provider],
            "bytes": ELF_SIZE,
            "mode": "0555",
            "sha256": _sha(ELF),
        }
    ]
    return _sha(_canonical({"format": "trader.cli-tree.v1", "files": inventory}))


def _candidate_sha256(rows: list[list[object]]) -> str:
    """IMAGE brain.cli.tree.v1 over candidate rows: no trailing LF, integer modes."""
    return _sha(
        json.dumps(["brain.cli.tree.v1", rows], ensure_ascii=True, separators=(",", ":")).encode(
            "ascii"
        )
    )


def _candidate_rows(provider: str) -> list[list[object]]:
    return [
        ["bin", "dir", 0o755, 0, None],
        ["bin/" + BINARIES[provider], "file", 0o555, ELF_SIZE, _sha(ELF)],
    ]


def _tar_limit_of(archives: list[bytes]) -> int:
    return max(len(archive) for archive in archives) + MANIFEST_BOUND + TAR_OVERHEAD


def _bundle_limit_of(tar_limit: int) -> int:
    return tar_limit + tar_limit // BLOCK + BUNDLE_MARGIN


def _verdict(module: ModuleType, path: Path) -> str:
    """What the CLI would decide: the refusal code, INPUT_INVALID or the status; for an error
    a mutant lets escape, its class name."""
    try:
        report = module.verify_bundle(path)
    except QualificationError as exc:
        return str(exc)
    except (ValueError, OSError):
        return "INPUT_INVALID"
    except Exception as exc:  # noqa: BLE001 - a mutant may let any error escape; its class is the verdict
        return type(exc).__name__
    return str(report["status"])


def _mutant(name: str) -> ModuleType:
    """The repository's own verifier text with one named mutant applied, executed in memory."""
    filename = verifier.__file__
    source = Path(filename).read_text(encoding="utf-8")
    for old, new in MUTANTS[name]:
        assert source.count(old) == 1, (name, old)
        source = source.replace(old, new)
    module = ModuleType(verifier.__name__ + "_mutant")
    module.__dict__.update(__file__=filename, __package__="scripts.deploy")
    exec(compile(source, filename, "exec"), module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


# --- runners: each changes one property of a genuine bundle and returns the verdict ----------


def _bundle_runner(make: Callable[[Built], bytes], provider: str = "kimi_cli") -> Runner:
    def run(bundles: Bundles, scratch: Path, module: ModuleType, _patch: pytest.MonkeyPatch) -> str:
        built = bundles[provider]
        bundle = make(built)
        assert bundle != built.bundle
        path = scratch / "case.tar.gz"
        path.write_bytes(bundle)
        return _verdict(module, path)

    return run


def _entries_runner(mutate: Callable[[Entries], Entries], provider: str = "kimi_cli") -> Runner:
    def make(built: Built) -> bytes:
        return _gz(_pack(mutate(_unpack(gzip.decompress(built.bundle)))))

    return _bundle_runner(make, provider)


def _tar_runner(change: Callable[[bytes, Built], bytes]) -> Runner:
    def make(built: Built) -> bytes:
        return _gz(change(gzip.decompress(built.bundle), built))

    return _bundle_runner(make)


def _reheadered(header: bytes, optional: bytes) -> Runner:
    def make(built: Built) -> bytes:
        archive = gzip.decompress(built.bundle)
        bundle = _reencoded(archive, header=header, optional=optional)
        # A well-formed member with the canonical payload: only the header differs.
        assert gzip.decompress(bundle) == archive
        assert bundle[: len(GZIP_HEADER)] != GZIP_HEADER
        return bundle

    return _bundle_runner(make)


def _with_manifest(mutate: Callable[[dict[str, object]], bytes]) -> Callable[[Entries], Entries]:
    def replace(entries: Entries) -> Entries:
        data = json.loads(entries[1][1])
        assert type(data) is dict
        raw = mutate(data)
        entries[1][0].size = len(raw)
        return [entries[0], (entries[1][0], raw)]

    return replace


def _manifest_runner(mutate: Callable[[dict[str, object]], bytes]) -> Runner:
    return _entries_runner(_with_manifest(mutate))


def _artifact_replaced(change: Callable[[bytes], bytes]) -> Callable[[Entries], Entries]:
    def replace(entries: Entries) -> Entries:
        content = change(entries[0][1])
        assert content != entries[0][1]
        entries[0][0].size = len(content)
        return [(entries[0][0], content), entries[1]]

    return replace


def _pin_runner(provider: str, change: Callable[[builder.PinRow], builder.PinRow]) -> Runner:
    """Change one row of the pin table after the build; the verifier reads it at call time."""

    def run(
        bundles: Bundles, _scratch: Path, module: ModuleType, monkeypatch: pytest.MonkeyPatch
    ) -> str:
        with monkeypatch.context() as patch:
            changed = change(builder.PINS[provider])
            assert changed != builder.PINS[provider]
            patch.setattr(builder, "PINS", MappingProxyType({**builder.PINS, provider: changed}))
            return _verdict(module, bundles[provider].path)

    return run


def _row_swap(
    bundles: Bundles, _scratch: Path, module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> str:
    """File the Kimi row under codex_cli too, then verify the untouched Kimi bundle."""
    with monkeypatch.context() as patch:
        kimi = builder.PINS["kimi_cli"]
        patch.setattr(builder, "PINS", MappingProxyType({**builder.PINS, "codex_cli": kimi}))
        return _verdict(module, bundles["kimi_cli"].path)


def _symlink_input(
    bundles: Bundles, scratch: Path, module: ModuleType, _patch: pytest.MonkeyPatch
) -> str:
    link = scratch / "link.tar.gz"
    link.symlink_to(bundles["kimi_cli"].path)
    return _verdict(module, link)


def _still_names(descriptor: int, device: int, inode: int) -> bool:
    try:
        info = os.fstat(descriptor)
    except OSError:
        return False
    return (info.st_dev, info.st_ino) == (device, inode)


@contextmanager
def _closing_descriptors_of(monkeypatch: pytest.MonkeyPatch, path: Path) -> Iterator[None]:
    """Close the descriptors a verification opened on ``path`` and left open, and nothing else.

    os.fdopen leaves a directory descriptor open when it refuses it (IsADirectoryError); only a
    mutant without the lstat S_ISREG check opens one. A recorded descriptor is closed only while
    it still names the inode it was opened on.
    """
    original_open = os.open
    opened: list[tuple[int, int, int]] = []

    def record(target: Path, flags: int) -> int:
        descriptor = original_open(target, flags)
        if target == path:
            info = os.fstat(descriptor)
            opened.append((descriptor, info.st_dev, info.st_ino))
        return descriptor

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", record)
        try:
            yield
        finally:
            for descriptor, device, inode in opened:
                if _still_names(descriptor, device, inode):
                    os.close(descriptor)


def _directory_input(
    _bundles: Bundles, scratch: Path, module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> str:
    directory = scratch / "directory.tar.gz"
    directory.mkdir()
    with _closing_descriptors_of(monkeypatch, directory):
        return _verdict(module, directory)


def _fifo_input(
    _bundles: Bundles, scratch: Path, module: ModuleType, _patch: pytest.MonkeyPatch
) -> str:
    fifo = scratch / "fifo.tar.gz"
    os.mkfifo(fifo)
    return _verdict(module, fifo)


def _empty_input(
    _bundles: Bundles, scratch: Path, module: ModuleType, _patch: pytest.MonkeyPatch
) -> str:
    path = scratch / "empty.tar.gz"
    path.write_bytes(b"")
    return _verdict(module, path)


def _oversize_input(
    bundles: Bundles, scratch: Path, module: ModuleType, _patch: pytest.MonkeyPatch
) -> str:
    """The genuine bundle padded to one byte above the bound recomputed from the pinned sizes."""
    built = bundles["kimi_cli"]
    limit = _bundle_limit_of(_tar_limit_of([item.archive for item in bundles.values()]))
    path = scratch / "oversize.tar.gz"
    path.write_bytes(built.bundle + bytes(limit + 1 - len(built.bundle)))
    return _verdict(module, path)


def _stable(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns)


def _replaced_at_open(
    bundles: Bundles, scratch: Path, module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> str:
    """Put a same-byte replacement at the path only around the open, then the original back.

    The path checks before and after the read see the unchanged original; the descriptor holds
    the replacement, so only the descriptor identity comparisons can refuse it.
    """
    path = scratch / "bundle.tar.gz"
    path.write_bytes(bundles["kimi_cli"].bundle)
    replacement, stash = scratch / "replacement.tar.gz", scratch / "original.tar.gz"
    replacement.write_bytes(path.read_bytes())
    before = path.lstat()
    original_open = os.open
    swapped: list[Path] = []

    def swap_around_open(target: Path, flags: int) -> int:
        if target != path or swapped:
            return original_open(target, flags)
        swapped.append(target)
        path.replace(stash)
        replacement.replace(path)
        try:
            return original_open(target, flags)
        finally:
            stash.replace(path)

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", swap_around_open)
        verdict = _verdict(module, path)
    assert swapped == [path]
    assert _stable(path.lstat()) == _stable(before)
    assert not replacement.exists()
    assert not stash.exists()
    return verdict


def _replaced_after_read(
    bundles: Bundles, scratch: Path, module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> str:
    """Put a same-byte replacement at the path right after the post-read descriptor fstat.

    The descriptor read the original bytes unchanged, so only the final path re-check can see
    that the path now names another inode.
    """
    content = bundles["kimi_cli"].bundle
    path = scratch / "bundle.tar.gz"
    path.write_bytes(content)
    replacement = scratch / "replacement.tar.gz"
    replacement.write_bytes(content)
    before = path.lstat()
    original_fstat = os.fstat
    observed: list[int] = []

    def replace_after_second_fstat(descriptor: int) -> os.stat_result:
        result = original_fstat(descriptor)
        if (result.st_dev, result.st_ino) == (before.st_dev, before.st_ino):
            observed.append(descriptor)
            if len(observed) == 2:
                replacement.replace(path)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(os, "fstat", replace_after_second_fstat)
        verdict = _verdict(module, path)
    assert len(observed) == 2
    assert path.lstat().st_ino != before.st_ino
    assert path.read_bytes() == content
    return verdict


# --- mutations of the bundle's members --------------------------------------------------------


def _extra(entries: Entries) -> Entries:
    return [*entries, _entry("notes.txt", b"x")]


def _missing_artifact(entries: Entries) -> Entries:
    return entries[1:]


def _missing_manifest(entries: Entries) -> Entries:
    return entries[:1]


def _reordered(entries: Entries) -> Entries:
    return entries[::-1]


def _duplicate(entries: Entries) -> Entries:
    return [*entries, (copy.copy(entries[1][0]), entries[1][1])]


def _retyped(kind: bytes, linkname: str = "") -> Callable[[Entries], Entries]:
    def mutate(entries: Entries) -> Entries:
        entry = entries[1][0]
        entry.type = kind
        entry.linkname = linkname
        entry.size = 0
        return entries

    return mutate


def _renamed(index: int, name: str) -> Callable[[Entries], Entries]:
    def mutate(entries: Entries) -> Entries:
        entries[index][0].name = name
        return entries

    return mutate


def _field(index: int, name: str, value: object) -> Callable[[Entries], Entries]:
    def mutate(entries: Entries) -> Entries:
        setattr(entries[index][0], name, value)
        return entries

    return mutate


def _provider_swap(entries: Entries) -> Entries:
    """Claim codex_cli and name the artifact member as Codex's; the bytes stay Kimi's."""
    swapped = _with_manifest(_edited("provider", "codex_cli"))(entries)
    swapped[0][0].name = ARTIFACT_PATHS["codex_cli"]
    return swapped


# --- mutations of the uncompressed bundle tar -------------------------------------------------


def _offsets(tar: bytes, built: Built) -> tuple[int, int, int]:
    """The manifest payload start, its padded end and its size, measured on the genuine tar."""
    manifest = _unpack(tar)[1][1]
    header_end = BLOCK + _padded(len(built.archive)) + BLOCK
    padded_end = header_end + _padded(len(manifest))
    assert tar[header_end : header_end + len(manifest)] == manifest
    assert tar[padded_end:] == bytes(len(tar) - padded_end)
    return header_end, padded_end, len(manifest)


def _checksum_digit(tar: bytes, _built: Built) -> bytes:
    # One digit of the first header's octal checksum ("%06o"), still an octal digit when flipped.
    assert tar[150:151] in {b"0", b"1", b"2", b"3", b"4", b"5", b"6", b"7"}
    return _flip(tar, 150)


def _gnu_magic(tar: bytes, _built: Built) -> bytes:
    gnu = _pack(_unpack(tar), tarfile.GNU_FORMAT)
    assert gnu[TAR_MAGIC] == GNU_TAR_MAGIC
    return gnu


def _pax_record(tar: bytes, _built: Built) -> bytes:
    entries = _unpack(tar)
    # A PAX archive without extended records is byte-identical USTAR; add one record.
    assert _pack(entries, tarfile.PAX_FORMAT) == tar
    entries[0][0].pax_headers = {"comment": "x"}
    extended = _pack(entries, tarfile.PAX_FORMAT)
    assert extended[TAR_TYPEFLAG] == b"x"
    return extended


def _no_end_block(tar: bytes, built: Built) -> bytes:
    _, padded_end, _ = _offsets(tar, built)
    return tar[:padded_end]


def _one_end_block(tar: bytes, built: Built) -> bytes:
    _, padded_end, _ = _offsets(tar, built)
    return tar[: padded_end + BLOCK]


def _two_end_blocks(tar: bytes, built: Built) -> bytes:
    # Exactly two end blocks is a complete tar, but not the builder's full record.
    _, padded_end, _ = _offsets(tar, built)
    assert len(tar) > padded_end + 2 * BLOCK
    return tar[: padded_end + 2 * BLOCK]


def _cut_in_manifest(tar: bytes, built: Built) -> bytes:
    # Block-aligned, inside the manifest payload: the header announces more than remains.
    header_end, _, size = _offsets(tar, built)
    assert size > BLOCK
    return tar[: header_end + BLOCK]


def _partial_block_after_end(tar: bytes, _built: Built) -> bytes:
    return tar + bytes(100)


def _trailing_data(tar: bytes, _built: Built) -> bytes:
    assert tar[-1] == 0
    return tar[:-1] + b"\x01"


def _oversized_tar(tar: bytes, _built: Built) -> bytes:
    return tar + bytes(200_000)


# --- mutations of manifest.json ---------------------------------------------------------------


def _edited(key: str, value: object) -> Callable[[dict[str, object]], bytes]:
    def mutate(data: dict[str, object]) -> bytes:
        assert key in data
        assert data[key] != value or type(data[key]) is not type(value)
        data[key] = value
        return _canonical(data)

    return mutate


def _bumped(key: str) -> Callable[[dict[str, object]], bytes]:
    def mutate(data: dict[str, object]) -> bytes:
        value = data[key]
        assert type(value) is int
        data[key] = value + 1
        return _canonical(data)

    return mutate


def _removed(key: str) -> Callable[[dict[str, object]], bytes]:
    def mutate(data: dict[str, object]) -> bytes:
        del data[key]
        return _canonical(data)

    return mutate


def _added(data: dict[str, object]) -> bytes:
    data["activated"] = False
    return _canonical(data)


def _float_mode(data: dict[str, object]) -> bytes:
    inventory = json.loads(json.dumps(data["candidate_installed_tree_inventory"]))
    assert inventory[0][2] == 493
    inventory[0][2] = 493.0
    data["candidate_installed_tree_inventory"] = inventory
    return _canonical(data)


def _archive_file_mode(data: dict[str, object]) -> bytes:
    # The vendor member mode 0755 in place of the installed, IMAGE-admitted 0555.
    inventory = json.loads(json.dumps(data["tree_inventory"]))
    assert inventory[0]["mode"] == "0555"
    inventory[0]["mode"] = "0755"
    data["tree_inventory"] = inventory
    return _canonical(data)


def _indented(data: dict[str, object]) -> bytes:
    return json.dumps(data, sort_keys=True, indent=2).encode("ascii") + b"\n"


def _unsorted(data: dict[str, object]) -> bytes:
    pairs = dict(reversed(list(data.items())))
    return json.dumps(pairs, separators=(",", ":")).encode("ascii") + b"\n"


def _no_newline(data: dict[str, object]) -> bytes:
    return _canonical(data)[:-1]


def _duplicate_key(data: dict[str, object]) -> bytes:
    raw = _canonical(data)
    assert raw.startswith(b'{"artifact_bytes":')
    return b'{"executed":false,' + raw[1:]


def _executed_as(literal: bytes) -> Callable[[dict[str, object]], bytes]:
    def mutate(data: dict[str, object]) -> bytes:
        raw = _canonical(data)
        assert raw.count(b'"executed":false') == 1
        return raw.replace(b'"executed":false', b'"executed":' + literal)

    return mutate


def _array(_data: dict[str, object]) -> bytes:
    return b"[]\n"


def _not_json(_data: dict[str, object]) -> bytes:
    return b"{\n"


def _not_utf8(_data: dict[str, object]) -> bytes:
    return b"\xff\n"


def _empty(_data: dict[str, object]) -> bytes:
    return b""


def _oversized(data: dict[str, object]) -> bytes:
    data["source_url"] = "x" * (64 * 1024)
    raw = _canonical(data)
    assert len(raw) > MANIFEST_BOUND
    return raw


class Case(NamedTuple):
    """One refusal control: its runner, the real verifier's verdict and the mutant that bites."""

    run: Runner
    verdict: str
    mutant: str


def _flagged(key: str) -> Case:
    return Case(_manifest_runner(_edited(key, value=True)), "MANIFEST_FLAG", "drop-false-flags")


def _mismatched(key: str, value: object) -> Case:
    return Case(_manifest_runner(_edited(key, value)), "MANIFEST_MISMATCH", "drop-manifest-compare")


def _provider_case(value: object) -> Case:
    return Case(
        _manifest_runner(_edited("provider", value)), "MANIFEST_PROVIDER", "drop-provider-check"
    )


def _not_canonical(mutate: Callable[[dict[str, object]], bytes]) -> Case:
    return Case(_manifest_runner(mutate), "MANIFEST_NOT_CANONICAL", "drop-canonical-check")


def _envelope(header: bytes, optional: bytes = b"") -> Case:
    return Case(_reheadered(header, optional), "GZIP_ENVELOPE", "drop-gzip-envelope")


OTHER_KIMI_URL: Final = (
    "https://code.kimi.ai/kimi-code/binaries/2.1.1/kimi-code-linux-arm64-v2.tar.gz"
)
HEADER_CRC: Final = struct.pack("<H", zlib.crc32(_gzip_header(flg=2)) & 0xFFFF)

# Each refusal control and the named verifier mutant that turns it RED (another verdict).
CASES: Final[Mapping[str, Case]] = MappingProxyType(
    {
        # One bounded no-follow snapshot of a regular file.
        "input-symlink": Case(_symlink_input, "INPUT_NOT_REGULAR", "drop-lstat-regular"),
        "input-directory": Case(_directory_input, "INPUT_NOT_REGULAR", "drop-lstat-regular"),
        "input-fifo": Case(_fifo_input, "INPUT_NOT_REGULAR", "drop-lstat-regular"),
        "input-empty": Case(_empty_input, "INPUT_SIZE", "drop-size-bound"),
        "input-oversize": Case(_oversize_input, "INPUT_SIZE", "drop-size-bound"),
        "input-replaced-at-open": Case(
            _replaced_at_open, "INPUT_CHANGED", "drop-both-descriptor-identities"
        ),
        "input-replaced-after-read": Case(
            _replaced_after_read, "INPUT_CHANGED", "drop-path-recheck"
        ),
        # Exactly one complete gzip member with the builder's fixed header.
        "gzip-trailing-byte": Case(
            _bundle_runner(lambda built: built.bundle + b"\0"),
            "GZIP_TRAILING_BYTES",
            "drop-gzip-tail",
        ),
        "gzip-second-member": Case(
            _bundle_runner(lambda built: built.bundle + built.bundle),
            "GZIP_SECOND_MEMBER",
            "drop-second-member",
        ),
        "gzip-missing-trailer": Case(
            _bundle_runner(lambda built: built.bundle[:-8]), "GZIP_TRUNCATED", "drop-gzip-eof"
        ),
        "gzip-partial-trailer": Case(
            _bundle_runner(lambda built: built.bundle[:-1]), "GZIP_TRUNCATED", "drop-gzip-eof"
        ),
        "gzip-crc32": Case(
            _bundle_runner(lambda built: _flip(built.bundle, -8)),
            "GZIP_INVALID",
            "drop-gzip-error-mapping",
        ),
        "gzip-isize": Case(
            _bundle_runner(lambda built: _flip(built.bundle, -4)),
            "GZIP_INVALID",
            "drop-gzip-error-mapping",
        ),
        "gzip-not-gzip": Case(
            _bundle_runner(lambda built: gzip.decompress(built.bundle)),
            "GZIP_INVALID",
            "drop-gzip-error-mapping",
        ),
        "gzip-header-mtime": _envelope(_gzip_header(mtime=1)),
        "gzip-header-xfl-default": _envelope(_gzip_header(xfl=0)),
        "gzip-header-xfl-fastest": _envelope(_gzip_header(xfl=4)),
        "gzip-header-os-unix": _envelope(_gzip_header(system=3)),
        "gzip-header-file-name": _envelope(_gzip_header(flg=8), b"name\0"),
        "gzip-header-comment": _envelope(_gzip_header(flg=16), b"comment\0"),
        "gzip-header-extra-field": _envelope(_gzip_header(flg=4), struct.pack("<H", 4) + b"data"),
        "gzip-header-crc": _envelope(_gzip_header(flg=2), HEADER_CRC),
        "tar-size": Case(_tar_runner(_oversized_tar), "TAR_SIZE", "drop-tar-size"),
        # A strict hand parse of the uncompressed USTAR members.
        "tar-checksum": Case(_tar_runner(_checksum_digit), "TAR_HEADER", "drop-header-checksum"),
        "tar-gnu-magic": Case(_tar_runner(_gnu_magic), "TAR_NOT_USTAR", "drop-ustar-magic"),
        "tar-pax-header": Case(_tar_runner(_pax_record), "TAR_PAX_HEADER", "drop-pax-type"),
        "tar-symlink-member": Case(
            _entries_runner(_retyped(tarfile.SYMTYPE, "kimi")), "TAR_LINK", "drop-link-type"
        ),
        "tar-hardlink-member": Case(
            _entries_runner(_retyped(tarfile.LNKTYPE, ARTIFACT_PATHS["kimi_cli"])),
            "TAR_LINK",
            "drop-link-type",
        ),
        "tar-char-device": Case(
            _entries_runner(_retyped(tarfile.CHRTYPE)), "TAR_DEVICE", "drop-device-type"
        ),
        "tar-block-device": Case(
            _entries_runner(_retyped(tarfile.BLKTYPE)), "TAR_DEVICE", "drop-device-type"
        ),
        "tar-fifo-member": Case(
            _entries_runner(_retyped(tarfile.FIFOTYPE)), "TAR_DEVICE", "drop-device-type"
        ),
        # Under the mutant the directory's trailing slash fails the name parts instead.
        "tar-directory-member": Case(
            _entries_runner(_retyped(tarfile.DIRTYPE)), "TAR_MEMBER_TYPE", "drop-regular-type"
        ),
        "tar-name-prefix": Case(
            _entries_runner(_renamed(1, "d" * 100 + "/manifest.json")),
            "TAR_MEMBER_NAME",
            "drop-name-field-check",
        ),
        "tar-name-parent": Case(
            _entries_runner(_renamed(1, "../manifest.json")),
            "TAR_MEMBER_NAME",
            "drop-name-part-check",
        ),
        "tar-name-dot": Case(
            _entries_runner(_renamed(1, "./manifest.json")),
            "TAR_MEMBER_NAME",
            "drop-name-part-check",
        ),
        # Refused by both name checks: only dropping both lets it through (OVERLAPS).
        "tar-name-absolute": Case(
            _entries_runner(_renamed(1, "/manifest.json")),
            "TAR_MEMBER_NAME",
            "drop-both-name-checks",
        ),
        "tar-no-end-block": Case(_tar_runner(_no_end_block), "TAR_TRUNCATED", "drop-block-length"),
        "tar-one-end-block": Case(_tar_runner(_one_end_block), "TAR_TRUNCATED", "drop-tail-length"),
        "tar-partial-block-after-end": Case(
            _tar_runner(_partial_block_after_end), "TAR_TRUNCATED", "drop-block-multiple"
        ),
        # The payload bound and the next-block length check overlap here (OVERLAPS).
        "tar-cut-in-manifest": Case(
            _tar_runner(_cut_in_manifest), "TAR_TRUNCATED", "drop-end-bound-and-block-length"
        ),
        "tar-trailing-data": Case(
            _tar_runner(_trailing_data), "TAR_TRAILING_DATA", "drop-tail-zeros"
        ),
        # Exactly the builder's two members, names, order and metadata.
        "tar-duplicate-member": Case(
            _entries_runner(_duplicate), "TAR_DUPLICATE_MEMBER", "drop-duplicate-check"
        ),
        "tar-extra-member": Case(_entries_runner(_extra), "TAR_MEMBER_SET", "drop-member-set"),
        "tar-missing-artifact": Case(
            _entries_runner(_missing_artifact), "TAR_MEMBER_SET", "drop-member-set"
        ),
        "tar-missing-manifest": Case(
            _entries_runner(_missing_manifest), "TAR_MEMBER_SET", "drop-manifest-presence"
        ),
        "tar-renamed-artifact": Case(
            _entries_runner(_renamed(0, "artifact/other.tar.gz")),
            "TAR_MEMBER_SET",
            "drop-member-set",
        ),
        "tar-reordered": Case(_entries_runner(_reordered), "TAR_MEMBER_ORDER", "drop-member-order"),
        "tar-artifact-mode": Case(
            _entries_runner(_field(0, "mode", 0o755)), "TAR_MEMBER_MODE", "drop-member-mode"
        ),
        "tar-manifest-mode": Case(
            _entries_runner(_field(1, "mode", 0o600)), "TAR_MEMBER_MODE", "drop-member-mode"
        ),
        "tar-uid": Case(
            _entries_runner(_field(0, "uid", 1000)), "TAR_MEMBER_OWNER", "drop-member-owner"
        ),
        "tar-gid": Case(
            _entries_runner(_field(1, "gid", 1)), "TAR_MEMBER_OWNER", "drop-member-owner"
        ),
        "tar-uname": Case(
            _entries_runner(_field(0, "uname", "root")),
            "TAR_MEMBER_OWNER_NAME",
            "drop-owner-name",
        ),
        "tar-artifact-mtime": Case(
            _entries_runner(_field(0, "mtime", 1)), "TAR_MEMBER_MTIME", "drop-member-mtime"
        ),
        "tar-manifest-mtime": Case(
            _entries_runner(_field(1, "mtime", 1_700_000_000)),
            "TAR_MEMBER_MTIME",
            "drop-member-mtime",
        ),
        "tar-regular-linkname": Case(
            _entries_runner(_field(0, "linkname", "elsewhere")),
            "TAR_LINK",
            "drop-member-linkname",
        ),
        # Strict canonical JSON.
        "manifest-empty": Case(_manifest_runner(_empty), "MANIFEST_SIZE", "drop-manifest-size"),
        "manifest-oversized": Case(
            _manifest_runner(_oversized), "MANIFEST_SIZE", "drop-manifest-size"
        ),
        "manifest-not-json": Case(
            _manifest_runner(_not_json), "MANIFEST_JSON", "drop-json-error-mapping"
        ),
        "manifest-not-utf8": Case(
            _manifest_runner(_not_utf8), "MANIFEST_JSON", "drop-json-error-mapping"
        ),
        "manifest-duplicate-key": Case(
            _manifest_runner(_duplicate_key), "MANIFEST_DUPLICATE_KEY", "drop-duplicate-key"
        ),
        "manifest-nan": Case(
            _manifest_runner(_executed_as(b"NaN")), "MANIFEST_NONFINITE", "default-constants"
        ),
        "manifest-negative-infinity": Case(
            _manifest_runner(_executed_as(b"-Infinity")),
            "MANIFEST_NONFINITE",
            "default-constants",
        ),
        "manifest-overflowing-number": Case(
            _manifest_runner(_executed_as(b"1e999")), "MANIFEST_NONFINITE", "default-floats"
        ),
        "manifest-array": Case(_manifest_runner(_array), "MANIFEST_SHAPE", "drop-shape-check"),
        "manifest-indented": _not_canonical(_indented),
        "manifest-unsorted": _not_canonical(_unsorted),
        "manifest-no-newline": _not_canonical(_no_newline),
        # The provider is one of the builder's PROVIDERS.
        "provider-claude_cli": _provider_case("claude_cli"),
        "provider-agy_cli": _provider_case("agy_cli"),
        "provider-upper-case": _provider_case("KIMI_CLI"),
        "provider-trailing-space": _provider_case("kimi_cli "),
        "provider-integer": _provider_case(7),
        "provider-missing": Case(
            _manifest_runner(_removed("provider")), "MANIFEST_PROVIDER", "drop-provider-check"
        ),
        "provider-swap": Case(_entries_runner(_provider_swap), "ARTIFACT_PIN", "drop-archive-pin"),
        # Each envelope field against the expectation recomputed from the artifact and the row.
        "field-format": _mismatched("format", "trader.cli-bundle.v2"),
        "field-provider": Case(
            _manifest_runner(_edited("provider", "codex_cli")),
            "TAR_MEMBER_SET",
            "drop-member-set",
        ),
        "field-version": _mismatched("version", "2.1.2"),
        "field-platform": _mismatched("platform", "linux-amd64"),
        "field-source_url": _mismatched("source_url", OTHER_KIMI_URL),
        "field-artifact_path": _mismatched("artifact_path", "artifact/kimi"),
        "field-artifact_format": _mismatched("artifact_format", "tar.gz-single-elf"),
        "field-artifact_bytes": Case(
            _manifest_runner(_bumped("artifact_bytes")),
            "MANIFEST_MISMATCH",
            "drop-manifest-compare",
        ),
        "field-artifact_sha256": _mismatched("artifact_sha256", ZERO_DIGEST),
        "field-member_name": _mismatched("member_name", "kimi-code"),
        "field-binary_bytes": Case(
            _manifest_runner(_bumped("binary_bytes")),
            "MANIFEST_MISMATCH",
            "drop-manifest-compare",
        ),
        "field-binary_sha256": _mismatched("binary_sha256", ZERO_DIGEST),
        "field-tree_format": _mismatched("tree_format", "trader.cli-tree.v2"),
        "field-tree_inventory": _mismatched("tree_inventory", []),
        "field-tree_sha256": Case(
            _manifest_runner(_edited("tree_sha256", ZERO_DIGEST)),
            "MANIFEST_TREE_DIGEST",
            "drop-tree-digest",
        ),
        "field-installed_tree_format": _mismatched("installed_tree_format", "brain.cli.tree.v2"),
        "field-candidate_installed_tree_inventory": _mismatched(
            "candidate_installed_tree_inventory", []
        ),
        "field-candidate_installed_tree_sha256": Case(
            _manifest_runner(_edited("candidate_installed_tree_sha256", ZERO_DIGEST)),
            "MANIFEST_INSTALLED_TREE_DIGEST",
            "drop-installed-tree-digest",
        ),
        "field-installed_tree_measured": _flagged("installed_tree_measured"),
        "field-qualification": _mismatched("qualification", "QUALIFIED"),
        "field-signature_verified": _flagged("signature_verified"),
        "field-executed": _flagged("executed"),
        "field-installed": _flagged("installed"),
        "flag-zero-is-not-false": Case(
            _manifest_runner(_edited("installed", 0)), "MANIFEST_FLAG", "drop-false-flags"
        ),
        "flag-null": Case(
            _manifest_runner(_edited("installed", None)), "MANIFEST_FLAG", "drop-false-flags"
        ),
        "float-mode": Case(
            _manifest_runner(_float_mode), "MANIFEST_MISMATCH", "drop-manifest-compare"
        ),
        "float-binary-bytes": _mismatched("binary_bytes", float(ELF_SIZE)),
        "tree-file-mode-0755": Case(
            _manifest_runner(_archive_file_mode), "MANIFEST_MISMATCH", "drop-manifest-compare"
        ),
        "manifest-extra-field": Case(
            _manifest_runner(_added), "MANIFEST_FIELDS", "drop-manifest-fields"
        ),
        "manifest-missing-field": Case(
            _manifest_runner(_removed("qualification")), "MANIFEST_FIELDS", "drop-manifest-fields"
        ),
        # The artifact against the row's archive pin, then the builder's own parse.
        "artifact-tampered-byte": Case(
            # The vendor gzip MTIME byte: still a valid archive of the same binary.
            _entries_runner(_artifact_replaced(lambda archive: _flip(archive, 4))),
            "ARTIFACT_PIN",
            "drop-archive-pin",
        ),
        "artifact-other-kimi-binary": Case(
            _entries_runner(
                _artifact_replaced(
                    lambda _archive: _vendor_archive("kimi_cli", FORMS["kimi_cli"], OTHER_ELF)
                )
            ),
            "ARTIFACT_PIN",
            "drop-archive-pin",
        ),
        "artifact-other-codex-binary": Case(
            _entries_runner(
                _artifact_replaced(
                    lambda _archive: _vendor_archive("codex_cli", FORMS["codex_cli"], OTHER_ELF)
                ),
                "codex_cli",
            ),
            "ARTIFACT_PIN",
            "drop-archive-pin",
        ),
        # The pin table changed after the build: it is read through the builder at call time.
        "pin-kimi-archive-sha256": Case(
            _pin_runner(
                "kimi_cli", lambda row: dataclasses.replace(row, archive_sha256=ZERO_DIGEST)
            ),
            "ARTIFACT_PIN",
            "drop-archive-pin",
        ),
        "pin-codex-archive-sha256": Case(
            _pin_runner(
                "codex_cli", lambda row: dataclasses.replace(row, archive_sha256=ZERO_DIGEST)
            ),
            "ARTIFACT_PIN",
            "drop-archive-pin",
        ),
        "pin-copilot-archive-sha256": Case(
            _pin_runner(
                "copilot_cli", lambda row: dataclasses.replace(row, archive_sha256=ZERO_DIGEST)
            ),
            "ARTIFACT_PIN",
            "drop-archive-pin",
        ),
        "pin-kimi-archive-bytes": Case(
            _pin_runner(
                "kimi_cli",
                lambda row: dataclasses.replace(row, archive_bytes=row.archive_bytes + 1),
            ),
            "ARTIFACT_PIN",
            "drop-archive-pin",
        ),
        "pin-kimi-binary-sha256": Case(
            _pin_runner(
                "kimi_cli", lambda row: dataclasses.replace(row, binary_sha256=ZERO_DIGEST)
            ),
            "BINARY_PIN",
            "trust-embedded-binary-facts",
        ),
        "pin-kimi-binary-bytes": Case(
            _pin_runner(
                "kimi_cli", lambda row: dataclasses.replace(row, binary_bytes=ELF_SIZE + 1)
            ),
            "BINARY_PIN",
            "trust-embedded-binary-facts",
        ),
        "pin-codex-binary-pin-added": Case(
            _pin_runner(
                "codex_cli",
                lambda row: dataclasses.replace(
                    row, binary_bytes=ELF_SIZE, binary_sha256=ZERO_DIGEST
                ),
            ),
            "BINARY_PIN",
            "trust-embedded-binary-facts",
        ),
        "pin-kimi-member-name": Case(
            _pin_runner("kimi_cli", lambda row: dataclasses.replace(row, member_name="kimi-code")),
            "TAR_MEMBER_NAME",
            "trust-embedded-binary-facts",
        ),
        "pin-kimi-version": Case(
            _pin_runner("kimi_cli", lambda row: dataclasses.replace(row, version="2.1.2")),
            "MANIFEST_MISMATCH",
            "drop-manifest-compare",
        ),
        "pin-kimi-source-url": Case(
            _pin_runner(
                "kimi_cli", lambda row: dataclasses.replace(row, source_url=OTHER_KIMI_URL)
            ),
            "TAR_MEMBER_SET",
            "drop-member-set",
        ),
        "pin-table-row-swap": Case(_row_swap, "PIN_TABLE", "bound-reads-raw-table"),
        # The builder's tar of the expected members must equal the decompressed archive.
        "tar-two-end-blocks-only": Case(
            _tar_runner(_two_end_blocks), "BUNDLE_NOT_CANONICAL", "drop-rebuild"
        ),
    }
)

# Single mutants that an overlapping guard leaves GREEN on a control (lesson 46); the control's
# own row names the combined mutant that bites.
OVERLAPS: Final = (
    ("input-replaced-at-open", "drop-open-identity"),
    ("input-replaced-at-open", "drop-read-identity"),
    ("input-replaced-at-open", "drop-path-recheck"),
    ("input-replaced-after-read", "drop-both-descriptor-identities"),
    ("tar-name-absolute", "drop-name-field-check"),
    ("tar-name-absolute", "drop-name-part-check"),
    ("tar-cut-in-manifest", "drop-end-bound"),
    ("tar-cut-in-manifest", "drop-block-length"),
)

# In-memory edits of the real verifier text: (exact unique original, replacement).
_OPEN_IDENTITY: Final = (
    "if not stat.S_ISREG(opened.st_mode) or _identity(opened) != _identity(before):",
    "if not stat.S_ISREG(opened.st_mode):",
)
_READ_IDENTITY: Final = ("or _identity(after) != _identity(before)", "or False")
_PATH_RECHECK: Final = ("or _identity(path.lstat()) != _identity(before)", "or False")
_NAME_FIELD: Final = (
    r'if block[345:500].strip(b"\0") or not name or name.startswith("/") or "\\" in name:',
    "if False:",
)
_NAME_PARTS: Final = ('if any(part in {"", ".", ".."} for part in name.split("/")):', "if False:")
_END_BOUND: Final = ("if end > len(archive):", "if False:")
_BLOCK_LENGTH: Final = ("if len(block) != BLOCK:", "if False:")
MUTANTS: Final[Mapping[str, tuple[tuple[str, str], ...]]] = MappingProxyType(
    {
        "drop-lstat-regular": (("if not stat.S_ISREG(before.st_mode):", "if False:"),),
        "drop-size-bound": (("if not 0 < before.st_size <= maximum:", "if False:"),),
        "drop-open-identity": (_OPEN_IDENTITY,),
        "drop-read-identity": (_READ_IDENTITY,),
        "drop-both-descriptor-identities": (_OPEN_IDENTITY, _READ_IDENTITY),
        "drop-path-recheck": (_PATH_RECHECK,),
        "drop-gzip-error-mapping": (("except zlib.error as exc:", "except MemoryError as exc:"),),
        "drop-tar-size": (("if len(payload) > limit:", "if False:"),),
        "drop-gzip-eof": (("if not stream.eof:", "if False:"),),
        "drop-gzip-tail": (("if stream.unused_data:", "if False:"),),
        "drop-second-member": (("if stream.unused_data.startswith(GZIP_MAGIC):", "if False:"),),
        "drop-gzip-envelope": (("if bundle[: len(GZIP_HEADER)] != GZIP_HEADER:", "if False:"),),
        "drop-header-checksum": (("if _octal(block[148:156]) != checksum:", "if False:"),),
        "drop-ustar-magic": ((r'if block[257:265] != b"ustar\x0000":', "if False:"),),
        "drop-pax-type": (("if kind in _PAX_TYPES:", "if False:"),),
        "drop-link-type": (("if kind in _LINK_TYPES:", "if False:"),),
        "drop-device-type": (("if kind in _DEVICE_TYPES:", "if False:"),),
        "drop-regular-type": (("if kind != _REGULAR:", "if False:"),),
        "drop-name-field-check": (_NAME_FIELD,),
        "drop-name-part-check": (_NAME_PARTS,),
        "drop-both-name-checks": (_NAME_FIELD, _NAME_PARTS),
        "drop-block-multiple": (("if not archive or len(archive) % BLOCK:", "if not archive:"),),
        "drop-block-length": (_BLOCK_LENGTH,),
        "drop-end-bound": (_END_BOUND,),
        "drop-end-bound-and-block-length": (_END_BOUND, _BLOCK_LENGTH),
        "drop-tail-length": (("if len(tail) < 2 * BLOCK:", "if False:"),),
        "drop-tail-zeros": ((r'if tail.strip(b"\0"):', "if False:"),),
        "drop-duplicate-check": (("if len(set(names)) != len(names):", "if False:"),),
        "drop-manifest-presence": (("if builder.MANIFEST_MEMBER not in names:", "if False:"),),
        "drop-member-mode": (('if fields["mode"] != MEMBER_MODE:', "if False:"),),
        "drop-member-owner": (('if fields["uid"] != 0 or fields["gid"] != 0:', "if False:"),),
        "drop-owner-name": (('if fields["owner_name_bytes"]:', "if False:"),),
        "drop-member-mtime": (('if fields["mtime"] != 0:', "if False:"),),
        "drop-member-linkname": (('if fields["linkname_bytes"]:', "if False:"),),
        "drop-manifest-size": (("if not 0 < len(raw) <= MAX_MANIFEST_BYTES:", "if False:"),),
        "drop-json-error-mapping": (
            (
                (
                    "except QualificationError:\n        raise\n"
                    "    except (ValueError, RecursionError) as exc:"
                ),
                "except QualificationError:\n        raise\n    except RecursionError as exc:",
            ),
        ),
        "drop-duplicate-key": (("if key in data:", "if False:"),),
        "default-constants": (("parse_constant=_constant,", ""),),
        "default-floats": (("parse_float=_number,", ""),),
        "drop-shape-check": (("if type(data) is not dict:", "if False:"),),
        "drop-canonical-check": (("if canonical != raw:", "if False:"),),
        "drop-provider-check": (
            ("if type(provider) is not str or provider not in builder.PROVIDERS:", "if False:"),
        ),
        "drop-member-set": (("if set(names) != set(expected):", "if False:"),),
        "drop-member-order": (("if names != expected:", "if False:"),),
        "drop-archive-pin": (
            ("builder._archive_pin(content, row)", "hashlib.sha256(content).hexdigest()"),
        ),
        "trust-embedded-binary-facts": (
            ("builder._inspect(content, row)", '(data["binary_bytes"], data["binary_sha256"])'),
        ),
        "bound-reads-raw-table": (
            (
                "max(builder._row(provider).archive_bytes for provider in builder.PROVIDERS)",
                "max(row.archive_bytes for row in builder.PINS.values())",
            ),
        ),
        "drop-manifest-fields": (("if set(data) != set(expected):", "if False:"),),
        "drop-false-flags": (("if data[flag] is not False:", "if False:"),),
        "drop-tree-digest": (('if data["tree_sha256"] != expected["tree_sha256"]:', "if False:"),),
        "drop-installed-tree-digest": (
            (
                (
                    'if data["candidate_installed_tree_sha256"]'
                    ' != expected["candidate_installed_tree_sha256"]:'
                ),
                "if False:",
            ),
        ),
        "drop-manifest-compare": (
            ("if builder._canonical(data[key]) != builder._canonical(value):", "if False:"),
        ),
        "drop-rebuild": (("if rebuilt != archive:", "if False:"),),
        "main-echoes-path": (
            (
                'print(json.dumps({"status": "REFUSED", "reason": reason}))',
                (
                    'print(json.dumps({"status": "REFUSED", "reason": reason,'
                    ' "bundle": str(args.bundle)}))'
                ),
            ),
        ),
    }
)


# --- positive controls ------------------------------------------------------------------------


def test_fixed_names_are_the_builder_names() -> None:
    # Equality pins of the literals the controls below iterate over.
    assert builder.PROVIDERS == PROVIDERS
    for provider in PROVIDERS:
        row = builder.PINS[provider]
        assert (row.version, row.source_url) == (VERSIONS[provider], SOURCE_URLS[provider])
        assert (row.member_name, row.binary_name) == (MEMBERS[provider], BINARIES[provider])
    assert verifier.GZIP_HEADER == GZIP_HEADER


@pytest.mark.parametrize("provider", PROVIDERS)
def test_mutation_helpers_are_identities_on_the_built_bundle(
    bundles: dict[str, Built], provider: str
) -> None:
    built = bundles[provider]
    archive = gzip.decompress(built.bundle)
    entries = _unpack(archive)
    assert [entry.name for entry, _payload in entries] == [
        ARTIFACT_PATHS[provider],
        "manifest.json",
    ]
    assert entries[0][1] == built.archive
    assert _pack(entries) == archive
    assert _gz(archive) == built.bundle
    assert _reencoded(archive) == built.bundle
    assert built.bundle[: len(GZIP_HEADER)] == GZIP_HEADER
    for entry, _payload in entries:
        assert archive[entry.offset : entry.offset + BLOCK][TAR_MAGIC] == POSIX_TAR_MAGIC
    data = json.loads(entries[1][1])
    assert set(data) == ENVELOPE_KEYS
    assert _canonical(data) == entries[1][1]


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize(
    "form",
    [
        pytest.param(tarfile.GNU_FORMAT, id="gnu-ustar-member"),
        pytest.param(tarfile.USTAR_FORMAT, id="ustar-member"),
    ],
)
def test_built_bundle_verifies_with_an_exact_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str, form: Literal[0, 1]
) -> None:
    # The whole closed report from independent recomputations. RED if a key is added or lost,
    # if a flag stops being the boolean False, or if a value leaves its recomputed form.
    built = _build_all(tmp_path, monkeypatch, dict.fromkeys(PROVIDERS, form))[provider]
    assert gzip.decompress(built.archive)[TAR_MAGIC] == (
        GNU_TAR_MAGIC if form == tarfile.GNU_FORMAT else POSIX_TAR_MAGIC
    )
    before = sorted(path.name for path in tmp_path.iterdir())
    report = verifier.verify_bundle(built.path)
    tar = gzip.decompress(built.bundle)
    assert report == {
        "status": STATUS,
        "format": "trader.cli-bundle.v1",
        "provider": provider,
        "version": VERSIONS[provider],
        "source_url": SOURCE_URLS[provider],
        "bundle_bytes": len(built.bundle),
        "bundle_sha256": _sha(built.bundle),
        "tar_bytes": len(tar),
        "tar_sha256": _sha(tar),
        "artifact_path": ARTIFACT_PATHS[provider],
        "artifact_format": "tar.gz-single-member",
        "artifact_bytes": len(built.archive),
        "artifact_sha256": _sha(built.archive),
        "member_name": MEMBERS[provider],
        "binary_name": BINARIES[provider],
        "binary_bytes": ELF_SIZE,
        "binary_sha256": _sha(ELF),
        "tree_sha256": _tree_sha256(provider),
        "installed_tree_format": "brain.cli.tree.v1",
        "candidate_installed_tree_sha256": _candidate_sha256(_candidate_rows(provider)),
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "install_plan": {
            "target_root": TARGET_ROOTS[provider],
            "owner_uid": 0,
            "owner_gid": 0,
            "effects_performed": False,
            "rows": [
                {"path": "bin", "kind": "dir", "mode": "0755", "bytes": 0, "sha256": None},
                {
                    "path": "bin/" + BINARIES[provider],
                    "kind": "file",
                    "mode": "0555",
                    "bytes": ELF_SIZE,
                    "sha256": _sha(ELF),
                    "source_member": ARTIFACT_PATHS[provider],
                    "archive_member": MEMBERS[provider],
                },
            ],
        },
    }
    # Dictionary equality takes 0 for False; the flags must be the booleans.
    for flag in FLAGS:
        assert report[flag] is False
    plan = report["install_plan"]
    assert type(plan) is dict
    assert plan["effects_performed"] is False
    # The plan is DATA only: nothing was created, extracted or rewritten.
    assert sorted(path.name for path in tmp_path.iterdir()) == before
    assert built.path.read_bytes() == built.bundle
    json.dumps(report)


@pytest.mark.parametrize("provider", PROVIDERS)
def test_report_reproduces_every_builder_report_field(
    bundles: dict[str, Built], provider: str
) -> None:
    built = bundles[provider]
    report = verifier.verify_bundle(built.path)
    assert built.report["status"] == "BUNDLE_BUILT_RUNTIME_OPEN"
    shared = set(built.report) - {"status"}
    assert shared <= set(report)
    for key in sorted(shared):
        assert report[key] == built.report[key], key


@pytest.mark.parametrize("provider", PROVIDERS)
def test_two_independent_builds_verify_to_one_tar_identity(
    bundles: dict[str, Built],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
) -> None:
    # B10 acceptance: the archive is made again from nothing in another directory and built
    # again; both bundles verify to one report and one tar_sha256, the recomputed digest of the
    # decompressed tar.
    first = bundles[provider]
    second_root = tmp_path / "second"
    second_root.mkdir()
    second = _build_all(second_root, monkeypatch)[provider]
    assert second.path != first.path
    assert second.archive == first.archive
    one, two = verifier.verify_bundle(first.path), verifier.verify_bundle(second.path)
    assert one == two
    tar = gzip.decompress(second.bundle)
    assert (
        one["tar_sha256"] == two["tar_sha256"] == _sha(tar) == _sha(gzip.decompress(first.bundle))
    )
    assert first.report["tar_sha256"] == second.report["tar_sha256"] == _sha(tar)
    # One host and one zlib: the gzip bytes agree here too, but they are not the identity.
    assert second.bundle == first.bundle
    assert one["bundle_sha256"] == _sha(first.bundle) != one["tar_sha256"]


@pytest.mark.parametrize(
    ("level", "split"),
    [
        pytest.param(0, False, id="stored"),
        pytest.param(1, False, id="fastest"),
        pytest.param(9, True, id="two-deflate-blocks"),
    ],
)
def test_acceptance_does_not_depend_on_the_deflate_encoder(
    bundles: dict[str, Built], tmp_path: Path, level: int, split: bool
) -> None:
    # What another zlib build does to the same payload: other compressed bytes, same tar.
    built = bundles["kimi_cli"]
    archive = gzip.decompress(built.bundle)
    bundle = _reencoded(archive, level=level, split=split)
    assert bundle != built.bundle
    assert gzip.decompress(bundle) == archive
    path = tmp_path / "re-deflated.tar.gz"
    path.write_bytes(bundle)
    report = verifier.verify_bundle(path)
    reference = verifier.verify_bundle(built.path)
    assert report["bundle_sha256"] == _sha(bundle) != reference["bundle_sha256"]
    assert report["bundle_bytes"] == len(bundle)
    assert report["tar_sha256"] == reference["tar_sha256"] == _sha(archive)
    variable = {"bundle_bytes", "bundle_sha256"}
    assert {key: value for key, value in report.items() if key not in variable} == {
        key: value for key, value in reference.items() if key not in variable
    }


@pytest.mark.parametrize("provider", PROVIDERS)
def test_install_plan_is_the_candidate_tree_of_the_archived_binary(
    bundles: dict[str, Built], provider: str
) -> None:
    report = verifier.verify_bundle(bundles[provider].path)
    plan = report["install_plan"]
    assert type(plan) is dict
    rows = plan["rows"]
    assert type(rows) is list
    # The installed file is the vendor archive's one binary member, not the archive itself.
    with tarfile.open(fileobj=io.BytesIO(bundles[provider].archive), mode="r:gz") as vendor:
        members = vendor.getmembers()
        assert [member.name for member in members] == [rows[1]["archive_member"]]
        stream = vendor.extractfile(members[0])
        assert stream is not None
        binary = stream.read()
    assert binary == ELF
    assert (rows[1]["bytes"], rows[1]["sha256"]) == (len(binary), _sha(binary))
    assert rows[1]["sha256"] != report["artifact_sha256"]
    candidate = [
        [row["path"], row["kind"], int(row["mode"], 8), row["bytes"], row["sha256"]] for row in rows
    ]
    assert candidate == _candidate_rows(provider)
    assert _candidate_sha256(candidate) == report["candidate_installed_tree_sha256"]
    assert f"{plan['target_root']}/{rows[1]['path']}" == (
        TARGET_ROOTS[provider] + "/bin/" + BINARIES[provider]
    )
    assert (plan["owner_uid"], plan["owner_gid"]) == (0, 0)


def test_bound_follows_the_largest_pinned_archive(
    bundles: dict[str, Built], monkeypatch: pytest.MonkeyPatch
) -> None:
    # The bound is read through the pin table at call time. RED for a verifier with a fixed
    # bound of its own, or one that ignores the manifest or overhead margin.
    archives = [built.archive for built in bundles.values()]
    assert verifier._tar_limit() == _tar_limit_of(archives)
    assert verifier._bundle_limit() == _bundle_limit_of(_tar_limit_of(archives))
    monkeypatch.undo()
    approved = LARGEST_APPROVED_ARCHIVE + MANIFEST_BOUND + TAR_OVERHEAD
    assert builder.PINS["copilot_cli"].archive_bytes == LARGEST_APPROVED_ARCHIVE
    assert verifier._tar_limit() == approved
    assert verifier._bundle_limit() == _bundle_limit_of(approved)


def test_size_bound_admits_exactly_its_limit(bundles: dict[str, Built], tmp_path: Path) -> None:
    # The boundary of input-oversize: one byte less reaches the gzip checks.
    built = bundles["kimi_cli"]
    limit = _bundle_limit_of(_tar_limit_of([item.archive for item in bundles.values()]))
    path = tmp_path / "at-limit.tar.gz"
    path.write_bytes(built.bundle + bytes(limit - len(built.bundle)))
    assert path.stat().st_size == limit
    assert _verdict(verifier, path) == "GZIP_TRAILING_BYTES"


def test_gzip_header_rows_differ_only_in_the_header(bundles: dict[str, Built]) -> None:
    archive = gzip.decompress(bundles["kimi_cli"].bundle)
    for header in (
        _gzip_header(mtime=1),
        _gzip_header(xfl=0),
        _gzip_header(xfl=4),
        _gzip_header(system=3),
        _gzip_header(flg=8),
        _gzip_header(flg=16),
        _gzip_header(flg=4),
        _gzip_header(flg=2),
    ):
        assert len(header) == len(GZIP_HEADER)
        assert sum(left != right for left, right in zip(header, GZIP_HEADER, strict=True)) == 1
    assert _reencoded(archive, header=_gzip_header()) == bundles["kimi_cli"].bundle


def test_docstring_keeps_the_open_bindings_and_the_one_verifier() -> None:
    assert verifier.__doc__ is not None
    text = " ".join(verifier.__doc__.split())
    for phrase in (
        "ONE read half of the single producer scripts/deploy/build_pinned_cli_bundle.py",
        "artifact_format tar.gz-single-member",
        "verify_codex_copilot_bundle.py",
        "Kimi and Copilot have no ProviderSpec",
        "bindings stay OPEN and none is invented",
        "no signature is verified",
    ):
        assert phrase in text, phrase


# --- refusal controls and their measured mutants ----------------------------------------------


@pytest.mark.parametrize("name", sorted(CASES))
def test_refusal_control_and_its_named_mutant(
    bundles: dict[str, Built], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    # Lesson 46/81: the control runs on the real verifier first, then the named mutant of the
    # real verifier text runs on the same input with the same comparison and must change it.
    case = CASES[name]
    control, mutated = tmp_path / "control", tmp_path / "mutant"
    control.mkdir()
    mutated.mkdir()
    assert case.verdict != STATUS
    assert case.run(bundles, control, verifier, monkeypatch) == case.verdict
    assert case.run(bundles, mutated, _mutant(case.mutant), monkeypatch) != case.verdict


@pytest.mark.parametrize(
    ("name", "mutant"), [pytest.param(*row, id=f"{row[0]}:{row[1]}") for row in OVERLAPS]
)
def test_overlapping_single_mutant_is_measured(
    bundles: dict[str, Built],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    mutant: str,
) -> None:
    case = CASES[name]
    control, mutated = tmp_path / "control", tmp_path / "mutant"
    control.mkdir()
    mutated.mkdir()
    assert case.run(bundles, control, verifier, monkeypatch) == case.verdict
    assert case.run(bundles, mutated, _mutant(mutant), monkeypatch) == case.verdict


@pytest.mark.parametrize("mutant", sorted(MUTANTS))
def test_each_mutant_still_verifies_the_genuine_bundles(
    bundles: dict[str, Built], mutant: str
) -> None:
    # Only the one guard was removed: the unmutated bundles still verify under the mutant.
    module = _mutant(mutant)
    for provider in PROVIDERS:
        assert _verdict(module, bundles[provider].path) == STATUS


def test_every_mutant_is_named_or_measured() -> None:
    named = {case.mutant for case in CASES.values()}
    overlapping = {mutant for _name, mutant in OVERLAPS}
    assert named | overlapping | {"main-echoes-path"} == set(MUTANTS)
    assert {name for name, _mutant in OVERLAPS} <= set(CASES)
    for name, mutant in OVERLAPS:
        assert mutant != CASES[name].mutant
    assert len(set(OVERLAPS)) == len(OVERLAPS)


def test_every_envelope_field_has_its_tamper_control(bundles: dict[str, Built]) -> None:
    fields = {name.removeprefix("field-") for name in CASES if name.startswith("field-")}
    assert fields == ENVELOPE_KEYS
    manifest = _unpack(gzip.decompress(bundles["kimi_cli"].bundle))[1][1]
    assert set(json.loads(manifest)) == ENVELOPE_KEYS


def test_every_verifier_refusal_code_is_a_control_verdict() -> None:
    # RED when the verifier raises a new code without a control here, or loses one.
    tree = ast.parse(Path(verifier.__file__).read_text(encoding="utf-8"))
    raised = {
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "QualificationError"
        and len(node.args) == 1
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    }
    assert raised == VERIFIER_CODES
    assert {case.verdict for case in CASES.values()} >= VERIFIER_CODES


def _refusal_output(module: ModuleType, bundle: Path, capsys: pytest.CaptureFixture[str]) -> str:
    assert module.main(["--bundle", str(bundle)]) == 1
    captured = capsys.readouterr()
    return captured.out + captured.err


def test_main_reports_json_and_data_free_refusals(
    bundles: dict[str, Built], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    built = bundles["kimi_cli"]
    assert verifier.main(["--bundle", str(built.path)]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    printed = json.loads(captured.out)
    assert printed["status"] == STATUS
    assert printed == verifier.verify_bundle(built.path)
    mutated = tmp_path / "secret-marker-bundle.tar.gz"
    mutated.write_bytes(built.bundle + b"secret-looking-trailer")
    expected = '{"status": "REFUSED", "reason": "GZIP_TRAILING_BYTES"}\n'
    output = _refusal_output(verifier, mutated, capsys)
    assert output == expected
    # Mutant main-echoes-path (executed here): a refusal that writes its argument leaks the path.
    leaked = _refusal_output(_mutant("main-echoes-path"), mutated, capsys)
    assert leaked != expected
    assert "secret-marker" in leaked
    absent = tmp_path / "absent-secret-marker.tar.gz"
    output = _refusal_output(verifier, absent, capsys)
    assert output == '{"status": "REFUSED", "reason": "INPUT_INVALID"}\n'
    assert "secret" not in output
