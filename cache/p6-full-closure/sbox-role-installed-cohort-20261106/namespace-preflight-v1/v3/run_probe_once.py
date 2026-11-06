"""One fixed metadata attempt through immutable adbd RouterLink. AUTHOR STOP before release."""

import ast
import builtins
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
from types import ModuleType

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = (
    ROOT
    / ".cache/p6-full-closure/sbox-role-installed-cohort-20261106/namespace-preflight-v1"
    / "v3"
)
HEAD = "adbd532870e8fbaf88617b1a6ae45f988c8f63e9"
GATE_SHA256 = "40dcfa39c9cb892644499796711bcdc65f56dadf88cea3a8fe9203cc6370cb79"
PROBE_SHA256 = "bf9245a6b0718e11a142357cddf73ea646cb9505549796dfffdb69b6357792fd"
RUN = "P6-ROLE-INSTALLED-ADBD-ARM--role-26532eba109abae0c5ce4349aeca7a19"
EXPECTED = {
    "binding.json": (330084, "a19b4f5f7137f26b6d7b4c787318fac47bc7cb4c134dbb8e6829a99584f0ce70"),
    "payload.tar.gz": (5745173, "bac74e4ed80c5ebbedb82d6bb5f68761f8ef8af25b22ad2111596a8b9c8842b7"),
    "role-payload.json": (
        262522,
        "b859bc1298748876327c494e5a1eb26f7338c6556858439c367c57f75f77d293",
    ),
    "snapshot.tar.gz": (
        10859156,
        "c20074444a157270ba68d9bc1c19c976982333c38490f8f638286002a7833809",
    ),
    "staging.json": (137, "a4a4482f7872abac5ac8e060739a3832621e6e35205f3079c3272a938f9f72f9"),
}
STAGES = (
    "ADMISSION",
    "NATIVE_BINDING",
    "ROOT_DIRECTORY",
    "PROC_DIRECTORY",
    "SELF_PID",
    "SELF_PROC_DIRECTORY",
    "SELF_NS_DIRECTORY",
    "PROC_SYS_DIRECTORY",
    "PROC_KERNEL_DIRECTORY",
    "PROC_RANDOM_DIRECTORY",
    "BOOT_READ",
    "START_READ",
    "NAMESPACES_BEFORE",
    "OFFSETS_BEFORE",
    "CONFIG_BEFORE",
    "SCRATCH_DIRECTORY",
    "ROLE_PARENT_DIRECTORY",
    "RUN_DIRECTORY",
    "RUN_IDENTITY",
    "RUN_NAMES_BEFORE",
    "RUN_MEMBER_OPEN",
    "RUN_MEMBER_HASH",
    "RUN_NAMES_AFTER",
    "NAMESPACES_AFTER",
    "OFFSETS_AFTER",
    "CONFIG_AFTER",
    "SELF_RECHECK",
    "ANCESTRY_RECHECK",
    "MEMBERS_RECHECK",
    "ROOT_RECHECK",
    "OUTPUT_BUILD",
    "FD_RETIREMENT",
    "UNCLASSIFIED",
)


def refuse():
    raise ValueError("FIXED_METADATA_RECEIPT_REFUSED")


def strict_pairs(items):
    result = {}
    for name, value in items:
        if name in result:
            refuse()
        result[name] = value
    return result


def exact_dict(value, keys):
    if type(value) is not dict or set(value) != set(keys):
        refuse()


def digest(value):
    if type(value) is not str or re.fullmatch("[0-9a-f]{64}", value) is None:
        refuse()


def integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        refuse()


def parse_kernel_metadata(value):
    rows = value["kernel_metadata"]
    required = {"proc", "sys", "kernel", "random", "boot_id"}
    if value["config"]["availability"] == "PRESENT_OBSERVED":
        required.add("config.gz")
    exact_dict(rows, required)
    for name, row in rows.items():
        exact_dict(row, ("identity", "fstatfs_type"))
        integer(row["fstatfs_type"])
        if row["fstatfs_type"] != 40864:
            refuse()
        meta = row["identity"]
        if type(meta) is not list or len(meta) != 9:
            refuse()
        for item in meta:
            integer(item)
        _dev, ino, mode, _actual_uid, _actual_gid, _links, _size, _mtime, _ctime = meta
        if ino <= 0 or mode & 18:
            refuse()
        if name in ("proc", "sys", "kernel", "random"):
            if not stat.S_ISDIR(mode):
                refuse()
        elif not stat.S_ISREG(mode):
            refuse()


