# ruff: noqa: INP001
"""L10 v1 content validation: no extraction, installation or release authority.

Owner: canonical .cache/linux-design/PLAN.md L10 and its bounded bundle amendment.
This standalone IMAGE helper uses only the standard library. Hashes bind bytes,
not an authenticated producer, an installed schema or executable readiness.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import itertools
import json
import re
import stat
import zipfile
import zlib
from dataclasses import dataclass
from datetime import UTC, datetime
from email.parser import BytesParser
from typing import TYPE_CHECKING, Final, cast

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from email.message import Message

FORMAT: Final = 1
BLOCK: Final = 512
MAX_BUNDLE: Final = 512 * 1024 * 1024
MAX_MEMBER: Final = 128 * 1024 * 1024
MAX_MEMBERS: Final = 256
MAX_MANIFEST: Final = 64 * 1024
MAX_LOCK: Final = 1024 * 1024
MAX_NAME: Final = 100
MAX_WHEEL_FILES: Final = 20_000
MAX_WHEEL_UNPACKED: Final = 256 * 1024 * 1024
MAX_ZIP_NAME: Final = 1024
_ZIP_HEADER_SIZE: Final = 30
_ZIP_CHUNK: Final = 64 * 1024
MAX_METADATA: Final = 1024 * 1024
MIN_EPOCH: Final = 315532800  # ZIP timestamps start at 1980-01-01 UTC.
MAX_EPOCH: Final = 4102444800  # Engineering bound: 2100-01-01 UTC.
MAX_SCHEMA: Final = 2**31 - 1
SCHEMAS: Final = frozenset({"core.db", "market.db"})
MANIFEST_NAME: Final = "manifest.json"
LOCK_NAME: Final = "requirements.lock"
_SHA: Final = re.compile(r"[0-9a-f]{64}")
_COMMIT: Final = re.compile(r"[0-9a-f]{40}")
_NAME: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+!-]{0,99}")
_PACKAGE: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_VERSION: Final = re.compile(r"[0-9][A-Za-z0-9.!+_]*")
_PLATFORM: Final = re.compile(r"manylinux_2_([0-9]{1,2})_aarch64")
_MIN_GLIBC: Final = 17
_MAX_GLIBC: Final = 41  # Existing lock target, Linux PLAN L1; never inferred from host.
_ABI_MINOR: Final = re.compile(r"cp3([0-9]{1,2})")
_MIN_ABI_MINOR: Final = 2
_MAX_ABI_MINOR: Final = 14
_WHEEL_PARTS: Final = frozenset({5, 6})
_MODE: Final = 0o644
_RECORD_COLUMNS: Final = 3


class BundleError(ValueError):
    """Closed diagnostics never echo an archive, pathname, key or subprocess output."""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _text(value: object) -> str:
    if type(value) is not str:
        raise BundleError("bundle text required")
    return value


def integer(value: object, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise BundleError("bundle integer refused")
    return value


def flat_name(value: object) -> str:
    value = _text(value)
    if _NAME.fullmatch(value) is None or value in {".", ".."}:
        raise BundleError("bundle flat name refused")
    return value


def canonical_name(value: object) -> str:
    text = _text(value)
    if _PACKAGE.fullmatch(text) is None:
        raise BundleError("bundle package name refused")
    return re.sub(r"[-_.]+", "-", text).lower()


def release_version(value: object) -> str:
    text = _text(value)
    if len(text) > MAX_NAME or _VERSION.fullmatch(text) is None:
        raise BundleError("bundle version refused")
    return text


def image_version(value: object) -> tuple[int, int, int]:
    text = _text(value)
    if (
        re.fullmatch(r"(?:0|[1-9][0-9]{0,4})\.(?:0|[1-9][0-9]{0,4})\.(?:0|[1-9][0-9]{0,4})", text)
        is None
    ):
        raise BundleError("bundle image version refused")
    major, minor, patch = (int(part) for part in text.split("."))
    return major, minor, patch


def _fields(value: object, expected: set[str]) -> dict[str, object]:
    if type(value) is not dict or set(value) != expected:
        raise BundleError("bundle fields refused")
    if any(type(key) is not str for key in value):
        raise BundleError("bundle field names refused")
    return cast("dict[str, object]", value)


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            raise BundleError("bundle duplicate JSON field refused")
        result[key] = value
    return result


def _nonfinite(_value: str) -> object:
    raise BundleError("bundle nonfinite JSON refused")


def _sha(value: object) -> str:
    text = _text(value)
    if _SHA.fullmatch(text) is None:
        raise BundleError("bundle digest refused")
    return text


@dataclass(frozen=True, slots=True)
class SourceIdentity:
    commit: str | None
    dirty: bool
    tree_sha256: str

    def __post_init__(self) -> None:
        if type(self.dirty) is not bool:
            raise BundleError("bundle source identity refused")
        if self.dirty:
            if self.commit is not None:
                raise BundleError("dirty snapshot cannot claim a clean commit")
        elif type(self.commit) is not str or _COMMIT.fullmatch(self.commit) is None:
            raise BundleError("bundle source commit refused")
        _sha(self.tree_sha256)


@dataclass(frozen=True, slots=True)
class Target:
    python: str
    platform: str

    def __post_init__(self) -> None:
        if self.python != "cp314" or type(self.python) is not str:
            raise BundleError("bundle Python ABI refused")
        match = _PLATFORM.fullmatch(_text(self.platform))
        if match is None or not _MIN_GLIBC <= int(match[1]) <= _MAX_GLIBC:
            raise BundleError("bundle target baseline refused")

    @property
    def glibc_minor(self) -> int:
        return int(self.platform.split("_")[2])


@dataclass(frozen=True, slots=True)
class SchemaRange:
    name: str
    minimum: int
    maximum: int

    def __post_init__(self) -> None:
        if type(self.name) is not str or self.name not in SCHEMAS:
            raise BundleError("bundle schema name refused")
        integer(self.minimum, 0, MAX_SCHEMA)
        integer(self.maximum, self.minimum, MAX_SCHEMA)


@dataclass(frozen=True, slots=True)
class ReleaseSpec:
    project_name: str
    version: str
    source: SourceIdentity
    source_date_epoch: int
    target: Target
    image_min: str
    schemas: tuple[SchemaRange, ...]

    def __post_init__(self) -> None:
        if canonical_name(self.project_name) != self.project_name:
            raise BundleError("bundle project name must be canonical")
        release_version(self.version)
        if type(self.source) is not SourceIdentity or type(self.target) is not Target:
            raise BundleError("bundle source or target type refused")
        integer(self.source_date_epoch, MIN_EPOCH, MAX_EPOCH)
        image_version(self.image_min)
        if type(self.schemas) is not tuple or any(
            type(row) is not SchemaRange for row in self.schemas
        ):
            raise BundleError("bundle schemas required")
        if len(self.schemas) != len(SCHEMAS) or {row.name for row in self.schemas} != SCHEMAS:
            raise BundleError("bundle schemas required")

    @property
    def built_utc(self) -> str:
        return datetime.fromtimestamp(self.source_date_epoch, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True, slots=True)
class Artifact:
    name: str
    sha256: str
    size: int

    def __post_init__(self) -> None:
        flat_name(self.name)
        _sha(self.sha256)
        integer(self.size, 1, MAX_MEMBER)

    def document(self) -> dict[str, object]:
        return {"name": self.name, "sha256": self.sha256, "size": self.size}


@dataclass(frozen=True, slots=True)
class Manifest:
    spec: ReleaseSpec
    lock: Artifact
    project: Artifact
    wheels: tuple[Artifact, ...]

    def document(self) -> dict[str, object]:
        spec = self.spec
        return {
            "format": FORMAT,
            "project_name": spec.project_name,
            "version": spec.version,
            "source": {
                "commit": spec.source.commit,
                "dirty": spec.source.dirty,
                "tree_sha256": spec.source.tree_sha256,
            },
            "source_date_epoch": spec.source_date_epoch,
            "built_utc": spec.built_utc,
            "target": {"python": spec.target.python, "platform": spec.target.platform},
            "lock": self.lock.document(),
            "project": self.project.document(),
            "wheels": [row.document() for row in self.wheels],
            "image_min": spec.image_min,
            "schemas": {row.name: {"min": row.minimum, "max": row.maximum} for row in spec.schemas},
        }

    def to_bytes(self) -> bytes:
        return (
            json.dumps(self.document(), ensure_ascii=True, sort_keys=True, separators=(",", ":"))
            + "\n"
        ).encode("ascii")


def _artifact(value: object) -> Artifact:
    fields = _fields(value, {"name", "sha256", "size"})
    return Artifact(
        flat_name(fields["name"]), _sha(fields["sha256"]), integer(fields["size"], 1, MAX_MEMBER)
    )


def json_object(data: bytes, maximum: int) -> dict[str, object]:
    if type(data) is not bytes or not 0 < len(data) <= maximum:
        raise BundleError("bundle JSON size refused")
    try:
        value: object = json.loads(
            data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_nonfinite
        )
    except (UnicodeError, ValueError, RecursionError):
        raise BundleError("bundle JSON refused") from None
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise BundleError("bundle JSON object required")
    return cast("dict[str, object]", value)


def parse_manifest(data: bytes) -> Manifest:
    value = json_object(data, MAX_MANIFEST)
    fields = _fields(
        value,
        {
            "format",
            "project_name",
            "version",
            "source",
            "source_date_epoch",
            "built_utc",
            "target",
            "lock",
            "project",
            "wheels",
            "image_min",
            "schemas",
        },
    )
    if type(fields["format"]) is not int or fields["format"] != FORMAT:
        raise BundleError("bundle format refused")
    source = _fields(fields["source"], {"commit", "dirty", "tree_sha256"})
    target = _fields(fields["target"], {"python", "platform"})
    schemas = _fields(fields["schemas"], set(SCHEMAS))
    ranges = []
    for name, raw in sorted(schemas.items()):
        row = _fields(raw, {"min", "max"})
        ranges.append(
            SchemaRange(
                name, integer(row["min"], 0, MAX_SCHEMA), integer(row["max"], 0, MAX_SCHEMA)
            )
        )
    commit = None if source["commit"] is None else _text(source["commit"])
    if type(source["dirty"]) is not bool:
        raise BundleError("bundle dirty flag refused")
    spec = ReleaseSpec(
        _text(fields["project_name"]),
        _text(fields["version"]),
        SourceIdentity(commit, source["dirty"], _sha(source["tree_sha256"])),
        integer(fields["source_date_epoch"], MIN_EPOCH, MAX_EPOCH),
        Target(_text(target["python"]), _text(target["platform"])),
        _text(fields["image_min"]),
        tuple(ranges),
    )
    if fields["built_utc"] != spec.built_utc:
        raise BundleError("bundle build time refused")
    if type(fields["wheels"]) is not list or not fields["wheels"]:
        raise BundleError("bundle dependency wheels required")
    wheels = tuple(_artifact(row) for row in fields["wheels"])
    if [row.name for row in wheels] != sorted({row.name for row in wheels}):
        raise BundleError("bundle wheel ordering or duplicate refused")
    return Manifest(spec, _artifact(fields["lock"]), _artifact(fields["project"]), wheels)


@dataclass(frozen=True, slots=True)
class LockedRequirement:
    name: str
    version: str
    hashes: frozenset[str]


def parse_lock(data: bytes) -> tuple[LockedRequirement, ...]:
    """Read the existing generated hash-pinned grammar; no URLs, markers or includes."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_LOCK:
        raise BundleError("bundle lock size refused")
    try:
        lines = data.decode("utf-8").splitlines()
    except UnicodeError:
        raise BundleError("bundle lock text refused") from None
    rows: dict[str, LockedRequirement] = {}
    options: set[str] = set()
    pending = ""
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        continued = line.endswith("\\")
        pending += " " + (line[:-1] if continued else line)
        if continued:
            continue
        tokens = pending.split()
        pending = ""
        if len(tokens) == 1 and tokens[0] in {"--only-binary=:all:", "--require-hashes"}:
            if tokens[0] in options:
                raise BundleError("bundle duplicate lock option")
            options.add(tokens[0])
            continue
        if not tokens or tokens[0].count("==") != 1:
            raise BundleError("bundle lock pin refused")
        name, version = tokens[0].split("==")
        name, version = canonical_name(name), release_version(version)
        hashes = frozenset(
            _sha(token.removeprefix("--hash=sha256:"))
            for token in tokens[1:]
            if token.startswith("--hash=sha256:")
        )
        if not hashes or len(hashes) != len(tokens) - 1 or name in rows:
            raise BundleError("bundle lock hashes or duplicate refused")
        rows[name] = LockedRequirement(name, version, hashes)
    if pending or options != {"--only-binary=:all:", "--require-hashes"} or not rows:
        raise BundleError("bundle complete wheel lock required")
    return tuple(rows[name] for name in sorted(rows))


