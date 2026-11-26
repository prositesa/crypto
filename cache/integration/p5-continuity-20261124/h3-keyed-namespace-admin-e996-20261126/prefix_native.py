"""Closed e996 ADMIN census/disposal only; never native acceptance or production code."""

# ruff: noqa: INP001, S102, SLF001, T201 -- Standalone admin; original protected Gate/Root primitives and bounded metadata-only stdout.

import fcntl
import hashlib
import importlib.util
import json
import os
import select
import stat
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

RUN = "DIAG-P5-H3-KEYED-E99601-NATIVE--role-39bad6e1fc1e28d9959fb2e39eddbcd3"
DEV, INO = 21, 27792857
PID, BIRTH = 19408, 42383809
BOOT = "bf5edb1e-b251-441e-b85f-64aefc464634"
GATE_SHA = "6053afd571cf79b1fd403e9b0a8913fd2f04955f1eed8f1bd648486efc344916"
BINDING_SHA = "c7126ef3d5d40962def56ecfcf305e58198ec70aac475458c335d8e16bd970e0"
RETIREMENT_SHA = "7b1dc1c910fac05b927d8286a4cd38ab83455dd9d42ef49c45b4db8c0fa928aa"
OWNER_SHA = "1bc0af056bca7f309c37fc3ed99b54036908bcf6558681156741b566193b9484"
BOOTSTRAP_SHA = "b45a0c1ff7e80c486b40c14d930498f8f2da964152ff43d938602bc7b09554ce"
PREFIX = "/run/trader-sbox"
PREFIX_ID = (21, 17828927)
RECORD_LIMIT = 4096
PROC_FIELDS_MIN = 4
NS = {
    "format": "linux-gate.native-namespace-view.v1",
    "mandatory": {
        "mnt": {"dev": 4, "ino": 4026533562},
        "pid": {"dev": 4, "ino": 4026533564},
        "user": {"dev": 4, "ino": 4026533389},
    },
    "time_interface": {
        "paths": ["ns/time", "ns/time_for_children", "timens_offsets"],
        "state": "LSTAT_ABSENT",
    },
}
LITERAL = {
    "keyed-state/vault/vault.tv1.prev": (21, 21236690, 136),
    "keyed-state/vault/backup/vault.tv1.g000000000001": (21, 21236690, 136),
    "keyed-state/vault/vault.tv1": (21, 21236691, 537),
    "keyed-state/vault/backup/vault.tv1.g000000000002": (21, 21236691, 537),
}


def require(value: object, reason: str) -> None:
    if not value:
        raise RuntimeError("E996_PREFIX_ADMIN_REFUSED:" + reason)


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def load_gate() -> ModuleType:
    source = Path("/scratch/linux-gate-installed-role") / RUN / "source/work/scripts/linux_gate.py"
    raw = source.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == GATE_SHA, "ORIGINAL_GATE_BYTES")
    spec = importlib.util.spec_from_file_location("_e996_admin_original", source)
    require(spec is not None, "ORIGINAL_LOADER")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    exec(compile(raw, str(source), "exec"), module.__dict__)
    return module


