"""Finite Git-only repair for registered worktrees of the canonical CRYPTO repository."""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
COMMON = (ROOT / ".git").resolve(strict=True)
BASE_EVIDENCE = ROOT / ".cache/p6-full-closure/git-fsmonitor-resource-repair-20261112"
EVIDENCE = BASE_EVIDENCE / "continuation-v3"
CLAIM = "1a08f56c650e26c91784c969f7474d879bc4934a"
MAX_WORKERS = 4
MAX_ROUNDS = 3
MAX_TARGETS = 1400
STOP = threading.Event()
TIMED_OUT_CHILDREN: list[subprocess.Popen[bytes]] = []


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def save(name: str, value: object) -> None:
    path = EVIDENCE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")


def command(path: Path, args: list[str], timeout: float = 20.0) -> dict[str, object]:
    argv = ["git", "-C", str(path), *args]
    started = time.monotonic()
    process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as failure:
        # No PID kill, taskkill or timeout fallback. Dependent actions stop; retain ownership.
        TIMED_OUT_CHILDREN.append(process)
        STOP.set()
        raise RuntimeError(f"GIT_TIMEOUT_NOT_RETIRED pid={process.pid} argv={argv!r}") from failure
    return {
        "argv": argv,
        "exit": process.returncode,
        "stdout": stdout.decode("utf-8", errors="strict"),
        "stderr": stderr.decode("utf-8", errors="strict"),
        "seconds": time.monotonic() - started,
    }


def accepted(row: dict[str, object], codes: tuple[int, ...] = (0,)) -> dict[str, object]:
    if row["exit"] not in codes:
        raise RuntimeError("GIT_COMMAND_REFUSED " + json.dumps(row, sort_keys=True))
    return row


def values(row: dict[str, object]) -> list[str]:
    accepted(row, (0, 1))
    output = str(row["stdout"])
    if row["exit"] == 1:
        if output or row["stderr"]:
            raise RuntimeError("CONFIG_ABSENCE_NOT_CLEAN " + json.dumps(row))
        return []
    if not output.endswith("\0"):
        raise RuntimeError("CONFIG_NULL_RECORD_REQUIRED")
    return output[:-1].split("\0")


def config(path: Path, scope: str, key: str) -> tuple[list[str], dict[str, object]]:
    result = command(path, ["config", scope, "--no-includes", "--null", "--get-all", key])
    return values(result), result


def directory_id(path: Path) -> list[int]:
    data = path.stat()
    if not path.is_dir():
        raise RuntimeError("DIRECTORY_REQUIRED " + str(path))
    return [data.st_dev, data.st_ino]


def identity(raw_path: str) -> dict[str, object]:
    path = Path(raw_path)
    if not path.is_absolute() or ".." in path.parts:
        raise RuntimeError("REGISTERED_ABSOLUTE_PATH_REQUIRED " + raw_path)
    resolved = path.resolve(strict=True)
    info = path.lstat()
    if info.st_file_attributes & 0x400:
        raise RuntimeError("REGISTERED_REPARSE_ROOT_HOLD " + raw_path)
    result = accepted(command(resolved, [
        "rev-parse", "--path-format=absolute", "--git-common-dir", "--git-dir", "--show-toplevel",
    ]))
    lines = str(result["stdout"]).splitlines()
    if len(lines) != 3:
        raise RuntimeError("EXACT_THREE_GIT_IDENTITY_FIELDS_REQUIRED")
    common, git_dir, top = (Path(item).resolve(strict=True) for item in lines)
    if common != COMMON or top != resolved:
        raise RuntimeError("CANONICAL_COMMON_AND_TOPLEVEL_REQUIRED " + raw_path)
    if git_dir != COMMON and not git_dir.is_relative_to(COMMON / "worktrees"):
        raise RuntimeError("OWNED_GIT_ADMIN_DIRECTORY_REQUIRED " + str(git_dir))
    return {
        "registered_path": raw_path, "resolved_path": str(resolved),
        "common_git_dir": str(common), "git_dir": str(git_dir),
        "root_id": directory_id(resolved), "git_dir_id": directory_id(git_dir),
        "metadata_command": result,
    }


def stable_identity(before: dict[str, object], after: dict[str, object]) -> None:
    for key in ("registered_path", "resolved_path", "common_git_dir", "git_dir", "root_id", "git_dir_id"):
        if before[key] != after[key]:
            raise RuntimeError("WORKTREE_IDENTITY_CHANGED " + key)


