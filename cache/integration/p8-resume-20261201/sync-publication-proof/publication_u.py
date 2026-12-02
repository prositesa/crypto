"""Closed U selection, using the existing reviewed publication verifier."""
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
T_HELPER = Path(__file__).with_name("publication_t.py")
T_SHA = "de82e54a9b7186f913fa3d2167d0389fa9b169b6ac5e023bf64458e5ce1fe5df"
T_MANIFEST = CANON / ".cache/integration/p8-publication-T-20261202-93843.json"
T_MANIFEST_SHA = "18f74727546b68324156fce0dc4390ffd4628274b34265c3b17d9e59feed2003"
MANIFEST = CANON / ".cache/integration/p8-publication-U-20261202-9a85.json"
PRIMARY = "9a85b268d9c802c9925d2140b7c6a07257b1c88f"
REVIEW_SHA = "6102908940793466193dbbe94cdd5a8882822c01e42063cf2a1d040595744b7e"
SCRIPT = Path("C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO/.cache/integration/sync-push-source-oid-20261202/scripts/sync_state.py")
SCRIPT_SHA = "9b61d5de629171f060a1fab25daca52867f38ff4a3f21489912d251a81220aa0"
LABELS = (
    "QUAL-P8-CLI-PRIVATE-64D0-XA", "QUAL-P8-CLI-PRIVATE-64D0-XB",
    "QUAL-P8-GROK-DECODE-E0DB-XA", "QUAL-P8-GROK-DECODE-E0DB-XB",
    "QUAL-SYNC-PUSH-OID-3705-XB", "QUAL-SYNC-PUSH-OID-FA06-XA",
    "QUAL-SYNC-PUSH-OID-FA06-XB",
)
DELTA = (
    "cli-private-layouts-778a-20261202/composite-source-return.json",
    "grok-linux-decode-93843-20261202/candidate.patch",
    "grok-linux-decode-93843-20261202/fixture-generation.json",
    "grok-linux-decode-93843-20261202/input-delivery.json",
    "grok-linux-decode-93843-20261202/mypy.stderr.txt",
    "grok-linux-decode-93843-20261202/mypy.stdout.txt",
    "grok-linux-decode-93843-20261202/public-input-extension-proposal.json",
    "grok-linux-decode-93843-20261202/qualification-evidence.json",
    "grok-linux-decode-93843-20261202/ruff-check.stderr.txt",
    "grok-linux-decode-93843-20261202/ruff-check.stdout.txt",
    "grok-linux-decode-93843-20261202/ruff-format.stderr.txt",
    "grok-linux-decode-93843-20261202/ruff-format.stdout.txt",
    "grok-linux-decode-93843-20261202/source-preservation.json",
    "grok-linux-decode-93843-20261202/source-return.json",
    "grok-linux-decode-93843-20261202/static-results.json",
    "grok-linux-decode-contract.json", "grok-linux-runner-package-facts.json",
    "private-v2-ffa0-20261202/guard-stream-composite-terminal-return.json",
    "private-v2-ffa0-20261202/mypy-before64-shadow5/.gitignore",
    "private-v2-ffa0-20261202/mypy-before64-shadow5/CACHEDIR.TAG",
    "private-v2-ffa0-20261202/mypy-guard-composite-baa447/.gitignore",
    "private-v2-ffa0-20261202/mypy-guard-composite-baa447/CACHEDIR.TAG",
    "private-v2-ffa0-20261202/mypy-nine-race-clock2-64d0/.gitignore",
    "private-v2-ffa0-20261202/mypy-nine-race-clock2-64d0/CACHEDIR.TAG",
    "private-v2-ffa0-20261202/remaining-contracts-shipped-closure.json",
    "private-v2-ffa0-20261202/remaining-nine-race-64d0-candidate.patch",
    "private-v2-ffa0-20261202/remaining-nine-race-64d0-impact.json",
    "private-v2-ffa0-20261202/remaining-nine-race-clock2-terminal-return.json",
    "private-v2-ffa0-20261202/typing-association-64d0-vs-5dd.json",
    "private-v2-ffa0-20261202/typing-before64-shadow5-result.json",
    "sync-82460-T-publication-proof-20261202.json",
    "sync-push-source-oid-20261202/candidate.patch",
    "sync-push-source-oid-20261202/encoding-repair.json",
    "sync-push-source-oid-20261202/merge-adoption.json",
    "sync-push-source-oid-20261202/qualification-evidence.json",
    "sync-push-source-oid-20261202/result-8bb5-pregate.stderr.txt",
    "sync-push-source-oid-20261202/result-8bb5-pregate.stdout.txt",
    "sync-push-source-oid-20261202/result-association.json",
    "sync-push-source-oid-20261202/source-return.json",
)