@dataclass(frozen=True, slots=True)
class WheelInfo:
    distribution: str
    version: str
    python_tags: frozenset[str]
    abi_tags: frozenset[str]
    platform_tags: frozenset[str]
    dist_info: str


def wheel_name(name: str) -> WheelInfo:
    flat_name(name)
    parts = name.removesuffix(".whl").split("-")
    if not name.endswith(".whl") or len(parts) not in _WHEEL_PARTS:
        raise BundleError("bundle wheel name refused")
    if len(parts) == max(_WHEEL_PARTS) and re.fullmatch(r"[0-9][A-Za-z0-9_]*", parts[2]) is None:
        raise BundleError("bundle wheel build tag refused")
    python, abi, platform = parts[-3:]
    return WheelInfo(
        canonical_name(parts[0]),
        release_version(parts[1]),
        frozenset(python.split(".")),
        frozenset(abi.split(".")),
        frozenset(platform.split(".")),
        parts[0] + "-" + parts[1] + ".dist-info",
    )


def _compatible_wheel(info: WheelInfo, target: Target) -> None:
    abi_ok = info.abi_tags == {"cp314"} and info.python_tags == {"cp314"}
    if info.abi_tags == {"abi3"}:
        matches = [_ABI_MINOR.fullmatch(tag) for tag in info.python_tags]
        abi_ok = bool(matches) and all(
            m is not None and _MIN_ABI_MINOR <= int(m[1]) <= _MAX_ABI_MINOR for m in matches
        )
    if info.abi_tags == {"none"}:
        abi_ok = "py3" in info.python_tags and all(
            tag in {"py2", "py3"} for tag in info.python_tags
        )
    if not abi_ok:
        raise BundleError("bundle wheel ABI refused")
    if info.platform_tags == {"any"}:
        if info.abi_tags != {"none"}:
            raise BundleError("bundle universal wheel ABI refused")
        return
    for tag in info.platform_tags:
        if tag == "manylinux2014_aarch64":
            continue
        match = _PLATFORM.fullmatch(tag)
        if match is None or not _MIN_GLIBC <= int(match[1]) <= target.glibc_minor:
            raise BundleError("bundle wheel platform refused")


