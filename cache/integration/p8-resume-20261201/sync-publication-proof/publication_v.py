"""Closed completed V cut; reuse the reviewed cache verifier with three exact wf targets."""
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
U_HELPER = Path(__file__).with_name("publication_u.py")
U_HELPER_SHA = "5243afec16a635cfe21b81d9850ecf7d3220a34f50c303e4533a8eccf75ecd5f"
U_MANIFEST = CANON / ".cache/integration/p8-publication-U-20261202-9a85.json"
U_SHA = "775dd1fbb740326ae74140c9869dc7ff3a55e3c5f3470bd857609054c4a6e5aa"
MANIFEST = CANON / ".cache/integration/p8-publication-V-20261202-3f61.json"
PRIMARY = "3f61323625162292d5eb2a8d2ffa562d076477f4"
REVIEW_SHA = "0f87844b9c1e3713852a718e666e972aaf76936930445088ffd181f2fdd24983"
P6_REVIEW_SHA = "313f75529d0c3dc377da77072693a115da3846e3d30912ae72b2743c5b9a14df"
P6_SOURCE = "7be6409e0fcda441c7b6e15d594315f14cb00ae4"
WF = {
    "wf/claude-85437152/qualify.py": "20153fd6c0af90bf287eb1ed9e5d662265523c0221c3580eb98a37b856d51d8f",
    "wf/claude-85437152/run_with_receipt.py": "bf337abeb6d2767d0816a61c4df461a1034d7568279da21bf94ae482a3b02148",
    "wf/claude-85437152/pregate.py": "aa32d8f7e9807a124d04966744a3c4a3134b423287cb2165bfdb5d72e7f97ca8",
}
DELTA = (
    "grok-public-input-f9a2-20261202/combined-return.json",
    "grok-public-input-f9a2-20261202/ephemeral-workflow-carrier.patch",
    "grok-public-input-f9a2-20261202/fixture-repair-association.json",
    "grok-public-input-f9a2-20261202/fixture-repair.patch",
    "grok-public-input-f9a2-20261202/gate-direct-controls-v2.patch",
    "grok-public-input-f9a2-20261202/gate-direct-controls.patch",
    "grok-public-input-f9a2-20261202/gate-production-v2.patch",
    "grok-public-input-f9a2-20261202/gate-production.patch",
    "grok-public-input-f9a2-20261202/p2-receipt-abbreviation-repair.patch",
    "grok-public-input-f9a2-20261202/p2-repair-association.json",
    "grok-public-input-f9a2-20261202/p2-typing-association/association.json",
    "grok-public-input-f9a2-20261202/p2-typing-association/initial-9f0.stderr.txt",
    "grok-public-input-f9a2-20261202/p2-typing-association/initial-9f0.stdout.txt",
    "grok-public-input-f9a2-20261202/p2-typing-association/original-a3dd.stderr.txt",
    "grok-public-input-f9a2-20261202/p2-typing-association/original-a3dd.stdout.txt",
    "grok-public-input-f9a2-20261202/p2-typing-association/repair.stderr.txt",
    "grok-public-input-f9a2-20261202/p2-typing-association/repair.stdout.txt",
    "grok-public-input-f9a2-20261202/packet.json",
    "grok-public-input-f9a2-20261202/post-close-repair-association.json",
    "grok-public-input-f9a2-20261202/post-close-repair.patch",
    "grok-public-input-f9a2-20261202/workflow-controls-p2.patch",
    "grok-public-input-f9a2-20261202/workflow-production-v2.patch",
    "grok-public-input-f9a2-20261202/workflow-production.patch",
    "private-v2-ffa0-20261202/codec-6fab-pregate.stderr.txt",
    "private-v2-ffa0-20261202/codec-6fab-pregate.stdout.txt",
    "private-v2-ffa0-20261202/guard-35ff-qualification-association.json",
    "private-v2-ffa0-20261202/paper-clock-note-35ff-source-terminal-return.json",
    "private-v2-ffa0-20261202/paper-clock-note-88f-proposal.json",
    "private-v2-ffa0-20261202/paper-clock-note-88f-selected-proposal.patch",
)
QUALS = ("QUAL-P8-GUARD-35FF-XA", "QUAL-P8-GUARD-35FF-XB")
DIAGS = ("DIAG-P8-GROK-POSTCLOSE-BEFORE-XB", "DIAG-P8-GROK-PUBLIC-CONTROLS-AD5-XB", "DIAG-P8-GROK-WORKFLOW-4D8-XB")
P6 = (
    "cache/integration/p6-resume-20261130/integrated-review.md",
    "cache/integration/p6-resume-20261130/p5-row1612-adoption-20261202/adoption.json",
    "cache/integration/p6-resume-20261130/p5-row1612-adoption-20261202/pregate.original.py",
    "cache/integration/p6-resume-20261130/image-workflow-adoption-20261202/adoption.json",
)
RISK_LABEL = "DIAG-P8-PAPER-CODEC-6FAB-RISK-XB"


