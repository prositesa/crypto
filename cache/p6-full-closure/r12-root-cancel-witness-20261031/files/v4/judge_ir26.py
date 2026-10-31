"""Closed DATA receipt validation. Passing DATA is never native evidence."""

from __future__ import annotations

import errno
import re
import stat
from typing import cast


def need(value: object) -> None:
    if not value:
        raise ValueError("IR26_RECEIPT_REFUSED")


def mapping(value: object, keys: set[str]) -> dict[str, object]:
    need(type(value) is dict and set(cast("dict[str, object]", value)) == keys)
    return cast("dict[str, object]", value)


def integer(value: object, *, positive: bool = False) -> int:
    need(type(value) is int and (value > 0 if positive else value >= 0))
    return cast("int", value)


def sequence(value: object, length: int | None = None) -> list[object]:
    need(type(value) is list)
    result = cast("list[object]", value)
    need(length is None or len(result) == length)
    return result


def stamp(value: object) -> list[int]:
    result = [integer(n) for n in sequence(value, 9)]
    need(result[0] > 0 and result[1] > 0)
    return result


def digest(value: object) -> str:
    need(type(value) is str and re.fullmatch("[0-9a-f]{64}", value))
    return cast("str", value)


def peer(value: object, uid: int) -> dict[str, object]:
    row = mapping(value, {"pid", "uids", "gids", "start_ticks", "caps", "groups", "nnp"})
    integer(row["pid"], positive=True)
    integer(row["start_ticks"], positive=True)
    for key in ("uids", "gids"):
        need(sequence(row[key], 4) == [uid] * 4)
        for n in sequence(row[key]):
            need(type(n) is int)
    caps = mapping(row["caps"], {"CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"})
    for cap in caps.values():
        integer(cap)
    groups = [integer(n) for n in sequence(row["groups"])]
    integer(row["nnp"])
    if uid:
        need(all(n == 0 for n in caps.values()) and row["nnp"] == 1)
        need(groups == ([1110] if uid == 1120 else []))
    else:
        need(caps["CapEff"] == caps["CapBnd"] == int("a80425fb", 16))
    return row


def product(value: object, case: str) -> dict[str, object]:
    row = mapping(
        value,
        {
            "event",
            "case",
            "terminal",
            "public_eof",
            "actual_peer",
            "actual_core",
            "home_identity",
            "actual_cli",
            "actual_worker",
            "actual_daemon",
            "root_peer",
            "native_mount",
            "actual_exit_before_C_events",
            "permit_sha256",
            "durable_claim_sha256",
            "run_removed",
            "permit_retired",
            "DATA_Core_report_approval_CLI",
            "full_factory_provider_P0",
        },
    )
    need(row["event"] == "IR26_ROOT_CANCEL_PRODUCT" and row["case"] == case)
    for key in ("public_eof", "run_removed", "permit_retired", "DATA_Core_report_approval_CLI"):
        need(row[key] is True)
    need(row["full_factory_provider_P0"] is False)
    early = case == "early-unlink"
    terminal = mapping(
        row["terminal"], {"type", "code" if early else "reason", "cleanup", "wait_status"}
    )
    need(
        terminal
        == (
            {
                "type": "helper.failure",
                "code": "EXECUTION_FAILED",
                "cleanup": "COMPLETE",
                "wait_status": 0,
            }
            if early
            else {
                "type": "helper.exit",
                "reason": "EXITED",
                "cleanup": "COMPLETE",
                "wait_status": 0,
            }
        )
    )
    integer(terminal["wait_status"])
    identities = {
        key: peer(row[key], uid)
        for key, uid in (
            ("actual_peer", 1120),
            ("actual_core", 1001),
            ("actual_cli", 1101),
            ("actual_worker", 0),
            ("actual_daemon", 0),
        )
    }
    pids = [integer(v["pid"], positive=True) for v in identities.values()]
    need(len(set(pids)) == 5)
    root_peer = [integer(n) for n in sequence(row["root_peer"], 3)]
    # SO_PEERCRED belongs to the accepting daemon, not its forked worker.
    need(root_peer == [identities["actual_daemon"]["pid"], 0, 0])
    home = [integer(n) for n in sequence(row["home_identity"], 5)]
    need(home[0] > 0 and home[1] > 0 and home[2:] == [1101, 1101, stat.S_IFDIR | 0o700])
    mount = mapping(
        row["native_mount"],
        {
            "rw_mount_id",
            "ro_mount_id",
            "device",
            "inode",
            "root_uid",
            "root_gid",
            "root_mode",
            "root_write_errno",
        },
    )
    for n in mount.values():
        integer(n)
    need(
        mount["rw_mount_id"] != mount["ro_mount_id"]
        and mount["rw_mount_id"] != 0
        and mount["ro_mount_id"] != 0
    )
    need(
        mount["device"] != 0 and mount["inode"] != 0 and mount["root_uid"] == mount["root_gid"] == 0
    )
    need(mount["root_mode"] == stat.S_IFDIR | 0o755 and mount["root_write_errno"] == errno.EROFS)
    events = sequence(row["actual_exit_before_C_events"], 3)
    custody = mapping(events[0], {"event", "worker_pid", "lease_identity", "home_identity"})
    need(
        custody["event"] == "CUSTODY_READY"
        and custody["worker_pid"] == identities["actual_worker"]["pid"]
    )
    integer(custody["worker_pid"], positive=True)
    lease = [integer(n) for n in sequence(custody["lease_identity"], 6)]
    need(
        lease[0] > 0
        and lease[1] > 0
        and lease[2:4] == [0, 0]
        and lease[4] == stat.S_IFREG | 0o600
        and lease[5] == 1
    )
    need([integer(n) for n in sequence(custody["home_identity"], 5)] == home)
    fence = mapping(events[1], {"event", "worker_pid", "root_uid"})
    queued = mapping(events[2], {"event", "peer_pid", "peer_uid", "peer_gid"})
    integer(fence["worker_pid"], positive=True)
    integer(fence["root_uid"])
    for key in ("peer_pid", "peer_uid", "peer_gid"):
        integer(queued[key], positive=True)
    need(
        fence
        == {"event": "POST_FENCE", "worker_pid": identities["actual_worker"]["pid"], "root_uid": 0}
    )
    need(
        queued
        == {
            "event": "C_QUEUED",
            "peer_pid": identities["actual_peer"]["pid"],
            "peer_uid": 1120,
            "peer_gid": 1120,
        }
    )
    digest(row["permit_sha256"])
    digest(row["durable_claim_sha256"])
    return row


