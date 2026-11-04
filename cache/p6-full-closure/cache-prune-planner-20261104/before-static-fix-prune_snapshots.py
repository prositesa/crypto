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
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Iterator, NoReturn

ROOT = Path("C:/Users/NSDAA/CRYPTO")
TASK = "p6-full-closure/cache-prune-planner-20261104"
SCOPES = ("continuation-20261024", "p4-impl", "review-p4")
CUTOFF = "2026-11-04"  # Never broadens merely because another day passes.
ACTIVE = (
    "p6-full-closure", "claude-85437152", "linux-gate", "sync-router",
    "sync-incremental", "p5-admin-risk-status-current1", "p5-kernel-current-main1",
    "p5-native-ej-existing-first1", "p5-live-authority-current-union1",
    "p5-admin-safety-current-union1", "p5-safety-current-callers1",
    "p6-safety-owner-current-union1", "p5-report-wait-key", "p5-financial-read",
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
ACK = "ROOT_REVIEWED_REDUNDANT_GIT_SNAPSHOTS"


class Stop(RuntimeError):
    """Unsafe/unreadable input: stop, never convert it to an empty inventory."""


class Keep(RuntimeError):
    """Unsupported/unqualified snapshot: preserve every byte."""


def relative(value: str) -> str:
    if not value or "\\" in value or ":" in value or value.startswith("/"):
        raise Stop("unsafe relative path")
    parts = value.split("/")
    if any(p in {"", ".", ".."} or p.rstrip(" .") != p for p in parts):
        raise Stop("unsafe path component")
    if any(len(p) > 255 or any(ord(c) < 32 for c in p) for p in parts):
        raise Stop("unrepresentable path")
    devices = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
               *(f"lpt{i}" for i in range(1, 10))}
    if any(p.split(".")[0].casefold() in devices for p in parts):
        raise Stop("Windows device path")
    return value


def protected(value: str) -> bool:
    """Name-only gate, before reading any body (including Git/ZIP members)."""
    for part in PurePosixPath(value).parts:
        name = part.casefold()
        if (name.startswith(".env") or name in {".ssh", ".git", "transcripts", "credentials",
                "secrets", "evidence", "id_rsa", "id_ed25519"}
                or (name.startswith("bootstrap") and name.endswith(".toml"))
                or any(word in name for word in ("privatekey", "private_key", "credential", "transcript",
                                                 "password", "passphrase", "secret", "auth", "token"))
                or name.endswith((".pem", ".key", ".p12", ".pfx", ".jks"))):
            return True
    return False


