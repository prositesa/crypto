"""Claim ONLY adopted SAME-R11 initial guard scope after actual final G0 publication.

Root-reviewed cache helper. No product imports/tests/commit/sync/router actions.
All three existing shared files are backed up and immediately reread before writes.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
MEMORY = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
PREFIX = ".cache/p4-impl/R11/resume-20261019/"
ADOPTION = {
    "path": PREFIX + "next-guard-source-root-adoption-v1.json",
    "sha256": "2ecc60e5dd7a5e479acd754c6384f8d755424d6948da6f65563fc0a153d8dd3f",
}
VERIFIER_SHA = "233724d49adc79d48ac02adb59d8b8a8c03fabc1a80668fa26e7ed26c92144e4"
GATE_HEAD = "15cd63c483aa5b4d8d368351f56619fc9e5c1838"
HANDOFF = "docs/HANDOFF.md"
SOURCE_FIVE = (
    "src/trader_domain/paper_config.py",
    "src/trader/risk/paper_config.py",
    "src/trader/admin/ctl/virtual_account.py",
    "tests/unit/risk/test_paper_config_source.py",
    "tests/unit/ctl/test_paper_config_wiring.py",
)
MARKER = "ACTIVE SAME R11 initial owned guard-source exact6source5test claim"
BOARD_START = b"FINITE enum-repaired configured-risk projection ACCEPTED/Codex01a15a21:"
SAVED = {}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def regular(path):
    assert path.is_absolute() and path.resolve(strict=True) == path.absolute()
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    return path


def saved(path, digest=None):
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    assert path.is_relative_to(ROOT)
    raw = regular(path).read_bytes()
    if digest is not None:
        assert sha(raw) == digest, str(path)
    if path in SAVED:
        assert SAVED[path] == raw, str(path)
    SAVED[path] = raw
    return raw


def referenced(row):
    raw = saved(row["path"], row["sha256"])
    if "bytes" in row:
        assert len(raw) == row["bytes"]
    return json.loads(raw)


def git(*args):
    return (
        subprocess.check_output(["git", "-c", "core.fsmonitor=false", *args], cwd=ROOT)
        .decode()
        .strip()
    )


def proof_rows(proof, expected_head):
    assert proof["schema"] == "explicit-checkpoint-publication-v1"
    assert proof["helper_sha256"] == VERIFIER_SHA
    assert proof["allExact"] is True and proof["error"] is None
    assert proof["referenceHeads"]["main"] == expected_head
    state = proof["referenceHeads"]["sync-state"]
    assert type(state) is str and len(state) == 40 and all(c in "0123456789abcdef" for c in state)
    assert type(proof["objects"]) is list and 1 <= len(proof["objects"]) <= 64
    rows = {}
    for row in proof["objects"]:
        assert row["exact"] is row["localUnchanged"] is True and row["errors"] == []
        assert row["localBefore"] == row["localAfter"] == row["remoteBlob"]
        item = row["input"]
        assert set(item) == {"localPath", "referenceKind", "gitPath"}
        assert item["referenceKind"] in {"main", "sync-state"}
        assert (
            row["pinnedGitObject"]
            == proof["referenceHeads"][item["referenceKind"]] + ":" + item["gitPath"]
        )
        key = (item["referenceKind"], item["gitPath"])
        assert key not in rows
        rows[key] = row
    return rows


def validate_g0(adoption, current_head, final_proof_sha, shared_paths):
    g0 = adoption["g0"]
    assert final_proof_sha == g0["finalCurrentPublication"]["sha256"]
    acceptance = referenced(g0["acceptance"])
    freeze = referenced(g0["gateFreeze"])
    summary = referenced(g0["bulkSummary"])
    checkpoint = referenced(g0["lateCheckpoint"])
    final_proof = referenced(g0["finalCurrentPublication"])
    assert acceptance["schema"] == "same-r11-risk-projection-enum-repaired-full-gate-review-v3"
    assert (
        acceptance["gateLedgerAccepted"]
        is acceptance["configuredRiskModelProjectionAccepted"]
        is True
    )
    assert acceptance["wholeR11Accepted"] is acceptance["entryAccepted"] is False
    assert (
        acceptance["feeSourceAccepted"]
        is acceptance["current18PRiskConfigurationAccepted"]
        is False
    )
    assert acceptance["head"] == freeze["head"] == GATE_HEAD
    assert acceptance["fullFreeze"] == g0["gateFreeze"]
    assert len(freeze["files"]) == 945
    assert (
        checkpoint["schema"]
        == "same-r11-enum-repaired-risk-projection-fullgate-publication-checkpoint-v1"
    )
    assert checkpoint["acceptance_sha256"] == g0["acceptance"]["sha256"]
    assert checkpoint["acceptedGateFreezeSha256"] == g0["gateFreeze"]["sha256"]
    assert checkpoint["acceptedGateHead"] == checkpoint["bulkOriginMain"] == GATE_HEAD
    assert (
        checkpoint["finiteProjectionAccepted"]
        is checkpoint["bulkSelectedPublicationComplete"]
        is True
    )
    assert checkpoint["wholeR11Accepted"] is checkpoint["entryAccepted"] is False
    assert (
        checkpoint["all944NonHandoffUnchanged"] is checkpoint["lateHandoffOnlyCheckpoint"] is True
    )
    assert checkpoint["bulkPublicationSummary"]["sha256"] == g0["bulkSummary"]["sha256"]
    assert (
        checkpoint["currentLateBookkeepingPublicationProof"]["path"]
        == g0["finalCurrentPublication"]["path"]
    )
    assert checkpoint["currentLateBookkeepingPublicationProof"]["status"] == "PendingAtWrite"
    assert summary["schema"] == "same-r11-risk-projection-selected-bulk-publication-summary-v1"
    assert summary["allExact"] is True and summary["originMain"] == GATE_HEAD
    assert summary["gateFreezeSha256"] == g0["gateFreeze"]["sha256"]
    assert summary["acceptanceSha256"] == g0["acceptance"]["sha256"]
    assert summary["finalSmallProofPath"] == g0["finalCurrentPublication"]["path"]
    expected_proof_paths = {
        PREFIX + "next-risk-projection-publication-bulk-part-" + part + "-proof-v3.json"
        for part in "abcdef"
    }
    assert (
        len(summary["proofRefs"]) == 6
        and {row["path"] for row in summary["proofRefs"]} == expected_proof_paths
    )
    coverage, checks = {}, 0
    for ref in summary["proofRefs"]:
        rows = proof_rows(referenced(ref), GATE_HEAD)
        assert not set(coverage) & set(rows)
        coverage.update(rows)
        checks += len(rows)
    assert summary["rowChecks"] == checks and summary["uniqueFiles"] == len(coverage)
    for key in ("acceptance", "gateFreeze"):
        ref = g0[key]
        row = coverage[("sync-state", ref["path"][1:])]
        assert row["remoteBlob"]["sha256"] == ref["sha256"]
    shared_records = {Path(row["path"]): row for row in checkpoint["files"]}
    assert set(shared_records) == set(shared_paths) and len(checkpoint["files"]) == 3
    assert summary["priorHandoffSha256"] == shared_records[shared_paths[0]]["before"]
    assert summary["priorMemorySha256"] == {
        p.name: shared_records[p]["before"] for p in shared_paths[1:]
    }
    final_rows = proof_rows(final_proof, current_head)
    expected = {("main", name): ROOT / name for name in (*SOURCE_FIVE, HANDOFF)}
    expected.update({("sync-state", "claude-memory/" + p.name): p for p in shared_paths[1:]})
    for ref in (*summary["proofRefs"], g0["bulkSummary"], g0["lateCheckpoint"]):
        expected[("sync-state", ref["path"][1:])] = ROOT / ref["path"]
    assert len(expected) == len(final_rows) == 16 and set(expected) == set(final_rows)
    current = {}
    for key, path in expected.items():
        row = final_rows[key]
        assert Path(row["input"]["localPath"]) == path
        raw = regular(path).read_bytes()
        assert {"bytes": len(raw), "sha256": sha(raw)} == row["localAfter"], str(path)
        current[path] = raw
    for name in SOURCE_FIVE:
        assert final_rows[("main", name)]["localAfter"] == freeze["files"][name]
    for path in shared_paths:
        assert sha(current[path]) == shared_records[path]["after"]
    assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == current_head
    assert not git("status", "--porcelain")
    assert set(git("diff", "--name-only", GATE_HEAD, current_head).splitlines()) == {HANDOFF}
    assert set(git("ls-files", "-z").split("\0")) - {""} == set(freeze["files"])
    return acceptance, summary, current


def note_text(stamp, adoption, acceptance, summary, final_proof_sha):
    scope = adoption["scope"]
    lines = [
        f"- {MARKER} {stamp}; win-naji/main/Codex01a15a21, SAME sequential unfinishedR11.",
        f"  Prior finite configured-model G0 ACCEPTED: actual gate15cd/run0002 {acceptance['counts']['pytest-A']['passed']}PASS/A",
        f"  and {acceptance['counts']['pytest-B']['passed']}PASS/B exactknownledger; sourcefreezeafa8/reader74e acceptancec1ed.",
        f"  Actual bulk{summary['rowChecks']}checks/{summary['uniqueFiles']}unique at15cd plus FINAL16current proof {final_proof_sha}",
        "  allExact at preclaimcurrentHEAD. Finalproof covers actual currentHF/SAME2/source5/meta;",
        "  this NEW claim is later bookkeeping and is not claimed already in that earlier proof.",
        "  ROOT design adoption2ecc60e5: option1 design1246e123/24fieldmap77cec86f/peerb6475320.",
        "  CLAIM EXACT6source/5test before any productwrite;8existingpreimages/3newabsent:",
        *["  SOURCE " + name for name in scope["sourcePaths"]],
        *["  TEST " + name for name in scope["testPaths"]],
        "  Canonical clarifications remain in next-guard-source-root-adoption-v1.json, not a new policy:",
        "  legacyDecimal CeilingView semantics/bytes/IDs untouched; exactnative5/2 applies only",
        "  new BandToleranceRule(min_bps,min_ticks) same-field union in BOTH wiremirrors.",
        "  Pin old actualCeilingView goldens before either upgrade; preserve every oldsample/ID.",
        "  All24 actualfieldorigins and complete canonical localprofile/hash literalEnumtokens are",
        "  explicit in adopted designs; domain trader.paper.offline-ceiling-profile/v1 is local",
        "  content/revision1, not sbox aggregate/key/store/config revision or human/exchange auth.",
        "  No invented setting/default, scalar band resolution, currentfee observation or ENTRY.",
        "  One genuine heldoriginal SystemClock localpublication bracket; retain hostUTC/basis.",
        "  Manual/structuralclock preserves oldhealthyRuntime; newguardUNAVAILABLE without authority.",
        "  Same private flatgenesis/config/profile/steps/canary and exactfinancialpredecessor;",
    ]
    lines.extend(
        [
            "  deepcopy/hash/GR1/validators offlock; SameRoot7/Book5/financialCAS/tinycallback-freeU.",
            "  Laterfinancialchange invalidates initialguard; historicalcapture/duplicate/close uses",
            "  retainedcopies without currentloader/registry/factories/clock; no reopen/restamp.",
            "  GR1 risk_ceilings.py remains READONLY/formulas/signatures/body unchanged.",
            "  NEXT commit THIS claim+normalSYNC0 BEFORE product edits; then reviewed exactclaimed",
            "  APIs/candidates with8preimages/newinventory, meaningful native/legacy/race tests,",
            "  authoritative gate/readback and boundedpublication. No freshchecks claimed here.",
            "  FullR11/ENTRY/effective18P/FeeSource/feeage/recheck/durability/LIVE INCOMPLETE;",
            "  actual same-loop posthealthygenesis signingnegative/exactpositiveABA remain DEBT.",
            "  No newlane/branch/worktree/memory/routerdeploy. Current G0 text and oldRED proofs preserved.",
            "",
            "",
        ]
    )
    return "\n".join(lines).encode("utf-8")


def write_exclusive(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    assert path.read_bytes() == raw


def atomic_shared(path, old, new):
    assert path.read_bytes() == old, "concurrent shared update before temporary write"
    temporary = path.with_name(path.name + ".checkpoint-" + uuid.uuid4().hex + ".tmp")
    write_exclusive(temporary, new)
    try:
        assert path.read_bytes() == old, "concurrent shared update immediately before replace"
        os.replace(temporary, path)
        assert path.read_bytes() == new
    finally:
        if temporary.exists():
            temporary.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current-head", required=True)
    parser.add_argument("--final-proof-sha", required=True)
    parser.add_argument("--self-sha", required=True)
    parser.add_argument("--expected-handoff-sha", required=True)
    parser.add_argument("--expected-memory-index-sha", required=True)
    parser.add_argument("--expected-project-note-sha", required=True)
    args = parser.parse_args()
    saved(Path(__file__), args.self_sha)
    adoption = referenced(ADOPTION)
    assert adoption["schema"] == "same-r11-next-initial-guard-source-root-design-adoption-v1"
    assert adoption["head"] == args.current_head
    assert adoption["productSourceWritten"] is adoption["newClaimActive"] is False
    assert (
        adoption["adoptedDesign"]["sha256"]
        == "1246e12398d844d6a8d798f7cbe94801695bc87176db74774d6d31badfedcb12"
    )
    assert (
        adoption["independentDesignReview"]["sha256"]
        == "b64753200a3d67b2137220fa0d3bc89540c70ae65e981c0334a5e400c4fd9ff6"
    )
    design = referenced(adoption["adoptedDesign"])
    referenced(adoption["detailedFieldMap"])
    referenced(adoption["independentDesignReview"])
    scope = adoption["scope"]
    assert scope["sourceCount"] == len(scope["sourcePaths"]) == 6
    assert scope["testCount"] == len(scope["testPaths"]) == 5
    assert scope["existing8New3"] is True and scope["hiddenExtraPathsAllowed"] is False
    claimed = scope["sourcePaths"] + scope["testPaths"]
    assert len(set(claimed)) == 11
    for key in ("sourcePaths", "testPaths"):
        assert scope[key] == [
            name.removesuffix(" (NEW)") for name in design["exactOption1ClaimBeforeCode"][key]
        ]
    paths = [ROOT / HANDOFF, MEMORY / "MEMORY.md", MEMORY / "project_ai-trader-desktop.md"]
    acceptance, summary, current = validate_g0(
        adoption, args.current_head, args.final_proof_sha, paths
    )
    expected = [
        args.expected_handoff_sha,
        args.expected_memory_index_sha,
        args.expected_project_note_sha,
    ]
    originals = [current[path] for path in paths]
    assert [sha(raw) for raw in originals] == expected
    preimages = scope["currentPreimages"]
    assert {row["path"] for row in preimages} == set(claimed) and len(preimages) == 11
    for row in preimages:
        path = ROOT / row["path"]
        if row["kind"] == "NEW_EXPECTED_ABSENT":
            assert not path.exists() and not path.is_symlink()
        else:
            assert row["kind"] == "EXISTING"
            raw = regular(path).read_bytes()
            assert {"bytes": len(raw), "sha256": sha(raw)} == {
                "bytes": row["bytes"],
                "sha256": row["sha256"],
            }
    assert sum(row["kind"] == "NEW_EXPECTED_ABSENT" for row in preimages) == 3
    assert all(MARKER.encode() not in raw for raw in originals)
    receipt_path = HERE.parent / "next-guard-source-active-claim-v1.json"
    assert not receipt_path.exists()
    stamp = datetime.now(timezone.utc).isoformat()
    note = note_text(stamp, adoption, acceptance, summary, args.final_proof_sha)
    old = originals[0]
    assert old.count(b"\n## Now (") == 1
    position = old.index(b"\n", old.index(b"\n## Now (") + 1) + 1
    handoff = old[:position] + b"\n" + note + old[position:]
    boards = [
        line for line in handoff.splitlines(keepends=True) if line.startswith(b"| P4 chunk B ")
    ]
    assert len(boards) == 1 and boards[0].count(BOARD_START) == 1
    board = boards[0]
    start = board.index(BOARD_START)
    end = board.index(b" SAME R11:", start)
    clause = b"ACTIVE SAME initialguard6source5test/Codex01a15a21: priorfiniteG0 accepted+382bulk/16finalexact; rootdesign2ecc/1246+peerb647 adopted; source8existing/3new UNIMPLEMENTED; claimcommit+SYNC beforecode; legacyDecimal retained/newrule5and2 only; fullR11/ENTRY INCOMPLETE;"
    handoff = handoff.replace(board, board[:start] + clause + board[end:], 1)
    updates = [handoff]
    for raw in originals[1:]:
        position = raw.index(b"CURRENT ")
        prefix = f"CURRENT {stamp} SAME initialguard exact6source5test CLAIM; G0published; no productwrite beforeclaimcommit+SYNC.\n".encode()
        updates.append(raw[:position] + prefix + note + raw[position:])
    backup = HERE / ("before-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    backup.mkdir(exist_ok=False)
    records = []
    for i, (path, old, new) in enumerate(zip(paths, originals, updates, strict=True)):
        before_path = backup / (str(i) + "-" + path.name)
        write_exclusive(before_path, old)
        records.append(
            {"path": str(path), "before": sha(old), "after": sha(new), "backup": str(before_path)}
        )
    write_exclusive(backup / "manifest.json", (json.dumps(records, indent=2) + "\n").encode())
    assert all(path.read_bytes() == raw for path, raw in current.items())
    assert all(path.read_bytes() == raw for path, raw in SAVED.items())
    assert git("rev-parse", "HEAD") == args.current_head and not git("status", "--porcelain")
    completed = []
    try:
        for path, old, new in zip(paths, originals, updates, strict=True):
            assert all(
                p.read_bytes() == (updates[i] if i < len(completed) else originals[i])
                for i, p in enumerate(paths)
            )
            atomic_shared(path, old, new)
            completed.append(str(path))
            write_exclusive(
                backup / ("progress-" + str(len(completed)) + ".json"),
                (json.dumps({"completed": completed}) + "\n").encode(),
            )
    except BaseException as error:
        write_exclusive(
            backup / "failure.json",
            (
                json.dumps(
                    {
                        "completed": completed,
                        "errorType": type(error).__name__,
                        "manualRecoveryRequired": True,
                    }
                )
                + "\n"
            ).encode(),
        )
        raise
    assert all(path.read_bytes() == raw for path, raw in zip(paths, updates, strict=True))
    assert all(path.read_bytes() == raw for path, raw in current.items() if path not in paths)
    assert all(path.read_bytes() == raw for path, raw in SAVED.items())
    assert set(git("diff", "--name-only", "HEAD").splitlines()) == {HANDOFF}
    receipt = {
        "schema": "same-r11-initial-guard-source-active-claim-v1",
        "at": stamp,
        "headBeforeClaim": args.current_head,
        "assistant": "Codex01a15a21",
        "machine": "win-naji",
        "rootDesignAdoption": ADOPTION,
        "sourcePaths": scope["sourcePaths"],
        "testPaths": scope["testPaths"],
        "currentPreimages": preimages,
        "priorG0Evidence": adoption["g0"],
        "priorFinalCurrentProofSha256": args.final_proof_sha,
        "files": records,
        "backupDirectory": str(backup),
        "helper_sha256": args.self_sha,
        "actualProductSourceWritten": False,
        "guardImplementationAccepted": False,
        "wholeR11Accepted": False,
        "entryAccepted": False,
        "claimCommitAndSyncPending": True,
        "next": "root commit thisSAMEclaim+normalSYNC0 BEFORE product11paths; reviewed exactbounded API/candidates and oldgoldens beforeupgradingmirrors",
    }
    write_exclusive(receipt_path, (json.dumps(receipt, indent=2) + "\n").encode())
    print(
        json.dumps(
            {
                "receipt": str(receipt_path),
                "sha256": sha(receipt_path.read_bytes()),
                "actualProductSourceWritten": False,
                "claimCommitAndSyncPending": True,
            }
        )
    )


if __name__ == "__main__":
    main()