def registered(round_number: int) -> list[dict[str, object]]:
    result = accepted(command(ROOT, ["worktree", "list", "--porcelain", "-z"], 30.0))
    records = []
    seen = set()
    for block in str(result["stdout"]).split("\0\0"):
        if not block:
            continue
        fields = [field for field in block.split("\0") if field]
        if not fields or not fields[0].startswith("worktree "):
            raise RuntimeError("REGISTERED_WORKTREE_RECORD_REQUIRED")
        path = fields[0].removeprefix("worktree ")
        key = os.path.normcase(os.path.normpath(path))
        if key in seen:
            raise RuntimeError("DUPLICATE_REGISTERED_WORKTREE_HOLD")
        seen.add(key)
        records.append({"path": path, "key": key, "fields": fields})
    if not records or len(records) > MAX_TARGETS:
        raise RuntimeError("FINITE_REGISTERED_SCOPE_REQUIRED")
    save(f"REGISTERED_ROUND_{round_number}.json", {"count": len(records), "result": result})
    return records


def repair(index: int, record: dict[str, object]) -> dict[str, object]:
    path_text = str(record["path"])
    receipt_key = f"worktrees/{index:04d}-{digest(path_text.encode('utf-8'))[:12]}"
    trace: dict[str, object] = {"registered": record, "effects": [], "status": "OWNERSHIP_PENDING"}
    try:
        before = identity(path_text)
        path = Path(str(before["resolved_path"]))
        overrides, override_command = config(path, "--worktree", "core.fsmonitor")
        daemon_before = accepted(command(path, ["fsmonitor--daemon", "status"]), (0, 1))
        trace.update({"identity_before": before, "explicit_core_fsmonitor_before": overrides,
                      "config_before": override_command, "daemon_before": daemon_before})
        save(receipt_key + ".before.json", trace)
        if STOP.is_set():
            raise RuntimeError("OTHER_WORKTREE_HOLD_BEFORE_THIS_EFFECT")
        stable_identity(before, identity(path_text))
        current, _ = config(path, "--worktree", "core.fsmonitor")
        if current != overrides:
            raise RuntimeError("WORKTREE_FSMONITOR_CONFIG_CHANGED")
        effects = []
        trace["effects"] = effects
        if overrides and overrides != ["false"]:
            effects.append(accepted(command(path, ["config", "--worktree", "--replace-all", "core.fsmonitor", "false"])))
        # Git addresses this verified worktree's daemon; never enumerate or signal PIDs.
        if daemon_before["exit"] == 0:
            effects.append(accepted(command(path, ["fsmonitor--daemon", "stop"], 60.0)))
        save(receipt_key + ".effect.json", {"identity": before, "effects": effects})
        final_values, final_config = config(path, "--worktree", "core.fsmonitor")
        if final_values != (["false"] if overrides else []):
            raise RuntimeError("WORKTREE_FSMONITOR_OVERRIDE_AFTER_MISMATCH")
        effective = accepted(command(path, ["config", "--get", "core.fsmonitor"]))
        if str(effective["stdout"]).strip() != "false":
            raise RuntimeError("EFFECTIVE_FSMONITOR_NOT_FALSE")
        daemon_after = accepted(command(path, ["fsmonitor--daemon", "status"]), (0, 1))
        if daemon_after["exit"] != 1:
            raise RuntimeError("OWN_DAEMON_STILL_RUNNING")
        after = identity(path_text)
        stable_identity(before, after)
        trace.update({"status": "DISABLED_AND_OWN_DAEMON_STOPPED", "identity_after": after,
                      "config_after": final_config, "effective_after": effective, "daemon_after": daemon_after})
    except Exception as failure:
        STOP.set()
        trace.update({"status": "HOLD_PARTIAL", "error": str(failure), "error_type": type(failure).__name__})
    save(receipt_key + ".after.json", trace)
    return {"key": record["key"], "path": path_text, "status": trace["status"],
            "receipt": receipt_key + ".after.json",
            "before_running": trace.get("daemon_before", {}).get("exit") == 0,
            "explicit_override": bool(trace.get("explicit_core_fsmonitor_before")),
            "error": trace.get("error")}


def batch(records: list[dict[str, object]], start_index: int) -> list[dict[str, object]]:
    results = []
    iterator = iter(enumerate(records, start_index))
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        pending = {}
        for _ in range(MAX_WORKERS):
            item = next(iterator, None)
            if item is not None:
                future = pool.submit(repair, *item)
                pending[future] = item
        while pending:
            ready, _ = concurrent.futures.wait(pending, return_when=concurrent.futures.FIRST_COMPLETED)
            for future in ready:
                pending.pop(future)
                result = future.result()
                results.append(result)
                if len(results) % 25 == 0 or result["status"] != "DISABLED_AND_OWN_DAEMON_STOPPED":
                    print(json.dumps({"completed_this_round": len(results), "last": result}, sort_keys=True), flush=True)
                if not STOP.is_set():
                    item = next(iterator, None)
                    if item is not None:
                        pending[pool.submit(repair, *item)] = item
    return results


