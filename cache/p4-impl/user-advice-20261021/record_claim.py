"""Claim existing user risk-review work without changing product behavior."""
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import argparse
ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
OLD = ROOT / ".cache/p4-impl/R11/resume-20261019/post-risk-projection-guard-source-claim-helper-v1/record_claim_final.py"
assert hashlib.sha256(OLD.read_bytes()).hexdigest() == "8185ce9cc6d303e7b99dccc31aed1caebbd9559c938165bae5a8f22672315e9b"
spec = importlib.util.spec_from_file_location("old_claim_utils", OLD)
assert spec and spec.loader
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
HEAD = "ce13201c75d08d22ef4b1371c501d69038cc62aa"
MARKER = "ACTIVE SAME user risk-and-complexity review 2026-10-21"
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-sha", required=True)
    args = parser.parse_args()
    u.saved(Path(__file__), args.self_sha)
    freeze = u.referenced({"path": ".cache/p4-impl/R11/resume-20261019/next-guard-source-claim-freeze-v2.json", "sha256": "5d55ef267d21795cc66749b26be9a3cefef6b567ca207c27a18ae29286091f1f"})
    assert u.git("rev-parse", "HEAD") == u.git("rev-parse", "origin/main") == freeze["head"] == HEAD
    assert not u.git("status", "--porcelain")
    for name, row in freeze["files"].items():
        assert len(u.saved(name, row["sha256"])) == row["bytes"]
    pins = json.loads((HERE / "claim-preimages.json").read_bytes())
    assert pins["head"] == HEAD and len(pins["paths"]) == 4
    for row in pins["paths"]:
        raw = u.saved(row["path"], row["sha256"])
        assert raw == u.saved(HERE / "preimages" / row["path"], row["sha256"])
    paths = [ROOT / "docs/HANDOFF.md", u.MEMORY / "MEMORY.md", u.MEMORY / "project_ai-trader-desktop.md"]
    old = [u.regular(p).read_bytes() for p in paths]
    expected = ["a01fd6e1415118012f3860e382eb3d14fef79edc27778e0f134b063c6a5fb3e5", "ee08685501378cb7b8f5499e3d2f837346ae2a2b0f6714700814026b17125c4c", "a294f59786c8b16aa36ddd7a3658b3c38902c8f861ca86335c57468aa0b40d9e"]
    assert [u.sha(x) for x in old] == expected
    assert all(MARKER.encode() not in x for x in old)
    stamp = datetime.now(timezone.utc).isoformat()
    note = (f"- {MARKER}; claimed {stamp}, win-naji/main/Codex01a15a21, SAME task.\n"
        "  User asks verify supplied risk/remedy list and apply valid improvements to existing\n"
        "  build and future phases. Reuse179-map; inspect actual code, primary-source facts,\n"
        "  consolidate duplicates and reject unsafe/contradictory fixes, no completion bydocs.\n"
        "  Exact existing4path scope before edits: src/trader_domain/brain_ensemble.py,\n"
        "  tests/unit/brain/test_ensemble.py, docs/spec/readme-answers.md,\n"
        "  docs/spec/decision-quality-requirements-2026-10-19.md. Original4 preserved in\n"
        "  .cache/p4-impl/user-advice-20261021/preimages/ with immutable claim-preimages.\n"
        "  Concrete observed defect: valid same-pack PORTFOLIO advice dropped from outcome\n"
        "  votes/audit at discussion_outcome1322. Minimal retention fix+meaningful regression;\n"
        "  preserve Quorum3/C22, moderator action and independent RiskEngine authority.\n"
        "  Clarify development-sync is not runtime dependency; AI cannot loosen hardlimits;\n"
        "  one-press GO LIVE/automatic bounded ladder existing decisions remain; no activity\n"
        "  quota, new arbitrary thresholds/cadence, new execution gateway or phase waiver.\n"
        "  Guard7source5test claim ce132 remains ACTIVE/cachecandidates only, source unmodified;\n"
        "  API42456a81/25a3v2 frozen, legacywire5 reviewed645d/static3d55/preupgrade801749.\n"
        "  Common guard test not written; native/core cache implementation continues.\n"
        "  NEXT claimcommit+normalSYNC0, finish exhaustive existing/future evidence map,\n"
        "  demonstrate old Portfolio omission RED then actualminimalrepair+focusedchecks;\n"
        "  samecommit records user's decision and corrected implementation obligations.\n"
        "  Guard/fullR11/ENTRY/LIVE remain UNACCEPTED. No newlane/worktree/memory/routerdeploy.\n\n\n").encode()
    pos = old[0].index(b"\n", old[0].index(b"\n## Now (") + 1) + 1
    handoff = old[0][:pos] + b"\n" + note + old[0][pos:]
    boards = [line for line in handoff.splitlines(keepends=True) if line.startswith(b"| P4 chunk B ")]
    assert len(boards) == 1
    board = boards[0]
    before = b"ACTIVE SAME initialguard7source5test/Codex01a15a21:"
    assert board.count(before) == 1
    handoff = handoff.replace(board, board.replace(before, b"ACTIVE SAME user-risk-review4existingpaths +initialguard7source5test/Codex01a15a21:", 1), 1)
    updates = [handoff]
    for raw in old[1:]:
        pos = raw.index(b"CURRENT ")
        updates.append(raw[:pos] + f"CURRENT {stamp} SAME user-risk/complexity audit+Portfolio retention4pathclaim; guardcache continues.\n".encode() + note + raw[pos:])
    backup = HERE / ("claim-before-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    backup.mkdir(exist_ok=False)
    records = []
    for i, (p, before_raw, after_raw) in enumerate(zip(paths, old, updates, strict=True)):
        out = backup / (str(i) + "-" + p.name)
        u.write_exclusive(out, before_raw)
        records.append({"path": str(p), "before": u.sha(before_raw), "after": u.sha(after_raw), "backup": str(out)})
    u.write_exclusive(backup / "manifest.json", (json.dumps(records, indent=2) + "\n").encode())
    assert all(p.read_bytes() == raw for p, raw in u.SAVED.items())
    assert all(p.read_bytes() == raw for p, raw in zip(paths, old, strict=True))
    assert not u.git("status", "--porcelain")
    completed = []
    try:
        for p, before_raw, after_raw in zip(paths, old, updates, strict=True):
            assert all(q.read_bytes() == (updates[i] if i < len(completed) else old[i]) for i, q in enumerate(paths))
            u.atomic_shared(p, before_raw, after_raw)
            completed.append(str(p))
            u.write_exclusive(backup / ("progress-" + str(len(completed)) + ".json"), (json.dumps({"completed": completed}) + "\n").encode())
    except BaseException as exc:
        u.write_exclusive(backup / "failure.json", (json.dumps({"completed": completed, "errorType": type(exc).__name__, "manualRecoveryRequired": True}) + "\n").encode())
        raise
    assert all(p.read_bytes() == raw for p, raw in zip(paths, updates, strict=True))
    assert all(p.read_bytes() == raw for p, raw in u.SAVED.items() if p not in paths)
    assert set(u.git("diff", "--name-only").splitlines()) == {"docs/HANDOFF.md"}
    receipt = {"schema": "same-project-user-risk-review-active-claim-v1", "at": stamp, "headBeforeClaim": HEAD,
        "assistant": "Codex01a15a21", "machine": "win-naji", "paths": pins["paths"], "files": records,
        "guardClaimStillActive": True, "productWritten": False, "claimCommitAndSyncPending": True, "helper_sha256": args.self_sha}
    out = HERE / "active-claim.json"
    u.write_exclusive(out, (json.dumps(receipt, indent=2) + "\n").encode())
    print(json.dumps({"receipt": str(out), "sha256": u.sha(out.read_bytes()), "productWritten": False}))
if __name__ == "__main__":
    main()
