"""Deterministic IMAGE-only bootstrap distribution, never release/slot approval.

The caller must first validate the complete frozen source inventory. Every tracked
SafeBox source/data byte enters the wheel; the source census remains explicit.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import re
import tarfile
import tomllib
import zipfile
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

WHEEL_NAME = "trader_safebox_bootstrap-0-py3-none-any.whl"
_PREFIX = "src/trader_safebox/"
_DIST = "trader_safebox_bootstrap-0.dist-info/"


class BootstrapBuildError(ValueError):
    """Closed bootstrap distribution refusal, no input or native error text."""


_MANIFEST = "src/trader_safebox/data/MANIFEST.toml"


_TABLE = "src/trader_safebox/attestd/data/deciders.toml"


_LOCK = "deps/locks/safebox.lock"


_DIGEST = re.compile(r"[0-9a-f]{64}")


_COMMIT = re.compile(r"[0-9a-f]{40}")


_COMPONENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")


_MAX_ARCHIVE = 64 * 1024 * 1024


_MAX_FILE = 8 * 1024 * 1024


_MAX_MANIFEST = 1024 * 1024


_MAX_MEMBERS = 4096


_MAX_PATH_CHARS = 512


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")


def _release_name(value: object) -> str:
    if (
        type(value) is not str
        or len(value) > _MAX_PATH_CHARS
        or any(
            _COMPONENT.fullmatch(part) is None or part in {".", ".."} for part in value.split("/")
        )
    ):
        raise BootstrapBuildError("bootstrap release path refused")
    return value


def _manifest_locks(rows: object) -> dict[str, tuple[str, frozenset[str]]]:
    if type(rows) is not list or not rows:
        raise BootstrapBuildError("bootstrap release lock refused")
    result: dict[str, tuple[str, frozenset[str]]] = {}
    for row in rows:
        if type(row) is not dict or set(row) != {"name", "version", "sha256"}:
            raise BootstrapBuildError("bootstrap release lock refused")
        name, version, hashes = row["name"], row["version"], row["sha256"]
        if (
            type(name) is not str
            or name in result
            or re.fullmatch(r"[a-z][a-z0-9-]*", name) is None
            or type(version) is not str
            or re.fullmatch(r"[0-9][A-Za-z0-9.+-]*", version) is None
            or type(hashes) is not list
            or not hashes
            or any(type(value) is not str or _DIGEST.fullmatch(value) is None for value in hashes)
            or len(hashes) != len(set(hashes))
        ):
            raise BootstrapBuildError("bootstrap release lock refused")
        result[name] = version, frozenset(hashes)
    return result


def _source_locks(raw: bytes) -> dict[str, tuple[str, frozenset[str]]]:
    try:
        lines = raw.decode("ascii").splitlines()
    except UnicodeError:
        raise BootstrapBuildError("bootstrap release lock refused") from None
    result: dict[str, tuple[str, set[str]]] = {}
    current: str | None = None
    for line in lines:
        if not line or line.startswith("#") or line in {"--only-binary=:all:", "--require-hashes"}:
            continue
        matched = re.fullmatch(r"([a-z][a-z0-9-]*)==([0-9][A-Za-z0-9.+-]*) \\", line)
        if matched is not None:
            name, version = matched.groups()
            if name in result:
                raise BootstrapBuildError("bootstrap release lock refused")
            current = name
            result[name] = version, set()
        else:
            digest = line.strip().removesuffix(" \\")
            if (
                current is None
                or not digest.startswith("--hash=sha256:")
                or _DIGEST.fullmatch(digest[14:]) is None
            ):
                raise BootstrapBuildError("bootstrap release lock refused")
            result[current][1].add(digest[14:])
    return {name: (version, frozenset(hashes)) for name, (version, hashes) in result.items()}


def _release_members(source: Mapping[str, bytes]) -> tuple[bytes, dict[str, bytes]]:
    manifest = source.get(_MANIFEST)
    if type(manifest) is not bytes or not 0 < len(manifest) <= _MAX_MANIFEST:
        raise BootstrapBuildError("bootstrap release manifest refused")
    try:
        document = tomllib.loads(manifest.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise BootstrapBuildError("bootstrap release manifest refused") from None
    rows = document.get("file")
    if (
        set(document) != {"format", "file", "lock"}
        or type(document["format"]) is not int
        or document["format"] != 1
        or type(rows) is not list
        or not 0 < len(rows) < _MAX_MEMBERS
    ):
        raise BootstrapBuildError("bootstrap release manifest refused")
    contents: dict[str, bytes] = {}
    bound: list[str] = []
    for row in rows:
        if type(row) is not dict or not {"path", "kind", "sha256"} <= row.keys():
            raise BootstrapBuildError("bootstrap release row refused")
        name, kind, digest = _release_name(row["path"]), row["kind"], row["sha256"]
        fields = (
            {"path", "kind", "sha256", "bound"} if kind == "PIN" else {"path", "kind", "sha256"}
        )
        content = source.get(name)
        if (
            type(kind) is not str
            or kind not in {"FILE", "INVARIANT", "PIN"}
            or set(row) != fields
            or name == _MANIFEST
            or name in contents
            or type(digest) is not str
            or _DIGEST.fullmatch(digest) is None
            or type(content) is not bytes
            or len(content) > _MAX_FILE
            or hashlib.sha256(content).hexdigest() != digest
        ):
            raise BootstrapBuildError("bootstrap release source mismatch")
        contents[name] = content
        if kind == "PIN":
            bound.append(_release_name(row["bound"]))
    if not {_TABLE, _LOCK} <= contents.keys() or any(name not in contents for name in bound):
        raise BootstrapBuildError("bootstrap release closure refused")
    if _source_locks(contents[_LOCK]) != _manifest_locks(document["lock"]):
        raise BootstrapBuildError("bootstrap release lock mismatch")
    contents[_MANIFEST] = manifest
    return manifest, contents


def release_distribution(
    source: Mapping[str, bytes], source_head: str
) -> tuple[bytes, bytes, bytes]:
    """Retain original frozen release DATA; no installed tree, approval, key or sequence.

    The exact export.validate_archive closure includes the original lock and MANIFEST.
    Only deterministic regular USTAR members are emitted. The IMAGE slot owner later
    validates these public inputs and performs its own install/confirmation transaction.
    """
    if type(source_head) is not str or _COMMIT.fullmatch(source_head) is None:
        raise BootstrapBuildError("bootstrap release source identity refused")
    held = dict(source)
    if any(type(name) is not str or type(data) is not bytes for name, data in held.items()):
        raise BootstrapBuildError("bootstrap source bytes refused")
    manifest, contents = _release_members(held)
    archive_size = 1024 + sum(512 + ((len(data) + 511) // 512) * 512 for data in contents.values())
    if archive_size > _MAX_ARCHIVE:
        raise BootstrapBuildError("bootstrap release size refused")
    output = io.BytesIO()
    try:
        with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as archive:
            for name, data in sorted(contents.items()):
                member = tarfile.TarInfo(name)
                member.mode, member.uid, member.gid, member.mtime = 0o444, 0, 0, 0
                member.uname = member.gname = ""
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
    except (ValueError, UnicodeError, tarfile.TarError):
        raise BootstrapBuildError("bootstrap release USTAR refused") from None
    raw = output.getvalue()
    if len(raw) > _MAX_ARCHIVE:
        raise BootstrapBuildError("bootstrap release size refused")
    pins = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(held.items())}
    identity = _canonical(
        {
            "format": "trader.sbox-bootstrap-release.v1",
            "sv": source_head,
            "source_head": source_head,
            "source_sha256": hashlib.sha256(_canonical(pins)).hexdigest(),
            "archive_sha256": hashlib.sha256(raw).hexdigest(),
            "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
        }
    )
    return raw, manifest, identity


def distribution(source: Mapping[str, bytes]) -> tuple[bytes, bytes]:
    """Pure byte assembly; a caller mapping is DATA, not source/release authority."""
    if any(type(name) is not str or type(data) is not bytes for name, data in source.items()):
        raise BootstrapBuildError("bootstrap source bytes refused")
    package = {
        name.removeprefix("src/"): data for name, data in source.items() if name.startswith(_PREFIX)
    }
    required = {
        "trader_safebox/" + name
        for name in ("__init__.py", "bootstrap.py", "sbx.py", "data/MANIFEST.toml")
    }
    if not required <= package.keys() or any(
        type(name) is not str
        or type(data) is not bytes
        or any(part in {"", ".", "..", "__pycache__"} for part in name.split("/"))
        or "\\" in name
        or "\x00" in name
        for name, data in package.items()
    ):
        raise BootstrapBuildError("bootstrap source closure refused")
    inventory = {
        name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
        for name, data in sorted(package.items())
    }
    census = (
        json.dumps(
            {
                "format": "trader.sbox-bootstrap-source.v1",
                "files": inventory,
                "source_files": len(package),
                "source_bytes": sum(map(len, package.values())),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("ascii")
    members = package | {
        _DIST
        + "METADATA": b"Metadata-Version: 2.1\nName: trader-safebox-bootstrap\nVersion: 0\n\n",
        _DIST + "WHEEL": (
            b"Wheel-Version: 1.0\nGenerator: trader-image-bootstrap\n"
            b"Root-Is-Purelib: true\nTag: py3-none-any\n"
        ),
        _DIST + "bootstrap-source.json": census,
    }
    records = io.StringIO(newline="")
    writer = csv.writer(records, lineterminator="\n")
    for name, data in sorted(members.items()):
        digest = (
            base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
        )
        writer.writerow((name, "sha256=" + digest, str(len(data))))
    writer.writerow((_DIST + "RECORD", "", ""))
    members[_DIST + "RECORD"] = records.getvalue().encode("utf-8")
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w", compression=zipfile.ZIP_DEFLATED) as wheel:
        for name, data in sorted(members.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100444 << 16
            wheel.writestr(info, data)
    return result.getvalue(), census
