"""One fixed public /proc metadata read using the original captured transport."""

import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys
from types import ModuleType

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = (
    ROOT
    / ".cache/p6-full-closure/sbox-role-installed-cohort-20261106/proc-directory-facts-20261107"
)
BASE = ROOT / ".cache/p6-full-closure/sbox-role-installed-cohort-20261106/namespace-preflight-v1/v2"
CALLER_SHA = "0acdff76c13fea10537fa17be50e04b0905c1a1944d95f2caa9fb58d192e3c5c"
HEAD = "adbd532870e8fbaf88617b1a6ae45f988c8f63e9"
FIELDS = [
    "st_dev",
    "st_ino",
    "st_mode",
    "st_uid",
    "st_gid",
    "st_nlink",
    "st_size",
    "st_mtime_ns",
    "st_ctime_ns",
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    assert len(sys.argv) == 1
    ready = json.loads((HERE / "SOURCE_READY.json").read_text(encoding="utf-8"))
    own = Path(__file__).read_bytes()
    native = (HERE / "observe_proc.py").read_bytes()
    assert sha(own) == ready["caller_sha256"]
    assert sha(native) == ready["native_sha256"]
    data = (BASE / "run_probe_once.py").read_bytes()
    assert sha(data) == CALLER_SHA
    helper = ModuleType("_root_public_proc_helpers")
    helper.__file__ = str(BASE / "run_probe_once.py")
    exec(compile(data, helper.__file__, "exec", dont_inherit=True), helper.__dict__)
    gate_bytes = subprocess.check_output(["git", "show", HEAD + ":scripts/linux_gate.py"], cwd=ROOT)
    gate = helper.captured_gate(gate_bytes)
    link = gate.RouterLink(
        gate.RouterTarget("root@172.31.0.3", 22, ""),
        "C:/Windows/System32/OpenSSH/ssh.exe",
        "C:/Windows/System32/OpenSSH/scp.exe",
        gate._router_process,
    )
    output = HERE / "attempt-0001"
    output.mkdir()
    result = {
        "format": "public-proc-facts-host-attempt.v1",
        "accepted": False,
        "phase_accepted": False,
    }
    try:
        gate.check_target(link, ROOT)
        command = shlex.join(
            ("exec", gate.ROUTER_PYTHON, "-I", "-B", "-S", "-c", native.decode("utf-8"))
        )
        rc, raw = link.remote(
            command, cwd=ROOT, timeout_s=gate.QUICK_TIMEOUT_S, log=output / "native.log"
        )
        result.update(native_exit=rc, raw_sha256=sha(raw.encode("utf-8")))
        assert rc == 0 and len(raw.encode("utf-8")) <= 16384
        body = json.loads(raw, object_pairs_hook=helper.strict_pairs)
        expected = {
            "format",
            "fields",
            "root",
            "proc_open",
            "proc_named_before",
            "proc_fd_after",
            "proc_named_after",
            "fstatfs_return",
            "fstatfs_errno",
            "fstatfs_type",
            "open_named_equal",
            "open_after_equal",
            "proc_is_dir",
            "proc_root_owned",
            "proc_group_world_nonwritable",
            "is_procfs",
            "uids",
            "gids",
            "accepted",
            "phase_accepted",
        }
        assert type(body) is dict and set(body) == expected
        assert body["format"] == "public-proc-directory-facts.v1" and body["fields"] == FIELDS
        for key in ("root", "proc_open", "proc_named_before", "proc_fd_after", "proc_named_after"):
            assert type(body[key]) is list and len(body[key]) == 9
            assert all(type(v) is int for v in body[key])
        for key in ("open_named_equal", "open_after_equal"):
            assert (
                type(body[key]) is list
                and len(body[key]) == 9
                and all(type(v) is bool for v in body[key])
            )
        for key in ("proc_is_dir", "proc_root_owned", "proc_group_world_nonwritable", "is_procfs"):
            assert type(body[key]) is bool
        assert type(body["fstatfs_return"]) is int and type(body["fstatfs_errno"]) is int
        assert body["fstatfs_type"] is None or type(body["fstatfs_type"]) is int
        for key in ("uids", "gids"):
            assert type(body[key]) is list and len(body[key]) == 3
            assert all(type(v) is int and v == 0 for v in body[key])
        assert body["accepted"] is False and body["phase_accepted"] is False
        gate.check_target(link, ROOT)
        assert (HERE / "observe_proc.py").read_bytes() == native
        assert Path(__file__).read_bytes() == own
        assert (BASE / "run_probe_once.py").read_bytes() == data
        assert (
            subprocess.check_output(["git", "show", HEAD + ":scripts/linux_gate.py"], cwd=ROOT)
            == gate_bytes
        )
        result.update(status="PUBLIC_NATIVE_DIRECTORY_FACTS_ONLY", observation=body)
        print(json.dumps(body, indent=2))
    finally:
        (output / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
