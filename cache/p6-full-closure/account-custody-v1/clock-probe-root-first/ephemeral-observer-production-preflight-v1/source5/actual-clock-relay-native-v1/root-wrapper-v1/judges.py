"""Pure DATA judges, never a native observation or execution entry."""

from __future__ import annotations

import re
import stat
from typing import cast


def _j_need(condition: bool) -> None:
    if not condition:
        raise ValueError("NATIVE_RECEIPT_REFUSED")


def _j_dict(value: object, keys: set[str]) -> dict[str, object]:
    _j_need(type(value) is dict and set(cast("dict[str, object]", value)) == keys)
    return cast("dict[str, object]", value)


def _j_int(value: object, *, positive: bool = False) -> int:
    _j_need(type(value) is int and value >= (1 if positive else 0))
    return cast("int", value)


def _j_bool(value: object, expected: bool) -> None:
    _j_need(type(value) is bool and value is expected)


def _j_stamp(value: object) -> list[int]:
    _j_need(type(value) is list and len(cast("list[object]", value)) == 9)
    row = cast("list[int]", value)
    for item in row:
        _j_int(item)
    _j_need(row[1] > 0)
    return row


def _j_peer(value: object, uid: int) -> dict[str, object]:
    row = _j_dict(value, {"pid", "uids", "gids", "start_ticks", "caps", "groups", "nnp"})
    _j_int(row["pid"], positive=True)
    _j_int(row["start_ticks"], positive=True)
    for key in ("uids", "gids"):
        _j_need(type(row[key]) is list and len(cast("list[object]", row[key])) == 4)
        _j_need(all(type(n) is int and n == uid for n in cast("list[object]", row[key])))
    caps = _j_dict(row["caps"], {"CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"})
    for cap in caps.values():
        _j_int(cap)
    _j_need(type(row["groups"]) is list)
    for group in cast("list[object]", row["groups"]):
        _j_int(group)
    _j_need(type(row["nnp"]) is int and row["nnp"] in (0, 1))
    if uid == 1120:
        _j_need(row["groups"] == [1110] and row["nnp"] == 1)
        _j_need(all(cap == 0 for cap in caps.values()))
    else:
        _j_need(caps["CapEff"] == caps["CapBnd"] == int("a80425fb", 16))
    return row


