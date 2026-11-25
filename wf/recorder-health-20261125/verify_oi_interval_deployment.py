"""Verify supplied OI deployment metadata; no SSH, provider call or product import.

This verifies stored recovery samples against the actual preactivation read. It
does not assert instantaneous OI, complete backfill, whole-phase acceptance, a
global process census, or an old-PID physical join absent the helper's stdout.
"""

from __future__ import annotations

import argparse
import datetime as dt
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
from typing import Any

PERIOD_MS = 300_000
DAY_MS = 86_400_000
RESUME_LOOKBACK_MS = 600_000
SYMBOLS = ("BTCUSDT", "ETHUSDT")
RECOVERED = ("open_interest", "taker_ratio")
TAPE_ARGV = [
    "/data/recorder/venv/bin/python", "-I", "/data/recorder/tape_recorder.py"
]
PAYLOAD_PATHS = {
    "tape_recorder.py": "deploy/router/tape_recorder.py",
    "restart_tape_recorder.py": "deploy/router/restart_tape_recorder.py",
}
DEPLOY_ORDER = ["restart_tape_recorder", "tape_recorder"]
JOIN_LINE = re.compile(r"^tape-only reload physically joined (\d+); ready owner (\d+)\s*$")
HEX64 = re.compile(r"[0-9a-fA-F]{64}\Z")
HEX40 = re.compile(r"[0-9a-fA-F]{40}\Z")


class VerificationError(ValueError):
    """A required supplied observation cannot establish the claimed result."""