def modules():
    assert hashlib.sha256(U_HELPER.read_bytes()).hexdigest() == U_HELPER_SHA
    spec = importlib.util.spec_from_file_location("p8_publication_U_reuse_for_V", U_HELPER)
    assert spec and spec.loader
    u = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = u
    spec.loader.exec_module(u)
    previous, base = u.modules()
    previous.MANIFEST, previous.PRIMARY = MANIFEST, PRIMARY
    original_local = base.local_path

    def exact_local(key):
        if key in WF:
            return CANON / "_wf" / Path(key).relative_to("wf")
        return original_local(key)

    base.local_path = exact_local
    original_remote = previous.remote_rows

    def exact_remote(module, pinned, rows):
        result = original_remote(module, pinned, [row for row in rows if row["path"] not in WF and row["path"] not in P6])
        targets = [row for row in rows if row["path"] in WF]
        p6_targets = [row for row in rows if row["path"] in P6]
        if not targets and not p6_targets:
            return result
        root = module.api(f"repos/prositesa/crypto/git/commits/{pinned}")["tree"]["sha"]
        top = {row["path"]: row for row in module.tree(root)}
        if targets and "wf" in top:
            direct = {row["path"]: row for row in module.tree(top["wf"]["sha"])}
            if "claude-85437152" in direct:
                tools = {row["path"]: row for row in module.tree(direct["claude-85437152"]["sha"])}
                for row in targets:
                    child = tools.get(row["path"].rsplit("/", 1)[1])
                    if child and child["type"] == "blob":
                        result[row["path"]] = child
        if p6_targets and "cache" in top:
            cache = {row["path"]: row for row in module.tree(top["cache"]["sha"])}
            integration = {row["path"]: row for row in module.tree(cache["integration"]["sha"])} if "integration" in cache else {}
            if "p6-resume-20261130" in integration:
                p6 = {row["path"]: row for row in module.tree(integration["p6-resume-20261130"]["sha"])}
                folders = {}
                for row in p6_targets:
                    tail = row["path"].removeprefix("cache/integration/p6-resume-20261130/")
                    name, slash, rest = tail.partition("/")
                    if not slash:
                        child = p6.get(name)
                    else:
                        assert "/" not in rest
                        if name not in folders:
                            entry = p6.get(name)
                            folders[name] = {item["path"]: item for item in module.tree(entry["sha"])} if entry and entry["type"] == "tree" else {}
                        child = folders[name].get(rest)
                    if child and child["type"] == "blob":
                        result[row["path"]] = child
        return result

    previous.remote_rows = exact_remote
    return previous, base