def zip_path(name: str) -> str:
    if not name or len(name) > MAX_ZIP_NAME or not name.isascii() or "\\" in name or ":" in name:
        raise BundleError("bundle wheel path refused")
    parts = name.removesuffix("/").split("/")
    if any(
        not part or part in {".", ".."} or any(not c.isprintable() for c in part) for part in parts
    ):
        raise BundleError("bundle wheel path refused")
    return name


def _inflate(data: bytes, begin: int, end: int, limit: int) -> bytes:
    decoder = zlib.decompressobj(-zlib.MAX_WBITS)
    parts: list[bytes] = []
    total = 0
    for position in range(begin, end, _ZIP_CHUNK):
        chunk_end = min(position + _ZIP_CHUNK, end)
        compressed = data[position:chunk_end]
        while True:
            # One sentinel byte proves an overrun without allocating the tail.
            room = min(_ZIP_CHUNK, limit - total + 1)
            decoded = decoder.decompress(compressed, room)
            total += len(decoded)
            if total > limit:
                raise BundleError("bundle ZIP actual expansion refused")
            if decoded:
                parts.append(decoded)
            pending = decoder.unconsumed_tail
            if decoder.eof:
                if decoder.unused_data or pending or chunk_end != end:
                    raise BundleError("bundle ZIP trailing compressed bytes refused")
                break
            if pending:
                compressed = pending
            elif len(decoded) == room:
                compressed = b""
            else:
                break
        if decoder.eof:
            break
    if not decoder.eof:
        raise BundleError("bundle ZIP incomplete DEFLATE stream refused")
    return b"".join(parts)


