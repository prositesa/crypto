"""Pure synthetic DATA only: does not execute native controls, Gate or Docker."""

import ast
import copy
import importlib.util
import json
import stat
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("pure_clock_receipt_judges", HERE / "judges.py")
assert spec and spec.loader
judge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(judge)
req = json.loads((HERE / "requirements-unbound.json").read_text(encoding="utf-8"))
expected = req["stage_hashes"]
files = []
for index, (path, pin) in enumerate(expected.items()):
    mode = (
        0o444 if path.endswith(".json") else (0o644 if path.endswith("coordinator.py") else 0o555)
    )
    before = [9, 100 + index, stat.S_IFREG | mode, 0, 0, 1, 20, 1000, 1100]
    after = [*before]
    after[5] = 0
    after[8] = 1200
    files.append(
        {
            "path": path,
            "sha256": pin,
            "mode": mode,
            "uid": 0,
            "gid": 0,
            "nlink": 1,
            "before_full_stamp": before,
            "path_before_unlink_full_stamp": before.copy(),
            "fd_after_unlink_full_stamp": after,
            "post_unlink_sha256": pin,
            "removed": True,
            "fd_closed": True,
        }
    )
root = "/run/p6-clock-relay-" + "0" * 24
directories = []
for index, path in enumerate(
    [
        "/usr/local/lib/trader-vps",
        "/run/brain",
        "/run/brain/calls",
        root,
        root + "/run",
        root + "/logs",
        root + "/state",
    ]
):
    mode = 0o755 if index == 0 else (0o711 if index < 3 else 0o700)
    before = [9, 200 + index, stat.S_IFDIR | mode, 0, 0, 2, 4096, 1000, 1100]
    after = before.copy()
    after[5] = 0
    after[8] = 1200
    directories.append(
        {
            "path": path,
            "before_full_stamp": before,
            "fd_after_rmdir_full_stamp": after,
            "removed": True,
            "fd_closed": True,
        }
    )
stage = {
    "event": "OWNED_FIXTURE_STAGE_AUDIT",
    "files": files,
    "directories": directories,
    "fixed_paths_absent": {"/usr/local/lib/trader-vps": True, "/run/brain": True},
    "complete": True,
    "fixture_evidence_only": True,
}
peer = {
    "pid": 31,
    "uids": [1120] * 4,
    "gids": [1120] * 4,
    "start_ticks": 11,
    "caps": dict.fromkeys(["CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"], 0),
    "groups": [1110],
    "nnp": 1,
}
public = {
    "helper_reply": "CLOCK",
    "helper_version": 2,
    "nonce": "a" * 64,
    "peer_pid": 31,
    "peer_uid": 1120,
    "peer_start_ticks": 11,
    "boot_id": "11111111-1111-1111-1111-111111111111",
    "time_namespace": "time:[123]",
    "measured_mono_ns": 1000,
    "peer_proc_dev": 9,
    "peer_proc_ino": 300,
    "peer_ns_dev": 9,
    "peer_ns_ino": 301,
}
audit = {
    "event": "DATA_OBSERVER_TERMINAL",
    "observer": 41,
    "daemon": 42,
    "raw_wait_status": 0,
    "actual_EOF": True,
    "native_ECHILD": True,
    "product_closed": True,
    "duplicate_only_audit": True,
}
positive = {
    "event": "NATIVE_CLOCK_DAEMON_RELAY_RESULT",
    "actual_peer": peer,
    "actual_public_reply": public,
    "observer_audit": audit,
    "original_peer_alive": True,
    "engine_factory_DATA": True,
    "production_from_paths_qualified": False,
    "P0_or_phase_acceptance": False,
}
cleanup = {
    "event": "OWNED_OUTER_FIXTURE_CLEANUP",
    "complete": True,
    "product_cleanup_authority": False,
}
negative = {
    "event": "NATIVE_CLOCK_WORKER_BIRTH_RESULT",
    "actual_worker": {
        "pid": 51,
        "uids": [0] * 4,
        "gids": [0] * 4,
        "start_ticks": 12,
        "caps": {
            "CapInh": 0,
            "CapPrm": int("a80425fb", 16),
            "CapEff": int("a80425fb", 16),
            "CapBnd": int("a80425fb", 16),
            "CapAmb": 0,
        },
        "groups": [0],
        "nnp": 0,
    },
    "actual_peer": peer,
    "traced_after_real_setpgid_before_prctl": True,
    "worker_alive": True,
    "actual_adoption": True,
    "helper_group_released": True,
    "new_helper_admission": True,
    "original_peer_alive": True,
    "violation": True,
    "observed_before_outer_cleanup": True,
    "P0_or_phase_acceptance": False,
}
baseline = {"positive": [positive, stage, cleanup], "negative": [negative, stage, cleanup]}
pre = {
    "status": "CLOCK_DRIVER_PRECONDITIONS",
    "run_mount": {"root_st_dev": 9},
    "fixed_parent_mount": {"root_st_dev": 9},
}
for values in baseline.values():
    values.append(pre)
assert judge.judge_authored(copy.deepcopy(baseline["positive"]), "positive", expected) == {
    "held": True,
    "causal_violation": False,
}
assert judge.judge_authored(copy.deepcopy(baseline["negative"]), "negative", expected) == {
    "held": True,
    "causal_violation": True,
}
checks = []


def reject(kind, path, bad):
    data = copy.deepcopy(baseline[kind])
    node = data
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = bad
    assert judge.judge_authored(data, kind, expected)["held"] is False, (kind, path, bad)
    checks.append({"kind": kind, "path": path})


