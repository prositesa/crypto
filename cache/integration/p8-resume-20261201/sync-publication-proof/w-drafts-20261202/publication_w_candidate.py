"""LOCAL CANDIDATE: strict owned proof with six explicit live observers.

No executable CLI. Root must review this source, the frozen plan and Linux controls
before calling capture_plan or verify_manifest. Official sync and T/U/V stay unchanged.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
BASE = CANON / ".cache/integration/p8-resume-20261201/sync-publication-proof/publication_v.py"
BASE_SHA = "5ce7da9b0f0d7ffb8189ac7a0d1f5346dca9e637ad01b2f1969d0dbee562798e"
OWNER = "Root01a2302b/sync_retirement_execution"
OBSERVERS = frozenset({
    "cache/integration/p6-resume-20261130/integrated-review.md",
    "wf/claude-85437152/qualify.py",
    "wf/claude-85437152/run_with_receipt.py",
    "wf/claude-85437152/pregate.py",
    "claude-memory/project_ai-trader-desktop.md",
    "claude-memory/project_pr-workflow.md",
})
OWNED_MEMORY = frozenset({"claude-memory/MEMORY.md", "claude-memory/feedback_continue-without-asking.md"})


class PlanError(ValueError):
    """An ambiguous or unsafe publication classification."""


def path_ok(value):
    return (isinstance(value, str) and value and "\\" not in value and "\0" not in value
            and not value.startswith("/") and all(part not in {"", ".", ".."} for part in value.split("/"))
            and value.startswith(("cache/integration/", "claude-memory/", "wf/")))


def valid_oid(value):
    return isinstance(value, str) and len(value) == 40 and all(c in "0123456789abcdef" for c in value)


def validate_paths(owned, observers):
    if not owned or len(owned) != len(set(owned)) or len(observers) != len(set(observers)):
        raise PlanError("EMPTY_OR_DUPLICATE_PATHS")
    if any(not path_ok(key) for key in (*owned, *observers)):
        raise PlanError("UNSAFE_STATE_PATH")
    if set(owned) & set(observers) or set(owned) & OBSERVERS:
        raise PlanError("LIVE_OBSERVER_CANNOT_BYPASS_OWNED_GUARDS")
    if set(observers) != OBSERVERS:
        raise PlanError("EXACT_LIVE_OBSERVER_SCOPE_REQUIRED")
    if any(key.startswith("wf/") for key in owned):
        raise PlanError("WORKFLOW_SCOPE_IS_OBSERVER_ONLY")
    if any(key.startswith("claude-memory/") and key not in OWNED_MEMORY for key in owned):
        raise PlanError("UNAPPROVED_MEMORY_SCOPE")


def validate_rows(manifest):
    owned = manifest["owned_rows"]
    observers = manifest["observer_rows"]
    validate_paths([row["path"] for row in owned], [row["path"] for row in observers])
    for row in owned:
        oid, size = row.get("oid"), row.get("bytes")
        if not valid_oid(oid):
            raise PlanError("INVALID_OWNED_OID")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise PlanError("INVALID_OWNED_SIZE")
    contracts = manifest.get("source_publication_contract")
    if not isinstance(contracts, dict) or "primary" not in contracts or not all(isinstance(value, dict) and valid_oid(value.get("sha")) for value in contracts.values()):
        raise PlanError("INVALID_PUBLIC_SOURCE_CONTRACT")


def status(row, remote):
    actual = remote.get(row["path"])
    if actual is None:
        return "MISSING"
    return "MATCH" if actual.get("type") == "blob" and actual.get("sha") == row["oid"] and actual.get("size") == row["bytes"] else "DIFFERS"


def local_equal(row, local):
    value = local.get(row["path"], {})
    return value.get("status") == "OK" and value.get("oid") == row.get("oid") and value.get("bytes") == row.get("bytes")


def evaluate(manifest, remote, local_before, local_after, frame):
    """Pure guard evaluation; actual collectors below produce all observations."""
    validate_rows(manifest)
    owned = []
    for row in manifest["owned_rows"]:
        actual = remote.get(row["path"], {})
        owned.append({**row, "snapshot_status": status(row, remote),
                      "remote_oid": actual.get("sha"), "remote_bytes": actual.get("size"),
                      "local_before_unchanged": local_equal(row, local_before),
                      "local_after_unchanged": local_equal(row, local_after)})
    observers = []
    for row in manifest["observer_rows"]:
        key = row["path"]
        before, after = local_before.get(key, {}), local_after.get(key, {})
        actual = remote.get(key)
        current_match = (after.get("status") == "OK" and actual is not None
                         and actual.get("type") == "blob" and after.get("oid") == actual.get("sha")
                         and after.get("bytes") == actual.get("size"))
        observers.append({"path": key, "frozen_reference": row,
                          "local_before": before, "local_after": after,
                          "remote_oid": actual.get("sha") if actual else None,
                          "remote_bytes": actual.get("size") if actual else None,
                          "changed_since_cut": not local_equal(row, local_after),
                          "changed_during_probe": before != after,
                          "current_matches_remote": current_match,
                          "nonblocking_observer": True})
    heads = frame["source_before"], frame["source_after"]
    head_values = (heads[0]["local"], heads[0]["public"], heads[1]["local"], heads[1]["public"])
    stable_public = all(valid_oid(value) for value in head_values) and len(set(head_values)) == 1
    contracts = manifest["source_publication_contract"]
    immutable_public = bool(contracts) and all(frame["public_commits"].get(name) == value["sha"] for name, value in contracts.items())
    checks = {
        "remote_ref_unchanged": valid_oid(frame["ref_before"]) and frame["ref_before"] == frame["ref_after"],
        "manifest_bytes_unchanged": frame["manifest_before"] == frame["manifest_after"],
        "immutable_source_commits_public": immutable_public,
        "observed_current_primary_stable_public": stable_public,
        "owned_local_rows_unchanged": all(row["local_before_unchanged"] and row["local_after_unchanged"] for row in owned),
        "all_owned_snapshot_rows_published": all(row["snapshot_status"] == "MATCH" for row in owned),
    }
    return {"format": "p8.owned-publication-observation.v1", "checks": checks,
            "owned_publication_pass": all(checks.values()),
            "owned_rows": owned, "owned_counts": {value: sum(row["snapshot_status"] == value for row in owned) for value in ("MATCH", "MISSING", "DIFFERS")},
            "observer_rows": observers, "observer_drift_count": sum(row["changed_since_cut"] for row in observers),
            "source_before": heads[0], "source_after": heads[1],
            "source_expected_is_current_head": heads[1]["local"] == contracts["primary"]["sha"],
            "source_publication": frame["public_commits"], "pinned_ref": frame["ref_before"], "ref_after": frame["ref_after"],
            "historical_V_verdict_not_retagged": True, "phase_acceptance": False, "actual_case0": False}


def helpers():
    data = BASE.read_bytes()
    if hashlib.sha256(data).hexdigest() != BASE_SHA:
        raise PlanError("REVIEWED_HELPER_CHANGED")
    spec = importlib.util.spec_from_file_location("reviewed_V_helpers_for_W", BASE)
    if spec is None or spec.loader is None:
        raise PlanError("HELPER_LOADER_UNAVAILABLE")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    previous, base = module.modules()
    return previous, base


def local_observation(previous, base, key, rules):
    try:
        data, reason = base.public_bytes(base.local_path(key), rules)
    except OSError as error:
        return {"status": "UNAVAILABLE", "reason": type(error).__name__}
    if reason:
        return {"status": "POLICY_REJECTED", "reason": reason}
    return {"status": "OK", "oid": previous.fingerprint(data), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def manifest_target(path):
    root = CANON / ".cache/integration"
    resolved = path.resolve()
    if not resolved.is_relative_to(root.resolve()) or resolved.parent != root.resolve() or not path.name.startswith("p8-publication-W-") or path.suffix != ".json":
        raise PlanError("MANIFEST_OUTSIDE_OWNED_W_PATH")
    return "cache/integration/" + path.name


def verify_manifest(path):
    """Read-only live adapter; not executed by preparing/importing this candidate."""
    key = manifest_target(path)
    saved = path.read_bytes()
    manifest = json.loads(saved)
    if manifest.get("owner") != OWNER or manifest.get("frozen") is not True:
        raise PlanError("NOT_OWNED_FROZEN_W")
    validate_rows(manifest)
    previous, base = helpers()
    rules = base.policy()
    manifest["owned_rows"] = [*manifest["owned_rows"], {"path": key, "oid": previous.fingerprint(saved), "bytes": len(saved)}]
    validate_rows(manifest)
    all_rows = [*manifest["owned_rows"], *manifest["observer_rows"]]
    before = {"local": base.source_head(), "public": base.branch_head()}
    pin = base.remote_ref()
    local_before = {row["path"]: local_observation(previous, base, row["path"], rules) for row in all_rows}
    public = {name: base.api(f"repos/prositesa/crypto/git/commits/{contract['sha']}")["sha"] for name, contract in manifest["source_publication_contract"].items()}
    remote = previous.remote_rows(base, pin, all_rows)
    local_after = {row["path"]: local_observation(previous, base, row["path"], rules) for row in all_rows}
    frame = {"source_before": before, "source_after": {"local": base.source_head(), "public": base.branch_head()},
             "ref_before": pin, "ref_after": base.remote_ref(), "manifest_before": saved,
             "manifest_after": path.read_bytes(), "public_commits": public}
    result = evaluate(manifest, remote, local_before, local_after, frame)
    result.update({"manifest": str(path), "manifest_sha256": hashlib.sha256(saved).hexdigest(), "read_only": True})
    return result


def capture_plan(plan_path, expected_plan_sha256, destination):
    """Future Root-reviewed one-cut producer; no CLI or execution is enabled here."""
    saved = plan_path.read_bytes()
    if hashlib.sha256(saved).hexdigest() != expected_plan_sha256:
        raise PlanError("APPROVED_PLAN_CHANGED")
    plan = json.loads(saved)
    own_paths, observer_paths = plan["owned_paths"], plan["observer_paths"]
    validate_paths(own_paths, observer_paths)
    if plan["source_publication_contract"]["primary"]["sha"] != plan["primary"]:
        raise PlanError("PLAN_PRIMARY_CONTRACT_MISMATCH")
    manifest_target(destination)
    if destination.exists():
        raise PlanError("IMMUTABLE_W_ALREADY_EXISTS")
    previous, base = helpers()
    rules = base.policy()
    before = {"local": base.source_head(), "public": base.branch_head()}
    if before["local"] != before["public"] or before["local"] != plan["primary"]:
        raise PlanError("PRIMARY_PLAN_ANCHOR_CHANGED")
    owned, observers, excluded = [], [], []
    for key in own_paths:
        value = local_observation(previous, base, key, rules)
        if value["status"] != "OK":
            excluded.append({"path": key, **value})
        else:
            owned.append({"path": key, "oid": value["oid"], "bytes": value["bytes"]})
    for key in observer_paths:
        value = local_observation(previous, base, key, rules)
        observers.append({"path": key, **({"oid": value["oid"], "bytes": value["bytes"]} if value["status"] == "OK" else {"snapshot_unavailable": value})})
    if not owned:
        raise PlanError("NO_ELIGIBLE_OWNED_ROWS")
    after = {"local": base.source_head(), "public": base.branch_head()}
    if before != after or plan_path.read_bytes() != saved:
        raise PlanError("CAPTURE_INPUT_CHANGED")
    final_owned = {row["path"]: local_observation(previous, base, row["path"], rules) for row in owned}
    if not all(local_equal(row, final_owned) for row in owned):
        raise PlanError("OWNED_ROWS_CHANGED_DURING_CUT")
    manifest = {"format": "p8.publication-W.candidate.v1", "owner": OWNER, "frozen": True,
                "captured_utc": datetime.now(UTC).isoformat(), "approved_plan_sha256": expected_plan_sha256,
                "source_publication_contract": plan["source_publication_contract"],
                "owned_rows": owned, "observer_rows": observers, "excluded_at_cut": excluded,
                "capture_source_before": before, "capture_source_after": after,
                "historical_V_verdict_not_retagged": True, "phase_acceptance": False, "actual_case0": False}
    validate_rows(manifest)
    data = (json.dumps(manifest, indent=2) + "\n").encode()
    if rules.name_reason(destination.name) or rules.content_reason(data, assignments=True):
        raise PlanError("MANIFEST_POLICY_REJECTED")
    temporary = destination.with_name(destination.name + ".owned-tmp-" + str(os.getpid()))
    with temporary.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.rename(temporary, destination)
    return {"path": str(destination), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "owned_rows": len(owned), "observer_rows": len(observers), "excluded": excluded}


if __name__ == "__main__":
    raise SystemExit("LOCAL_CANDIDATE_ONLY: static review and Linux controls required before live execution/capture")
