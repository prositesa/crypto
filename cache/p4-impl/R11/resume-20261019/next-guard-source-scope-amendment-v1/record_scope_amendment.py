"""Amend SAME initial-guard claim by exactly the observed config constructor ABI seam.
No product imports, edits, tests, Git writes or sync. Preserve shared originals first.
"""
import argparse
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
PREFIX = ".cache/p4-impl/R11/resume-20261019/"
OLD_HELPER = ROOT / (PREFIX + "post-risk-projection-guard-source-claim-helper-v1/record_claim_final.py")
import hashlib
assert hashlib.sha256(OLD_HELPER.read_bytes()).hexdigest() == "8185ce9cc6d303e7b99dccc31aed1caebbd9559c938165bae5a8f22672315e9b"
spec = importlib.util.spec_from_file_location("prior_claim_util", OLD_HELPER)
assert spec is not None and spec.loader is not None
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
assert u.ROOT == ROOT
HEAD = "d5ea762dde5e38af351b38a46b2de4171c5e0478"
EXTRA = "src/trader/risk/paper_config.py"
EXTRA_SHA = "3e032f5b80d9d8744fb8f78d31b2b2a60270a2df8117160b7c274907e29684dd"
CLAIM = {"path": PREFIX + "next-guard-source-active-claim-v1.json", "sha256": "3a45074a99c76155c8ca07b1394ca07d83885362cddc1e04c34dfba8a3be078c"}
FREEZE = {"path": PREFIX + "next-guard-source-claim-freeze-v1.json", "sha256": "f70e3488b41d02f365a98d64794b2ab7ba33914c05a81bd8ab72c41748f3fe7c"}
PRESERVE = {"path": PREFIX + "next-guard-source-claim-preservation-v1.json", "sha256": "8fa3c64191aea84a064723d77d52accbe9bf4d032c363989c17f345dcb5c903c"}
MARKER = "ACTIVE SAME R11 initialguard scope7source5test constructor-preservation amendment"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-sha", required=True)
    args = parser.parse_args()
    u.saved(Path(__file__), args.self_sha)
    claim, freeze, preserve = (u.referenced(x) for x in (CLAIM, FREEZE, PRESERVE))
    assert claim["schema"] == "same-r11-initial-guard-source-active-claim-v1"
    assert claim["assistant"] == "Codex01a15a21" and claim["machine"] == "win-naji"
    assert claim["actualProductSourceWritten"] is claim["guardImplementationAccepted"] is False
    assert freeze["head"] == preserve["head"] == HEAD
    assert preserve["normalSyncObservedExit"] == 0 and preserve["workingTreeClean"] is True
    assert u.git("rev-parse", "HEAD") == u.git("rev-parse", "origin/main") == HEAD
    assert not u.git("status", "--porcelain")
    files = freeze["files"]
    assert len(files) == 945
    assert set(u.git("ls-files", "-z").split("\0")) - {""} == set(files)
    for name, row in files.items():
        raw = u.saved(name, row["sha256"])
        assert len(raw) == row["bytes"]
    assert files[EXTRA] == {"bytes": 65784, "sha256": EXTRA_SHA}
    extra_raw = u.saved(EXTRA, EXTRA_SHA)
    assert b"owned = shells.virtual(virtual.receipt, state)" in extra_raw
    assert extra_raw.count(b"Callable[[VirtualGenesisReceipt, _ConfigState], _OwnedVirtual]") == 2
    sources = claim["sourcePaths"] + [EXTRA]
    tests = claim["testPaths"]
    assert len(sources) == 7 and len(tests) == 5 and len(set(sources + tests)) == 12
    preimages = claim["currentPreimages"] + [{"path": EXTRA, "kind": "EXISTING", **files[EXTRA]}]
    for row in preimages:
        target = ROOT / row["path"]
        if row["kind"] == "NEW_EXPECTED_ABSENT":
            assert not target.exists() and not target.is_symlink() and not target.is_junction()
        else:
            assert row["kind"] == "EXISTING"
            raw = u.saved(row["path"], row["sha256"])
            assert len(raw) == row["bytes"]
            backup = PREFIX + "next-guard-source-root-preimages-v1/" + row["path"]
            assert u.saved(backup, row["sha256"]) == raw
    assert sum(x["kind"] == "EXISTING" for x in preimages) == 9
    paths = [ROOT / "docs/HANDOFF.md", u.MEMORY / "MEMORY.md", u.MEMORY / "project_ai-trader-desktop.md"]
    old = [u.regular(p).read_bytes() for p in paths]
    assert [u.sha(x) for x in old] == [r["after"] for r in claim["files"]]
    assert all(MARKER.encode() not in raw for raw in old)
    receipt_path = HERE.parent / "next-guard-source-scope-amendment-v1.json"
    assert not receipt_path.exists()
    stamp = datetime.now(timezone.utc).isoformat()
    note = (f"- {MARKER} {stamp}; win-naji/main/Codex01a15a21, SAME claim.\n"
        "  Before any productwrite, peer/root source audit found existing paper_config._install_state\n"
        "  rewraps _OwnedVirtual via retained TWO-argument _Shells.virtual and constructor cast.\n"
        "  Required guard child would otherwise be lost on configuration publication/close.\n"
        "  EXACT scope now7source/5test: priorclaim3a45074a11paths PLUS ONLY existing\n"
        "  src/trader/risk/paper_config.py, SHA3e032f5b80d9d8744fb8f78d31b2b2a60270a2df8117160b7c274907e29684dd.\n"
        "  Its original65784B is preserved with the other8 originals; new3 remainabsent.\n"
        "  Extend both constructor Callable annotations by required guard-state type and pass\n"
        "  virtual.guard unchanged in _install_state. No default/reset/sidecar workaround.\n"
        "  Root7/Book5, configLoad12/sevenownerfields, oldformula/policy remain unchanged.\n"
        "  Guard currentavailability still requires active originalconfig and exactfinancial\n"
        "  predecessor; configclose preserves historicalchild without restamp/reopen/authority.\n"
        "  Originaldesign2ecc/1246 and claim3a45/freezeF70/preservation8fa3 remain immutable;\n"
        "  this explicit narrow ABI amendment supersedes their6source scope only.\n"
        "  G0 gate/acceptance/publication remain accepted only at their recorded historicalepoch.\n"
        "  NEXT commit this scope amendment+normalSYNC0 BEFORE any of12 productpaths;\n"
        "  then rootfreeze reviewed APIs/cachecandidates and run meaningful checks+fullgate.\n"
        "  No productwrites/tests executed by this helper; guard/R11/ENTRY/LIVE UNACCEPTED.\n\n\n").encode()
    pos = old[0].index(b"\n", old[0].index(b"\n## Now (") + 1) + 1
    handoff = old[0][:pos] + b"\n" + note + old[0][pos:]
    boards = [x for x in handoff.splitlines(keepends=True) if x.startswith(b"| P4 chunk B ")]
    assert len(boards) == 1
    board = boards[0]
    before = b"ACTIVE SAME initialguard6source5test/Codex01a15a21: priorfiniteG0 accepted+382bulk/16finalexact; rootdesign2ecc/1246+peerb647 adopted; source8existing/3new UNIMPLEMENTED; claimcommit+SYNC beforecode;"
    after = b"ACTIVE SAME initialguard7source5test/Codex01a15a21: priorfiniteG0 accepted+382bulk/16finalexact; rootdesign2ecc/1246+peerb647 adopted; explicit configconstructor-preservation scopeamendment, source9existing/3new UNIMPLEMENTED; amendmentcommit+SYNC beforecode;"
    assert board.count(before) == 1
    handoff = handoff.replace(board, board.replace(before, after, 1), 1)
    updates = [handoff]
    for raw in old[1:]:
        pos = raw.index(b"CURRENT ")
        current = f"CURRENT {stamp} SAME initialguard exact7source5test claim amendment; preserve guard through configconstructor; beforecodecommit+SYNC.\n".encode()
        updates.append(raw[:pos] + current + note + raw[pos:])
    backup = HERE / ("before-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    backup.mkdir(exist_ok=False)
    records = []
    for i, (p, before_raw, after_raw) in enumerate(zip(paths, old, updates, strict=True)):
        out = backup / (str(i) + "-" + p.name)
        u.write_exclusive(out, before_raw)
        records.append({"path": str(p), "before": u.sha(before_raw), "after": u.sha(after_raw), "backup": str(out)})
    u.write_exclusive(backup / "manifest.json", (json.dumps(records, indent=2) + "\n").encode())
    assert all(p.read_bytes() == raw for p, raw in u.SAVED.items())
    assert all(p.read_bytes() == raw for p, raw in zip(paths, old, strict=True))
    assert u.git("rev-parse", "HEAD") == HEAD and not u.git("status", "--porcelain")
    completed = []
    try:
        for p, before_raw, after_raw in zip(paths, old, updates, strict=True):
            assert all(q.read_bytes() == (updates[i] if i < len(completed) else old[i]) for i, q in enumerate(paths))
            u.atomic_shared(p, before_raw, after_raw)
            completed.append(str(p))
            u.write_exclusive(backup / ("progress-" + str(len(completed)) + ".json"), (json.dumps({"completed": completed}) + "\n").encode())
    except BaseException as error:
        u.write_exclusive(backup / "failure.json", (json.dumps({"completed": completed, "errorType": type(error).__name__, "manualRecoveryRequired": True}) + "\n").encode())
        raise
    assert all(p.read_bytes() == raw for p, raw in zip(paths, updates, strict=True))
    assert all(p.read_bytes() == raw for p, raw in u.SAVED.items() if p not in paths)
    assert set(u.git("diff", "--name-only", "HEAD").splitlines()) == {"docs/HANDOFF.md"}
    receipt = {"schema": "same-r11-initial-guard-source-scope-amendment-v1", "at": stamp,
        "headBeforeAmendment": HEAD, "assistant": "Codex01a15a21", "machine": "win-naji",
        "priorClaim": CLAIM, "priorFreeze": FREEZE, "priorPreservation": PRESERVE,
        "sourcePaths": sources, "testPaths": tests, "currentPreimages": preimages,
        "addedOnlyPath": EXTRA, "reason": "required third _OwnedVirtual guard child must survive config rewrap; no default/reset workaround",
        "allowedExistingConfigChanges": ["_Shells.virtual required third typed argument", "owner constructor cast required third typed argument", "_install_state forwards existing virtual.guard"],
        "files": records, "backupDirectory": str(backup), "helper_sha256": args.self_sha,
        "all944NonHandoffTrackedUnchanged": True, "actualProductSourceWritten": False,
        "guardImplementationAccepted": False, "wholeR11Accepted": False, "entryAccepted": False,
        "amendmentCommitAndSyncPending": True}
    u.write_exclusive(receipt_path, (json.dumps(receipt, indent=2) + "\n").encode())
    print(json.dumps({"receipt": str(receipt_path), "sha256": u.sha(receipt_path.read_bytes()), "actualProductSourceWritten": False, "amendmentCommitAndSyncPending": True}))

if __name__ == "__main__":
    main()