def _zip_member(data: bytes, row: zipfile.ZipInfo, limit: int) -> bytes:
    """Decode actual bytes within budget; declared ZIP length never bounds zlib for us."""
    start = row.header_offset
    header = data[start : start + _ZIP_HEADER_SIZE]
    if start < 0 or len(header) != _ZIP_HEADER_SIZE or header[:4] != b"PK\x03\x04":
        raise BundleError("bundle ZIP local header refused")
    if (
        int.from_bytes(header[6:8], "little") != row.flag_bits
        or int.from_bytes(header[8:10], "little") != row.compress_type
    ):
        raise BundleError("bundle ZIP local method refused")
    begin = (
        start
        + _ZIP_HEADER_SIZE
        + int.from_bytes(header[26:28], "little")
        + int.from_bytes(header[28:30], "little")
    )
    end = begin + row.compress_size
    if begin > len(data) or end > len(data) or not 0 <= row.file_size <= limit:
        raise BundleError("bundle ZIP compressed range refused")
    if row.compress_type == zipfile.ZIP_STORED:
        if row.compress_size != row.file_size:
            raise BundleError("bundle ZIP stored size refused")
        result = data[begin:end]
    else:
        result = _inflate(data, begin, end, limit)
    if len(result) != row.file_size or zlib.crc32(result) != row.CRC:
        raise BundleError("bundle ZIP actual size or CRC refused")
    return result


