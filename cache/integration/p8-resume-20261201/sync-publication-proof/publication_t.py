"""One bounded, immutable publication snapshot for Root's 93843/504398 request."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
HELPER = CANON / ".cache/integration/p8-resume-20261201/sync-publication-proof/publication_inventory.py"
MANIFEST = CANON / ".cache/integration/p8-publication-T-20261202-93843.json"
AFTER = CANON / ".cache/integration/p8-resume-20261201/private-v2-ffa0-20261202/remaining-contracts-shipped-closure.json"
OWNER = "Root01a2302b/sync_retirement_execution"
PRIMARY = "93843bf18417d5a8113840450f010f29352c72e2"
CODEC = "e0088c8ae602862f04d038aaac910263b455b4d0"
REVIEW_SHA = "504398731bd5da0821e57fa5963b9f12f7b0e000d7cfb0446223fc9a2694fb95"
AFTER_NAMES = {"remaining-contracts-shipped-closure.json", "composite-source-return.json"}


def utc():
    return datetime.now(UTC).isoformat()


def base_module():
    assert hashlib.sha256(HELPER.read_bytes()).hexdigest() == "4c3faf5bfe6501bb2f44414c42920366ef793e02a1aaa18a5fd51c183e4b33a8"
    spec = importlib.util.spec_from_file_location("p8_publication_base", HELPER)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def fingerprint(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + bytes([0]) + data).hexdigest()


def capture(module):
    assert not MANIFEST.exists(), "IMMUTABLE_T_ALREADY_EXISTS"
    cutoff = AFTER.stat().st_mtime_ns
    original = module.public_bytes
    deferred = {}

    def bounded(path, rules):
        if module.protected(path.name):
            return None, "protected/transcript name"
        state_path = "cache/" + path.relative_to(CANON / ".cache").as_posix() if path.is_relative_to(CANON / ".cache") else "claude-memory/" + path.name
        if path.name in AFTER_NAMES or "64D0" in state_path.upper():
            deferred[state_path] = "explicit after-T work; excluded before content read"
            return None, deferred[state_path]
        try:
            if path.lstat().st_mtime_ns >= cutoff:
                deferred[state_path] = "modified at/after first explicit after-T boundary; excluded before content read"
                return None, deferred[state_path]
        except OSError:
            deferred[state_path] = "unavailable at capture"
            return None, deferred[state_path]
        return original(path, rules)

    module.public_bytes = bounded
    rules = module.policy()
    extras = [
        "claude-memory/MEMORY.md", "claude-memory/project_ai-trader-desktop.md",
        "claude-memory/feedback_continue-without-asking.md", "claude-memory/project_pr-workflow.md",
        "cache/integration/p8-sync-attempts-01a2302b.json",
        "cache/integration/p8-own2-refusal-repair-20261202/current-pins.json",
        "cache/integration/p8-own2-refusal-repair-20261202/evidence.json",
    ]
    rows, _, excluded, pending = module.local_snapshot(rules, extras)
    review = CANON / ".cache/integration/p8-resume-20261201/integrated-review-97df4d0d08.json"
    review_data, reason = bounded(review, rules)
    review_matches_anchor = reason is None and hashlib.sha256(review_data).hexdigest() == REVIEW_SHA
    review_key = "cache/integration/p8-resume-20261201/integrated-review-97df4d0d08.json"
    if not review_matches_anchor:
        rows = [row for row in rows if row["path"] != review_key]
        deferred[review_key] = "current review moved from request anchor; defer to next batch"
    foreign = [row for row in rows if row["path"] in module.FOREIGN_MEMORY]
    rows = [row for row in rows if row["path"] not in module.FOREIGN_MEMORY]
    manifest = {
        "format": "p8.publication-T.v1", "owner": OWNER, "frozen": True,
        "captured_utc": utc(),
        "boundary": {"kind": "logical Root request anchored by primary/review; first explicit after-T file mtime is the exclusive metadata cutoff", "primary_commit": PRIMARY, "review_sha256": REVIEW_SHA, "review_matches_anchor": review_matches_anchor, "cutoff_exclusive_mtime_ns": cutoff, "explicit_after_names": sorted(AFTER_NAMES), "live_64D0_excluded": True},
        "scope": "Public metadata under p8-resume plus proven-terminal P8 runs/receipts and explicit completed OWN2 records; current changes and after-T work remain deferred. Archives/weights/protected files are outside the content-read scope.",
        "source_publication_contract": {"primary": {"kind": "immutable_public_commit", "sha": PRIMARY}, "codec": {"kind": "immutable_public_ancestor_commit_not_current_head", "sha": CODEC}},
        "rows": rows, "excluded": excluded, "not_proven_terminal": pending,
        "deferred": [{"path": key, "reason": reason} for key, reason in sorted(deferred.items())],
        "foreign_scope": {"reason": "Shared mutable project/workflow memories are separate, historical observations; no all-global-current claim", "rows": foreign},
        "blob_payloads_fetched": False, "archives_or_weights_read": False,
    }
    data = (json.dumps(manifest, indent=2) + "\n").encode()
    temporary = MANIFEST.with_name(MANIFEST.name + ".tmp")
    with temporary.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.rename(MANIFEST)
    print(json.dumps({"manifest": str(MANIFEST), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "rows": len(rows), "proof_targets_including_manifest": len(rows) + 1, "deferred": len(deferred), "pending": len(pending), "excluded": len(excluded), "boundary": manifest["boundary"]}))


def remote_rows(module, pinned, rows):
    root = module.api(f"repos/prositesa/crypto/git/commits/{pinned}")["tree"]["sha"]
    integration = {row["path"]: row for row in module.tree(module.child(module.child(root, "cache"), "integration"))}
    result = {}
    groups = {}
    for row in rows:
        if row["path"].startswith("claude-memory/"):
            continue
        rest = row["path"].removeprefix("cache/integration/")
        first, sep, tail = rest.partition("/")
        groups.setdefault(first, []).append((tail if sep else "", row["path"]))
    for first, targets in groups.items():
        item = integration.get(first)
        if item is None:
            continue
        if item["type"] == "blob":
            result["cache/integration/" + first] = item
        elif first in {"qualifications", "diagnostics", "receipts"}:
            direct = {row["path"]: row for row in module.tree(item["sha"])}
            nested = {}
            for tail, full in targets:
                name, sep, rest = tail.partition("/")
                child = direct.get(name)
                if child is None:
                    continue
                if not sep:
                    result[full] = child
                elif child["type"] == "tree":
                    nested[name] = child["sha"]
            for name, oid in nested.items():
                for child in module.tree(oid, recursive=True):
                    if child["type"] == "blob":
                        result[f"cache/integration/{first}/{name}/{child['path']}"] = child
        elif first == "p8-own2-refusal-repair-20261202":
            direct = {child["path"]: child for child in module.tree(item["sha"])}
            for tail, full in targets:
                assert "/" not in tail
                child = direct.get(tail)
                if child and child["type"] == "blob":
                    result[full] = child
        else:
            for child in module.tree(item["sha"], recursive=True):
                if child["type"] == "blob":
                    result[f"cache/integration/{first}/{child['path']}"] = child
    memories = {row["path"]: row for row in module.tree(module.child(root, "claude-memory"))}
    for row in rows:
        if row["path"].startswith("claude-memory/"):
            item = memories.get(row["path"].removeprefix("claude-memory/"))
            if item and item["type"] == "blob":
                result[row["path"]] = item
    return result


def verify(module):
    saved = MANIFEST.read_bytes()
    manifest = json.loads(saved)
    assert manifest["owner"] == OWNER and manifest["frozen"] is True
    rules = module.policy()
    rows = [dict(row) for row in manifest["rows"]]
    rows.append({"path": "cache/integration/" + MANIFEST.name, "oid": fingerprint(saved), "bytes": len(saved), "mtime_ns": MANIFEST.stat().st_mtime_ns})
    source_before = {"local": module.source_head(), "public": module.branch_head()}
    pinned = module.remote_ref()
    published_sources = {}
    contracts = dict(manifest["source_publication_contract"])
    contracts["own2"] = {"kind": "immutable_public_commit_from_scoped_OWN2_receipts", "sha": "492b492f07d46e7df3f4b5332a803b909ada5497"}
    for name, contract in contracts.items():
        commit = module.api(f"repos/prositesa/crypto/git/commits/{contract['sha']}")
        published_sources[name] = {"kind": contract["kind"], "expected": contract["sha"], "public_commit": commit["sha"], "matches": commit["sha"] == contract["sha"]}
    remote = remote_rows(module, pinned, rows)
    for row in rows:
        actual = remote.get(row["path"])
        row["remote_oid"] = actual.get("sha") if actual else None
        row["remote_bytes"] = actual.get("size") if actual else None
        row["snapshot_status"] = "MATCH" if actual and row["oid"] == actual["sha"] and row["bytes"] == actual.get("size") else "MISSING" if actual is None else "DIFFERS"
        try:
            current, reason = module.public_bytes(module.local_path(row["path"]), rules)
            row["current_status"] = "UNCHANGED" if reason is None and fingerprint(current) == row["oid"] else "CHANGED_OR_UNAVAILABLE"
        except OSError:
            row["current_status"] = "CHANGED_OR_UNAVAILABLE"
    after_ref = module.remote_ref()
    source_after = {"local": module.source_head(), "public": module.branch_head()}
    checks = {
        "remote_ref_unchanged": pinned == after_ref,
        "manifest_bytes_unchanged": MANIFEST.read_bytes() == saved,
        "immutable_source_commits_public": all(row["matches"] for row in published_sources.values()),
        "observed_current_primary_stable_public": source_before["local"] == source_before["public"] == source_after["local"] == source_after["public"],
        "local_rows_unchanged": all(row["current_status"] == "UNCHANGED" for row in rows),
        "all_snapshot_rows_published": all(row["snapshot_status"] == "MATCH" for row in rows),
    }
    print(json.dumps({"read_only": True, "manifest": str(MANIFEST), "manifest_sha256": hashlib.sha256(saved).hexdigest(), "pinned_ref": pinned, "ref_after": after_ref, "source_before": source_before, "source_after": source_after, "source_expected_is_current_head": source_after["local"] == PRIMARY, "source_publication": published_sources, "checks": checks, "rows": len(rows), "counts": {key: sum(row["snapshot_status"] == key for row in rows) for key in ("MATCH", "MISSING", "DIFFERS")}, "changed": [row for row in rows if row["current_status"] != "UNCHANGED"], "remaining": [row for row in rows if row["snapshot_status"] != "MATCH"], "deferred_at_capture": manifest["deferred"]}))
    if not all(checks.values()):
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", action="store_true")
    args = parser.parse_args()
    module = base_module()
    if args.capture:
        capture(module)
    else:
        verify(module)


if __name__ == "__main__":
    main()