for kind in baseline:
    for path, bad in [
        ([1, "complete"], 1),
        ([1, "fixture_evidence_only"], False),
        ([2, "complete"], False),
        ([2, "product_cleanup_authority"], True),
        ([1, "fixed_paths_absent", "/run/brain"], False),
        ([1, "files"], []),
        ([1, "directories"], []),
        ([1, "files", 0, "fd_closed"], 1),
        ([1, "files", 0, "removed"], False),
        ([1, "files", 0, "post_unlink_sha256"], "b" * 64),
        ([1, "files", 0, "before_full_stamp", 3], False),
        ([1, "files", 0, "fd_after_unlink_full_stamp", 1], 999),
        ([1, "files", 0, "nlink"], 0),
        ([1, "files", 0, "mode"], 0o666),
        ([1, "files", 0, "uid"], True),
        ([1, "directories", 0, "fd_closed"], False),
        ([1, "directories", 0, "fd_after_rmdir_full_stamp", 5], 1),
        ([1, "directories", 3, "path"], "/run/p6-clock-relay-" + "f" * 24),
        ([0, "original_peer_alive"], False),
        ([0, "actual_peer", "uids"], [False] * 4),
        ([0, "actual_peer", "pid"], True),
        ([0, "actual_peer", "caps", "CapBnd"], 1),
        ([0, "actual_peer", "nnp"], False),
    ]:
        reject(kind, path, bad)
    for index in range(3):
        data = copy.deepcopy(baseline[kind])
        data[index]["extra"] = 1
        assert judge.judge_authored(data, kind, expected)["held"] is False
        checks.append({"kind": kind, "extra_keys": index})
    data = copy.deepcopy(baseline[kind])
    data[0], data[1] = data[1], data[0]
    assert judge.judge_authored(data, kind, expected)["held"] is False
    checks.append({"kind": kind, "wrong_order": True})
for path, bad in [
    ([0, "observer_audit", "actual_EOF"], False),
    ([0, "observer_audit", "native_ECHILD"], False),
    ([0, "observer_audit", "raw_wait_status"], False),
    ([0, "actual_public_reply", "helper_version"], True),
    ([0, "actual_public_reply", "peer_start_ticks"], 12),
    ([0, "actual_public_reply", "peer_pid"], True),
    ([0, "actual_public_reply", "nonce"], "a"),
    ([0, "production_from_paths_qualified"], True),
]:
    reject("positive", path, bad)
for key, bad in [
    ("actual_adoption", False),
    ("violation", False),
    ("observed_before_outer_cleanup", False),
    ("traced_after_real_setpgid_before_prctl", False),
    ("helper_group_released", 1),
]:
    reject("negative", [0, key], bad)
tree = ast.parse((HERE / "runner.template.py").read_text(encoding="utf-8"))
node = next(
    n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "outer_authored_proof"
)
namespace = {"judge_authored": judge.judge_authored}
exec(compile(ast.Module(body=[node], type_ignores=[]), "<pure-outer-DATA>", "exec"), namespace)
for kind in baseline:
    function = (
        "_native_clock_daemon_relay_control"
        if kind == "positive"
        else "_native_worker_birth_gap_control"
    )
    failed = kind == "negative"
    worker = {
        "status": "CLOCK_PRIMITIVE_WORKER_FINAL",
        "function": function,
        "pid": 61,
        "session": 61,
        "raw_function_returned": not failed,
        "error_class": "AssertionError" if failed else None,
        "cleanup_error_class": None,
        "fd_before": {},
        "fd_after": {},
        "children_after": [],
        "root": {
            "pid": 61,
            "uid": [0] * 3,
            "gid": [0] * 3,
            "cap_eff": "00000000a80425fb",
            "cap_bnd": "00000000a80425fb",
        },
        "loaded_sources": {},
        "cleanup_complete": True,
        "wrapper_untraced": True,
    }
    final = {
        "status": "CLOCK_DRIVER_FINAL",
        "original_failure_reraised": failed,
        "controls_requested": 1,
        "returned": [
            {
                "function": function,
                "worker_pid": 61,
                "native_wait_status": 256 if failed else 0,
                "eof": True,
                "pidfd_owned_and_closed": True,
                "reaped": True,
            }
        ],
        "native_cleanup_complete": True,
        "checks": {},
        "fixture_owns_staging": True,
        "full_installed_factory_or_P0": False,
        "phase_ready": False,
    }

    def tested(w, f):
        return namespace["outer_authored_proof"](
            baseline[kind],
            [w],
            [f],
            {"control_kind": kind, "stage_hashes": expected},
            {function},
            1 if failed else 0,
        )

    assert tested(worker, final) is True
    for path, bad in [
        ("eof", False),
        ("reaped", False),
        ("pidfd_owned_and_closed", False),
        ("native_wait_status", 0 if failed else 256),
        ("worker_pid", True),
    ]:
        altered = copy.deepcopy(final)
        altered["returned"][0][path] = bad
        assert tested(worker, altered) is False
        checks.append({"outer": kind, "returned": path})
    for key, bad in [
        ("cleanup_complete", False),
        ("wrapper_untraced", False),
        ("session", True),
        ("raw_function_returned", failed),
        ("error_class", "RuntimeError"),
        ("cleanup_error_class", "AssertionError"),
    ]:
        altered = copy.deepcopy(worker)
        altered[key] = bad
        assert tested(altered, final) is False
        checks.append({"outer": kind, "worker": key})
(HERE / "pure-DATA-proof.json").write_text(
    json.dumps(
        {
            "DATA_positive_cases": 4,
            "DATA_refused_mutations": len(checks),
            "checks": checks,
            "native_evidence": False,
            "native_or_Gate_Docker_execution": False,
        },
        indent=2,
    )
    + "\n",
    encoding="utf-8",
    newline="\n",
)
print(json.dumps({"DATA_only": True, "positive": 4, "refused": len(checks)}))