def capture(previous, base):
    assert not MANIFEST.exists(), "IMMUTABLE_V_ALREADY_EXISTS"
    saved = U_MANIFEST.read_bytes()
    assert hashlib.sha256(saved).hexdigest() == U_SHA
    prior = json.loads(saved)
    before = {"local": base.source_head(), "public": base.branch_head()}
    assert before["local"] == before["public"] == PRIMARY, "PRIMARY_ANCHOR_CHANGED"
    rules = base.policy()
    selected = {row["path"] for row in prior["rows"]}
    selected.add("cache/integration/" + U_MANIFEST.name)
    selected.update("cache/integration/p8-resume-20261201/" + name for name in DELTA)
    selected.update(P6)
    selected.update(WF)
    assert len(DELTA) == len(set(DELTA)) == 29
    terminal = {}
    for label in QUALS:
        prefix = f"cache/integration/qualifications/{label}/"
        data, reason = base.public_bytes(base.local_path(prefix + "result.json"), rules)
        assert reason is None
        result = json.loads(data)
        assert isinstance(result.get("exit"), int) and result["worktree_removed"] is True
        terminal[label] = {"status": result["status"], "exit": result["exit"], "head": result["head"]}
        selected.update(prefix + name for name in ("pregate.process.json", "pregate.stderr.txt", "pregate.stdout.txt", "result.json", "source.json"))
        receipt_prefix = "cache/integration/receipts/" + label
        data, reason = base.public_bytes(base.local_path(receipt_prefix + ".json"), rules)
        assert reason is None
        receipt = json.loads(data)
        assert receipt.get("state") == "TERMINAL" or isinstance(receipt.get("exit"), int)
        selected.update(receipt_prefix + suffix for suffix in (".json", ".pregate.stderr.txt", ".pregate.stdout.txt", ".stderr.txt", ".stdout.txt"))
    for label in DIAGS:
        prefix = f"cache/integration/diagnostics/{label}/"
        data, reason = base.public_bytes(base.local_path(prefix + "diagnostic.process.json"), rules)
        assert reason is None
        process = json.loads(data)
        assert process.get("terminal") is True and isinstance(process.get("exit"), int)
        terminal[label] = {"exit": process["exit"], "qualifying": False}
        selected.update(prefix + name for name in ("diagnostic.json", "diagnostic.process.json", "diagnostic.stderr.txt", "diagnostic.stdout.txt"))
    assert len(selected) == 836
    rows, excluded = [], []
    pins = dict(WF)
    pins["cache/integration/p8-resume-20261201/integrated-review-97df4d0d08.json"] = REVIEW_SHA
    pins[P6[0]] = P6_REVIEW_SHA
    pins["cache/integration/p8-resume-20261201/grok-public-input-f9a2-20261202/combined-return.json"] = "982799976ac12c195f009c04694f26d7d7f8c19478b1af3d0d0bc59b49643736"
    for key in sorted(selected):
        path = base.local_path(key)
        data, reason = base.public_bytes(path, rules)
        if reason:
            excluded.append({"path": key, "reason": reason})
            continue
        if key in pins:
            assert hashlib.sha256(data).hexdigest() == pins[key], "PINNED_COMPLETED_INPUT_CHANGED: " + key
        rows.append({"path": key, "oid": previous.fingerprint(data), "bytes": len(data), "mtime_ns": path.lstat().st_mtime_ns})
    for label in (*QUALS, *DIAGS):
        archive = CANON / ".cache/integration/run-logs" / (label + ".zip")
        if archive.is_file():
            reason = rules.name_reason(archive.name)
            assert reason == "excluded suffix"
            excluded.append({"path": "cache/integration/run-logs/" + archive.name, "bytes": archive.lstat().st_size, "reason": reason, "content_read": False})
    risk_path = CANON / ".cache/integration/diagnostics" / RISK_LABEL / "diagnostic.process.json"
    risk = {"status": "process record absent; deferred", "logs_read": False, "logs_hashed": False}
    if risk_path.is_file():
        value = json.loads(risk_path.read_text(encoding="utf-8"))
        risk["status"] = "process record present; deferred"
        risk["process_fields"] = {key: value[key] for key in ("terminal", "exit", "state", "status") if key in value}
        assert value.get("terminal") is not True, "RISK_JUST_COMPLETED_COORDINATE_BEFORE_CUT"
    after = {"local": base.source_head(), "public": base.branch_head()}
    assert before == after and U_MANIFEST.read_bytes() == saved, "CAPTURE_INPUT_CHANGED"
    contracts = dict(prior["source_publication_contract"])
    contracts["prior_U_primary"] = contracts.pop("primary")
    contracts["primary"] = {"kind": "immutable_public_snapshot_primary_commit", "sha": PRIMARY}
    contracts["P6_checkpoint"] = {"kind": "immutable_public_P6_checkpoint_not_phase_acceptance", "sha": P6_SOURCE}
    manifest = {
        "format": "p8.publication-V.v1", "owner": previous.OWNER, "frozen": True,
        "captured_utc": datetime.now(UTC).isoformat(),
        "scope": "Closed completed V selection: current U targets and unchanged historical U manifest, 29 named completed P8 deltas, terminal Guard and three Grok DIAG records, four named P6 records, and exactly three named wf tools. The running financial32 diagnostic and other after-cut work are excluded before log read/hash.",
        "boundary": {"source_before": before, "source_after": after, "primary": PRIMARY, "review_sha256": REVIEW_SHA, "prior_U_sha256": U_SHA, "prior_U_unchanged": True},
        "source_publication_contract": contracts, "workflow_pins": WF,
        "rows": rows, "selected_candidate_targets": len(selected), "excluded": excluded,
        "inherited_U_exclusions_historical": prior["excluded"],
        "inherited_T_exclusions_historical": prior["inherited_T_exclusions_historical"],
        "terminal_labels": terminal, "foreign_scope": prior["foreign_scope"],
        "deferred": [{"path": "cache/integration/diagnostics/" + RISK_LABEL, "reason": "not a completed selected record at cut", "process_observation": risk}, {"path": "any other after-selection work", "reason": "outside the closed completed cut"}],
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
    print(json.dumps({"manifest": str(MANIFEST), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "rows": len(rows), "proof_targets_including_manifest": len(rows) + 1, "excluded": excluded, "prior_U_unchanged": True, "source_before": before, "source_after": after, "deferred_risk": risk}))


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
