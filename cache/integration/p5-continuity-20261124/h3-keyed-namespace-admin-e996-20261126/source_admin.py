"""CACHE proposal: dispose only the failed E996 source namespace, never grant a pass.

Root alone may run a reviewed census and acknowledge its exact digest before
remaining-delete. No marker is cleared independently, no success census is made,
and the original native case and original success-CLEAN remain unchanged.
"""

# ruff: noqa: INP001 -- Standalone closed administrative workflow in its owned cache.

import argparse
import ast
import base64
import hashlib
import importlib.util
import json
import shlex
import stat
import sys
import textwrap
import zlib
from pathlib import Path
from types import ModuleType
from typing import Any

SHA_HEX_SIZE = 64
EXTRACT_ARGUMENTS = 5
OUT = Path(__file__).resolve().parent
FROZEN = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/frozen/DIAG-P5-H3-KEYED-E99601-NATIVE")
RUN = "DIAG-P5-H3-KEYED-E99601-NATIVE--role-39bad6e1fc1e28d9959fb2e39eddbcd3"
EVIDENCE = OUT / "source-census-r1"

NATIVE = r"""
import fcntl, hashlib, importlib.util, json, os, select, stat, sys, time, re
from typing import Any, Self, cast
from pathlib import Path

RUN = "DIAG-P5-H3-KEYED-E99601-NATIVE--role-39bad6e1fc1e28d9959fb2e39eddbcd3"
BASE = Path("/scratch/linux-gate-installed-role") / RUN
DEV, INO, PID, BIRTH = 21, 27792857, 19408, 42383809
BOOT = "bf5edb1e-b251-441e-b85f-64aefc464634"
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
PINS = {
    "binding.json": "c7126ef3d5d40962def56ecfcf305e58198ec70aac475458c335d8e16bd970e0",
    "role-payload.json": "dea21d7f7a6f7738b1a999a3c90dbeb08ab799005d780251795560817c1bf265",
}
PACK = "fca3465e7e5316b2ae2f23fbedcb7e859487d87c3218e8980c776636f066a3bb"
PAYLOAD = "e8c64acf51e9cf91e0d76cad11a117da348503d90adb10b98e3f1255ced8efa4"
EXTRACT_MODES = __EXTRACT_MODES__
__ORIGINAL_HELPERS__
phase, acked, program, view = sys.argv[1:]


def require(value, word="ORIGINAL_NATIVE_READ_REFUSED"):
    if not value:
        raise RuntimeError("E996_SOURCE_ONLY_REFUSED:" + word)


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def pairs(rows):
    out = {}
    for key, value in rows:
        require(key not in out, "DUPLICATE")
        out[key] = value
    return out


def decode(raw):
    value = json.loads(raw, object_pairs_hook=pairs)
    require(type(value) is dict and canonical(value) == raw, "CANONICAL_RECORD")
    return value


require(phase in {"census", "remaining-delete"} and (phase == "census") == (acked == "-"), "PHASE")
require(
    os.getresuid() == os.getresgid() == (0, 0, 0)
    and os.uname().nodename == "trader-test3"
    and os.uname().machine == "aarch64"
    and sys.version_info[:3] == (3, 14, 8),
    "TARGET",
)


owned = []
scope = None
timer = -1
removed = []
marker_removed = False
namespace_removed = False


def active():
    _role_active(timer)


def close(fd):
    owned.remove(fd)
    os.close(fd)


def read(name, limit=4 * 1024 * 1024):
    active()
    return _role_file_bytes(scope.directory, name, limit)


def group_preabsence():
    # Same fixed-owner proc group/session rejection as original administrative retirement.
    for path in Path("/proc").iterdir():
        active()
        if not path.name.isdecimal():
            continue
        try:
            raw = (path / "stat").read_bytes()
        except (FileNotFoundError, ProcessLookupError):
            continue
        require(len(raw) <= 4096, "PROC_STAT_SIZE")
        fields = raw.rpartition(b") ")[2].split()
        require(len(fields) >= 4 and fields[2].isdigit() and fields[3].isdigit(), "PROC_GROUP_DATA")
        require(PID not in (int(fields[2]), int(fields[3])), "OWNER_GROUP_LIVE")


def owner_dead():
    require(
        _root_role_boot_id(Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii"))
        == BOOT,
        "BOOT",
    )
    require(canonical(_native_namespace_view()) == canonical(NS), "NAMESPACE")
    try:
        fd = os.pidfd_open(PID)
    except ProcessLookupError:
        pass
    else:
        try:
            require(bool(select.select([fd], [], [], 0)[0]), "OWNER_LIVE_OR_REUSED")
        finally:
            os.close(fd)
    group_preabsence()
    _role_uid_preabsence(frozenset({1000, 1001, 1010, 1012}))


def lock_custody():
    require(
        identity(os.fstat(data))
        == identity(data_meta)
        == identity(os.stat("data", dir_fd=root, follow_symlinks=False)),
        "DATA_PARENT_CHANGED",
    )
    require(
        identity(os.fstat(runs))
        == identity(runs_meta)
        == identity(os.stat("test-runs", dir_fd=data, follow_symlinks=False)),
        "LEASE_PARENT_CHANGED",
    )
    require(identity(os.fstat(lock)) == lock_identity, "LEASE_CHANGED")
    require(
        identity(os.stat(".runner.lock", dir_fd=runs, follow_symlinks=False)) == lock_identity,
        "LEASE_REPLACED",
    )
    require(hashlib.sha256(os.pread(lock, 4097, 0)).hexdigest() == lock_hash, "LEASE_DATA_CHANGED")


def source_only_preconditions():
    # Fresh canonical parents and all EIGHT global Role prefixes must be absent.
    for name in (
        "/usr/local/lib/trader-vps", "/opt/wheels", "/opt/bootstrap", "/opt/sbox-bootstrap",
        "/run/sbox-local", "/run/trader-image-control", "/run/trader-sbox-channel",
        "/run/trader-sbox",
    ):
        active()
        fd = _role_parent(Path(name).parent)
        try:
            try:
                os.stat(Path(name).name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                require(False, "ROLE_PREFIX_STILL_PRESENT")
        finally:
            os.close(fd)
    # Original DATA reader is embedded, so Source deletion cannot delete its code.
    names = set(os.listdir(scope.directory))
    if "trade-portal-data-before.json" in names:
        original_data.prove_restored(scope.directory)
    else:
        require(view == "remaining", "ORIGINAL_DATA_RECORD_REQUIRED")
    info = os.fstat(data)
    require(
        (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid)
        == (66304, 27661461, stat.S_IFDIR | 0o750, 1000, 1000),
        "DATA_RESTORED_IDENTITY",
    )
    require(not os.listxattr(data), "DATA_XATTR_CHANGED")


def capture():
    active()
    scope.verify()
    lock_custody()
    owner_dead()
    source_only_preconditions()
    require(
        (os.fstat(scope.directory).st_dev, os.fstat(scope.directory).st_ino) == (DEV, INO),
        "CREATION",
    )
    names = set(os.listdir(scope.directory))
    top = {
        "binding.json",
        "bootstrap-owner.json",
        "owner.json",
        "payload",
        "payload.tar.gz",
        "role-payload.json",
        "snapshot.tar.gz",
        "source",
        "staging.json",
        "uncertainty.json",
        "tmp",
        "prefixes.json",
        "retirement.json",
        "trade-portal-data-before.json",
        *("prefix-" + str(index) + ".json" for index in range(8)),
    }
    require(names == top if view == "full" else names <= top, "SOURCE_ONLY_TOPLEVEL")
    anchors = {
        "staging.json": {
            "format": "linux-gate.role-staging.v1",
            "run": RUN,
            "dev": DEV,
            "ino": INO,
        },
        "bootstrap-owner.json": {
            "format": "linux-gate.role-bootstrap-owner.v1",
            "run": RUN,
            "dev": DEV,
            "ino": INO,
            "pid": PID,
            "pgid": PID,
            "session": PID,
            "start_ticks": BIRTH,
            "boot_id": BOOT,
            "namespaces": NS,
        },
        "owner.json": {"run": RUN, "pid": PID, "pgid": PID, "leader_start": BIRTH},
        "uncertainty.json": {"format": "linux-gate.role-uncertainty.v1", "run": RUN},
    }
    for name, expected in anchors.items():
        if name in names:
            require(decode(read(name, 4096)) == expected, "PRESENT_ORIGINAL_ANCHOR")
    documents = {
        name: host_artifact(BASE / name, 4 * 1024 * 1024) for name in PINS if name in names
    }
    require(
        all(hashlib.sha256(raw).hexdigest() == PINS[name] for name, raw in documents.items()),
        "PRESENT_BINDING_MANIFEST_BYTES",
    )
    binding = decode(documents["binding.json"]) if "binding.json" in documents else None
    expected_files = top - {"source", "payload", "tmp"}
    expected_directories = {"source", "payload", "tmp"}
    sizes = {}
    expected_modes = {}
    if binding is not None:
        require(
            binding["pack_sha256"] == PACK
            and binding["payload_sha256"] == PAYLOAD
            and binding["role_manifest_sha256"] == PINS["role-payload.json"],
            "BINDING",
        )
        for prefix, table in (("source", binding["source"]), ("payload", binding["payload"])):
            for name, row in table.items():
                require(
                    type(name) is str
                    and not name.startswith("/")
                    and "\\" not in name
                    and all(part not in {"", ".", ".."} for part in name.split("/")),
                    "BOUND_PATH",
                )
                relative = prefix + "/" + name
                expected_files.add(relative)
                sizes[relative] = row["size"]
                expected_modes[relative] = EXTRACT_MODES[prefix]
                above = relative.rpartition("/")[0]
                while above:
                    expected_directories.add(above)
                    above = above.rpartition("/")[0]
    entries = capture_namespace(scope.directory)
    require(len(entries) <= 20000, "ENTRY_BOUND")
    if view == "full":
        # Only this failed run's actual Root-owned tmp tree is outside courier hashes.
        for name, row in entries.items():
            if name.startswith("tmp/"):
                (expected_directories if stat.S_ISDIR(row["stat"][2]) else expected_files).add(name)
        require(set(entries) == expected_files | expected_directories, "FULL_BOUND_TREE")
    else:
        require(
            all(
                name in top or name.startswith(("source/", "payload/", "tmp/"))
                for name in entries
            ),
            "REMAINING_LEXICAL_SCOPE",
        )
        # Missing anchors are allowed only in this explicit remaining view. Host
        # must check every row against the immutable real initial census BEFORE
        # Root can ACK this exact new list; the native delete rechecks that digest.
    for name, row in entries.items():
        values = row["stat"]
        require(row["link"] is None and tuple(values[3:5]) == (0, 0), "FOREIGN_SOURCE_ENTRY")
        if stat.S_ISDIR(values[2]):
            require(not values[2] & 0o022, "SOURCE_DIRECTORY")
        else:
            require(stat.S_ISREG(values[2]) and values[5] == 1, "SOURCE_FILE")
            if name in sizes:
                matches = (
                    values[6] == sizes[name] and stat.S_IMODE(values[2]) == expected_modes[name]
                )
                if not matches:
                    # One existing-row metadata observation, then original refusal.
                    # No extra read, contents, clock, source/path value or retry.
                    print(
                        "E996-ADMIN-BOUND-ROW-REFUSAL "
                        + canonical(
                            {
                                "relative_path": name,
                                "actual_mode": oct(stat.S_IMODE(values[2])),
                                "actual_size": values[6],
                                "expected_mode": oct(expected_modes[name]),
                                "expected_size": sizes[name],
                            }
                        ).decode("ascii"),
                        flush=True,
                    )
                require(matches, "BOUND_SOURCE_SIZE_MODE")
    if "uncertainty.json" not in names:
        require(view == "remaining" and not entries, "MARKER_LAST_RESIDUE")
    active()
    scope.verify()
    lock_custody()
    return {
        "format": "p5.e996-source-only-admin-census.v1",
        "view": view,
        "run": RUN,
        "target": "test3",
        "dev": DEV,
        "ino": INO,
        "boot": BOOT,
        "namespaces": NS,
        "pid": PID,
        "birth": BIRTH,
        "root_groups": sorted(set(os.getgroups())),
        "binding_sha256": PINS["binding.json"],
        "pack_sha256": PACK,
        "data_identity": [66304, 27661461, stat.S_IFDIR | 0o750, 1000, 1000],
        "all_role_prefixes_absent": True,
        "kernel_flock": "EXCLUSIVE_ACTUALLY_ACQUIRED",
        "lease_stat": list(lock_identity),
        "lease_sha256": lock_hash,
        "program_sha256": program,
        "entries": entries,
        "original_case_failed": True,
        "native_case_accepted": False,
        "phase_accepted": False,
    }


try:
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    os.timerfd_settime_ns(timer, initial=2000000000, interval=0)
    active()
    scope = _RootRoleScope(RUN)
    require(scope.directory is not None, "OWNED_NAMESPACE_ABSENT")
    # Same public administrative flock pattern as existing P7 disposition: never
    # truncate/rewrite a stale record, break a lock, signal an owner or borrow a PID.
    root = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    owned.append(root)
    data = os.open("data", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=root)
    owned.append(data)
    data_meta = os.fstat(data)
    require(
        stat.S_ISDIR(data_meta.st_mode)
        and (data_meta.st_uid, data_meta.st_gid) == (1000, 1000)
        and not data_meta.st_mode & 0o022,
        "DATA_PARENT",
    )
    runs = os.open(
        "test-runs", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=data
    )
    owned.append(runs)
    runs_meta = os.fstat(runs)
    require(
        stat.S_ISDIR(runs_meta.st_mode)
        and (runs_meta.st_uid, runs_meta.st_gid) in {(0, 0), (1000, 1000)}
        and not runs_meta.st_mode & 0o022,
        "LEASE_PARENT",
    )
    lock = os.open(".runner.lock", os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=runs)
    owned.append(lock)
    lock_meta = os.fstat(lock)
    require(
        stat.S_ISREG(lock_meta.st_mode)
        and lock_meta.st_nlink == 1
        and (lock_meta.st_uid, lock_meta.st_gid) in {(0, 0), (1000, 1000)}
        and not lock_meta.st_mode & 0o022,
        "LEASE",
    )
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    lock_identity = identity(lock_meta)
    lock_hash = hashlib.sha256(os.pread(lock, 4097, 0)).hexdigest()
    state = capture()
    encoded = canonical(state)
    require(len(encoded) <= 16 * 1024 * 1024, "CENSUS_SIZE")
    if phase == "census":
        print("E996-ADMIN-CENSUS " + encoded.decode("ascii"), flush=True)
    else:
        require(hashlib.sha256(encoded).hexdigest() == acked, "ACKED_LIST_CHANGED")
        require(canonical(capture()) == encoded, "FINAL_FULL_RECHECK")
        entries = state["entries"]
        sequence = sorted(
            (name for name in entries if name != "uncertainty.json"),
            key=lambda name: (
                name
                in {
                    "binding.json",
                    "bootstrap-owner.json",
                    "owner.json",
                    "staging.json",
                    "role-payload.json",
                    "trade-portal-data-before.json",
                },
                -name.count("/"),
                name,
            ),
        )
        if "uncertainty.json" in entries:
            sequence.append("uncertainty.json")
        for relative in sequence:
            active()
            scope.verify()
            lock_custody()
            parts = relative.split("/")
            fd = scope.directory
            intermediate = []
            try:
                for part in parts[:-1]:
                    fd = os.open(
                        part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd
                    )
                    owned.append(fd)
                    intermediate.append(fd)
                expected = entries[relative]["stat"]
                current = identity(os.stat(parts[-1], dir_fd=fd, follow_symlinks=False))
                if stat.S_ISDIR(expected[2]):
                    require(tuple(expected[:5]) == current[:5], "DIRECTORY_CHANGED")
                    os.rmdir(parts[-1], dir_fd=fd)
                else:
                    require(tuple(expected) == current, "FILE_CHANGED")
                    os.unlink(parts[-1], dir_fd=fd)
                removed.append(relative)
                if relative == "uncertainty.json":
                    marker_removed = True
                os.fsync(fd)
            finally:
                for child in reversed(intermediate):
                    close(child)
        active()
        scope.verify()
        lock_custody()
        parent, name, _held = scope.edges[-1]
        meta = os.stat(name, dir_fd=parent, follow_symlinks=False)
        require((meta.st_dev, meta.st_ino) == (DEV, INO), "FINAL_CREATION")
        os.rmdir(name, dir_fd=parent)
        namespace_removed = True
        os.fsync(parent)
        lock_custody()
        print(
            "E996-ADMIN-DISPOSED "
            + canonical(
                {
                    "run": RUN,
                    "dev": DEV,
                    "ino": INO,
                    "namespace_removed": True,
                    "census_sha256": acked,
                    "original_case_failed": True,
                    "native_case_accepted": False,
                    "phase_accepted": False,
                }
            ).decode("ascii"),
            flush=True,
        )
finally:
    primary = sys.exception()
    if removed:
        print(
            "E996-ADMIN-PROGRESS "
            + canonical(
                {
                    "removed": removed,
                    "marker_removed": marker_removed,
                    "namespace_removed": namespace_removed,
                    "native_case_accepted": False,
                }
            ).decode("ascii"),
            flush=True,
        )
    errors = []
    if scope is not None:
        try:
            scope.close()
        except BaseException as error:
            errors.append(error)
    for fd in reversed(owned):
        try:
            os.close(fd)
        except OSError as error:
            errors.append(error)
    if timer >= 0:
        try:
            os.close(timer)
        except BaseException as error:
            errors.append(error)
    if errors:
        raise BaseExceptionGroup(
            "E996_ADMIN_FD_RETIREMENT_UNCONFIRMED", ([] if primary is None else [primary]) + errors
        )
"""


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def program() -> str:
    """Embed the original read/custody primitives; no deleted-file dependency."""
    gate = load_gate()
    root_raw = (FROZEN / "scripts/linux_gate.py").read_text(encoding="utf-8")
    ctl_raw = (FROZEN / "scripts/linux_si9_root_control.py").read_text(encoding="utf-8")

    def segment(raw: str, name: str, parent: str | None = None) -> str:
        tree = ast.parse(raw)
        body = (
            tree.body
            if parent is None
            else next(n.body for n in tree.body if isinstance(n, ast.ClassDef) and n.name == parent)
        )
        node = next(
            n for n in body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name
        )
        lines = raw.splitlines(keepends=True)
        text = "".join(lines[node.lineno - 1 : node.end_lineno])
        return textwrap.dedent(text)

    helpers = [
        gate._ROOT_NATIVE_NAMESPACE_SOURCE,  # noqa: SLF001 -- Original frozen native namespace reader.
        "class InfraError(Exception): pass",
        "class UsageError(Exception): pass",
        "class ControlError(Exception): pass",
        f"ROOT_ROLE_RUNS={gate.ROOT_ROLE_RUNS!r}\nROOT_ROLE_MODE={gate.ROOT_ROLE_MODE!r}\nROLE_UID=1010\nPROC_UID_FIELDS=4\nROLE_FILE_MODE=0o444\n_ROOT_ROLE_RUN_RE=re.compile({gate._ROOT_ROLE_RUN_RE.pattern!r})",  # noqa: SLF001 -- Original fixed protected nonce grammar.
    ]
    helpers += [
        segment(root_raw, "validate_root_role_run"),
        segment(root_raw, "_RootRoleScope"),
        segment(root_raw, "_root_role_boot_id"),
    ]
    helpers.append(
        segment(root_raw, "stat_identity", "_RootRoleFence").replace(
            "def stat_identity(", "def identity(", 1
        )
    )
    helpers.append(
        segment(root_raw, "_root_role_capture_namespace")
        .replace("_root_role_capture_namespace", "capture_namespace")
        .replace("_RootRoleFence.stat_identity", "identity")
    )
    native_reader = ast.parse(segment(root_raw, "_role_host_artifact")).body[0]
    if not isinstance(native_reader, ast.FunctionDef):
        raise TypeError("ORIGINAL_LINUX_READER")
    # The native proposal requires Linux explicitly; only the original Linux
    # reader branch is embedded, with every held-FD/name/digest guard unchanged.
    native_reader.body = [
        node
        for node in native_reader.body
        if not isinstance(node, ast.If) or ast.unparse(node.test) != "sys.platform == 'win32'"
    ]
    native_reader.name = "host_artifact"
    helpers.append(ast.unparse(native_reader))
    for name in [
        "_role_file_bytes",
        "_role_close",
        "_role_active",
        "_role_uid_preabsence",
        "_role_parent",
    ]:
        helpers.append(segment(ctl_raw, name).replace("_OwnedPrefix.identity_of", "identity"))
    data_path = FROZEN / "scripts/linux_trade_portal_data.py"
    data_raw = data_path.read_text(encoding="utf-8")
    if (
        hashlib.sha256(data_raw.encode()).hexdigest()
        != "bff2f9abf117887947d2156df6bf65debf0f7faa836a04b05de3623b407cf548"
    ):
        raise ValueError("ORIGINAL_DATA_READER_CHANGED")
    selected = [
        segment(data_raw, name)
        for name in ("require", "canonical", "_pairs", "_constant", "_record", "prove_restored")
    ]
    data_source = (
        "import os,stat,json\nfrom pathlib import Path\n"
        "BEFORE_NAME='trade-portal-data-before.json'\nBEFORE_MODE=0o444\nMAX_METADATA=128*1024\n"
        + "\n\n".join(selected)
    )
    helpers.append(
        "import types\noriginal_data=types.ModuleType('_e996_original_data_read')\nexec(compile("
        + repr(data_source)
        + ",'<original-data-read>','exec'),original_data.__dict__)"
    )
    modes = {}
    for node in ast.walk(ast.parse(gate._ROOT_ROLE_START)):  # noqa: SLF001 -- The original admitted extractor's two actual mode arguments.
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "unpack"
            and len(node.args) == EXTRACT_ARGUMENTS
        ):
            target = ast.literal_eval(node.args[1])
            if target in {"source", "payload"}:
                modes[target] = ast.literal_eval(node.args[4])
    if set(modes) != {"source", "payload"}:
        raise ValueError("ORIGINAL_EXTRACT_MODE_CONTRACT_REQUIRED")
    return NATIVE.replace("__EXTRACT_MODES__", repr(modes)).replace(
        "__ORIGINAL_HELPERS__", "\n\n".join(helpers)
    )