def run(phase: str, acked: str, program_sha: str, view: str) -> None:  # noqa: C901, PLR0912, PLR0915 -- One closed incident custody and original bounded transaction.
    require(phase in {"census", "delete"} and (phase == "census") == (acked == "-"), "PHASE")
    require(view in {"full", "remaining"}, "CLOSED_VIEW")
    gate = load_gate()
    require(os.getresuid() == os.getresgid() == (0, 0, 0), "ROOT")
    require(not gate.this_target_problems(gate.target_hostname("test3")), "TARGET")
    control = gate._root_role_module()
    timer = control._timer(2)
    scope = None
    fds: list[int] = []
    held_groups: dict[tuple[int, int], int] = {}
    removed: list[str] = []
    prefix_removed = False
    state: dict[str, Any] = {}
    observed_entries: dict[str, list[int]] = {}

    def active() -> None:
        control._role_active(timer)

    def directory(name: str, parent: int | None = None) -> int:
        active()
        fd = os.open(
            name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
        )
        fds.append(fd)
        return fd

    def record(name: str, expected_sha: str, cap: int = 16384) -> dict[str, Any]:
        active()
        raw = control._role_file_bytes(scope.directory, name, cap)
        require(hashlib.sha256(raw).hexdigest() == expected_sha, "ORIGINAL_" + name)
        value = json.loads(raw)
        require(type(value) is dict and canonical(value) == raw, "RECORD")
        return value

    def owner_dead() -> None:
        active()
        require(
            gate._root_role_boot_id(
                Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii")
            )
            == BOOT,
            "BOOT",
        )
        require(gate._root_role_native_namespaces() == NS, "NAMESPACE_VIEW")
        try:
            pidfd = os.pidfd_open(PID)
        except ProcessLookupError:
            pass
        else:
            try:
                require(bool(select.select([pidfd], [], [], 0)[0]), "OWNER_LIVE_OR_REUSED")
            finally:
                os.close(pidfd)
        require(gate.process_start(PID) is None and not gate.group_members(PID), "OWNER_GROUP")
        # Same original source-only admin group/session check; no signals or numeric kill.
        for proc in Path("/proc").iterdir():
            active()
            if not proc.name.isdecimal():
                continue
            try:
                raw = (proc / "stat").read_bytes()
            except (FileNotFoundError, ProcessLookupError):
                continue
            require(len(raw) <= RECORD_LIMIT, "PROC_STAT_SIZE")
            fields = raw.rpartition(b") ")[2].split()
            require(
                len(fields) >= PROC_FIELDS_MIN and fields[2].isdigit() and fields[3].isdigit(),
                "PROC_GROUP",
            )
            require(PID not in (int(fields[2]), int(fields[3])), "OWNER_SESSION_LIVE")
        control._role_uid_preabsence(frozenset({1000, 1001, 1010, 1012}))
        active()

    try:
        scope = gate._RootRoleScope(RUN)
        require(scope.directory is not None, "NAMESPACE_ABSENT")
        require(identity(os.fstat(scope.directory))[:2] == (DEV, INO), "NAMESPACE_CREATION")
        binding_fd = os.open(
            "binding.json",
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=scope.directory,
        )
        try:
            binding_meta = identity(os.fstat(binding_fd))
            require(
                stat.S_ISREG(binding_meta[2])
                and binding_meta[3:6] == (0, 0, 1)
                and not binding_meta[2] & 0o022
                and 0 < binding_meta[6] <= 4 * 1024 * 1024,
                "BINDING_METADATA",
            )
            chunks = []
            size = 0
            while chunk := os.read(binding_fd, 65536):
                active()
                size += len(chunk)
                require(size <= binding_meta[6], "BINDING_SIZE")
                chunks.append(chunk)
            require(
                size == binding_meta[6]
                and identity(os.fstat(binding_fd))
                == binding_meta
                == identity(os.stat("binding.json", dir_fd=scope.directory, follow_symlinks=False)),
                "BINDING_CHANGED",
            )
            require(hashlib.sha256(b"".join(chunks)).hexdigest() == BINDING_SHA, "BINDING_BYTES")
        finally:
            os.close(binding_fd)
        marker = json.loads(control._role_file_bytes(scope.directory, "uncertainty.json", 4096))
        require(
            marker == {"format": "linux-gate.role-uncertainty.v1", "run": RUN},
            "ORIGINAL_FAILURE_MARKER",
        )
        bootstrap = record("bootstrap-owner.json", BOOTSTRAP_SHA)
        owner = record("owner.json", OWNER_SHA)
        require(
            (
                bootstrap["pid"],
                bootstrap["pgid"],
                bootstrap["session"],
                bootstrap["start_ticks"],
                bootstrap["dev"],
                bootstrap["ino"],
                bootstrap["boot_id"],
                bootstrap["namespaces"],
            )
            == (PID, PID, PID, BIRTH, DEV, INO, BOOT, NS),
            "BOOTSTRAP",
        )
        require(
            owner == {"run": RUN, "pid": PID, "pgid": PID, "leader_start": BIRTH}
            and bootstrap["run"] == RUN,
            "OWNER",
        )
        root = directory("/")
        data = directory("data", root)
        runs = directory("test-runs", data)
        data_identity, runs_identity = identity(os.fstat(data)), identity(os.fstat(runs))
        for fd in (data, runs):
            meta = os.fstat(fd)
            require(
                (meta.st_uid, meta.st_gid) in {(0, 0), (1000, 1000)} and not meta.st_mode & 0o022,
                "LEASE_PARENT",
            )
        lock = os.open(".runner.lock", os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=runs)
        fds.append(lock)
        lock_meta = identity(os.fstat(lock))
        require(
            stat.S_ISREG(lock_meta[2])
            and lock_meta[5] == 1
            and lock_meta[3:5] in {(0, 0), (1000, 1000)}
            and not lock_meta[2] & 0o022,
            "LEASE_FILE",
        )
        lock_bytes = os.pread(lock, 4097, 0)
        require(len(lock_bytes) <= RECORD_LIMIT, "LEASE_SIZE")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        parent = control._role_parent(Path("/run"))
        fds.append(parent)
        runtime = directory("trader-sbox", parent)
        retirement = record("retirement.json", RETIREMENT_SHA)
        fixed = (*control.ROLE_PREFIXES, control.METADATA_PREFIX, control.GATE_READ_PREFIX)
        require(set(retirement["prefixes"]) == set(fixed), "PREFIX_SET")
        require(
            retirement["prefixes"][PREFIX]["created"] is True
            and tuple(retirement["prefixes"][PREFIX]["identity"]) == PREFIX_ID,
            "OWN_PREFIX",
        )

        def custody() -> None:
            active()
            scope.verify()
            require(identity(os.fstat(scope.directory))[:2] == (DEV, INO), "NAMESPACE_CHANGED")
            require(
                identity(os.fstat(lock))
                == lock_meta
                == identity(os.stat(".runner.lock", dir_fd=runs, follow_symlinks=False))
                and os.pread(lock, 4097, 0) == lock_bytes,
                "LEASE_CHANGED",
            )
            require(
                identity(os.fstat(data))
                == data_identity
                == identity(os.stat("data", dir_fd=root, follow_symlinks=False)),
                "DATA_PARENT_CHANGED",
            )
            require(
                identity(os.fstat(runs))
                == runs_identity
                == identity(os.stat("test-runs", dir_fd=data, follow_symlinks=False)),
                "RUNS_PARENT_CHANGED",
            )
            require(
                identity(os.fstat(runtime))[:5]
                == identity(os.stat("trader-sbox", dir_fd=parent, follow_symlinks=False))[:5],
                "PREFIX_CHANGED",
            )
            require(
                identity(os.fstat(runtime))[:5] == (21, 17828927, stat.S_IFDIR | 0o755, 1010, 1010),
                "PREFIX_METADATA",
            )

        def other_prefixes_absent() -> None:
            for name in fixed:
                active()
                if name == PREFIX:
                    continue
                held = control._role_parent(Path(name).parent)
                try:
                    try:
                        os.stat(Path(name).name, dir_fd=held, follow_symlinks=False)
                    except FileNotFoundError:
                        pass
                    else:
                        raise RuntimeError("E996_PREFIX_ADMIN_REFUSED:OTHER_PREFIX_PRESENT")
                finally:
                    os.close(held)

        def capture() -> dict[str, Any]:  # noqa: PLR0915 -- One complete held-FD census and literal-link validation before any possible effect.
            custody()
            owner_dead()
            other_prefixes_absent()
            control._role_gate_data().prove_restored(scope.directory)
            data_meta = identity(os.fstat(data))
            require(
                data_meta[:5] == (66304, 27661461, stat.S_IFDIR | 0o750, 1000, 1000),
                "DATA_RESTORATION_IDENTITY",
            )
            entries: dict[str, list[int]] = {}

            def walk(fd: int, prefix: str) -> None:
                active()
                before_names = sorted(os.listdir(fd))
                for name in before_names:
                    active()
                    require(
                        name not in {"", ".", ".."} and "/" not in name and "\\" not in name, "NAME"
                    )
                    relative = prefix + name
                    row = identity(os.stat(name, dir_fd=fd, follow_symlinks=False))
                    entries[relative] = list(row)
                    observed_entries[relative] = list(row)
                    require(len(entries) <= control.ROLE_FILE_COUNT_LIMIT, "ENTRY_BOUND")
                    require(
                        row[0] == PREFIX_ID[0]
                        and row[3:5]
                        in {(0, 0), (1000, 1000), (1001, 1001), (1010, 1010), (1012, 1012)}
                        and not row[2] & 0o7022,
                        "ENTRY_METADATA",
                    )
                    if stat.S_ISDIR(row[2]):
                        child = os.open(
                            name,
                            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                            dir_fd=fd,
                        )
                        try:
                            require(identity(os.fstat(child)) == row, "DIRECTORY_FD")
                            walk(child, relative + "/")
                            require(identity(os.fstat(child)) == row, "DIRECTORY_CHANGED")
                        finally:
                            os.close(child)
                    else:
                        require(
                            stat.S_ISREG(row[2]) and row[6] <= control.ROLE_ARTIFACT_LIMIT,
                            "ENTRY_TYPE_SIZE",
                        )
                        if relative in LITERAL:
                            require(
                                (row[0], row[1], row[6]) == LITERAL[relative]
                                and row[2:5] == (stat.S_IFREG | 0o600, 1010, 1010)
                                and row[5] in ({2} if view == "full" else {1, 2}),
                                "LITERAL_VAULT_LINK",
                            )
                        else:
                            require(row[5] == 1, "OTHER_FILE_LINKS")
                        leaf = os.open(
                            name,
                            os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                            dir_fd=fd,
                        )
                        try:
                            require(identity(os.fstat(leaf)) == row, "FILE_FD")
                            key = row[:2]
                            if relative in LITERAL and key not in held_groups:
                                held_groups[key] = leaf
                                fds.append(leaf)
                                leaf = -1
                        finally:
                            if leaf >= 0:
                                os.close(leaf)
                    require(
                        identity(os.stat(name, dir_fd=fd, follow_symlinks=False)) == row,
                        "ENTRY_CHANGED",
                    )
                require(sorted(os.listdir(fd)) == before_names, "NEW_ENTRY")

            walk(runtime, "")
            require(view == "remaining" or set(LITERAL) <= set(entries), "LITERAL_SET")
            groups: dict[tuple[int, int], list[str]] = {}
            for name, row in entries.items():
                if stat.S_ISREG(row[2]):
                    groups.setdefault(tuple(row[:2]), []).append(name)
            for key, names in groups.items():
                require(len(names) == entries[names[0]][5], "LINKS_NOT_ALL_INSIDE_CENSUS")
                if len(names) > 1:
                    require(
                        set(names)
                        == {name for name, wanted in LITERAL.items() if wanted[:2] == key},
                        "UNEXPECTED_LINK_GROUP",
                    )
            custody()
            return {
                "format": "p5.e996-prefix-admin-census.v1",
                "view": view,
                "run": RUN,
                "target": "test3",
                "namespace_identity": [DEV, INO],
                "prefix": PREFIX,
                "prefix_stat": list(identity(os.fstat(runtime))),
                "entries": entries,
                "inode_groups": [
                    {"identity": list(key), "paths": names} for key, names in sorted(groups.items())
                ],
                "lease_stat": list(lock_meta),
                "lease_sha256": hashlib.sha256(lock_bytes).hexdigest(),
                "boot": BOOT,
                "namespaces": NS,
                "owner": owner,
                "retirement_sha256": RETIREMENT_SHA,
                "data_stat": list(data_meta),
                "program_sha256": program_sha,
                "original_case_failed": True,
                "native_case_accepted": False,
                "phase_accepted": False,
            }

        state = capture()
        encoded = canonical(state)
        if phase == "census":
            print("E996-PREFIX-ADMIN-CENSUS " + encoded.decode("ascii"), flush=True)
        else:
            require(hashlib.sha256(encoded).hexdigest() == acked, "ACKED_CENSUS_CHANGED")
            require(canonical(capture()) == encoded, "FINAL_COMPLETE_RECHECK")
            entries = state["entries"]
            group_rows = {key: list(identity(os.fstat(fd))) for key, fd in held_groups.items()}
            group_initial_links = {key: row[5] for key, row in group_rows.items()}
            group_removed = dict.fromkeys(held_groups, 0)
            for relative in sorted(entries, key=lambda name: (-name.count("/"), name)):
                custody()
                parts = relative.split("/")
                fd = runtime
                intermediate = []
                try:
                    for part_index, part in enumerate(parts[:-1]):
                        active()
                        child = os.open(
                            part,
                            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                            dir_fd=fd,
                        )
                        intermediate.append(child)
                        ancestor = "/".join(parts[: part_index + 1])
                        require(
                            identity(os.fstat(child))[:5]
                            == tuple(entries[ancestor][:5])
                            == identity(os.stat(part, dir_fd=fd, follow_symlinks=False))[:5],
                            "ANCESTOR_CHANGED",
                        )
                        fd = child
                    expected = tuple(entries[relative])
                    current = identity(os.stat(parts[-1], dir_fd=fd, follow_symlinks=False))
                    if stat.S_ISDIR(expected[2]):
                        require(current[:5] == expected[:5], "DELETE_DIRECTORY_CHANGED")
                        os.rmdir(parts[-1], dir_fd=fd)
                        removed.append(relative)
                    else:
                        key = expected[:2]
                        wanted = tuple(group_rows[key]) if key in held_groups else expected
                        require(current == wanted, "DELETE_FILE_CHANGED")
                        leaf = os.open(
                            parts[-1],
                            os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                            dir_fd=fd,
                        )
                        try:
                            require(identity(os.fstat(leaf)) == wanted, "DELETE_FILE_FD")
                            os.unlink(parts[-1], dir_fd=fd)
                            removed.append(relative)
                            if key in held_groups:
                                group_removed[key] += 1
                                changed = identity(os.fstat(held_groups[key]))
                                previous = tuple(group_rows[key])
                                require(
                                    changed[:5] == previous[:5]
                                    and changed[5] == group_initial_links[key] - group_removed[key]
                                    and changed[6:8] == previous[6:8],
                                    "OWN_UNLINK_GROUP_CHANGE",
                                )
                                group_rows[key] = list(changed)
                        finally:
                            os.close(leaf)
                    os.fsync(fd)
                finally:
                    for child in reversed(intermediate):
                        os.close(child)
            custody()
            require(not os.listdir(runtime), "PREFIX_RESIDUE")  # noqa: PTH208 -- Held directory FD, never a path-following replacement.
            os.rmdir("trader-sbox", dir_fd=parent)
            prefix_removed = True
            os.fsync(parent)
            require(
                identity(os.fstat(lock)) == lock_meta and os.pread(lock, 4097, 0) == lock_bytes,
                "FINAL_LEASE_CHANGED",
            )
            print(
                "E996-PREFIX-ADMIN-DISPOSED "
                + canonical(
                    {
                        "run": RUN,
                        "prefix": PREFIX,
                        "identity": list(PREFIX_ID),
                        "census_sha256": acked,
                        "prefix_removed": True,
                        "original_case_failed": True,
                        "native_case_accepted": False,
                        "phase_accepted": False,
                    }
                ).decode("ascii"),
                flush=True,
            )
    except BaseException as error:
        print(
            "E996-PREFIX-ADMIN-REFUSED "
            + canonical(
                {
                    "exception_type": type(error).__name__,
                    "observed_entries": observed_entries,
                    "removed": removed,
                    "prefix_removed": prefix_removed,
                    "native_case_accepted": False,
                }
            ).decode("ascii"),
            flush=True,
        )
        raise
    finally:
        primary = sys.exception()
        if removed:
            print(
                "E996-PREFIX-ADMIN-PROGRESS "
                + canonical(
                    {
                        "removed": removed,
                        "prefix_removed": prefix_removed,
                        "native_case_accepted": False,
                    }
                ).decode("ascii"),
                flush=True,
            )
        errors = []
        for fd in reversed(fds):
            try:
                os.close(fd)
            except OSError as error:
                errors.append(error)
        if scope is not None:
            try:
                scope.close()
            except BaseException as error:  # noqa: BLE001 -- Preserve original failure while attempting all independent owned FD closes.
                errors.append(error)
        try:
            control._role_close((timer,))
        except BaseException as error:  # noqa: BLE001 -- Original failure retains custody; close debt is reported independently.
            errors.append(error)
        if errors:
            if primary is not None:
                primary.add_note(
                    "E996_ADMIN_CLOSE_FAILURE_TYPES:"
                    + ",".join(type(error).__name__ for error in errors)
                )
            else:
                raise BaseExceptionGroup("E996_ADMIN_FD_RETIREMENT_UNCONFIRMED", errors)


if __name__ == "__main__":
    run(*sys.argv[1:])