def require(condition: object, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def object_value(value: object, label: str) -> dict[str, Any]:
    require(isinstance(value, dict), label + " must be a JSON object")
    return value


def integer(value: object, label: str) -> int:
    require(type(value) is int, label + " must be an integer, not a Boolean")
    return value


def nonnegative_number(value: object, label: str) -> None:
    require(isinstance(value, (str, int, float)) and not isinstance(value, bool), label + " is not numeric")
    try:
        number = Decimal(str(value))
    except InvalidOperation as error:
        raise VerificationError(label + " is not a finite nonnegative decimal") from error
    require(number.is_finite() and number >= 0, label + " is not a finite nonnegative decimal")


def load(path: Path, label: str, bindings: dict[str, Any]) -> dict[str, Any]:
    raw = path.read_bytes()
    bindings[label] = {"path": str(path.resolve()), "sha256": hashlib.sha256(raw).hexdigest()}
    return object_value(json.loads(raw), label)


def actual_locks(worker: dict[str, Any]) -> set[tuple[str, int, int]]:
    result = set()
    for row in worker.get("locks", []):
        if not isinstance(row, dict) or row.get("flock_write") is not True:
            continue
        if isinstance(row.get("path"), str) and type(row.get("dev")) is int and type(row.get("ino")) is int:
            result.add((row["path"], row["dev"], row["ino"]))
    return result


def positive_owner(worker: object) -> bool:
    if not isinstance(worker, dict) or worker.get("error"):
        return False
    return (
        type(worker.get("pid")) is int and worker["pid"] > 1
        and worker.get("uid") == 1000
        and type(worker.get("birth_ticks")) is int
        and worker.get("same_birth_at_recheck") is True
        and isinstance(worker.get("argv"), list)
        and bool(actual_locks(worker))
    )


def tape_owner(packet: dict[str, Any], label: str) -> dict[str, Any]:
    worker = object_value(packet.get("tape_worker"), label + ".tape_worker")
    require(positive_owner(worker), label + " lacks positive current tape ownership proof")
    pid = worker["pid"]
    require(packet.get("uid") == worker["uid"] == 1000, label + " tape UID differs")
    require(worker["argv"] == TAPE_ARGV, label + " tape argv differs")
    require(worker.get("ppid") == 1 and worker.get("pgrp") == worker.get("sid") == pid,
            label + " tape standalone parent/session differs")
    require(any(row[0] == "/data/tape/.lock" for row in actual_locks(worker)),
            label + " lacks actual exclusive tape lifetime FLOCK")
    return worker


def owner_comparison(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    rows = []
    old_public = before.get("known_public_workers", [])
    new_public = after.get("known_public_workers", [])
    by_pid = {row.get("pid"): row for row in new_public if isinstance(row, dict)}
    targets = [("public:" + str(row.get("pid")), row, by_pid.get(row.get("pid")))
               for row in old_public if isinstance(row, dict)]
    old_xv, new_xv = before.get("xv_workers", {}), after.get("xv_workers", {})
    if isinstance(old_xv, dict) and isinstance(new_xv, dict):
        targets += [("xv:" + name, row, new_xv.get(name)) for name, row in old_xv.items()]
    identity_keys = ("pid", "uid", "ppid", "pgrp", "sid", "birth_ticks", "argv")
    for name, old, new in targets:
        if not positive_owner(old) or not positive_owner(new):
            rows.append({"owner": name, "status": "UNVERIFIED", "positive_before": positive_owner(old),
                         "positive_after": positive_owner(new),
                         "detail": "Missing positive proof is not process absence or a global census."})
            continue
        held = all(old.get(key) == new.get(key) for key in identity_keys)
        held = held and actual_locks(old).issubset(actual_locks(new))
        rows.append({"owner": name, "status": "PRESERVED" if held else "CHANGED",
                     "before_pid": old["pid"], "after_pid": new["pid"],
                     "before_birth": old["birth_ticks"], "after_birth": new["birth_ticks"],
                     "actual_FLOCKs_before": sorted(actual_locks(old)),
                     "actual_FLOCKs_after": sorted(actual_locks(new))})
    return {"scope": "Only supplied known workers, never a global census", "owners": rows,
            "supplied_owner_slots": len(rows), "requested_known_owner_slots": 12,
            "preserved": sum(row["status"] == "PRESERVED" for row in rows),
            "changed": sum(row["status"] == "CHANGED" for row in rows),
            "unverified": sum(row["status"] == "UNVERIFIED" for row in rows)}


def provider_rows(sample: dict[str, Any], symbol: str, metric: str, post_ms: int) -> list[dict[str, Any]]:
    rows = sample.get("tail_rows")
    require(isinstance(rows, list) and rows, symbol + "/" + metric + " has no provider tail rows")
    checked = []
    for raw in rows:
        row = object_value(raw, symbol + "/" + metric + " provider row")
        timestamp = integer(row.get("timestamp"), "provider timestamp")
        require(0 < timestamp <= post_ms + PERIOD_MS, "provider timestamp is invalid or beyond the post-read bound")
        if metric == "open_interest":
            require(row.get("symbol") == symbol, symbol + " OI payload symbol differs")
            fields = ("sumOpenInterest", "sumOpenInterestValue")
        else:
            fields = ("buySellRatio", "buyVol", "sellVol")
        for name in fields:
            require(name in row, symbol + "/" + metric + " lacks " + name)
            nonnegative_number(row[name], symbol + "/" + metric + "/" + name)
        checked.append(row)
    require(max(row["timestamp"] for row in checked) == sample.get("latest_ms"),
            symbol + "/" + metric + " latest value lacks a matching supplied provider row")
    return checked


def preserved_prefix(old: dict[str, Any], new: dict[str, Any], label: str) -> dict[str, Any]:
    old_size, new_size = integer(old.get("size"), label + " old size"), integer(new.get("size"), label + " new size")
    old_sha, new_sha = old.get("prefix4096_sha256"), new.get("prefix4096_sha256")
    require(isinstance(old_sha, str) and HEX64.fullmatch(old_sha), label + " lacks the old prefix hash")
    require(old_sha == new_sha and new_size >= old_size, label + " old fixed prefix changed or file shrank")
    require(old_size >= 4096 or new_size == old_size,
            label + " short old prefix cannot be proved after growth from fixed4096 hashes alone")
    return {"metric": label, "old_size": old_size, "new_size": new_size,
            "preserved_prefix_bytes": min(old_size, 4096), "sha256": old_sha}


def recovery_gap(old_latest: int, symbol: str, metric: str, gaps: dict[str, Any],
                 new_sample: dict[str, Any], pre_ms: int, post_ms: int) -> dict[str, Any]:
    sample = object_value(gaps.get(metric), symbol + "/" + metric + " gap sample")
    require(not sample.get("error"), symbol + "/" + metric + " gap was not read")
    candidates = []
    for line in sample.get("tail", []):
        try:
            row = object_value(json.loads(line), "recovery gap row")
        except (ValueError, TypeError):
            continue
        if row.get("metric") == metric and row.get("symbol") == symbol and row.get("from_ms") == old_latest + 1:
            candidates.append(row)
    require(candidates, symbol + "/" + metric + " has no matching old-last+1 recovery interval")
    for row in candidates:
        observed = integer(row.get("observed_at_ms"), "gap observed_at_ms")
        start, end = integer(row.get("from_ms"), "gap from_ms"), integer(row.get("to_ms"), "gap to_ms")
        require(row.get("kind") == "retention_recovery" and row.get("reason") == "backfill_policy_window",
                "gap recovery reason differs")
        require(row.get("interval") == "[from_ms,to_ms)" and start < end, "gap interval is not a nonempty half-open span")
        require(row.get("recovery_days") == 29 and end == observed - 29 * DAY_MS,
                "gap does not describe the existing29-day recovery policy")
        require(row.get("documented_window_start_ms") == observed - 30 * DAY_MS,
                "gap's documented30-day reference differs")
        require(row.get("entire_interval_proven_unavailable") is False,
                "gap falsely labels the entire conservative policy span unavailable")
        require(pre_ms <= observed <= post_ms + PERIOD_MS,
                "gap observation is outside the supplied activation/post-read interval")
    gap_mtime = integer(sample.get("mtime_ms"), "gap mtime")
    data_mtime = integer(new_sample.get("mtime_ms"), "provider-file mtime")
    require(gap_mtime <= data_mtime, "gap sidecar mtime is later than all sampled provider-file progress")
    chosen = min(candidates, key=lambda row: row["observed_at_ms"])
    return {"symbol": symbol, "metric": metric, "matching_marker": chosen,
            "gap_mtime_ms": gap_mtime, "provider_mtime_ms": data_mtime,
            "custody_basis": "Readback of truthful marker plus mtime ordering and exact deployed qualified fsync-before-admission code path; metadata alone is not a per-write fsync trace."}


def verify(before: dict[str, Any], after: dict[str, Any], deployment: dict[str, Any],
           release: dict[str, Any], bindings: dict[str, Any], helper_stdout: str) -> dict[str, Any]:
    require(type(deployment.get("code")) is int and deployment["code"] == 0,
            "original official dispatcher code is not0")
    require(deployment.get("official_call_returned") is True, "original dispatcher has not returned")
    require(deployment.get("selected_deploy_order") == DEPLOY_ORDER, "official selected tape-only entries differ")
    require(deployment.get("official_command") == ["deploy", "--yes", "--only", *DEPLOY_ORDER],
            "original official command differs")
    head = deployment.get("head", deployment.get("qualified_head"))
    require(head == release.get("qualified_head"), "dispatcher and qualified source differ")
    merge = release.get("merged_commit")
    require(isinstance(merge, str) and HEX40.fullmatch(merge), "release has no exact ordinary merged commit")
    require(deployment.get("merged_commit") == merge, "dispatcher and release merge differ")
    require(release.get("status") == "ALL4_GREEN_SOURCE_REVIEW_CLOSED_AND_MERGED",
            "supplied release is prepared/pending rather than qualified and merged")
    require(deployment.get("runtime_sha256") == bindings["before"]["sha256"],
            "before packet differs from the actual activation-bound runtime")
    lines = deployment.get("lines", [])
    require(isinstance(lines, list) and all(isinstance(line, str) for line in lines), "dispatcher lines are not a string list")
    copied_lines = {name: any(line == f"{name}: deployed to /data/recorder/{name}.py" for line in lines)
                    for name in DEPLOY_ORDER}
    pre_ms, post_ms = integer(before.get("observed_ms"), "before.observed_ms"), integer(after.get("observed_ms"), "after.observed_ms")
    old, new = tape_owner(before, "before"), tape_owner(after, "after")
    require(deployment.get("tape_pid") == old["pid"], "actual dispatcher old tape PID differs")
    require((old["pid"], old["birth_ticks"]) != (new["pid"], new["birth_ticks"]), "the tape owner did not change")
    require(actual_locks(old) == actual_locks(new), "the tape lifetime lock resource changed")
    expected = {}
    for name, path in PAYLOAD_PATHS.items():
        matches = [row for row in release.get("files", []) if isinstance(row, dict) and row.get("path") == path]
        require(len(matches) == 1, "qualified release lacks one exact " + path)
        expected[name] = matches[0].get("sha256")
        require(isinstance(expected[name], str) and HEX64.fullmatch(expected[name]), "invalid expected source hash")
        require(after.get("source_sha256", {}).get(name) == expected[name], "deployed source hash differs: " + name)
    progress, prefixes, gaps = [], [], []
    for symbol in SYMBOLS:
        old_metrics = object_value(before.get("metric_samples", {}).get(symbol), symbol + " before metrics")
        new_metrics = object_value(after.get("metric_samples", {}).get(symbol), symbol + " after metrics")
        for metric in (*RECOVERED, "basis"):
            previous = object_value(old_metrics.get(metric), symbol + "/" + metric + " before")
            current = object_value(new_metrics.get(metric), symbol + "/" + metric + " after")
            prefixes.append(preserved_prefix(previous, current, symbol + "/" + metric))
            if metric not in RECOVERED:
                continue
            prior_latest = integer(previous.get("latest_ms"), "old metric latest_ms")
            latest = integer(current.get("latest_ms"), "new metric latest_ms")
            rows = provider_rows(current, symbol, metric, post_ms)
            require(latest > prior_latest, symbol + "/" + metric + " has no strict stored timestamp advance")
            # Binance taker timestamps mark the START; OI timestamps mark the END.
            interval_end = latest + PERIOD_MS if metric == "taker_ratio" else latest
            require(interval_end >= pre_ms - RESUME_LOOKBACK_MS,
                    symbol + "/" + metric + " has not reached the preactivation interval-end sample bound")
            require(interval_end <= post_ms + PERIOD_MS,
                    symbol + "/" + metric + " interval end exceeds the unchanged future bound")
            require(current["size"] > previous["size"], symbol + "/" + metric + " has no appended-byte evidence")
            progress.append({"symbol": symbol, "metric": metric, "before_latest_ms": prior_latest,
                             "after_latest_ms": latest, "after_interval_end_ms": interval_end,
                             "timestamp_origin": "period_start" if metric == "taker_ratio" else "period_end",
                             "period_ms": PERIOD_MS, "required_min_interval_end_ms": pre_ms - RESUME_LOOKBACK_MS,
                             "post_future_max_ms": post_ms + PERIOD_MS, "valid_provider_tail_rows": rows})
            gaps.append(recovery_gap(prior_latest, symbol, metric,
                                     object_value(new_metrics.get("recovery_gaps"), symbol + " gaps"),
                                     current, pre_ms, post_ms))
    actual_stdout = helper_stdout
    for name in ("helper_stdout", "restart_stdout"):
        if isinstance(deployment.get(name), str):
            actual_stdout += "\n" + deployment[name]
    joins = [JOIN_LINE.fullmatch(line) for line in [*lines, *actual_stdout.splitlines()]]
    joins = [match for match in joins if match is not None]
    join = {"status": "UNOBSERVED_IN_SUPPLIED_STDOUT", "limitation": "New positive exclusive owner is not itself an old-PID physical-join witness; Root may bind a separate actual readonly check."}
    if joins:
        require(any((int(match[1]), int(match[2])) == (old["pid"], new["pid"]) for match in joins),
                "helper physical-join stdout contradicts the observed owner transition")
        join = {"status": "OBSERVED_HELPER_STDOUT", "old_pid": old["pid"], "new_pid": new["pid"],
                "line": next(match[0] for match in joins if (int(match[1]), int(match[2])) == (old["pid"], new["pid"]))}
    comparisons = owner_comparison(before, after)
    limits = [
        "Only the supplied fixed4096-byte prefixes were compared; no whole historic-file byte audit.",
        "Five-minute historical OI/taker aggregates with hourly sweeps; no instantaneous OI/private account position claim.",
        "Stored resume bound is preactivation minus600000ms against documented period END: taker raw START plus300000ms, OI raw END unchanged; no current-time freshness claim.",
        "Original raw-timestamp checker and its verification1 RED remain immutable; this separate version corrects timestamp semantics only, not production requests or cadence.",
        "Backfill and full-history/whole-phase acceptance remain open; no total-feed or global-process coverage claim.",
        "Runtime capture SSH exit receipts and release qualifications are bound by Root separately; valid JSON alone is not an SSH success receipt.",
    ]
    if join["status"] != "OBSERVED_HELPER_STDOUT":
        limits.append(join["limitation"])
    if comparisons["changed"] or comparisons["unverified"]:
        limits.append("Some known-owner comparisons changed or lack positive proof; see explicit rows, not an absence assertion.")
    if comparisons["supplied_owner_slots"] != comparisons["requested_known_owner_slots"]:
        limits.append("The supplied packets do not contain all12 requested known-owner slots; no absent-worker conclusion inferred.")
    if not all(copied_lines.values()):
        limits.append("Not every selected payload has a literal copied-line in supplied stdout; actual returned0 and exact post-read payload hashes are verified separately.")
    return {"status": "VERIFIED_STORED_OI_RECOVERY_USING_DOCUMENTED_INTERVAL_ENDS",
            "timestamp_contract": {"source": "https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data",
                                   "taker_ratio_raw": "period_start", "open_interest_raw": "period_end",
                                   "period_ms": PERIOD_MS, "lookback_ms": RESUME_LOOKBACK_MS,
                                   "unchanged_original_checker_sha256": "5343b7d69335d18d19a611131a463aa3418d00b804f92dfbbdf7e771a3259b7c"},
            "qualified_head": head,
            "merged_commit": merge, "official_dispatcher_returned_code": 0,
            "selected_payload_deployed_lines_observed": copied_lines,
            "preactivation_observed_ms": pre_ms, "post_observed_ms": post_ms,
            "matched_payload_sha256": expected,
            "tape_owner_transition": {"old_pid": old["pid"], "new_pid": new["pid"],
                "old_birth": old["birth_ticks"], "new_birth": new["birth_ticks"],
                "new_uid": new["uid"], "new_argv": new["argv"], "new_ppid": new["ppid"],
                "new_pgrp": new["pgrp"], "new_sid": new["sid"],
                "same_birth_at_recheck": new["same_birth_at_recheck"],
                "positive_exclusive_FLOCK_resource": sorted(actual_locks(new)), "global_census": False},
            "old_PID_physical_join": join, "four_metric_stored_progress": progress,
            "six_prefixes": prefixes, "four_truthful_recovery_gaps": gaps,
            "known_public7_XV5_comparison": comparisons, "limits": limits}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--deployment-result", type=Path, required=True)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--helper-stdout", type=Path, help="Optional actual captured helper stdout; never synthetic.")
    parser.add_argument("--output", type=Path, required=True, help="New metadata receipt; existing file is preserved.")
    args = parser.parse_args()
    bindings: dict[str, Any] = {}
    try:
        before = load(args.before, "before", bindings)
        after = load(args.after, "after", bindings)
        deployment = load(args.deployment_result, "deployment_result", bindings)
        release = load(args.release, "qualified_release", bindings)
        stdout = ""
        if args.helper_stdout is not None:
            raw = args.helper_stdout.read_bytes()
            bindings["helper_stdout"] = {"path": str(args.helper_stdout.resolve()), "sha256": hashlib.sha256(raw).hexdigest()}
            stdout = raw.decode("utf-8", "strict")
        report = verify(before, after, deployment, release, bindings, stdout)
        code = 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        report = {"status": "NOT_VERIFIED", "reason": type(error).__name__ + ": " + str(error)}
        code = 1
    report.update({"format": 1, "kind": "METADATA_ONLY_POSTDEPLOYMENT_VERIFICATION_NOT_QUALIFICATION",
                   "recorded_utc": dt.datetime.now(dt.UTC).isoformat(), "input_bindings": bindings,
                   "production_action": False, "provider_requests": False, "exit_code": code})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with args.output.open("xb") as output:
            output.write((json.dumps(report, indent=2) + "\n").encode("utf-8"))
    except FileExistsError:
        print("REFUSED: existing output preserved; choose a new receipt path")
        return 2
    print(json.dumps({"status": report["status"], "exit_code": code, "output": str(args.output),
                      "sha256": hashlib.sha256(args.output.read_bytes()).hexdigest()}))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