def parse_reply(raw):
    if type(raw) is not str or len(raw.encode("utf-8")) > 32768:
        refuse()
    value = json.loads(raw, object_pairs_hook=strict_pairs)
    if raw.strip() != json.dumps(value, sort_keys=True, separators=(",", ":")):
        refuse()
    exact_dict(
        value,
        (
            "format",
            "status",
            "run",
            "dev",
            "ino",
            "self",
            "namespaces",
            "timens_offsets",
            "config",
            "census",
            "time_capability_approved",
            "namespace_retirement",
            "process_retirement",
            "cleanup_authorized",
            "phase_accepted",
            "kernel_metadata",
        ),
    )
    if (
        value["format"] != "fixed-role-metadata-observation.v1"
        or value["status"] not in ("BOUNDED_METADATA_OBSERVED", "PARTIAL_TIME_AVAILABILITY_UNKNOWN")
        or value["run"] != RUN
    ):
        refuse()
    integer(value["dev"])
    integer(value["ino"], 1)
    if (value["dev"], value["ino"]) != (27, 23073093):
        refuse()
    for name in ("time_capability_approved", "cleanup_authorized", "phase_accepted"):
        if value[name] is not False:
            refuse()
    if (
        value["namespace_retirement"] != "UNCONFIRMED"
        or value["process_retirement"] != "UNCONFIRMED"
    ):
        refuse()
    owner = value["self"]
    exact_dict(owner, ("pid", "parent_pid", "pgid", "session", "start_ticks", "boot_id"))
    for key in ("pid", "pgid", "session", "start_ticks"):
        integer(owner[key], 1)
    integer(owner["parent_pid"])
    if (
        type(owner["boot_id"]) is not str
        or re.fullmatch("[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", owner["boot_id"]) is None
    ):
        refuse()
    namespaces = value["namespaces"]
    exact_dict(namespaces, ("pid", "user", "mnt", "time", "time_for_children"))
    for name, row in namespaces.items():
        if type(row) is not dict:
            refuse()
        if row.get("availability") == "PRESENT_OBSERVED":
            exact_dict(row, ("availability", "dev", "ino"))
            integer(row["dev"])
            integer(row["ino"], 1)
        else:
            exact_dict(row, ("availability",))
            if name in ("pid", "user", "mnt") or row["availability"] != "ABSENT_OBSERVED":
                refuse()
    partial = namespaces["time"]["availability"] != namespaces["time_for_children"]["availability"]
    if (value["status"] == "PARTIAL_TIME_AVAILABILITY_UNKNOWN") != partial:
        refuse()
    offsets = value["timens_offsets"]
    if type(offsets) is not dict:
        refuse()
    if offsets.get("availability") == "PRESENT_OBSERVED":
        exact_dict(offsets, ("availability", "sha256"))
        digest(offsets["sha256"])
    else:
        exact_dict(offsets, ("availability",))
        if offsets["availability"] != "ABSENT_OBSERVED":
            refuse()
    config = value["config"]
    if type(config) is not dict:
        refuse()
    if config.get("availability") == "PRESENT_OBSERVED":
        exact_dict(config, ("availability", "time_ns", "compressed_sha256", "content_sha256"))
        if config["time_ns"] not in (
            "ENABLED_CONFIG_REPORTED",
            "DISABLED_CONFIG_REPORTED",
            "UNKNOWN",
        ):
            refuse()
        digest(config["compressed_sha256"])
        digest(config["content_sha256"])
    else:
        exact_dict(config, ("availability", "time_ns"))
        if config != {"availability": "ABSENT_OBSERVED", "time_ns": "UNKNOWN"}:
            refuse()
    exact_dict(value["census"], EXPECTED)
    seen = set()
    for name, row in value["census"].items():
        exact_dict(row, ("identity", "size", "sha256"))
        size, expected_hash = EXPECTED[name]
        integer(row["size"], 1)
        digest(row["sha256"])
        if (row["size"], row["sha256"]) != (size, expected_hash):
            refuse()
        meta = row["identity"]
        if type(meta) is not list or len(meta) != 9:
            refuse()
        for item in meta:
            integer(item)
        dev, ino, mode, uid, gid, nlink, file_size, _mtime, _ctime = meta
        if (
            ino <= 0
            or not stat.S_ISREG(mode)
            or (uid, gid, nlink, file_size) != (0, 0, 1, size)
            or mode & 18
        ):
            refuse()
        if name == "staging.json" and stat.S_IMODE(mode) != 292:
            refuse()
        if (dev, ino) in seen:
            refuse()
        seen.add((dev, ino))
    parse_kernel_metadata(value)
    return value