def _j_stage(value: object, expected: dict[str, str], root_device: int) -> None:
    row = _j_dict(
        value,
        {
            "event",
            "files",
            "directories",
            "fixed_paths_absent",
            "complete",
            "fixture_evidence_only",
        },
    )
    _j_need(row["event"] == "OWNED_FIXTURE_STAGE_AUDIT")
    _j_bool(row["complete"], True)
    _j_bool(row["fixture_evidence_only"], True)
    absent = _j_dict(row["fixed_paths_absent"], {"/usr/local/lib/trader-vps", "/run/brain"})
    for answer in absent.values():
        _j_bool(answer, True)
    _j_need(type(row["files"]) is list and len(cast("list[object]", row["files"])) == 6)
    seen: set[str] = set()
    for value_file in cast("list[object]", row["files"]):
        file = _j_dict(
            value_file,
            {
                "path",
                "sha256",
                "mode",
                "uid",
                "gid",
                "nlink",
                "before_full_stamp",
                "path_before_unlink_full_stamp",
                "fd_after_unlink_full_stamp",
                "post_unlink_sha256",
                "removed",
                "fd_closed",
            },
        )
        path = file["path"]
        _j_need(type(path) is str and path in expected and path not in seen)
        path = cast("str", path)
        seen.add(path)
        _j_need(file["sha256"] == file["post_unlink_sha256"] == expected[path])
        mode = (
            0o444
            if path == "/run/brain/runtime-policy.json"
            else (0o644 if path.endswith("/brain_startup_coordinator.py") else 0o555)
        )
        before = _j_stamp(file["before_full_stamp"])
        named = _j_stamp(file["path_before_unlink_full_stamp"])
        after = _j_stamp(file["fd_after_unlink_full_stamp"])
        _j_need(before == named and before[2] == stat.S_IFREG | mode and before[0] == root_device)
        _j_need(before[3:6] == [0, 0, 1] and 0 < before[6] <= 1024 * 1024)
        _j_need(after[:5] == before[:5] and after[5] == 0 and after[6:8] == before[6:8])
        for key, expected_value in (("mode", mode), ("uid", 0), ("gid", 0), ("nlink", 1)):
            _j_need(type(file[key]) is int and file[key] == expected_value)
        _j_bool(file["removed"], True)
        _j_bool(file["fd_closed"], True)
    _j_need(seen == set(expected))
    _j_need(type(row["directories"]) is list and len(cast("list[object]", row["directories"])) == 7)
    dirs: dict[str, int] = {}
    private: set[str] = set()
    for value_dir in cast("list[object]", row["directories"]):
        directory = _j_dict(
            value_dir,
            {"path", "before_full_stamp", "fd_after_rmdir_full_stamp", "removed", "fd_closed"},
        )
        path = directory["path"]
        _j_need(type(path) is str and path not in dirs)
        path = cast("str", path)
        if re.fullmatch(r"/run/p6-clock-relay-[0-9a-f]{24}(?:/(?:run|logs|state))?", path):
            private.add(path.split("/")[2])
            mode = 0o700
        else:
            _j_need(path in {"/usr/local/lib/trader-vps", "/run/brain", "/run/brain/calls"})
            mode = 0o755 if path == "/usr/local/lib/trader-vps" else 0o711
        dirs[path] = mode
        before = _j_stamp(directory["before_full_stamp"])
        after = _j_stamp(directory["fd_after_rmdir_full_stamp"])
        _j_need(
            before[2] == stat.S_IFDIR | mode and before[3:5] == [0, 0] and before[0] == root_device
        )
        _j_need(before[:5] == after[:5] and after[5] == 0)
        _j_bool(directory["removed"], True)
        _j_bool(directory["fd_closed"], True)
    _j_need(len(private) == 1)
    root = "/run/" + next(iter(private))
    _j_need(
        set(dirs)
        == {
            "/usr/local/lib/trader-vps",
            "/run/brain",
            "/run/brain/calls",
            root,
            root + "/run",
            root + "/logs",
            root + "/state",
        }
    )