def modules():
    assert hashlib.sha256(T_HELPER.read_bytes()).hexdigest() == T_SHA
    spec = importlib.util.spec_from_file_location("p8_publication_T_reuse", T_HELPER)
    assert spec and spec.loader
    previous = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = previous
    spec.loader.exec_module(previous)
    base = previous.base_module()
    base.ACCEPTED, base.EXPECTED = SCRIPT, SCRIPT_SHA
    previous.MANIFEST, previous.PRIMARY = MANIFEST, PRIMARY
    return previous, base


def capture(previous, base):
    assert not MANIFEST.exists(), "IMMUTABLE_U_ALREADY_EXISTS"
    old_bytes = T_MANIFEST.read_bytes()
    assert hashlib.sha256(old_bytes).hexdigest() == T_MANIFEST_SHA
    old = json.loads(old_bytes)
    before = {"local": base.source_head(), "public": base.branch_head()}
    assert before["local"] == before["public"] == PRIMARY, "SOURCE_ANCHOR_CHANGED"
    rules = base.policy()
    selected = {row["path"] for row in old["rows"]}
    selected.add("cache/integration/" + T_MANIFEST.name)
    selected.update("cache/integration/p8-resume-20261201/" + name for name in DELTA)
    assert len(DELTA) == len(set(DELTA)) == 39
    qualification_files = ("pregate.process.json", "pregate.stderr.txt", "pregate.stdout.txt", "result.json", "source.json")
    receipt_files = (".json", ".pregate.stderr.txt", ".pregate.stdout.txt", ".stderr.txt", ".stdout.txt")
    terminal_labels = {}
    archives = []
    for label in LABELS:
        folder = CANON / ".cache/integration/qualifications" / label
        data, reason = base.public_bytes(folder / "result.json", rules)
        assert reason is None
        result = json.loads(data)
        assert result["label"] == label and isinstance(result.get("exit"), int)
        assert result["worktree_removed"] is True
        terminal_labels[label] = {"status": result["status"], "exit": result["exit"], "head": result["head"]}
        selected.update(f"cache/integration/qualifications/{label}/{name}" for name in qualification_files)
        if label != "QUAL-SYNC-PUSH-OID-3705-XB":
            receipt = CANON / ".cache/integration/receipts" / (label + ".json")
            data, reason = base.public_bytes(receipt, rules)
            assert reason is None
            receipt_value = json.loads(data)
            assert receipt_value.get("state") == "TERMINAL" or isinstance(receipt_value.get("exit"), int)
            selected.update(f"cache/integration/receipts/{label}{suffix}" for suffix in receipt_files)
        archive = CANON / ".cache/integration/run-logs" / (label + ".zip")
        assert Path(result["archive"]) == archive
        archives.append(archive)
    rows, excluded = [], []
    for key in sorted(selected):
        path = base.local_path(key)
        data, reason = base.public_bytes(path, rules)
        if reason:
            excluded.append({"path": key, "reason": reason})
            continue
        if key.endswith("/integrated-review-97df4d0d08.json"):
            assert hashlib.sha256(data).hexdigest() == REVIEW_SHA, "REVIEW_ANCHOR_CHANGED"
        if key.endswith("/public-input-extension-proposal.json"):
            assert len(data) == 13244 and hashlib.sha256(data).hexdigest() == "a045f1fb1abf4d1a86d9801f940410e6ee04f378a92196399cde69bcb589ee85"
        rows.append({"path": key, "oid": previous.fingerprint(data), "bytes": len(data), "mtime_ns": path.lstat().st_mtime_ns})
    for path in archives:
        reason = rules.name_reason(path.name)
        assert reason is not None, "ARCHIVE_POLICY_REVIEW_REQUIRED"
        excluded.append({"path": "cache/integration/run-logs/" + path.name, "bytes": path.lstat().st_size, "reason": reason, "content_read": False})
    after = {"local": base.source_head(), "public": base.branch_head()}
    assert before == after and T_MANIFEST.read_bytes() == old_bytes, "CAPTURE_INPUT_CHANGED"
    manifest = {
        "format": "p8.publication-U.v1", "owner": previous.OWNER, "frozen": True,
        "captured_utc": datetime.now(UTC).isoformat(),
        "scope": "Closed Root-approved selection: current versions of T's owned targets, unchanged T manifest, 39 explicit completed P8 deltas, seven terminal qualification labels and their six available terminal receipt groups. No active Guard35FF or current Grok tool packet/worktree or live logs.",
        "boundary": {"primary": PRIMARY, "review_sha256": REVIEW_SHA, "source_before": before, "source_after": after, "prior_manifest_sha256": T_MANIFEST_SHA, "prior_T_unchanged": True},
        "source_publication_contract": {
            "primary": {"kind": "immutable_public_snapshot_primary_commit", "sha": PRIMARY},
            "grok_e0db": {"kind": "immutable_public_qualified_component_commit", "sha": "e0db57c99f09c850bdffd0ef3c30c5639916803b"},
            "sync_fa06": {"kind": "immutable_public_qualified_sync_commit", "sha": "fa06e6ad58a71f1673421125dd8a292cc6eb22d7"},
            "sync_result_8bb": {"kind": "immutable_public_prose_result_association_commit", "sha": "8bb5d3f6e0387302875132f533d9058afce062e2"},
            "sync_merge_176": {"kind": "immutable_public_ordinary_merge_commit", "sha": "176e48d86e41e862e70ad34120a03ca5f92cb141"},
        },
        "rows": rows, "selected_candidate_targets": len(selected) + len(archives),
        "excluded": excluded, "inherited_T_exclusions_historical": old["excluded"],
        "deferred": [{"path": "qualifications/receipts/QUAL-P8-GUARD-35FF-*", "reason": "active run excluded before content read"}, {"path": "current Grok tool packet/worktree and any other after-selection work", "reason": "outside closed approved target set; excluded before content read"}],
        "terminal_labels": terminal_labels, "foreign_scope": old["foreign_scope"],
        "proposal_semantics": "a045 public-input-extension-proposal is READ_ONLY_DESIGN on the original35FF base, not implementation or acceptance",
        "current_case0_actual": False, "phase_acceptance": False,
        "protected_or_blob_payloads_fetched": False, "archives_or_weights_read": False,
        "manifest_itself_is_additional_proof_target": True,
    }
    data = (json.dumps(manifest, indent=2) + "\n").encode()
    assert rules.content_reason(data, assignments=True) is None, "MANIFEST_CONTENT_GUARD"
    temporary = MANIFEST.with_name(MANIFEST.name + ".owned-tmp-" + str(os.getpid()))
    with temporary.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.rename(temporary, MANIFEST)
    assert MANIFEST.read_bytes() == data
    print(json.dumps({"manifest": str(MANIFEST), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "rows": len(rows), "proof_targets_including_manifest": len(rows) + 1, "excluded": excluded, "prior_T_unchanged": True, "source_before": before, "source_after": after}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", action="store_true")
    args = parser.parse_args()
    previous, base = modules()
    if args.capture:
        capture(previous, base)
    else:
        previous.verify(base)


if __name__ == "__main__":
    main()