def identity(info: os.stat_result) -> list[int]:
    return [info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_uid,
            info.st_gid, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def checked(path: Path) -> os.stat_result:
    """Check every lexical ancestor before resolve can hide an alias."""
    if not path.is_absolute() or ".." in path.parts or len(str(path)) > 32760:
        raise Stop("unsafe absolute path")
    current = Path(path.anchor)
    for index, part in enumerate(path.parts[1:]):
        current /= part
        info = current.lstat()  # OSError is fatal, including inaccessible/long paths.
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise Stop("alias/reparse path")
        if index < len(path.parts) - 2 and not stat.S_ISDIR(info.st_mode):
            raise Stop("non-directory ancestor")
    return path.lstat()


@contextmanager
def held_file(path: Path) -> Iterator[BinaryIO]:
    before = checked(path)
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise Stop("not a singly linked regular file")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        if identity(os.fstat(stream.fileno())) != identity(before):
            raise Stop("file changed at open")
        yield stream
        if identity(os.fstat(stream.fileno())) != identity(before) or identity(checked(path)) != identity(before):
            raise Stop("file changed while read")


def sha_file(path: Path, cap: int | None = None) -> str:
    with held_file(path) as stream:
        if cap is not None and os.fstat(stream.fileno()).st_size > cap:
            raise Keep("bounded-file-cap")
        digest = hashlib.sha256()
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
        return digest.hexdigest()


def pairs(values: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in values:
        if key in result:
            raise Stop("duplicate JSON key")
        result[key] = value
    return result


def invalid_number(_value: str) -> NoReturn:
    raise Stop("nonfinite JSON")


def document(path: Path) -> dict[str, Any]:
    with held_file(path) as stream:
        data = stream.read(MAX_METADATA + 1)
    if len(data) > MAX_METADATA:
        raise Stop("metadata cap")
    value = json.loads(data.decode("utf-8"), object_pairs_hook=pairs,
                       parse_constant=invalid_number)
    if not isinstance(value, dict):
        raise Stop("metadata is not an object")
    return value


def running(value: Any) -> bool:
    if isinstance(value, dict):
        return any((key in {"state", "status", "phase"} and isinstance(child, str)
                    and child.upper().startswith(("RUNNING", "IN_PROGRESS"))) or running(child)
                   for key, child in value.items())
    return isinstance(value, list) and any(running(child) for child in value)


@dataclass
class Planner:
    """Alternate repo is an explicit hermetic-test seam; CLI never accepts one."""

    repo: Path

    def __post_init__(self) -> None:
        self.repo = self.repo.absolute()
        checked(self.repo)
        self.cache = self.repo / ".cache"
        if not stat.S_ISDIR(checked(self.cache).st_mode):
            raise Stop("canonical cache missing")

    def path(self, name: str) -> Path:
        path = self.cache / relative(name)
        if not path.is_relative_to(self.cache):
            raise Stop("outside canonical cache")
        return path

    def _git(self, *args: str) -> bytes:
        result = subprocess.run(
            ["git", "--no-optional-locks", "--no-replace-objects", "-C", str(self.repo), *args],
            capture_output=True, check=False, timeout=30,
        )
        if result.returncode or len(result.stdout) > MAX_METADATA:
            raise Stop("read-only Git proof failed")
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
            raise Stop("non-directory traversal")
        with os.scandir(folder) as entries:
            names = sorted(entry.name for entry in entries)
        for name in names:
            relative(name)
            path = folder / name
            info = checked(path)
            if protected(path.relative_to(self.cache).as_posix()):
                continue
            if stat.S_ISDIR(info.st_mode):
                yield from self.walk(path)
            else:
                yield path

    def discover(self, folder: Path) -> Iterator[Path]:
        checked(folder)
        names = {p.name for p in folder.iterdir()}
        if "manifest.json" in names:
            yield folder
            return  # Never discover a second snapshot inside a frozen source copy.
        for name in sorted(names):
            relative(name)
            path = folder / name
            info = checked(path)
            if stat.S_ISDIR(info.st_mode) and not protected(name):
                yield from self.discover(path)

    def qualification(self, folder: Path, manifest: dict[str, Any]) -> dict[str, str]:
        results: list[tuple[Path, dict[str, Any]]] = []
        for path in self.walk(folder):
            name = path.name.casefold()
            if name.endswith(".json") and ("result" in name or "running" in name):
                data = document(path)
                if "running" in name or running(data):
                    raise Keep("RUNNING result")
                results.append((path, data))
        for path, data in results:
            same = all(data.get(key) == manifest[key] for key in ("head", "archive_sha256", "file_count"))
            summary = data.get("summary")
            if (same and data.get("state") == "FULL_GATE_PASS_SOURCE_BOUND"
                    and data.get("qualified") is True and type(data.get("exit")) is int and data["exit"] == 0
                    and data.get("all_git_blobs_match") is True
                    and data.get("source_ZIP_wrapper_image_held") is True
                    and data.get("image_before") == data.get("image_after")
                    and isinstance(data.get("image_before"), str)
                    and re.fullmatch(r"sha256:[0-9a-f]{64}", data["image_before"])
                    and isinstance(summary, dict) and summary.get("verdict") == "GREEN"
                    and summary.get("findings") == [] and path.name.endswith("-result.json")):
                log = path.with_name(path.name.removesuffix("-result.json") + ".log")
                if protected(log.name):
                    raise Stop("protected log name")
                try:
                    checked(log)
                except FileNotFoundError:
                    continue
                if sha_file(log, MAX_ARCHIVE) == data.get("log_sha256"):
                    return {"result": path.relative_to(self.cache).as_posix(),
                            "result_sha256": sha_file(path),
                            "log": log.relative_to(self.cache).as_posix(), "log_sha256": sha_file(log)}
        raise Keep("no matching qualified FULL_GATE_PASS_SOURCE_BOUND result/log")

    def snapshot(self, folder: Path, active_heads: set[str]) -> dict[str, Any]:
        label = folder.relative_to(self.cache).as_posix()
        if any(label == prefix or label.startswith(prefix) for prefix in ACTIVE):
            raise Keep("active prefix")
        if CUTOFF.replace("-", "") in label:
            raise Keep("current-date path")
        manifest_path, archive, source = folder / "manifest.json", folder / "frozen.zip", folder / "source"
        manifest = document(manifest_path)
        head = manifest.get("head")
        files = manifest.get("files")
        if (not isinstance(head, str) or HEX40.fullmatch(head) is None
                or not isinstance(manifest.get("archive_sha256"), str)
                or HEX64.fullmatch(manifest["archive_sha256"]) is None
                or manifest.get("all_git_blobs_match") is not True
                or manifest.get("worktree_status_at_freeze") != ""
                or manifest.get("source_basis") != BASIS or not isinstance(files, dict)
                or type(manifest.get("file_count")) is not int or len(files) != manifest["file_count"]
                or not files or any(not isinstance(k, str) or not isinstance(v, str)
                                    or HEX64.fullmatch(v) is None for k, v in files.items())):
            raise Keep("unknown manifest format")
        for name in files:
            relative(name)
        if len({name.casefold() for name in files}) != len(files):
            raise Stop("case-aliased manifest paths")
        if head in active_heads:
            raise Keep("currently referenced/active source head")
        if self._git("cat-file", "-t", head).strip() != b"commit":
            raise Stop("HEAD is not an actual repository commit")
        committed = self._git("show", "-s", "--format=%cs", head).decode("ascii").strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", committed) or committed >= CUTOFF:
            raise Keep("current/new commit date")
        if RETIRED.get(label) == head:
            raise Keep("already-retired known record: retain any remaining paths")
        try:
            checked(archive)
        except FileNotFoundError:
            raise Keep("archive absent: keep all paths") from None
        proof = self.qualification(folder, manifest)
        try:
            checked(source)
        except FileNotFoundError:
            reason = "already-retired" if RETIRED.get(label) == head else "source absent: preserve unknown history"
            raise Keep(reason) from None
        tree: dict[str, tuple[str, str]] = {}
        for row in self._git("ls-tree", "-rz", "--full-tree", head).split(b"\0"):
            if not row:
                continue
            meta, raw_name = row.split(b"\t", 1)
            mode, kind, oid = meta.decode("ascii").split()
            name = relative(raw_name.decode("utf-8"))
            if kind != "blob" or mode not in {"100644", "100755"}:
                raise Keep("non-regular Git tree entry")
            tree[name] = (mode, oid)
        if set(tree) != set(files):
            raise Stop("manifest/Git tree mismatch")
        if sha_file(archive, MAX_ARCHIVE) != manifest["archive_sha256"]:
            raise Stop("archive SHA mismatch")
        selected: list[dict[str, Any]] = []
        retained: list[dict[str, str]] = []
        with held_file(archive) as stream, zipfile.ZipFile(stream) as zipped:
            if zipped.comment != head.encode("ascii"):
                raise Stop("archive commit comment mismatch")
            members: dict[str, zipfile.ZipInfo] = {}
            seen: set[str] = set()
            for entry in zipped.infolist():
                name = relative(entry.filename.removesuffix("/"))
                folded = name.casefold()
                if folded in seen:
                    raise Stop("duplicate/case-aliased ZIP member")
                seen.add(folded)
                kind = stat.S_IFMT(entry.external_attr >> 16)
                if kind not in {0, stat.S_IFDIR if entry.is_dir() else stat.S_IFREG}:
                    raise Stop("ZIP link or special member")
                if not entry.is_dir():
                    members[name] = entry
            if set(members) != set(files):
                raise Stop("ZIP/manifest members mismatch")
            if sum(entry.file_size for name, entry in members.items() if not protected(name)) > MAX_SOURCE:
                raise Keep("bounded-source-cap")
            for name, entry in members.items():
                if protected(name):
                    retained.append({"path": name, "git_blob": tree[name][1], "reason": "protected name: body NOT opened/hashed/extracted"})
                    continue
                if entry.file_size > MAX_MEMBER:
                    raise Keep("bounded-member-cap")
                sha = hashlib.sha256()
                blob = hashlib.sha1(f"blob {entry.file_size}\0".encode("ascii"), usedforsecurity=False)
                with zipped.open(entry) as member:
                    while chunk := member.read(1024 * 1024):
                        sha.update(chunk)
                        blob.update(chunk)
                if sha.hexdigest() != files[name] or blob.hexdigest() != tree[name][1]:
                    raise Stop("archived file/Git blob mismatch")
                path = source / name
                try:
                    before = identity(checked(path))
                except FileNotFoundError:
                    raise Keep("incomplete source: keep all remaining paths") from None
                if sha_file(path, MAX_MEMBER) != files[name]:
                    raise Stop("current copy differs from archive")
                if identity(checked(path)) != before:
                    raise Stop("copy changed during verification")
                selected.append({"path": name, "identity": before, "sha256": files[name],
                                 "bytes": entry.file_size, "git_blob": tree[name][1], "git_mode": tree[name][0],
                                 "remote_path": "cache/" + label + "/source/" + name})
        return {"label": label, "head": head, "archive_sha256": manifest["archive_sha256"],
                "manifest_sha256": sha_file(manifest_path), "proof": proof,
                "archive_identity": identity(checked(archive)),
                "files": sorted(selected, key=lambda row: row["path"]), "protected_members": retained,
                "preserve": [label + "/manifest.json", label + "/frozen.zip", proof["result"], proof["log"]],
                "preserve_all_unlisted_paths": True}

    def plan(self) -> dict[str, Any]:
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
                except Keep as exc:
                    kept.append({"path": candidate.relative_to(self.cache).as_posix(), "reason": str(exc)})
        return {"format": "cache-prune-plan.v1", "root": str(self.repo),
                "tool_sha256": sha_file(Path(__file__).absolute()), "cutoff": CUTOFF,
                "scopes": list(SCOPES), "active_prefixes": list(ACTIVE), "active_heads": sorted(active),
                "known_retired": RETIRED, "targets": groups, "kept": kept,
                "files": sum(len(group["files"]) for group in groups),
                "bytes": sum(row["bytes"] for group in groups for row in group["files"]),
                "preservation": "Every unlisted path, directory, ZIP, manifest, report/log and protected member retained; no ref/history/network operation.",
                "remote": "Expected source Git blob IDs supplied. ROOT must separately compare actual sync-state blobs/modes before ordinary D-only commit; absent/different remote versions MUST remain."}

    def apply(self, plan: dict[str, Any], journal: BinaryIO) -> None:
        if (plan.get("format") != "cache-prune-plan.v1" or plan.get("root") != str(self.repo)
                or plan.get("cutoff") != CUTOFF or plan.get("scopes") != list(SCOPES)
                or plan.get("tool_sha256") != sha_file(Path(__file__).absolute())
                or plan.get("active_prefixes") != list(ACTIVE)):
            raise Stop("plan policy mismatch")
        if (type(plan.get("files")) is not int or type(plan.get("bytes")) is not int
                or plan["files"] != sum(len(group["files"]) for group in plan["targets"])
                or plan["bytes"] != sum(row["bytes"] for group in plan["targets"] for row in group["files"])):
            raise Stop("plan count mismatch")
        active = self.heads()
        verified: list[dict[str, Any]] = []
        for group in plan["targets"]:
            label = relative(group["label"])
            if not any(label == scope or label.startswith(scope + "/") for scope in SCOPES):
                raise Stop("unapproved deletion scope")
            current = self.snapshot(self.path(label), active)
            if current != group:
                raise Stop("plan changed: no unlink")
            verified.append(current)
        self._record(journal, {"state": "APPLYING", "files": plan["files"]})
        for group in verified:
            # Recheck evidence/archive/result and active heads for each candidate.
            if self.snapshot(self.path(group["label"]), self.heads()) != group:
                raise Stop("candidate changed before deletion")
            source = self.path(group["label"]) / "source"
            with held_file(self.path(group["label"]) / "frozen.zip") as archive:
                for row in group["files"]:
                    if identity(os.fstat(archive.fileno())) != group["archive_identity"]:
                        raise Stop("archive changed during application")
                    path = source / relative(row["path"])
                    unlink_exact(path, row)
                    self._record(journal, {"removed": row["remote_path"], "expected_git_blob": row["git_blob"]})
        self._record(journal, {"state": "APPLIED_LOCAL_ONLY", "files": plan["files"], "remote_deleted": False})

    @staticmethod
    def _record(stream: BinaryIO, value: dict[str, Any]) -> None:
        stream.write(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii") + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


@contextmanager
def windows_parents(path: Path) -> Iterator[None]:
    """Deny ancestor rename/delete while the verified native file is disposed."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                       ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    create.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handles: list[int] = []
    try:
        for parent in reversed(path.parents):
            checked(parent)
            handle = create(str(parent), 0x80, 3, None, 3, 0x02200000, None)
            if handle in {None, ctypes.c_void_p(-1).value}:
                raise Stop("cannot hold native ancestor")
            handles.append(handle)
            checked(parent)
        yield
    finally:
        failed = False
        for handle in reversed(handles):
            if not kernel.CloseHandle(handle):
                failed = True
        if failed:
            raise Stop("native ancestor handle close failed")


def unlink_exact(path: Path, row: dict[str, Any]) -> None:
    """Only this already-qualified file; never a tree or a replacement inode."""
    with ExitStack() as stack:
        if os.name == "nt":
            import msvcrt

            stack.enter_context(windows_parents(path))
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            create = kernel.CreateFileW
            create.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                               ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
            create.restype = ctypes.c_void_p
            handle = create(str(path), 0x80010000, 3, None, 3, 0x00200000, None)
            if handle in {None, ctypes.c_void_p(-1).value}:
                raise Stop("cannot hold native delete handle")
            try:
                fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
            except BaseException:
                kernel.CloseHandle.argtypes = [ctypes.c_void_p]
                kernel.CloseHandle(handle)
                raise
        else:
            import fcntl

            parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            stack.callback(os.close, parent)
            fcntl.flock(parent, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            before = checked(path)
            if identity(before) != row["identity"] or identity(os.fstat(fd)) != row["identity"]:
                raise Stop("file identity changed before unlink")
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise Stop("unsafe unlink target")
            digest = hashlib.sha256()
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
            if (digest.hexdigest() != row["sha256"] or identity(os.fstat(fd)) != row["identity"]
                    or identity(checked(path)) != row["identity"]):
                raise Stop("file changed at unlink fence")
            if os.name == "nt":
                dispose = kernel.SetFileInformationByHandle
                dispose.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
                dispose.restype = ctypes.c_int
                remove = ctypes.c_int(1)
                if not dispose(handle, 4, ctypes.byref(remove), ctypes.sizeof(remove)):
                    raise Stop("native handle deletion refused")
            else:
                os.unlink(path.name, dir_fd=parent)
                os.fsync(parent)
        try:
            checked(path)
        except FileNotFoundError:
            return
        raise Stop("newer entry exists after unlink: preserved")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "apply"))
    parser.add_argument("--id", required=True)
    parser.add_argument("--sha256")
    parser.add_argument("--ack")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9-]{1,40}", args.id):
        raise Stop("invalid public run ID")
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
        print(json.dumps({"files": plan["files"], "bytes": plan["bytes"],
                          "plan_sha256": hashlib.sha256(encoded).hexdigest()}))
    else:
        if args.ack != ACK or not isinstance(args.sha256, str) or not HEX64.fullmatch(args.sha256):
            raise Stop("explicit ROOT acknowledgement and exact plan SHA required")
        if sha_file(plan_path) != args.sha256:
            raise Stop("plan SHA mismatch")
        plan = document(plan_path)
        with (base / ("apply-" + args.id + ".jsonl")).open("xb") as journal:
            planner.apply(plan, journal)


if __name__ == "__main__":
    main()