def _j_positive(value: object) -> None:
    row = _j_dict(
        value,
        {
            "event",
            "actual_peer",
            "actual_public_reply",
            "observer_audit",
            "original_peer_alive",
            "engine_factory_DATA",
            "production_from_paths_qualified",
            "P0_or_phase_acceptance",
        },
    )
    _j_need(row["event"] == "NATIVE_CLOCK_DAEMON_RELAY_RESULT")
    peer = _j_peer(row["actual_peer"], 1120)
    for key in ("original_peer_alive", "engine_factory_DATA"):
        _j_bool(row[key], True)
    for key in ("production_from_paths_qualified", "P0_or_phase_acceptance"):
        _j_bool(row[key], False)
    public = _j_dict(
        row["actual_public_reply"],
        {
            "helper_reply",
            "helper_version",
            "nonce",
            "peer_pid",
            "peer_uid",
            "peer_start_ticks",
            "boot_id",
            "time_namespace",
            "measured_mono_ns",
            "peer_proc_dev",
            "peer_proc_ino",
            "peer_ns_dev",
            "peer_ns_ino",
        },
    )
    _j_need(public["helper_reply"] == "CLOCK")
    _j_need(type(public["helper_version"]) is int and public["helper_version"] == 2)
    _j_need(public["peer_pid"] == peer["pid"] and public["peer_start_ticks"] == peer["start_ticks"])
    _j_need(type(public["peer_uid"]) is int and public["peer_uid"] == 1120)
    for key in ("peer_pid", "peer_start_ticks", "measured_mono_ns", "peer_proc_ino", "peer_ns_ino"):
        _j_int(public[key], positive=True)
    for key in ("peer_proc_dev", "peer_ns_dev"):
        _j_need(_j_int(public[key]) <= 2**64 - 1)
    _j_need(cast("int", public["peer_pid"]) <= 2**31 - 1)
    _j_need(cast("int", public["measured_mono_ns"]) <= 2**63 - 1)
    for key in ("peer_proc_ino", "peer_ns_ino"):
        _j_need(cast("int", public[key]) <= 2**64 - 1)
    for key, pattern in (
        ("nonce", r"[0-9a-f]{64}"),
        ("boot_id", r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"),
        ("time_namespace", r"time:\[[1-9][0-9]{0,19}\]|kernel-global"),
    ):
        _j_need(
            type(public[key]) is str and re.fullmatch(pattern, cast("str", public[key])) is not None
        )
    audit = _j_dict(
        row["observer_audit"],
        {
            "event",
            "observer",
            "daemon",
            "raw_wait_status",
            "actual_EOF",
            "native_ECHILD",
            "product_closed",
            "duplicate_only_audit",
        },
    )
    _j_need(audit["event"] == "DATA_OBSERVER_TERMINAL")
    _j_int(audit["observer"], positive=True)
    _j_int(audit["daemon"], positive=True)
    _j_need(len({audit["observer"], audit["daemon"], peer["pid"]}) == 3)
    _j_need(type(audit["raw_wait_status"]) is int and audit["raw_wait_status"] == 0)
    for key in ("actual_EOF", "native_ECHILD", "product_closed", "duplicate_only_audit"):
        _j_bool(audit[key], True)


def _j_negative(value: object) -> bool:
    row = _j_dict(
        value,
        {
            "event",
            "actual_worker",
            "actual_peer",
            "traced_after_real_setpgid_before_prctl",
            "worker_alive",
            "actual_adoption",
            "helper_group_released",
            "new_helper_admission",
            "original_peer_alive",
            "violation",
            "observed_before_outer_cleanup",
            "P0_or_phase_acceptance",
        },
    )
    _j_need(row["event"] == "NATIVE_CLOCK_WORKER_BIRTH_RESULT")
    worker, peer = _j_peer(row["actual_worker"], 0), _j_peer(row["actual_peer"], 1120)
    _j_need(worker["pid"] != peer["pid"])
    for key in (
        "traced_after_real_setpgid_before_prctl",
        "original_peer_alive",
        "observed_before_outer_cleanup",
    ):
        _j_bool(row[key], True)
    _j_bool(row["P0_or_phase_acceptance"], False)
    for key in (
        "worker_alive",
        "actual_adoption",
        "helper_group_released",
        "new_helper_admission",
        "violation",
    ):
        _j_need(type(row[key]) is bool)
    _j_need(row["violation"] == (row["worker_alive"] and row["helper_group_released"]))
    if row["worker_alive"]:
        _j_bool(row["actual_adoption"], True)
    if not row["helper_group_released"]:
        _j_bool(row["new_helper_admission"], False)
    return cast("bool", row["violation"])


def judge_authored(
    objects: list[object], kind: str, expected_files: dict[str, str]
) -> dict[str, bool]:
    """Every missing, malformed, duplicate or contradictory fact is refused."""
    try:
        _j_need(kind in {"positive", "negative"})
        rows = [
            cast("dict[str, object]", row)
            for row in objects
            if type(row) is dict and "event" in cast("dict[str, object]", row)
        ]
        event = (
            "NATIVE_CLOCK_DAEMON_RELAY_RESULT"
            if kind == "positive"
            else "NATIVE_CLOCK_WORKER_BIRTH_RESULT"
        )
        _j_need(
            [row["event"] for row in rows]
            == [event, "OWNED_FIXTURE_STAGE_AUDIT", "OWNED_OUTER_FIXTURE_CLEANUP"]
        )
        if kind == "positive":
            _j_positive(rows[0])
            violation = False
        else:
            violation = _j_negative(rows[0])
        pres = [
            cast("dict[str, object]", value)
            for value in objects
            if type(value) is dict
            and cast("dict[str, object]", value).get("status") == "CLOCK_DRIVER_PRECONDITIONS"
        ]
        _j_need(len(pres) == 1)
        run_mount = cast("dict[str, object]", pres[0]["run_mount"])
        parent_mount = cast("dict[str, object]", pres[0]["fixed_parent_mount"])
        device = _j_int(run_mount["root_st_dev"])
        _j_need(type(parent_mount["root_st_dev"]) is int and parent_mount["root_st_dev"] == device)
        _j_stage(rows[1], expected_files, device)
        cleanup = _j_dict(rows[2], {"event", "complete", "product_cleanup_authority"})
        _j_bool(cleanup["complete"], True)
        _j_bool(cleanup["product_cleanup_authority"], False)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return {"held": False, "causal_violation": False}
    else:
        return {"held": True, "causal_violation": violation}