def parse_failure(raw):
    if type(raw) is not str or len(raw.encode("utf-8")) > 32768:
        refuse()
    value = json.loads(raw, object_pairs_hook=strict_pairs)
    if raw.strip() != json.dumps(value, sort_keys=True, separators=(",", ":")):
        refuse()
    exact_dict(
        value,
        (
            "format",
            "status",
            "process_retirement",
            "namespace_retirement",
            "cleanup_authorized",
            "phase_accepted",
            "stage",
            "exception_class",
        ),
    )
    if (
        value["format"] != "fixed-role-metadata-observation.v1"
        or value["status"] != "REFUSED_OR_UNKNOWN"
    ):
        refuse()
    if (
        value["process_retirement"] != "UNCONFIRMED"
        or value["namespace_retirement"] != "UNCONFIRMED"
        or value["cleanup_authorized"] is not False
        or (value["phase_accepted"] is not False)
    ):
        refuse()
    if type(value["stage"]) is not str or value["stage"] not in STAGES:
        refuse()
    name = value["exception_class"]
    if type(name) is not str or re.fullmatch("[A-Za-z_][A-Za-z0-9_]{0,63}", name) is None:
        refuse()
    return value


def capture_local(path, expected):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        refuse()
    with path.open("rb") as source:
        first = os.fstat(source.fileno())
        data = source.read(1048577)
        after = os.fstat(source.fileno())

    def key(meta):
        return (meta.st_dev, meta.st_ino, meta.st_size, meta.st_mtime_ns)

    if (
        key(before) != key(first)
        or key(first) != key(after)
        or key(after) != key(path.lstat())
        or (hashlib.sha256(data).hexdigest() != expected)
    ):
        refuse()
    return data


def captured_gate(data):
    if hashlib.sha256(data).hexdigest() != GATE_SHA256:
        refuse()
    tree = ast.parse(data)
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = (
                [alias.name for alias in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
            )
            if isinstance(node, ast.ImportFrom) and node.level:
                refuse()
            if any((name.split(".", 1)[0] not in sys.stdlib_module_names for name in names)):
                refuse()
    original_import = builtins.__import__

    def host_import(name, globals=None, locals=None, fromlist=(), level=0):
        if level != 0 or name.split(".", 1)[0] not in sys.stdlib_module_names:
            refuse()
        return original_import(name, globals, locals, fromlist, level)

    name = "_fixed_adbd_metadata_gate"
    missing = object()
    previous = sys.modules.get(name, missing)
    module = ModuleType(name)
    module.__file__ = str(ROOT / "scripts/linux_gate.py")
    module.__builtins__ = dict(vars(builtins), __import__=host_import)
    sys.modules[name] = module
    try:
        exec(compile(data, module.__file__, "exec", dont_inherit=True), module.__dict__)
    finally:
        if previous is missing:
            del sys.modules[name]
        else:
            sys.modules[name] = previous
    return module


def main():
    if len(sys.argv) != 1 or os.name != "nt":
        refuse()
    probe = capture_local(HERE / "probe_native.py", PROBE_SHA256)
    gate_bytes = subprocess.check_output(["git", "show", HEAD + ":scripts/linux_gate.py"], cwd=ROOT)
    gate = captured_gate(gate_bytes)
    ssh = Path("C:/Windows/System32/OpenSSH/ssh.exe")
    scp = Path("C:/Windows/System32/OpenSSH/scp.exe")
    if not ssh.is_file() or not scp.is_file():
        refuse()
    link = gate.RouterLink(
        gate.RouterTarget("root@172.31.0.3", 22, ""), str(ssh), str(scp), gate._router_process
    )
    output = HERE / "attempt-0001"
    output.mkdir()
    result = {
        "format": "fixed-role-metadata-host-attempt.v1",
        "source_head": HEAD,
        "gate_sha256": GATE_SHA256,
        "probe_sha256": PROBE_SHA256,
        "qualified": False,
        "phase_accepted": False,
        "process_retirement": "UNCONFIRMED",
        "namespace_retirement": "UNCONFIRMED",
    }
    try:
        gate.check_target(link, ROOT)
        command = shlex.join(
            ("exec", gate.ROUTER_PYTHON, "-I", "-B", "-S", "-c", probe.decode("utf-8"))
        )
        code, raw = link.remote(
            command, cwd=ROOT, timeout_s=gate.QUICK_TIMEOUT_S, log=output / "native.log"
        )
        result["native_exit"] = code
        result["raw_sha256"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        if code == 1:
            result["native_failure"] = parse_failure(raw)
        if code != 0:
            refuse()
        result["observation"] = parse_reply(raw)
        gate.check_target(link, ROOT)
        capture_local(HERE / "probe_native.py", PROBE_SHA256)
        after = subprocess.check_output(["git", "show", HEAD + ":scripts/linux_gate.py"], cwd=ROOT)
        if after != gate_bytes:
            refuse()
        result["status"] = "BOUNDED_READ_ONLY_METADATA_OBSERVED_NO_RETIREMENT"
    except BaseException as error:
        result["status"] = "REFUSED_OR_UNKNOWN"
        result["error_class"] = type(error).__name__
        raise
    finally:
        (output / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
