"""Closed diagnostic helpers. No exception text/locals or source mutation."""

from __future__ import annotations

import stat
from pathlib import Path
from typing import cast

DIAG_PATHS = ("/usr/local/lib", "/run", "/usr/local/lib/trader-vps", "/run/brain")
DIAG_CLASSES = {
    "AssertionError",
    "RuntimeError",
    "ValueError",
    "TypeError",
    "AttributeError",
    "OSError",
    "FileNotFoundError",
    "PermissionError",
    "ChildProcessError",
    "ProcessLookupError",
    "SupervisorError",
    "HeldError",
    "HelperError",
    "ClockProbeHeldError",
    "AccountHeldError",
}
# Bound by the cache builder from the exact frozen source AST, never error text.
DIAG_CODES: set[str] = set()
DIAG_FRAMES: dict[str, list[tuple[str, int, int]]] = {}


def diagnostic_paths() -> list[dict[str, object]]:
    result: list[dict[str, object]] = []
    for name in DIAG_PATHS:
        path = Path(name)
        try:
            info = path.lstat()
        except FileNotFoundError:
            row: dict[str, object] = {"path": name, "state": "ABSENT", "stamp": None}
        except OSError:
            row = {"path": name, "state": "UNKNOWN", "stamp": None}
        else:
            stamp = [
                info.st_dev,
                info.st_ino,
                info.st_mode,
                info.st_uid,
                info.st_gid,
                info.st_nlink,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            ]
            row = {
                "path": name,
                "state": "DIRECTORY" if stat.S_ISDIR(info.st_mode) else "OTHER",
                "stamp": stamp,
            }
        result.append(row)
    return result


def diagnostic_chain(error: BaseException) -> dict[str, object]:
    chain: list[dict[str, object]] = []
    seen: set[int] = set()
    relation = "RAISED"
    current: BaseException | None = error
    while current is not None and len(chain) < 4 and id(current) not in seen:
        seen.add(id(current))
        name = type(current).__name__
        reason = "UNKNOWN"
        if isinstance(current, AssertionError) and len(current.args) == 1:
            value = current.args[0]
            if type(value) is str and value in DIAG_CODES:
                reason = value
        frames: list[dict[str, object]] = []
        omitted = 0
        scanned = 0
        traceback = current.__traceback__
        while traceback is not None and scanned < 64:
            code = traceback.tb_frame.f_code
            filename, function, line = code.co_filename, code.co_name, traceback.tb_lineno
            allowed = any(
                function == known and first <= line <= last
                for known, first, last in DIAG_FRAMES.get(filename, [])
            )
            if allowed and len(frames) < 8:
                frames.append({"path": filename, "function": function, "line": line})
            else:
                omitted += 1
            traceback = traceback.tb_next
            scanned += 1
        chain.append(
            {
                "relation": relation,
                "class": name if name in DIAG_CLASSES else "UNKNOWN",
                "reason_code": reason,
                "frames": frames,
                "omitted_frames": omitted,
                "frames_truncated": traceback is not None,
            }
        )
        if current.__cause__ is not None:
            relation, current = "CAUSE", current.__cause__
        else:
            relation, current = "CONTEXT", current.__context__
    return {"chain": chain, "chain_truncated": current is not None}


def diagnostic_judge(value: object) -> bool:
    """Pure DATA validation; never upgrades native RED or failed cleanup."""
    try:
        if type(value) is not dict:
            return False
        row = cast("dict[str, object]", value)
        if set(row) != {
            "status",
            "function",
            "failure",
            "paths_before",
            "paths_after",
            "source_unchanged",
            "diagnostic_only",
            "qualified",
        }:
            return False
        if (
            row["status"] != "CLOCK_EARLY_FAILURE_DIAGNOSTIC"
            or row["function"] != "_native_clock_daemon_relay_control"
        ):
            return False
        if (
            row["source_unchanged"] is not True
            or row["diagnostic_only"] is not True
            or row["qualified"] is not False
        ):
            return False
        for key in ("paths_before", "paths_after"):
            paths = row[key]
            if type(paths) is not list or len(paths) != len(DIAG_PATHS):
                return False
            for path, expected in zip(
                cast("list[dict[str, object]]", paths), DIAG_PATHS, strict=True
            ):
                if (
                    type(path) is not dict
                    or set(path) != {"path", "state", "stamp"}
                    or path["path"] != expected
                ):
                    return False
                if path["state"] not in {"ABSENT", "DIRECTORY", "OTHER", "UNKNOWN"}:
                    return False
                if path["state"] in {"ABSENT", "UNKNOWN"}:
                    if path["stamp"] is not None:
                        return False
                else:
                    stamp = path["stamp"]
                    if (
                        type(stamp) is not list
                        or len(stamp) != 9
                        or any(type(n) is not int for n in stamp)
                    ):
                        return False
                    if path["state"] == "DIRECTORY" and not stat.S_ISDIR(stamp[2]):
                        return False
        failure = row["failure"]
        if type(failure) is not dict or set(failure) != {"chain", "chain_truncated"}:
            return False
        if (
            type(failure["chain_truncated"]) is not bool
            or type(failure["chain"]) is not list
            or not 1 <= len(failure["chain"]) <= 4
        ):
            return False
        for index, entry in enumerate(failure["chain"]):
            if type(entry) is not dict or set(entry) != {
                "relation",
                "class",
                "reason_code",
                "frames",
                "omitted_frames",
                "frames_truncated",
            }:
                return False
            if entry["relation"] not in ({"RAISED"} if index == 0 else {"CAUSE", "CONTEXT"}):
                return False
            if entry["class"] not in DIAG_CLASSES | {"UNKNOWN"} or entry[
                "reason_code"
            ] not in DIAG_CODES | {"UNKNOWN"}:
                return False
            if (
                type(entry["omitted_frames"]) is not int
                or entry["omitted_frames"] < 0
                or type(entry["frames_truncated"]) is not bool
            ):
                return False
            if type(entry["frames"]) is not list or len(entry["frames"]) > 8:
                return False
            for frame in entry["frames"]:
                if (
                    type(frame) is not dict
                    or set(frame) != {"path", "function", "line"}
                    or type(frame["line"]) is not int
                ):
                    return False
                if not any(
                    frame["function"] == name and first <= frame["line"] <= last
                    for name, first, last in DIAG_FRAMES.get(frame["path"], [])
                ):
                    return False
        return True
    except (ValueError, TypeError, KeyError, AttributeError):
        return False