def wheel_contents(data: bytes) -> dict[str, bytes]:
    """Bound all ZIP members before reading; never extract or import wheel contents."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_MEMBER:
        raise BundleError("bundle wheel size refused")
    contents: dict[str, bytes] = {}
    unpacked = 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if (
                len(infos) > MAX_WHEEL_FILES
                or sum(row.file_size for row in infos) > MAX_WHEEL_UNPACKED
            ):
                raise BundleError("bundle wheel expansion refused")
            seen: set[str] = set()
            for row in infos:
                name = zip_path(row.filename)
                mode = stat.S_IFMT(row.external_attr >> 16)
                if name in seen or row.flag_bits & 1 or mode not in {0, stat.S_IFREG, stat.S_IFDIR}:
                    raise BundleError("bundle wheel link or duplicate refused")
                seen.add(name)
                if row.file_size > MAX_MEMBER or row.compress_type not in {
                    zipfile.ZIP_STORED,
                    zipfile.ZIP_DEFLATED,
                }:
                    raise BundleError("bundle wheel member refused")
                if not row.is_dir():
                    # Retain stdlib local-name/overlap/unsupported-flag validation,
                    # but do not use ZipExtFile.read: it may truncate to metadata.
                    with archive.open(row):
                        pass
                    content = _zip_member(
                        data, row, min(row.file_size, MAX_MEMBER, MAX_WHEEL_UNPACKED - unpacked)
                    )
                    contents[name] = content
                    unpacked += len(content)
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error):
        raise BundleError("bundle wheel ZIP refused") from None
    return contents


def one_header(message: Message, name: str) -> str:
    values: list[str] = message.get_all(name, [])
    if len(values) != 1 or type(values[0]) is not str:
        raise BundleError("bundle wheel metadata field refused")
    return values[0]


def _record_row(row: list[str], path: str, content: bytes, record: str) -> None:
    if len(row) != _RECORD_COLUMNS:
        raise BundleError("bundle wheel RECORD row refused")
    if path == record:
        if row[1:] != ["", ""]:
            raise BundleError("bundle wheel RECORD self hash refused")
        return
    expected = "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(
        b"="
    ).decode("ascii")
    if row[1] != expected or row[2] != str(len(content)):
        raise BundleError("bundle wheel RECORD hash refused")


def _wheel_record(contents: Mapping[str, bytes], directory: str) -> None:
    record = directory + "/RECORD"
    if record not in contents or len(contents[record]) > MAX_METADATA:
        raise BundleError("bundle wheel RECORD absent or oversized")
    try:
        rows = list(csv.reader(io.StringIO(contents[record].decode("utf-8")), strict=True))
    except (UnicodeError, csv.Error):
        raise BundleError("bundle wheel RECORD refused") from None
    seen: set[str] = set()
    for row in rows:
        if not row or row[0] not in contents or row[0] in seen:
            raise BundleError("bundle wheel RECORD membership refused")
        seen.add(row[0])
        _record_row(row, row[0], contents[row[0]], record)
    if seen != set(contents):
        raise BundleError("bundle wheel RECORD incomplete")


def inspect_wheel(name: str, data: bytes, target: Target) -> WheelInfo:
    info = wheel_name(name)
    _compatible_wheel(info, target)
    contents = wheel_contents(data)
    directories = {
        path.split("/")[0] for path in contents if path.split("/")[0].endswith(".dist-info")
    }
    if directories != {info.dist_info}:
        raise BundleError("bundle wheel distribution directories refused")
    _wheel_record(contents, info.dist_info)
    metadata_name, wheel_file = info.dist_info + "/METADATA", info.dist_info + "/WHEEL"
    if metadata_name not in contents or wheel_file not in contents:
        raise BundleError("bundle wheel metadata absent")
    if max(len(contents[metadata_name]), len(contents[wheel_file])) > MAX_METADATA:
        raise BundleError("bundle wheel metadata size refused")
    metadata = BytesParser().parsebytes(contents[metadata_name])
    if (
        canonical_name(one_header(metadata, "Name")) != info.distribution
        or one_header(metadata, "Version") != info.version
    ):
        raise BundleError("bundle wheel metadata identity refused")
    wheel = BytesParser().parsebytes(contents[wheel_file])
    if one_header(wheel, "Wheel-Version") != "1.0" or one_header(wheel, "Root-Is-Purelib") not in {
        "true",
        "false",
    }:
        raise BundleError("bundle wheel format refused")
    expected = {
        "-".join(tags)
        for tags in itertools.product(info.python_tags, info.abi_tags, info.platform_tags)
    }
    tags: list[str] = wheel.get_all("Tag", [])
    if len(tags) != len(set(tags)) or set(tags) != expected:
        raise BundleError("bundle wheel metadata tags refused")
    return info


def metadata_requirements(message: Message) -> frozenset[tuple[str, str, str | None]]:
    """Existing exact-pin and extra-equality subset; no resolver or marker evaluator."""
    rows: list[str] = message.get_all("Requires-Dist", [])
    result = set()
    for row in rows:
        match = re.fullmatch(
            r"([A-Za-z0-9_.-]+)==([0-9][A-Za-z0-9.!+_]*)(?:\s*;\s*extra\s*==\s*[\"']([A-Za-z0-9_.-]+)[\"'])?",
            row,
        )
        if match is None:
            raise BundleError("bundle wheel dependency metadata refused")
        extra = None if match[3] is None else canonical_name(match[3])
        result.add((canonical_name(match[1]), release_version(match[2]), extra))
    if len(rows) != len(result):
        raise BundleError("bundle duplicate wheel dependency metadata")
    return frozenset(result)


def require_runtime_pins(
    requirements: Iterable[tuple[str, str, str | None]], locked: Iterable[LockedRequirement]
) -> None:
    # scripts/lock.py:128,592-599: base + every process group; dev has its own lock.
    versions = {pin.name: pin.version for pin in locked}
    for name, version, extra in requirements:
        if extra != "dev" and versions.get(name) != version:
            raise BundleError("bundle direct runtime requirement is absent from lock")


def _octal(field: bytes) -> int:
    text = field.strip(b" \0")
    if not text:
        return 0
    if re.fullmatch(rb"[0-7]+", text) is None:
        raise BundleError("bundle tar numeric field refused")
    return int(text, 8)


def _tar_header(header: bytes) -> tuple[str, int, int]:
    if header[257:265] != b"ustar\x00" + b"00":
        raise BundleError("bundle USTAR header required")
    if _octal(header[148:156]) != sum(header[:148]) + sum(b" " * 8) + sum(header[156:]):
        raise BundleError("bundle tar checksum refused")
    if header[156:157] != b"0" or any(header[157:257]) or any(header[345:512]):
        raise BundleError("bundle regular flat tar member required")
    if (
        any(header[265:329])
        or _octal(header[108:116])
        or _octal(header[116:124])
        or _octal(header[100:108]) != _MODE
    ):
        raise BundleError("bundle tar ownership or mode refused")
    raw_name, separator, padding = header[:100].partition(b"\0")
    if separator and any(padding):
        raise BundleError("bundle tar name padding refused")
    try:
        name = flat_name(raw_name.decode("ascii"))
    except UnicodeError:
        raise BundleError("bundle tar name refused") from None
    return name, _octal(header[124:136]), _octal(header[136:148])


def _tar_files(data: bytes) -> tuple[dict[str, bytes], set[int]]:
    if type(data) is not bytes or not 2 * BLOCK <= len(data) <= MAX_BUNDLE or len(data) % BLOCK:
        raise BundleError("bundle tar size refused")
    files: dict[str, bytes] = {}
    mtimes: set[int] = set()
    position = 0
    while position + BLOCK <= len(data):
        header = data[position : position + BLOCK]
        if not any(header):
            if len(data) - position < 2 * BLOCK or any(data[position:]):
                raise BundleError("bundle tar trailer refused")
            return files, mtimes
        name, size, mtime = _tar_header(header)
        cap = (
            MAX_MANIFEST if name == MANIFEST_NAME else MAX_LOCK if name == LOCK_NAME else MAX_MEMBER
        )
        if name in files or len(files) >= MAX_MEMBERS or not 0 < size <= cap:
            raise BundleError("bundle tar member size or duplicate refused")
        begin = position + BLOCK
        end = begin + size
        padded = end + (-size % BLOCK)
        if padded > len(data) or any(data[end:padded]):
            raise BundleError("bundle truncated tar member refused")
        files[name] = data[begin:end]
        mtimes.add(mtime)
        position = padded
    raise BundleError("bundle tar trailer absent")


def check_compatibility(
    manifest: Manifest, image: str, target: Target, schemas: Mapping[str, int]
) -> None:
    if image_version(image) < image_version(manifest.spec.image_min):
        raise BundleError("bundle requires a newer image")
    if (
        target.python != manifest.spec.target.python
        or target.glibc_minor < manifest.spec.target.glibc_minor
    ):
        raise BundleError("bundle target compatibility refused")
    if set(schemas) != SCHEMAS:
        raise BundleError("bundle observed schemas required")
    for row in manifest.spec.schemas:
        current = integer(schemas[row.name], 0, MAX_SCHEMA)
        if not row.minimum <= current <= row.maximum:
            raise BundleError("bundle schema compatibility refused")


def validate_bundle(data: bytes) -> Manifest:
    """Validate bytes only. Receiver compatibility needs explicit check_compatibility inputs."""
    files, mtimes = _tar_files(data)
    if MANIFEST_NAME not in files:
        raise BundleError("bundle manifest absent")
    manifest = parse_manifest(files[MANIFEST_NAME])
    if manifest.lock.name != LOCK_NAME or mtimes != {manifest.spec.source_date_epoch}:
        raise BundleError("bundle lock name or mtime refused")
    artifacts = (manifest.lock, manifest.project, *manifest.wheels)
    names = [row.name for row in artifacts]
    if len(set(names)) != len(names) or set(files) != {MANIFEST_NAME, *names}:
        raise BundleError("bundle artifact membership refused")
    for artifact in artifacts:
        content = files[artifact.name]
        if len(content) != artifact.size or digest(content) != artifact.sha256:
            raise BundleError("bundle artifact hash refused")
    project = inspect_wheel(
        manifest.project.name, files[manifest.project.name], manifest.spec.target
    )
    if (project.distribution, project.version) != (
        manifest.spec.project_name,
        manifest.spec.version,
    ):
        raise BundleError("bundle project identity refused")
    locked = {row.name: row for row in parse_lock(files[LOCK_NAME])}
    project_metadata = wheel_contents(files[manifest.project.name])[project.dist_info + "/METADATA"]
    require_runtime_pins(
        metadata_requirements(BytesParser().parsebytes(project_metadata)), locked.values()
    )
    observed: set[str] = set()
    for artifact in manifest.wheels:
        wheel = inspect_wheel(artifact.name, files[artifact.name], manifest.spec.target)
        pin = locked.get(wheel.distribution)
        if (
            pin is None
            or pin.version != wheel.version
            or artifact.sha256 not in pin.hashes
            or wheel.distribution in observed
        ):
            raise BundleError("bundle lock to wheel binding refused")
        observed.add(wheel.distribution)
    if observed != set(locked) or manifest.spec.project_name in observed:
        raise BundleError("bundle complete locked wheel set required")
    return manifest