def cleanup(value: object, expected: dict[str, str]) -> None:
    row = mapping(value, {"event", "files", "directories", "complete", "native_authority"})
    need(
        row["event"] == "IR26_ROOT_CANCEL_FIXTURE_CLEANUP"
        and row["complete"] is True
        and row["native_authority"] is False
    )
    files = sequence(row["files"], 6)
    seen: set[str] = set()
    root_device = None
    for item in files:
        f = mapping(
            item,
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
        path = f["path"]
        need(type(path) is str and path in expected and path not in seen)
        path = cast("str", path)
        seen.add(path)
        need(digest(f["sha256"]) == digest(f["post_unlink_sha256"]) == expected[path])
        mode = (
            0o444
            if path.endswith("runtime-policy.json")
            else 0o644
            if path.endswith("brain_startup_coordinator.py")
            else 0o555
        )
        before, named, after = (
            stamp(f[k])
            for k in (
                "before_full_stamp",
                "path_before_unlink_full_stamp",
                "fd_after_unlink_full_stamp",
            )
        )
        need(
            before == named
            and before[2:6] == [stat.S_IFREG | mode, 0, 0, 1]
            and 0 < before[6] <= 1024 * 1024
        )
        need(after[:5] == before[:5] and after[5] == 0 and after[6:8] == before[6:8])
        need(f["mode"] == mode and f["uid"] == f["gid"] == 0 and f["nlink"] == 1)
        for key in ("mode", "uid", "gid", "nlink"):
            integer(f[key])
        need(f["removed"] is True and f["fd_closed"] is True)
        root_device = before[0] if root_device is None else root_device
        need(before[0] == root_device)
    need(seen == set(expected))
    dirs = sequence(row["directories"])
    need(len(dirs) in (5, 6))
    names: set[str] = set()
    modes = {
        "/usr/local/lib/trader-vps": 0o755,
        "/run/brain": 0o711,
        "/run/brain/calls": 0o711,
        "/home/ai": 0o755,
        "/data/brain": 0o700,
        "/data": 0o755,
    }
    for item in dirs:
        d = mapping(
            item, {"path", "before_full_stamp", "fd_after_rmdir_full_stamp", "removed", "fd_closed"}
        )
        path = d["path"]
        need(type(path) is str and path in modes and path not in names)
        path = cast("str", path)
        names.add(path)
        before, after = stamp(d["before_full_stamp"]), stamp(d["fd_after_rmdir_full_stamp"])
        need(before[0] == root_device and before[2:5] == [stat.S_IFDIR | modes[path], 0, 0])
        need(after[:5] == before[:5] and after[5] == 0)
        need(d["removed"] is True and d["fd_closed"] is True)
    need(names - {"/data"} == set(modes) - {"/data"})


def judge_authored(objects: object, stage_hashes: dict[str, str]) -> dict[str, object]:
    try:
        rows = sequence(objects)
        authored = [
            mapping(v, set(cast("dict[str, object]", v)))
            for v in rows
            if type(v) is dict and "event" in v
        ]
        need(len(authored) == 6)
        products: list[dict[str, object]] = []
        for offset, case in ((0, "early-unlink"), (3, "retained")):
            products.append(product(authored[offset], case))
            cleanup(authored[offset + 1], stage_hashes)
            reaped = mapping(
                authored[offset + 2],
                {"event", "case", "pid", "native_wait_status", "eof", "pidfd_closed", "reaped"},
            )
            need(reaped["event"] == "IR26_CASE_PROCESS_REAP" and reaped["case"] == case)
            integer(reaped["pid"], positive=True)
            need(integer(reaped["native_wait_status"]) == 0)
            need(all(reaped[k] is True for k in ("eof", "pidfd_closed", "reaped")))
        need(products[0]["permit_sha256"] == products[1]["permit_sha256"])
        need(products[0]["durable_claim_sha256"] == products[1]["durable_claim_sha256"])
        return {
            "held": True,
            "causal_violation": False,
            "cases": 2,
            "early_unlink_refused": True,
            "retained_clean_exit": True,
            "native_acceptance": False,
            "DATA_Core_report_approval_CLI": True,
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return {
            "held": False,
            "causal_violation": False,
            "cases": 0,
            "early_unlink_refused": False,
            "retained_clean_exit": False,
            "native_acceptance": False,
            "DATA_Core_report_approval_CLI": True,
        }


def judge_diagnosis(
    objects: object, source_sha256: str, sites: dict[str, object]
) -> dict[str, object]:
    """Code metadata only; never upgrades an actual failed witness to a pass."""
    try:
        errors = [
            row
            for row in sequence(objects)
            if type(row) is dict and row.get("event") == "IR26_CASE_ERROR"
        ]
        need(len(errors) == 1)
        row = mapping(errors[0], {"event", "error_class", "diagnosis"})
        need(row["error_class"] in {"AssertionError", "ExceptionGroup", "BaseExceptionGroup"})
        raw = row["diagnosis"]
        if raw == {"available": False}:
            return {"held": False, "available": False, "chain": []}
        diagnosis = mapping(raw, {"available", "source_sha256", "chain", "truncated"})
        need(diagnosis["available"] is True)
        need(digest(diagnosis["source_sha256"]) == source_sha256)
        need(type(diagnosis["truncated"]) is bool)
        chain = sequence(diagnosis["chain"])
        need(1 <= len(chain) <= 4)
        for value in chain:
            item = mapping(value, {"frames"})
            frames = sequence(item["frames"])
            need(len(frames) <= 8)
            for value_frame in frames:
                frame = mapping(value_frame, {"source", "function", "line", "literal_reason"})
                need(frame["source"] == "tests/unit/deploy/test_brain_status_cancel_native.py")
                line = integer(frame["line"], positive=True)
                ranges = sequence(sites["functions"])
                need(
                    any(
                        type(r) is list
                        and len(r) == 3
                        and r[0] == frame["function"]
                        and type(r[1]) is int
                        and type(r[2]) is int
                        and r[1] <= line <= r[2]
                        for r in ranges
                    )
                )
                wanted = [
                    r[2]
                    for r in sequence(sites["reasons"])
                    if type(r) is list
                    and len(r) == 3
                    and type(r[0]) is int
                    and type(r[1]) is int
                    and r[0] <= line <= r[1]
                ]
                need(frame["literal_reason"] == (wanted[0] if len(wanted) == 1 else None))
        return {
            "held": True,
            "available": True,
            "chain": chain,
            "truncated": diagnosis["truncated"],
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"held": False, "available": False, "chain": []}


def judge_volume_prep(objects: object) -> dict[str, object]:
    """Validate one native setup receipt; DATA-only calls prove no native fact."""
    try:
        rows = [
            row
            for row in sequence(objects)
            if type(row) is dict and row.get("status") == "IR26_OWNED_VOLUME_PREP"
        ]
        need(len(rows) == 1)
        row = mapping(
            rows[0],
            {
                "status",
                "rw_path",
                "ro_path",
                "before_full_stamp",
                "after_full_stamp",
                "mount_before",
                "mount_after",
                "empty_before",
                "empty_after",
                "aliases_path_fd_full_identity_held",
                "rw_native_writable",
                "ro_native_readonly",
                "fds_closed",
            },
        )
        need(row["rw_path"] == "/scratch" and row["ro_path"] == "/run/trader-brain-context")
        before, after = stamp(row["before_full_stamp"]), stamp(row["after_full_stamp"])
        need(stat.S_ISDIR(before[2]) and not before[2] & 0o022 and before[5] >= 2)
        need(before[3] <= 2**32 - 2 and before[4] <= 2**32 - 2)
        need(after[:2] == before[:2] and after[5:8] == before[5:8])
        need(after[2:5] == [stat.S_IFDIR | 0o755, 0, 0])
        for key in (
            "empty_before",
            "empty_after",
            "aliases_path_fd_full_identity_held",
            "rw_native_writable",
            "ro_native_readonly",
        ):
            need(row[key] is True)
        need(sequence(row["fds_closed"], 2) == [True, True])
        need(all(n is True for n in sequence(row["fds_closed"])))
        need(row["mount_before"] == row["mount_after"])
        view = mapping(row["mount_before"], {"/scratch", "/run/trader-brain-context"})
        rw, ro = (
            mapping(view[path], {"mount_id", "parent_id", "device", "inode", "readonly"})
            for path in ("/scratch", "/run/trader-brain-context")
        )
        for item in (rw, ro):
            for key in ("mount_id", "parent_id", "device", "inode"):
                integer(item[key], positive=True)
        need(rw["readonly"] is False and ro["readonly"] is True)
        need(rw["mount_id"] != ro["mount_id"])
        need(rw["device"] == ro["device"] == before[0])
        need(rw["inode"] == ro["inode"] == before[1])
        return {"held": True, "receipt": row}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"held": False}


def _code_metadata(value: object, source_sha256: str, sites: dict[str, object]) -> None:
    if value == {"available": False}:
        return
    row = mapping(value, {"available", "source_sha256", "chain", "truncated"})
    need(row["available"] is True and digest(row["source_sha256"]) == source_sha256)
    need(type(row["truncated"]) is bool)
    chain = sequence(row["chain"])
    need(1 <= len(chain) <= 4)
    for value_item in chain:
        item = mapping(value_item, {"frames"})
        frames = sequence(item["frames"])
        need(len(frames) <= 8)
        for value_frame in frames:
            frame = mapping(value_frame, {"source", "function", "line", "literal_reason"})
            need(frame["source"] == "tests/unit/deploy/test_brain_status_cancel_native.py")
            line = integer(frame["line"], positive=True)
            need(
                any(
                    type(r) is list
                    and len(r) == 3
                    and r[0] == frame["function"]
                    and type(r[1]) is int
                    and type(r[2]) is int
                    and r[1] <= line <= r[2]
                    for r in sequence(sites["functions"])
                )
            )
            reasons = [
                r[2]
                for r in sequence(sites["reasons"])
                if type(r) is list
                and len(r) == 3
                and type(r[0]) is int
                and type(r[1]) is int
                and r[0] <= line <= r[1]
            ]
            need(frame["literal_reason"] == (reasons[0] if len(reasons) == 1 else None))


def judge_cases_diagnosis(
    objects: object, source_sha256: str, sites: dict[str, object]
) -> dict[str, object]:
    """Independent actual case/peer metadata; any error keeps whole witness RED."""
    try:
        rows = [row for row in sequence(objects) if type(row) is dict]
        errors = [row for row in rows if row.get("event") == "IR26_CASE_ERROR"]
        need(1 <= len(errors) <= 2)
        cases: set[str] = set()
        for value in errors:
            row = mapping(value, {"event", "case", "error_class", "diagnosis"})
            need(row["case"] in {"early-unlink", "retained"} and row["case"] not in cases)
            cases.add(cast("str", row["case"]))
            need(
                type(row["error_class"]) is str
                and re.fullmatch("[A-Za-z_]{1,64}", row["error_class"])
            )
            _code_metadata(row["diagnosis"], source_sha256, sites)
        peers = [row for row in rows if row.get("event") == "IR26_PEER_FAILURE"]
        need(len(peers) <= 2)
        allowed = {
            "AssertionError",
            "HelperFailureError",
            "HelperHeldError",
            "HelperError",
            "ConnectionResetError",
            "ConnectionAbortedError",
            "BrokenPipeError",
            "BlockingIOError",
            "TimeoutError",
            "OSError",
            "ValueError",
            "TypeError",
            "CancelledError",
            "ExceptionGroup",
            "BaseExceptionGroup",
            "UNKNOWN",
        }
        seen_peers: set[str] = set()
        for value in peers:
            row = mapping(
                value,
                {
                    "event",
                    "case",
                    "error_classes",
                    "diagnosis",
                    "observed_session_complete",
                    "observed_cancel_sent",
                },
            )
            need(row["case"] in cases and row["case"] not in seen_peers)
            seen_peers.add(cast("str", row["case"]))
            classes = sequence(row["error_classes"])
            need(1 <= len(classes) <= 4 and all(type(c) is str and c in allowed for c in classes))
            need(
                type(row["observed_session_complete"]) is bool
                and type(row["observed_cancel_sent"]) is bool
            )
            _code_metadata(row["diagnosis"], source_sha256, sites)
        framing = [row for row in rows if row.get("event") == "IR26_PRIVATE_FRAME_FAILURE"]
        need(len(framing) <= 2)
        for value in framing:
            row = mapping(value, {"event", "raw_length", "flags", "ancillary_count", "eof"})
            size, flags, ancillary = (
                integer(row[k]) for k in ("raw_length", "flags", "ancillary_count")
            )
            need(
                size <= 8193 and flags <= 2**32 - 1 and ancillary <= 64 and type(row["eof"]) is bool
            )
            # Linux CMSG_CLOEXEC is fixed by the frozen native Linux source.
            unknown = flags & ~(1 << 30)
            need(not (ancillary == 0 and unknown == 0 and 0 < size <= 8192))
            need(row["eof"] is (size == 0 and ancillary == 0 and unknown == 0))
        reaps = [row for row in rows if row.get("event") == "IR26_CASE_ERROR_REAP"]
        need(len(reaps) == len(errors))
        seen_reaps: set[str] = set()
        for value in reaps:
            row = mapping(
                value,
                {"event", "case", "pid", "native_wait_status", "eof", "pidfd_closed", "reaped"},
            )
            need(row["case"] in cases and row["case"] not in seen_reaps)
            seen_reaps.add(cast("str", row["case"]))
            integer(row["pid"], positive=True)
            need(integer(row["native_wait_status"]) == 256)
            need(all(row[k] is True for k in ("eof", "pidfd_closed", "reaped")))
        continuation = [
            row for row in rows if row.get("event") == "IR26_SAFE_RETAINED_CONTINUATION"
        ]
        need(len(continuation) <= 1)
        for value in continuation:
            row = mapping(
                value,
                {
                    "event",
                    "shared_sha256",
                    "shared_full_stamp",
                    "descriptor_identity_held",
                    "no_owned_children",
                    "fixture_paths_clear",
                    "helper_receipt_or_cleanup_claim",
                },
            )
            need("early-unlink" in cases)
            digest(row["shared_sha256"])
            before = stamp(row["shared_full_stamp"])
            need(before[2:6] == [stat.S_IFREG | 0o444, 0, 0, 1] and 0 < before[6] <= 8192)
            need(
                all(
                    row[k] is True
                    for k in (
                        "descriptor_identity_held",
                        "no_owned_children",
                        "fixture_paths_clear",
                    )
                )
            )
            need(row["helper_receipt_or_cleanup_claim"] is False)
        products = [row for row in rows if row.get("event") == "IR26_ROOT_CANCEL_PRODUCT"]
        case_results: dict[str, object] = {name: {"case_error": True} for name in cases}
        for value in products:
            case = value.get("case")
            need(case in {"early-unlink", "retained"} and case not in case_results)
            case_results[cast("str", case)] = {
                "case_error": False,
                "actual_product": product(value, cast("str", case)),
            }
        return {
            "held": True,
            "cases": case_results,
            "peer_failures": peers,
            "private_framing": framing,
            "continuation": continuation,
            "phase_ready": False,
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"held": False, "phase_ready": False}