def load_gate() -> ModuleType:
    if (
        hashlib.sha256((FROZEN / "scripts/linux_gate.py").read_bytes()).hexdigest()
        != "6053afd571cf79b1fd403e9b0a8913fd2f04955f1eed8f1bd648486efc344916"
    ):
        raise RuntimeError("ORIGINAL_E996_HOST_GATE_CHANGED")
    spec = importlib.util.spec_from_file_location(
        "_e996_original_admin_host", FROZEN / "scripts/linux_gate.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("ORIGINAL_HOST_GATE_UNAVAILABLE")
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    return gate


def command(phase: str, census_sha256: str | None = None, *, remaining: bool = False) -> str:
    """Concrete callable proposal. Produces a command; never executes it."""
    if phase not in {"census", "remaining-delete"} or (phase == "census") != (
        census_sha256 is None
    ):
        raise ValueError("CLOSED_PHASE")
    if census_sha256 is not None and (
        len(census_sha256) != SHA_HEX_SIZE
        or any(ch not in "0123456789abcdef" for ch in census_sha256)
    ):
        raise ValueError("CENSUS_SHA")
    text = program()
    encoded = base64.b64encode(zlib.compress(text.encode(), 9)).decode("ascii")
    bootstrap = (
        "import base64,zlib;exec(compile(zlib.decompress(base64.b64decode("
        + repr(encoded)
        + ")), '<e996-admin>', 'exec'))"
    )
    return shlex.join(
        (
            "exec",
            "/usr/local/bin/python3.14",
            "-I",
            "-S",
            "-B",
            "-c",
            bootstrap,
            phase,
            census_sha256 or "-",
            hashlib.sha256(text.encode()).hexdigest(),
            "remaining" if remaining else "full",
        )
    )


def validate_remaining(state: dict[str, Any], baseline: dict[str, Any]) -> None:
    """Only a real surviving subset of the original acknowledged full census."""
    stable = (
        "format",
        "run",
        "target",
        "dev",
        "ino",
        "boot",
        "namespaces",
        "pid",
        "birth",
        "binding_sha256",
        "pack_sha256",
        "data_identity",
        "all_role_prefixes_absent",
        "program_sha256",
        "original_case_failed",
        "native_case_accepted",
        "phase_accepted",
    )
    if any(state.get(key) != baseline.get(key) for key in stable):
        raise ValueError("ORIGINAL_INCIDENT_CHANGED")
    original = baseline["entries"]
    current = state["entries"]
    if type(current) is not dict or not set(current) <= set(original):
        raise ValueError("NEW_OR_FOREIGN_REMAINING_ENTRY")
    for name, row in current.items():
        old = original[name]
        if row.get("link") != old.get("link"):
            raise ValueError("REMAINING_LINK_CHANGED")
        values, before = row["stat"], old["stat"]
        if stat.S_ISDIR(before[2]):
            if values[:5] != before[:5]:
                raise ValueError("REMAINING_DIRECTORY_REPLACED")
        elif values != before:
            raise ValueError("REMAINING_FILE_REPLACED")


def main() -> None:  # noqa: C901, PLR0912, PLR0915 -- One fixed incident census/ACK/remaining-only lifecycle.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("census", "remaining-delete"))
    parser.add_argument("--ack", type=Path)
    parser.add_argument("--evidence", type=Path, default=EVIDENCE)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    if (args.phase == "census") != (args.ack is None):
        raise ValueError("ROOT_ACK_REQUIRED")
    evidence = args.evidence
    if (
        evidence.is_symlink()
        or evidence.is_junction()
        or not evidence.resolve().is_relative_to(OUT.resolve())
    ):
        raise ValueError("OWN_LOCAL_EVIDENCE_ONLY")
    text = program()
    program_sha = hashlib.sha256(text.encode()).hexdigest()
    source_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    baseline = None
    baseline_sha = None
    if args.baseline is not None:
        raw = args.baseline.read_bytes()
        baseline_sha = hashlib.sha256(raw).hexdigest()
        baseline = json.loads(raw)
        if (
            canonical(baseline) != raw
            or baseline.get("run") != RUN
            or baseline.get("view") != "full"
            or baseline.get("program_sha256") != program_sha
        ):
            raise ValueError("ORIGINAL_REAL_FULL_BASELINE_REQUIRED")
    digest = None
    remaining = baseline is not None
    if args.phase == "census":
        evidence.mkdir(exist_ok=False)
    else:
        raw = (evidence / "administrative-census.json").read_bytes()
        state = json.loads(raw)
        if (
            canonical(state) != raw
            or state.get("program_sha256") != program_sha
            or state.get("run") != RUN
        ):
            raise ValueError("ACTUAL_ADMIN_CENSUS_REQUIRED")
        remaining = state.get("view") == "remaining"
        if remaining != (baseline is not None):
            raise ValueError("REMAINING_REQUIRES_ORIGINAL_BASELINE")
        if baseline is not None:
            validate_remaining(state, baseline)
        digest = hashlib.sha256(raw).hexdigest()
        expected = {
            "format": "p5.e996-source-only-admin-ack.v1",
            "run": RUN,
            "census_sha256": digest,
            "program_sha256": program_sha,
            "source_sha256": source_sha,
            "baseline_sha256": baseline_sha,
            "action": "remaining-owned-namespace-only",
            "native_case_accepted": False,
            "phase_accepted": False,
        }
        if (
            args.ack.is_symlink()
            or args.ack.is_junction()
            or args.ack.read_bytes() != canonical(expected)
        ):
            raise ValueError("EXACT_ROOT_ADMIN_ACK_REFUSED")
    gate = load_gate()
    link = gate.RouterLink.default("test3")
    gate.check_target(link, evidence)
    code, output = link.remote(
        command(args.phase, digest, remaining=remaining),
        cwd=evidence,
        log=evidence / (args.phase + ".log"),
    )
    if code != 0:
        raise RuntimeError("ADMIN_REFUSED_OR_PARTIAL_RETAIN_ACTUAL_PROGRESS")
    if args.phase == "census":
        lines = [
            line.removeprefix("E996-ADMIN-CENSUS ")
            for line in output.splitlines()
            if line.startswith("E996-ADMIN-CENSUS ")
        ]
        if len(lines) != 1:
            raise RuntimeError("ONE_ACTUAL_ADMIN_CENSUS_REQUIRED")
        raw = lines[0].encode("ascii")
        body = json.loads(raw)
        if (
            canonical(body) != raw
            or body.get("run") != RUN
            or body.get("program_sha256") != program_sha
            or body.get("native_case_accepted") is not False
            or body.get("view") != ("remaining" if remaining else "full")
        ):
            raise RuntimeError("ADMIN_CENSUS_GRAMMAR")
        if baseline is not None:
            validate_remaining(body, baseline)
        with (evidence / "administrative-census.json").open("xb") as file:
            file.write(raw)
    else:
        lines = [
            line.removeprefix("E996-ADMIN-DISPOSED ")
            for line in output.splitlines()
            if line.startswith("E996-ADMIN-DISPOSED ")
        ]
        expected = {
            "run": RUN,
            "dev": 21,
            "ino": 27792857,
            "namespace_removed": True,
            "census_sha256": digest,
            "original_case_failed": True,
            "native_case_accepted": False,
            "phase_accepted": False,
        }
        if len(lines) != 1 or lines[0].encode("ascii") != canonical(expected):
            raise RuntimeError("ACTUAL_DISPOSITION_REPORT_REQUIRED")
    record = {
        "phase": args.phase,
        "exit": code,
        "program_sha256": program_sha,
        "source_sha256": source_sha,
        "baseline_sha256": baseline_sha,
        "original_case_failed": True,
        "native_case_accepted": False,
        "phase_accepted": False,
    }
    with (evidence / (args.phase + "-report.json")).open("x", encoding="utf-8") as file:
        json.dump(record, file, indent=2)
    print(json.dumps(record, indent=2))  # noqa: T201 -- Fixed administrative receipt only.


if __name__ == "__main__":
    main()
