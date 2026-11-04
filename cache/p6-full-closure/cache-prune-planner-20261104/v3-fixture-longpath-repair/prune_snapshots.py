"""Conservative, local-only retirement of redundant committed frozen source copies.

CLI roots/scopes are fixed. Planning is read-only except its NEW report. Apply is
explicit, hash-bound, and never removes directories, archives, evidence or refs.
Windows holds non-delete-sharing ancestor handles and deletes the verified file
handle. POSIX uses pinned no-follow parents and a cooperative directory flock;
that is not conditional unlink against a noncooperating same-owner attacker.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import re
import stat
import subprocess
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, BinaryIO, NoReturn

if TYPE_CHECKING:
    from collections.abc import Iterator

ROOT = Path("C:/Users/NSDAA/CRYPTO")
TASK = "p6-full-closure/cache-prune-planner-20261104"
SCOPES = ("continuation-20261024", "p4-impl", "review-p4")
CUTOFF = "2026-11-04"  # Never broadens merely because another day passes.
ACTIVE = (
    "p6-full-closure",
    "claude-85437152",
    "linux-gate",
    "sync-router",
    "sync-incremental",
    "p5-admin-risk-status-current1",
    "p5-kernel-current-main1",
    "p5-native-ej-existing-first1",
    "p5-live-authority-current-union1",
    "p5-admin-safety-current-union1",
    "p5-safety-current-callers1",
    "p6-safety-owner-current-union1",
    "p5-report-wait-key",
    "p5-financial-read",
)
RETIRED = {
    "p5-admin-live-authority-current1": "5f2b0a5fb2b918b37e4a3fd1a4b9ac96f138b945",
    "p5-core-shutdown-first1": "24a248db25265d6ac99150a73c2add50bf864a6f",
    "p5-kernel-boot-procfs-repair1": "9ea6552b756c79256c5227e4500fbdb3eeb30788",
}
BASIS = "committed Git tree only; separately-owned uncommitted files excluded"
MAX_METADATA = 16 * 1024 * 1024
MAX_ARCHIVE = 128 * 1024 * 1024
MAX_MEMBER = 32 * 1024 * 1024
MAX_SOURCE = 256 * 1024 * 1024
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
MAX_PATH_CHARS = 32760
WIN32_PATH_LIMIT = 260
MAX_COMPONENT = 255
MIN_PRINTABLE = 32
ACK = "ROOT_REVIEWED_REDUNDANT_GIT_SNAPSHOTS"


class StopError(RuntimeError):
    """Unsafe/unreadable input: stop, never convert it to an empty inventory."""


class KeepError(RuntimeError):
    """Unsupported/unqualified snapshot: preserve every byte."""


def relative(value: str) -> str:
    if not value or "\\" in value or ":" in value or value.startswith("/"):
        raise StopError("unsafe relative path")
    parts = value.split("/")
    if any(p in {"", ".", ".."} or p.rstrip(" .") != p for p in parts):
        raise StopError("unsafe path component")
    if any(len(p) > MAX_COMPONENT or any(ord(c) < MIN_PRINTABLE for c in p) for p in parts):
        raise StopError("unrepresentable path")
    devices = {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
    if any(p.split(".")[0].casefold() in devices for p in parts):
        raise StopError("Windows device path")
    return value


def protected(value: str) -> bool:
    """Name-only gate, before reading any body (including Git/ZIP members)."""
    for part in PurePosixPath(value).parts:
        name = part.casefold()
        if (
            name.startswith(".env")
            or name
            in {
                ".ssh",
                ".git",
                "transcripts",
                "credentials",
                "secrets",
                "evidence",
                "id_rsa",
                "id_ed25519",
                "auth.json",
                ".npmrc",
                ".pypirc",
            }
            or (name.startswith("bootstrap") and name.endswith(".toml"))
            or any(
                word in name
                for word in (
                    "privatekey",
                    "private_key",
                    "credential",
                    "transcript",
                    "password",
                    "passphrase",
                    "secret",
                    "token",
                )
            )
            or name.endswith((".pem", ".key", ".p12", ".pfx", ".jks"))
        ):
            return True
    return False


def identity(info: os.stat_result) -> list[int]:
    return [
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_nlink,
        info.st_uid,
        info.st_gid,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    ]


def native_path(path: Path) -> str:
    """Keep logical paths; only long Windows syscall arguments get NT syntax."""
    raw = os.fspath(path)
    if os.name != "nt" or len(raw) < WIN32_PATH_LIMIT:
        return raw
    if not path.is_absolute() or ".." in path.parts or not re.fullmatch(r"[A-Za-z]:", path.drive):
        raise StopError("unsupported Windows long path")
    return "\\\\?\\" + raw


def checked(path: Path) -> os.stat_result:
    """Check every lexical ancestor before resolve can hide an alias."""
    if not path.is_absolute() or ".." in path.parts or len(str(path)) > MAX_PATH_CHARS:
        raise StopError("unsafe absolute path")
    current = Path(path.anchor)
    for index, part in enumerate(path.parts[1:]):
        current /= part
        info = os.lstat(
            native_path(current)
        )  # OSError is fatal, including inaccessible/long paths.
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise StopError("alias/reparse path")
        if index < len(path.parts) - 2 and not stat.S_ISDIR(info.st_mode):
            raise StopError("non-directory ancestor")
    return os.lstat(native_path(path))


def path_fd_match(path_info: os.stat_result, fd_info: os.stat_result) -> bool:
    """Cross-object correlation, without conflating Windows time representations.

    Python 3.14 on this Windows host exposes birth time as lstat ctime and a
    different ctime through fstat. Both FULL identities still have independent
    before/after fences; only their cross-comparison uses shared native fields.
    """
    if identity(path_info)[:-1] != identity(fd_info)[:-1]:
        return False
    if os.name == "nt":
        birth = getattr(path_info, "st_birthtime_ns", None)
        return type(birth) is int and birth == getattr(fd_info, "st_birthtime_ns", None)
    return path_info.st_ctime_ns == fd_info.st_ctime_ns


@contextmanager
def held_file(path: Path) -> Iterator[BinaryIO]:
    before = checked(path)
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise StopError("not a singly linked regular file")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(native_path(path), flags), "rb") as stream:
        fd_before = os.fstat(stream.fileno())
        if not path_fd_match(before, fd_before) or identity(checked(path)) != identity(before):
            raise StopError("file changed at open")
        yield stream
        if identity(os.fstat(stream.fileno())) != identity(fd_before) or identity(
            checked(path)
        ) != identity(before):
            raise StopError("file changed while read")


def sha_file(path: Path, cap: int | None = None) -> str:
    with held_file(path) as stream:
        if cap is not None and os.fstat(stream.fileno()).st_size > cap:
            raise KeepError("bounded-file-cap")
        digest = hashlib.sha256()
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
        return digest.hexdigest()


def pairs(values: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in values:
        if key in result:
            raise StopError("duplicate JSON key")
        result[key] = value
    return result


def invalid_number(_value: str) -> NoReturn:
    raise StopError("nonfinite JSON")


def document(path: Path) -> dict[str, Any]:
    with held_file(path) as stream:
        data = stream.read(MAX_METADATA + 1)
    if len(data) > MAX_METADATA:
        raise StopError("metadata cap")
    value = json.loads(data.decode("utf-8"), object_pairs_hook=pairs, parse_constant=invalid_number)
    if not isinstance(value, dict):
        raise StopError("metadata is not an object")
    return value


def running(value: object) -> bool:
    if isinstance(value, dict):
        return any(
            (
                key in {"state", "status", "phase"}
                and isinstance(child, str)
                and child.upper().startswith(("RUNNING", "IN_PROGRESS"))
            )
            or running(child)
            for key, child in value.items()
        )
    return isinstance(value, list) and any(running(child) for child in value)


def full_gate_shape(data: dict[str, Any]) -> bool:  # noqa: PLR0911 -- Closed early refusals.
    argv = data.get("argv")
    label = data.get("label")
    if (
        not isinstance(argv, list)
        or len(argv) not in {6, 7}
        or not all(isinstance(v, str) for v in argv)
    ):
        return False
    if (
        not isinstance(label, str)
        or argv[-3:] != ["gate", "--label", label]
        or argv[1:-4] not in [["-I"], ["-I", "-B"]]
        or tuple(PurePosixPath(argv[-4].replace("\\", "/")).parts[-3:])
        != ("source", "scripts", "linux_gate.py")
    ):
        return False
    summary = data.get("summary")
    if not isinstance(summary, dict):
        return False
    policy = summary.get("policy")
    if not isinstance(policy, dict) or policy.get("mode") != "strict":
        return False
    containers = summary.get("containers")
    counts = summary.get("counts")
    if (
        not isinstance(containers, dict)
        or not {"tools", "pytest-A", "pytest-B"} <= containers.keys()
    ):
        return False
    if not isinstance(counts, dict):
        return False
    for leg in ("pytest-A", "pytest-B"):
        row = counts.get(leg)
        if not isinstance(row, dict) or type(row.get("passed")) is not int or row["passed"] <= 0:
            return False
        if any(
            type(row.get(key, 0)) is not int or row.get(key, 0) != 0
            for key in ("failed", "error", "errors", "deselected")
        ):
            return False
    return True


@dataclass
class Planner:
    """Alternate repo is an explicit hermetic-test seam; CLI never accepts one."""

    repo: Path

    def __post_init__(self) -> None:
        self.repo = self.repo.absolute()
        checked(self.repo)
        self.cache = self.repo / ".cache"
        self.unclassified: list[str] = []
        if not stat.S_ISDIR(checked(self.cache).st_mode):
            raise StopError("canonical cache missing")

    def path(self, name: str) -> Path:
        path = self.cache / relative(name)
        if not path.is_relative_to(self.cache):
            raise StopError("outside canonical cache")
        return path

    def _git(self, *args: str) -> bytes:
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_NO_LAZY_FETCH="1",
            GIT_TERMINAL_PROMPT="0",
        )
        result = subprocess.run(
            ["git", "--no-optional-locks", "--no-replace-objects", "-C", str(self.repo), *args],
            capture_output=True,
            check=False,
            timeout=30,
            env=env,
        )
        if result.returncode or len(result.stdout) > MAX_METADATA:
            raise StopError("read-only Git proof failed")
        return result.stdout

    def heads(self) -> set[str]:
        values = self._git("for-each-ref", "--format=%(objectname)", "refs/heads", "refs/remotes")
        heads = set(values.decode("ascii").splitlines())
        for prefix in ACTIVE:
            candidate = self.path(prefix) / "manifest.json"
            try:
                checked(candidate)
            except FileNotFoundError:
                continue
            data = document(candidate)
            if isinstance(data.get("head"), str) and HEX40.fullmatch(data["head"]):
                heads.add(data["head"])
        return heads

    def walk(self, folder: Path) -> Iterator[Path]:
        if not stat.S_ISDIR(checked(folder).st_mode):
            raise StopError("non-directory traversal")
        with os.scandir(native_path(folder)) as entries:
            names = sorted(entry.name for entry in entries)
        for name in names:
            relative(name)
            path = folder / name
            info = checked(path)
            if protected(path.relative_to(self.cache).as_posix()):
                if not stat.S_ISDIR(info.st_mode):
                    yield path  # Name-only inspection; never open a protected body.
                continue
            if stat.S_ISDIR(info.st_mode):
                yield from self.walk(path)
            else:
                yield path

    def discover(self, folder: Path) -> Iterator[Path]:
        checked(folder)
        with os.scandir(native_path(folder)) as entries:
            names = {entry.name for entry in entries}
        if "manifest.json" in names or "frozen.zip" in names or "source" in names:
            yield folder
            return  # Never discover a second snapshot inside a frozen source copy.
        for name in sorted(names):
            relative(name)
            path = folder / name
            info = checked(path)
            if stat.S_ISDIR(info.st_mode) and not protected(name):
                yield from self.discover(path)
            else:
                self.unclassified.append(path.relative_to(self.cache).as_posix())

    def qualification(self, folder: Path, manifest: dict[str, Any]) -> dict[str, str]:
        results: list[tuple[Path, dict[str, Any]]] = []
        for path in self.walk(folder):
            name = path.name.casefold()
            if name.endswith(".json") and ("result" in name or "running" in name):
                if protected(path.relative_to(self.cache).as_posix()):
                    raise KeepError("protected result metadata: inactivity unproved")
                data = document(path)
                if "running" in name or running(data):
                    raise KeepError("RUNNING result")
                results.append((path, data))
        for path, data in results:
            same = all(
                data.get(key) == manifest[key] for key in ("head", "archive_sha256", "file_count")
            )
            summary = data.get("summary")
            if (
                same
                and full_gate_shape(data)
                and data.get("state") == "FULL_GATE_PASS_SOURCE_BOUND"
                and data.get("qualified") is True
                and type(data.get("exit")) is int
                and data["exit"] == 0
                and data.get("all_git_blobs_match") is True
                and data.get("source_ZIP_wrapper_image_held") is True
                and data.get("image_before") == data.get("image_after")
                and isinstance(data.get("image_before"), str)
                and re.fullmatch(r"sha256:[0-9a-f]{64}", data["image_before"])
                and isinstance(summary, dict)
                and summary.get("verdict") == "GREEN"
                and summary.get("findings") == []
                and path.name.endswith("-result.json")
            ):
                log = path.with_name(path.name.removesuffix("-result.json") + ".log")
                if protected(log.name):
                    raise StopError("protected log name")
                try:
                    checked(log)
                except FileNotFoundError:
                    continue
                if sha_file(log, MAX_ARCHIVE) == data.get("log_sha256"):
                    return {
                        "result": path.relative_to(self.cache).as_posix(),
                        "result_sha256": sha_file(path),
                        "log": log.relative_to(self.cache).as_posix(),
                        "log_sha256": sha_file(log),
                    }
        raise KeepError("no matching qualified FULL_GATE_PASS_SOURCE_BOUND result/log")

    def snapshot(  # noqa: C901, PLR0912, PLR0915 -- One fail-closed snapshot proof.
        self,
        folder: Path,
        active_heads: set[str],
    ) -> dict[str, Any]:
        label = folder.relative_to(self.cache).as_posix()
        if any(label == prefix or label.startswith(prefix) for prefix in ACTIVE):
            raise KeepError("active prefix")
        if CUTOFF.replace("-", "") in label:
            raise KeepError("current-date path")
        manifest_path, archive, source = (
            folder / "manifest.json",
            folder / "frozen.zip",
            folder / "source",
        )
        try:
            manifest = document(manifest_path)
        except FileNotFoundError:
            raise KeepError("standard manifest absent: preserve unknown format") from None
        head = manifest.get("head")
        files = manifest.get("files")
        if (
            not isinstance(head, str)
            or HEX40.fullmatch(head) is None
            or not isinstance(manifest.get("archive_sha256"), str)
            or HEX64.fullmatch(manifest["archive_sha256"]) is None
            or manifest.get("all_git_blobs_match") is not True
            or manifest.get("worktree_status_at_freeze") != ""
            or manifest.get("source_basis") != BASIS
            or not isinstance(files, dict)
            or type(manifest.get("file_count")) is not int
            or len(files) != manifest["file_count"]
            or not files
            or any(
                not isinstance(k, str) or not isinstance(v, str) or HEX64.fullmatch(v) is None
                for k, v in files.items()
            )
        ):
            raise KeepError("unknown manifest format")
        for name in files:
            relative(name)
        if len({name.casefold() for name in files}) != len(files):
            raise StopError("case-aliased manifest paths")
        if head in active_heads:
            raise KeepError("currently referenced/active source head")
        if self._git("cat-file", "-t", head).strip() != b"commit":
            raise StopError("HEAD is not an actual repository commit")
        committed = self._git("show", "-s", "--format=%cs", head).decode("ascii").strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", committed) or committed >= CUTOFF:
            raise KeepError("current/new commit date")
        if RETIRED.get(label) == head:
            raise KeepError("already-retired known record: retain any remaining paths")
        try:
            checked(archive)
        except FileNotFoundError:
            raise KeepError("archive absent: keep all paths") from None
        proof = self.qualification(folder, manifest)
        try:
            checked(source)
        except FileNotFoundError:
            reason = (
                "already-retired"
                if RETIRED.get(label) == head
                else "source absent: preserve unknown history"
            )
            raise KeepError(reason) from None
        tree: dict[str, tuple[str, str]] = {}
        for row in self._git("ls-tree", "-rz", "--full-tree", head).split(b"\0"):
            if not row:
                continue
            meta, raw_name = row.split(b"\t", 1)
            mode, kind, oid = meta.decode("ascii").split()
            name = relative(raw_name.decode("utf-8"))
            if kind != "blob" or mode not in {"100644", "100755"}:
                raise KeepError("non-regular Git tree entry")
            tree[name] = (mode, oid)
        if set(tree) != set(files):
            raise StopError("manifest/Git tree mismatch")
        if sha_file(archive, MAX_ARCHIVE) != manifest["archive_sha256"]:
            raise StopError("archive SHA mismatch")
        selected: list[dict[str, Any]] = []
        retained: list[dict[str, str]] = []
        with held_file(archive) as stream, zipfile.ZipFile(stream) as zipped:
            if zipped.comment != head.encode("ascii"):
                raise StopError("archive commit comment mismatch")
            members: dict[str, zipfile.ZipInfo] = {}
            seen: set[str] = set()
            for entry in zipped.infolist():
                name = relative(entry.filename.removesuffix("/"))
                folded = name.casefold()
                if folded in seen:
                    raise StopError("duplicate/case-aliased ZIP member")
                seen.add(folded)
                zip_kind = stat.S_IFMT(entry.external_attr >> 16)
                if zip_kind not in {0, stat.S_IFDIR if entry.is_dir() else stat.S_IFREG}:
                    raise StopError("ZIP link or special member")
                if not entry.is_dir():
                    members[name] = entry
            if set(members) != set(files):
                raise StopError("ZIP/manifest members mismatch")
            if (
                sum(entry.file_size for name, entry in members.items() if not protected(name))
                > MAX_SOURCE
            ):
                raise KeepError("bounded-source-cap")
            for name, entry in members.items():
                if protected(name):
                    retained.append(
                        {
                            "path": name,
                            "git_blob": tree[name][1],
                            "reason": "protected name: body NOT opened/hashed/extracted",
                        }
                    )
                    continue
                if entry.file_size > MAX_MEMBER:
                    raise KeepError("bounded-member-cap")
                sha = hashlib.sha256()
                blob = hashlib.sha1(
                    f"blob {entry.file_size}\0".encode("ascii"), usedforsecurity=False
                )
                with zipped.open(entry) as member:
                    while chunk := member.read(1024 * 1024):
                        sha.update(chunk)
                        blob.update(chunk)
                if sha.hexdigest() != files[name] or blob.hexdigest() != tree[name][1]:
                    raise StopError("archived file/Git blob mismatch")
                path = source / name
                try:
                    before = identity(checked(path))
                except FileNotFoundError:
                    raise KeepError("incomplete source: keep all remaining paths") from None
                if sha_file(path, MAX_MEMBER) != files[name]:
                    raise StopError("current copy differs from archive")
                if identity(checked(path)) != before:
                    raise StopError("copy changed during verification")
                selected.append(
                    {
                        "path": name,
                        "identity": before,
                        "sha256": files[name],
                        "bytes": entry.file_size,
                        "git_blob": tree[name][1],
                        "git_mode": tree[name][0],
                        "remote_path": "cache/" + label + "/source/" + name,
                    }
                )
        return {
            "label": label,
            "head": head,
            "archive_sha256": manifest["archive_sha256"],
            "manifest_sha256": sha_file(manifest_path),
            "proof": proof,
            "archive_identity": identity(checked(archive)),
            "files": sorted(selected, key=lambda row: row["path"]),
            "protected_members": retained,
            "preserve": [
                label + "/manifest.json",
                label + "/frozen.zip",
                proof["result"],
                proof["log"],
            ],
            "preserve_all_unlisted_paths": True,
        }

    def plan(self) -> dict[str, Any]:
        self.unclassified.clear()
        active = self.heads()
        groups: list[dict[str, Any]] = []
        kept: list[dict[str, str]] = []
        for scope in SCOPES:
            folder = self.path(scope)
            try:
                checked(folder)
            except FileNotFoundError:
                kept.append({"path": scope, "reason": "scope absent"})
                continue
            for candidate in self.discover(folder):
                try:
                    groups.append(self.snapshot(candidate, active))
                except zipfile.BadZipFile:
                    kept.append(
                        {
                            "path": candidate.relative_to(self.cache).as_posix(),
                            "reason": "unknown ZIP format: preserved",
                        }
                    )
                except KeepError as exc:
                    kept.append(
                        {"path": candidate.relative_to(self.cache).as_posix(), "reason": str(exc)}
                    )
        return {
            "format": "cache-prune-plan.v1",
            "root": str(self.repo),
            "tool_sha256": sha_file(Path(__file__).absolute()),
            "cutoff": CUTOFF,
            "scopes": list(SCOPES),
            "active_prefixes": list(ACTIVE),
            "active_heads": sorted(active),
            "unclassified_retained": sorted(self.unclassified),
            "known_retired": RETIRED,
            "targets": groups,
            "kept": kept,
            "files": sum(len(group["files"]) for group in groups),
            "bytes": sum(row["bytes"] for group in groups for row in group["files"]),
            "preservation": (
                "Every unlisted path, directory, ZIP, manifest, report/log and protected "
                "member retained; no ref/history/network operation."
            ),
            "remote_paths": [
                {
                    "path": row["remote_path"],
                    "expected_blob": row["git_blob"],
                    "expected_source_mode": row["git_mode"],
                }
                for group in groups
                for row in group["files"]
            ],
            "remote": (
                "Expected source Git blob IDs supplied. ROOT must separately compare actual "
                "sync-state blobs/modes before ordinary D-only commit; "
                "absent/different remote versions MUST remain."
            ),
        }

    def apply(self, plan: dict[str, Any], journal: BinaryIO) -> None:
        if (
            plan.get("format") != "cache-prune-plan.v1"
            or plan.get("root") != str(self.repo)
            or plan.get("cutoff") != CUTOFF
            or plan.get("scopes") != list(SCOPES)
            or plan.get("tool_sha256") != sha_file(Path(__file__).absolute())
            or plan.get("active_prefixes") != list(ACTIVE)
        ):
            raise StopError("plan policy mismatch")
        if (
            type(plan.get("files")) is not int
            or type(plan.get("bytes")) is not int
            or plan["files"] != sum(len(group["files"]) for group in plan["targets"])
            or plan["bytes"]
            != sum(row["bytes"] for group in plan["targets"] for row in group["files"])
        ):
            raise StopError("plan count mismatch")
        active = self.heads()
        verified: list[dict[str, Any]] = []
        for group in plan["targets"]:
            label = relative(group["label"])
            if not any(label == scope or label.startswith(scope + "/") for scope in SCOPES):
                raise StopError("unapproved deletion scope")
            current = self.snapshot(self.path(label), active)
            if current != group:
                raise StopError("plan changed: no unlink")
            verified.append(current)
        self._record(journal, {"state": "APPLYING", "files": plan["files"]})
        for group in verified:
            # Recheck evidence/archive/result and active heads for each candidate.
            if self.snapshot(self.path(group["label"]), self.heads()) != group:
                raise StopError("candidate changed before deletion")
            source = self.path(group["label"]) / "source"
            archive_path = self.path(group["label"]) / "frozen.zip"
            with held_file(archive_path) as archive:
                archive_fd_before = identity(os.fstat(archive.fileno()))
                for row in group["files"]:
                    if (
                        identity(os.fstat(archive.fileno())) != archive_fd_before
                        or identity(checked(archive_path)) != group["archive_identity"]
                    ):
                        raise StopError("archive changed during application")
                    path = source / relative(row["path"])
                    unlink_exact(path, row)
                    self._record(
                        journal,
                        {"removed": row["remote_path"], "expected_git_blob": row["git_blob"]},
                    )
        self._record(
            journal,
            {"state": "APPLIED_LOCAL_ONLY", "files": plan["files"], "remote_deleted": False},
        )

    @staticmethod
    def _record(stream: BinaryIO, value: dict[str, Any]) -> None:
        stream.write(
            json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii") + b"\n"
        )
        stream.flush()
        os.fsync(stream.fileno())


@contextmanager
def windows_parents(path: Path) -> Iterator[None]:
    """Deny ancestor rename/delete while the verified native file is disposed."""
    kernel = getattr(ctypes, "WinDLL")("kernel32", use_last_error=True)  # noqa: B009 -- Optional native API, no fallback.
    create = kernel.CreateFileW
    create.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    create.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handles: list[int] = []
    try:
        for parent in reversed(path.parents):
            checked(parent)
            handle = create(native_path(parent), 0x80, 3, None, 3, 0x02200000, None)
            if handle in {None, ctypes.c_void_p(-1).value}:
                raise StopError("cannot hold native ancestor")
            handles.append(handle)
            checked(parent)
        yield
    finally:
        failed = False
        for handle in reversed(handles):
            if not kernel.CloseHandle(handle):
                failed = True
        if failed:
            raise StopError("native ancestor handle close failed")


def verify_unlink_file(path: Path, stream: BinaryIO, row: dict[str, Any]) -> None:
    fd = stream.fileno()
    before = checked(path)
    fd_before = os.fstat(fd)
    if identity(before) != row["identity"] or not path_fd_match(before, fd_before):
        raise StopError("file identity changed before unlink")
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise StopError("unsafe unlink target")
    digest = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        digest.update(chunk)
    if (
        digest.hexdigest() != row["sha256"]
        or identity(os.fstat(fd)) != identity(fd_before)
        or identity(checked(path)) != row["identity"]
    ):
        raise StopError("file changed at unlink fence")


def windows_unlink(path: Path, row: dict[str, Any]) -> None:
    import msvcrt  # noqa: PLC0415 -- Windows-only handle ownership transfer.

    with windows_parents(path):
        kernel: ctypes.CDLL = getattr(ctypes, "WinDLL")("kernel32", use_last_error=True)  # noqa: B009 -- Platform-only API.
        create = kernel.CreateFileW
        create.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
        ]
        create.restype = ctypes.c_void_p
        handle = create(native_path(path), 0x80010000, 3, None, 3, 0x00200000, None)
        if handle in {None, ctypes.c_void_p(-1).value}:
            raise StopError("cannot hold native delete handle")
        try:
            fd = getattr(msvcrt, "open_osfhandle")(handle, os.O_RDONLY | getattr(os, "O_BINARY"))  # noqa: B009 -- Platform-only APIs.
        except BaseException:
            kernel.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel.CloseHandle(handle)
            raise
        with os.fdopen(fd, "rb") as stream:
            verify_unlink_file(path, stream, row)
            dispose = kernel.SetFileInformationByHandle
            dispose.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
            dispose.restype = ctypes.c_int
            remove = ctypes.c_int(1)
            if not dispose(handle, 4, ctypes.byref(remove), ctypes.sizeof(remove)):
                raise StopError("native handle deletion refused")


def posix_unlink(path: Path, row: dict[str, Any]) -> None:
    import fcntl  # noqa: PLC0415 -- POSIX-only cooperative directory lock.

    parent_identity = identity(checked(path.parent))
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if identity(os.fstat(parent)) != parent_identity:
            raise StopError("parent changed at open")
        fcntl.flock(parent, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            verify_unlink_file(path, stream, row)
            if (
                identity(os.fstat(parent)) != parent_identity
                or identity(checked(path.parent)) != parent_identity
            ):
                raise StopError("parent changed at unlink fence")
            os.unlink(path.name, dir_fd=parent)
            os.fsync(parent)
    finally:
        os.close(parent)


def unlink_exact(path: Path, row: dict[str, Any]) -> None:
    """Only the verified regular file; never a tree or a replacement inode."""
    if os.name == "nt":
        windows_unlink(path, row)
    else:
        posix_unlink(path, row)
    try:
        checked(path)
    except FileNotFoundError:
        return
    raise StopError("newer entry exists after unlink: preserved")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "apply"))
    parser.add_argument("--id", required=True)
    parser.add_argument("--sha256")
    parser.add_argument("--ack")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9-]{1,40}", args.id):
        raise StopError("invalid public run ID")
    planner = Planner(ROOT)
    base = planner.path(TASK)
    checked(base)
    plan_path = base / ("plan-" + args.id + ".json")
    if args.mode == "plan":
        plan = planner.plan()
        encoded = (json.dumps(plan, indent=2, sort_keys=True) + "\n").encode("ascii")
        with plan_path.open("xb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        print(
            json.dumps(
                {
                    "files": plan["files"],
                    "bytes": plan["bytes"],
                    "plan_sha256": hashlib.sha256(encoded).hexdigest(),
                }
            )
        )
    else:
        if args.ack != ACK or not isinstance(args.sha256, str) or not HEX64.fullmatch(args.sha256):
            raise StopError("explicit ROOT acknowledgement and exact plan SHA required")
        if sha_file(plan_path) != args.sha256:
            raise StopError("plan SHA mismatch")
        plan = document(plan_path)
        with (base / ("apply-" + args.id + ".jsonl")).open("xb") as journal:
            planner.apply(plan, journal)


if __name__ == "__main__":
    main()