def retained_successes() -> list[dict[str, object]]:
    raw = (EVIDENCE / "RETAINED_428.json").read_bytes()
    if digest(raw) != "75b0a11b23bfddaf26e02526ea3462b1af929c81962dcf97a6c08e46f15f65d0":
        raise RuntimeError("EXACT_RETAINED_428_REQUIRED")
    retained = json.loads(raw)
    for relative, expected in retained["proof_inputs"].items():
        if digest((BASE_EVIDENCE / relative).read_bytes()) != expected:
            raise RuntimeError("ORIGINAL_RESULT_OR_POSTCHECK_CHANGED")
    rows = retained["rows"]
    if len(rows) != 428 or len({row["key"] for row in rows}) != 428:
        raise RuntimeError("ORIGINAL_COMPLETION_KEYS_REQUIRED")
    return rows


def main() -> None:
    if (EVIDENCE / "REPAIR_RESULT.json").exists() or (EVIDENCE / "HELPER_START.json").exists():
        raise RuntimeError("ONE_ATTEMPT_HELPER_ALREADY_STARTED; preserve partial progress")
    before = json.loads((BASE_EVIDENCE / "CANONICAL_AFTER.json").read_text(encoding="utf-8"))
    if before["status"] != "CANONICAL_CORE_FSMONITOR_FALSE_VERIFIED":
        raise RuntimeError("PRIOR_CANONICAL_DISABLE_RECEIPT_REQUIRED")
    current, _ = config(ROOT, "--local", "core.fsmonitor")
    extension, _ = config(ROOT, "--local", "extensions.worktreeConfig")
    if current != ["false"] or extension != ["true"]:
        raise RuntimeError("CANONICAL_FALSE_AND_WORKTREE_CONFIG_REQUIRED")
    save("HELPER_START.json", {"claim": CLAIM, "helper_sha256": digest(Path(__file__).read_bytes()),
                              "max_concurrency": MAX_WORKERS, "max_rounds": MAX_ROUNDS,
                              "max_targets": MAX_TARGETS, "no_pid_kill_or_fallback": True})
    history = retained_successes()
    completed = {str(row["key"]): row for row in history}
    final_records = []
    for round_number in range(1, MAX_ROUNDS + 1):
        final_records = registered(round_number)
        todo = [item for item in final_records if str(item["key"]) not in completed]
        if not todo or STOP.is_set():
            break
        rows = batch(todo, len(history))
        history.extend(rows)
        for row in rows:
            if row["status"] == "DISABLED_AND_OWN_DAEMON_STOPPED":
                completed[str(row["key"])] = row
        save(f"ROUND_{round_number}_RESULT.json", {"attempted": len(rows), "registered": len(final_records), "rows": rows})
        if STOP.is_set():
            break
    final_records = registered(MAX_ROUNDS + 1)
    remaining = [row for row in final_records if str(row["key"]) not in completed]
    current, after_config = config(ROOT, "--local", "core.fsmonitor")
    clean = not STOP.is_set() and not remaining and current == ["false"] and not TIMED_OUT_CHILDREN
    result = {
        "status": "ALL_CURRENT_REGISTERED_WORKTREES_REPAIRED" if clean else "HOLD_PARTIAL",
        "retained_original_completed": 428,
        "completed": len(completed), "attempted": len(history), "final_registered": len(final_records),
        "before_daemon_running_count": sum(bool(row["before_running"]) for row in history),
        "explicit_override_count": sum(bool(row["explicit_override"]) for row in history),
        "canonical_after": after_config, "remaining": remaining,
        "failures": [row for row in history if row["status"] not in {"DISABLED_AND_OWN_DAEMON_STOPPED", "TARGET_GOAL_VERIFIED_POST_TIMEOUT"}],
        "completed_current_registered": sum(str(row["key"]) in completed for row in final_records),
        "completed_no_longer_registered": [row["path"] for key, row in completed.items() if key not in {str(item["key"]) for item in final_records}],
        "timed_out_owned_git_pids_not_killed": [p.pid for p in TIMED_OUT_CHILDREN],
        "no_source_index_or_worktree_deletion": True, "no_product_causality_claim": True,
        "no_process_kills_or_sync_lock_actions": True,
    }
    save("REPAIR_RESULT.json", result)
    print(json.dumps({key: result[key] for key in ("status", "completed", "attempted", "final_registered", "before_daemon_running_count", "explicit_override_count")}), flush=True)
    if not clean:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
