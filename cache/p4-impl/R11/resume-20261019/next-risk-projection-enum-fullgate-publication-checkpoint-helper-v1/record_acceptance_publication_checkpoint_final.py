"""Record a successful finite projection acceptance in existing HANDOFF and SAME memory.

Root execution only AFTER actual gate and reviewed reader success. No product imports,
tests, source edits, commit, sync or deployment. All three backups precede shared writes.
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
EXPECTED_HEAD = "15cd63c483aa5b4d8d368351f56619fc9e5c1838"
FREEZE_NAME = "next-risk-projection-full-gate-freeze-v2.json"
FREEZE_SHA = "afa8b8e80d6a5d2d0cd33c653eba3d41c030581781df0a151a94c8b265d8d3a3"
FINITE_NAME = "next-risk-projection-enum-finite-checkpoint-v1.json"
FINITE_SHA = "4cde9e81eed3a7a1b59f110da55c6f24eef1fc78bc9ac9ae12eb9aa4be6f0d05"
READER_SHA = "74e8209d480c88be37b138e33981b967ff1fd8d3b5df56bf31920036149e18b4"
MARKER = "ACTIVE SAME R11 enum-repaired riskprojection acceptance and bulk-publication checkpoint"
FINAL_SMALL_PROOF = ".cache/p4-impl/R11/resume-20261019/next-risk-projection-final-current-publication-proof-v2.json"
NEXT_DESIGN = (
    ".cache/p4-impl/R11/resume-20261019/post-risk-projection-next-integration-proposal-v1.json"
)
NEXT_DESIGN_SHA = "76af21e4ddee637c4c533520838fef7143819748e732214061580b37e71e1a55"
BOARD_START = b"ACTIVE SAME enum-origin repair2APPLIED/Codex01a15a21:"
HANDOFF = "docs/HANDOFF.md"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def regular(path):
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    assert path.resolve(strict=True) == path.absolute()
    return path


def project_input(path, digest):
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    assert path.is_relative_to(ROOT)
    raw = regular(path).read_bytes()
    assert sha(raw) == digest
    return path, raw, json.loads(raw)


def git(*args):
    return (
        subprocess.check_output(["git", "-c", "core.fsmonitor=false", *args], cwd=ROOT)
        .decode()
        .strip()
    )


def current_freeze(freeze):
    assert freeze["head"] == EXPECTED_HEAD and freeze["count"] == 945
    assert len(freeze["files"]) == 945
    assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == EXPECTED_HEAD
    assert git("status", "--porcelain") == ""
    assert set(git("ls-files", "-z").split("\0")) - {""} == set(freeze["files"])
    for name, meta in freeze["files"].items():
        raw = regular(ROOT / name).read_bytes()
        assert {"bytes": len(raw), "sha256": sha(raw)} == meta, name


def note_text(accepted, finite, publication, stamp, receipt_sha, publication_sha):
    counts = accepted["counts"]
    assert set(counts) == {"pytest-A", "pytest-B"}
    rows = []
    for leg in ("pytest-A", "pytest-B"):
        row = counts[leg]
        assert set(row) == {"passed", "collect", "failed", "skipped"}
        assert all(type(value) is int and value >= 0 for value in row.values())
        assert row["passed"] > 0
        rows.append(
            f"  {leg}: {row['passed']}PASS/{row['collect']}knowncollect/{row['failed']}knownfail/{row['skipped']}knownskip."
        )
    common, native = accepted["actualFreshCommonCaseIds"], accepted["actualFreshNativeCaseIds"]
    assert common and native and len(set(common)) == len(common) and len(set(native)) == len(native)
    assert accepted["actualAdditionalPassesEachLeg"] == len(common) + len(native)
    lines = [
        f"- {MARKER} {stamp}; win-naji/main/Codex01a15a21.",
        "  ENUM-REPAIRED configured RiskLimitSet/RiskMethod/eight-control projection ACCEPTED",
        "  only in its FINITE local configured-model custody scope. Actual authoritative",
        f"  R11-PAPER-RISK-PROJECTION/run0002 gate HEAD{EXPECTED_HEAD}/945freeze{FREEZE_SHA} GREEN/outer0.",
        *rows,
        "  Existing known ledger/locks/limits/mypy6/failure signatures/skips unchanged.",
        f"  Reviewed reader74e8209d successful acceptance {receipt_sha}; current945 exact.",
        f"  Actual collected ID additions vs accepted8d/23358 baseline: common{len(common)}/native{len(native)};",
        "  all old accepted IDs retained. Old unaccepted23434 is NOT the count baseline.",
        f"  Fresh actual finite Windows{finite['actualWindowsCases']}PASS/Linux{finite['actualLinuxCases']}PASS;",
        "  original run945ac4f/HF2de remain byte-exact; new gate includes ONLY explicit finite",
        "  checkpoint HANDOFF after-hash, source5 unchanged. No proof/XML artifact relabel.",
        "  ALL THREE current actual regressions: healthyACTIVE/HTTP1/open; owner attack fake0",
        "  REJECTED; ContractFamily.value+LimitOrdering.smaller and KeyClass.value+ActorKind.value",
        "  REJECTED/donor0. Actual configured HUMAN row positive; local metadata, no auth claim.",
        "  Historical aca/5866 run0001 GREEN23434/leg is FEATUREFALSE, never accepted:",
        "  genuine enum-origin1ff4 donor1+RuntimeACTIVE BOTH classes. RawGREEN/RED retained.",
        "  Earlier e534 donor1+ACTIVE, Linux540/1 test-scopeRED and Windows19dots/Proactor",
        "  raw4294967295/noPASS retained. Initial f954->b783 metadata-only191b and actual",
        "  a700/179 propertyrepair remain original epochs; current ac4f/33d enumrepair2 explicit.",
        "  Nativecc8/test7dc plus unchanged domainb607/risk3e032/common1748; no defaults/status/",
        "  limits/feeage or field-origin policy changes. Only named ActorKind/KeyClass ordinary",
        "  dispatch and ownvalueabsence; private enum/library/hierarchy rewrites excluded.",
        "  Load12/model/slot custody, held raw historical cloning, V13 dispatch/rawdict finalizer,",
        "  original7ownerfields/SameRoot7/Book5/financialCAS/tinyU/match[2]<cap_ns preserved.",
        "  Duplicate-first/stickyclose/historical activation stay; no current FeeSource/feeasof/",
        "  GuardFacts/Ceilings/effective18P/ENTRY or authenticated human/store history claimed.",
        f"  Bulk selected publication ALL EXACT at originmain{EXPECTED_HEAD}: {publication['rowChecks']}checks/",
        f"  {publication['uniqueFiles']}unique explicit paths; summary {publication_sha}.",
        "  That bulk proof covers accepted source/cache and PRIOR finite-checkpointHF/SAME2",
        "  after-hashes. Each proof's main/sync-state refs immutable; batch sync-state may differ.",
        "  THIS entry is a further late HANDOFF/SAME2 checkpoint AFTER that gate and bulk proof;",
        "  it is not claimed included in earlier proof or gate snapshots.",
        "  Final small CURRENT publication result record (PendingAtWrite):",
        f"  {FINAL_SMALL_PROOF}",
        "  NEXT commit this late HANDOFF+normalSYNC0; exact final small proof of currentHF/SAME2/",
        "  source5+bulkproofs/summary+thischeckpoint. Next work only after actual allExact result",
        "  exists; no endless late status-copy loop or claim current entry already published.",
        f"  Next DESIGNONLY/UNCLAIMED reference {NEXT_DESIGN} SHA{NEXT_DESIGN_SHA}.",
        "  Only after finalsmallproof, review COMPLETE offline CeilingView G1/G2 field-to-source",
        "  mapping and separate original PaperSteps/canary profile BEFORE any new4source/2test",
        "  claim. Actual Settings lacks fields; invent no defaults/feeasof/full18P/effectiveflow.",
        "  FullR11/ENTRY/effective18P/FeeSource/feeage/GuardFacts/CeilingSource/recheck/durability",
        "  INCOMPLETE. Same-loop postgenesis independent signingnegative/positiveABA DEBT.",
        "  No LIVE/routerdeploy; routerdrift5 existing. SAME checkout/claim/shared Claude memory.",
        "",
        "",
    ]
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


def validate_bulk_publication(
    summary, accepted_sha, accepted_path, accepted_raw, freeze, finite, originals
):
    assert summary["schema"] == "same-r11-risk-projection-selected-bulk-publication-summary-v1"
    assert summary["allExact"] is True and summary["originMain"] == EXPECTED_HEAD
    assert summary["gateFreezeSha256"] == FREEZE_SHA
    assert summary["acceptanceSha256"] == accepted_sha
    assert summary["priorHandoffSha256"] == freeze["files"][HANDOFF]["sha256"]
    memory_after = {
        Path(row["path"]).name: row["after"]
        for row in finite["files"]
        if Path(row["path"]).parent == MEMORY
    }
    assert summary["priorMemorySha256"] == memory_after
    assert summary["finalSmallProofPath"] == FINAL_SMALL_PROOF
    refs = summary["proofRefs"]
    assert type(refs) is list and refs and len({row["path"] for row in refs}) == len(refs)
    coverage, immutable, count = {}, [], 0
    for ref in refs:
        proof_path, raw, proof = project_input(ref["path"], ref["sha256"])
        immutable.append((proof_path, raw))
        assert proof["schema"] == "explicit-checkpoint-publication-v1"
        assert (
            proof["helper_sha256"]
            == "233724d49adc79d48ac02adb59d8b8a8c03fabc1a80668fa26e7ed26c92144e4"
        )
        assert proof["allExact"] is True and proof["error"] is None
        assert proof["referenceHeads"]["main"] == EXPECTED_HEAD
        state = proof["referenceHeads"]["sync-state"]
        assert (
            type(state) is str and len(state) == 40 and all(c in "0123456789abcdef" for c in state)
        )
        assert type(proof["objects"]) is list and proof["objects"]
        for row in proof["objects"]:
            assert row["exact"] is row["localUnchanged"] is True and row["errors"] == []
            assert row["localBefore"] == row["localAfter"] == row["remoteBlob"]
            item = row["input"]
            assert item["referenceKind"] in {"main", "sync-state"}
            assert (
                row["pinnedGitObject"]
                == proof["referenceHeads"][item["referenceKind"]] + ":" + item["gitPath"]
            )
            local = Path(item["localPath"])
            assert local.is_absolute()
            coverage.setdefault(local, []).append(row)
            count += 1
    assert summary["rowChecks"] == count and summary["uniqueFiles"] == len(coverage)
    required = []
    for name in (
        "src/trader_domain/paper_config.py",
        "src/trader/risk/paper_config.py",
        "src/trader/admin/ctl/virtual_account.py",
        "tests/unit/risk/test_paper_config_source.py",
        "tests/unit/ctl/test_paper_config_wiring.py",
        HANDOFF,
    ):
        required.append((ROOT / name, "main", name, freeze["files"][name]))
    for name, raw in zip(("MEMORY.md", "project_ai-trader-desktop.md"), originals[1:], strict=True):
        required.append(
            (
                MEMORY / name,
                "sync-state",
                "claude-memory/" + name,
                {"bytes": len(raw), "sha256": sha(raw)},
            )
        )
    assert accepted_path.is_relative_to(ROOT / ".cache")
    accepted_git_path = "cache/" + accepted_path.relative_to(ROOT / ".cache").as_posix()
    required.append(
        (
            accepted_path,
            "sync-state",
            accepted_git_path,
            {"bytes": len(accepted_raw), "sha256": accepted_sha},
        )
    )
    for local, kind, git_path, meta in required:
        assert any(
            row["input"]["referenceKind"] == kind
            and row["input"]["gitPath"] == git_path
            and row["remoteBlob"] == meta
            for row in coverage.get(local, [])
        ), str(local)
    return immutable


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--acceptance", required=True)
    parser.add_argument("--acceptance-sha", required=True)
    parser.add_argument("--self-sha", required=True)
    parser.add_argument("--publication-summary", required=True)
    parser.add_argument("--publication-summary-sha", required=True)
    args = parser.parse_args()
    assert EXPECTED_HEAD != "UNRESOLVED_AFTER_FRESH_FINITE_COMMIT", (
        "pending context draft; root must finalize exact actual pins"
    )
    own = regular(Path(__file__)).read_bytes()
    assert sha(own) == args.self_sha
    accepted_path, accepted_raw, accepted = project_input(args.acceptance, args.acceptance_sha)
    assert accepted["schema"] == "same-r11-risk-projection-enum-repaired-full-gate-review-v3"
    assert accepted["helper_sha256"] == READER_SHA
    assert (
        accepted["gateLedgerAccepted"] is accepted["configuredRiskModelProjectionAccepted"] is True
    )
    assert accepted["wholeR11Accepted"] is accepted["entryAccepted"] is False
    assert accepted["feeSourceAccepted"] is accepted["current18PRiskConfigurationAccepted"] is False
    assert accepted["current945BeforeAfterExact"] is accepted["oldCollectedIdsPreserved"] is True
    assert accepted["mypy6ExactlyKnown"] is True
    assert accepted["historical23434GateFeatureAccepted"] is False
    assert (
        accepted["preservedEnumOriginRed"]["sha256"]
        == "1ff4bbc0da2556f7e215b7c7ac233a262de98a11c53d27e8945ecd05e2e0f844"
    )
    assert (
        accepted["enumRepair"]["actualFreeze"]["sha256"]
        == "ac4f9e27003e4e99963a4bfa5ed2bae9158d23d2221ec15fb94ab2522a4117a2"
    )
    assert set(accepted["diagnostics"]) == {"owner", "property", "enum"}
    assert all(row["passed"] is True for row in accepted["diagnostics"].values())
    assert accepted["head"] == EXPECTED_HEAD
    assert accepted["fullFreeze"]["sha256"] == FREEZE_SHA
    freeze_path, freeze_raw, freeze = project_input(HERE.parent / FREEZE_NAME, FREEZE_SHA)
    finite_path, finite_raw, finite = project_input(HERE.parent / FINITE_NAME, FINITE_SHA)
    assert freeze["finiteCheckpoint_sha256"] == FINITE_SHA
    assert finite["schema"] == "same-r11-risk-projection-finite-checkpoint-v1"
    assert finite["sourceFiveUnchanged"] is finite["all944NonHandoffUnchanged"] is True
    assert (
        finite["featureAccepted"] is finite["wholeR11Accepted"] is finite["entryAccepted"] is False
    )
    current_freeze(freeze)
    paths = [ROOT / HANDOFF, MEMORY / "MEMORY.md", MEMORY / "project_ai-trader-desktop.md"]
    records_by_path = {Path(row["path"]): row for row in finite["files"]}
    assert set(records_by_path) == set(paths) and len(finite["files"]) == 3
    originals = [regular(path).read_bytes() for path in paths]
    assert all(
        sha(raw) == records_by_path[path]["after"]
        for path, raw in zip(paths, originals, strict=True)
    )
    assert sha(originals[0]) == freeze["files"][HANDOFF]["sha256"]
    assert all(MARKER.encode() not in raw for raw in originals)
    publication_path, publication_raw, publication = project_input(
        args.publication_summary, args.publication_summary_sha
    )
    proof_inputs = validate_bulk_publication(
        publication, args.acceptance_sha, accepted_path, accepted_raw, freeze, finite, originals
    )
    design_path, design_raw, _ = project_input(NEXT_DESIGN, NEXT_DESIGN_SHA)
    assert not (ROOT / FINAL_SMALL_PROOF).exists()
    stamp = datetime.now(timezone.utc).isoformat()
    note = note_text(
        accepted, finite, publication, stamp, args.acceptance_sha, args.publication_summary_sha
    )
    old = originals[0]
    assert old.count(b"\n## Now (") == 1
    end = old.index(b"\n", old.index(b"\n## Now (") + 1)
    new_hf = old[: end + 1] + b"\n" + note + old[end + 1 :]
    board = [line for line in new_hf.splitlines(keepends=True) if line.startswith(b"| P4 chunk B ")]
    assert len(board) == 1 and board[0].count(BOARD_START) == 1
    line = board[0]
    start, end = line.index(BOARD_START), line.index(b" SAME R11:", line.index(BOARD_START))
    a, b = accepted["counts"]["pytest-A"]["passed"], accepted["counts"]["pytest-B"]["passed"]
    clause = (
        f"FINITE enum-repaired configured-risk projection ACCEPTED/Codex01a15a21: gate{EXPECTED_HEAD[:8]} GREEN "
        f"A{a}/B{b} exactknownledger; actual{finite['actualWindowsCases']}W/"
        f"{finite['actualLinuxCases']}L+threeHTTP regressions zeroDonor; "
        "oldenum/propertyREDs+23434historicalfeaturefalse+stall preserved; bulkcurrentgate ALLexact; final-current-proof resultrecord required before nextwork; fullR11/ENTRY INCOMPLETE;"
    ).encode()
    assert new_hf.count(line) == 1
    new_hf = new_hf.replace(line, line[:start] + clause + line[end:], 1)
    updates = [new_hf]
    for raw in originals[1:]:
        pos = raw.index(b"CURRENT ")
        prefix = f"CURRENT {stamp} SAME finite riskprojection accepted/bulkexact; finalsmallproofRESULTbeforeNEXT.\n".encode()
        updates.append(raw[:pos] + prefix + note + raw[pos:])
    receipt_path = HERE.parent / "next-risk-projection-enum-fullgate-publication-checkpoint-v1.json"
    assert not receipt_path.exists()
    backup = HERE / ("before-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    backup.mkdir(exist_ok=False)
    names = ["HANDOFF.md", "memory-MEMORY.md", "memory-project_ai-trader-desktop.md"]
    records = []
    for path, before, after, name in zip(paths, originals, updates, names, strict=True):
        write_exclusive(backup / name, before)
        records.append(
            {
                "path": str(path),
                "before": sha(before),
                "after": sha(after),
                "backup": str(backup / name),
            }
        )
    write_exclusive(
        backup / "before-manifest.json", (json.dumps(records, indent=2) + "\n").encode()
    )
    assert all(path.read_bytes() == raw for path, raw in zip(paths, originals, strict=True))
    current_freeze(freeze)
    immutable = [
        (Path(__file__), own),
        (accepted_path, accepted_raw),
        (freeze_path, freeze_raw),
        (finite_path, finite_raw),
    ]
    immutable.extend(
        [(publication_path, publication_raw), (design_path, design_raw), *proof_inputs]
    )
    assert all(path.read_bytes() == raw for path, raw in immutable)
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
    assert all(path.read_bytes() == raw for path, raw in immutable)
    assert all(
        sha((ROOT / name).read_bytes()) == meta["sha256"]
        for name, meta in freeze["files"].items()
        if name != HANDOFF
    )
    receipt = {
        "schema": "same-r11-enum-repaired-risk-projection-fullgate-publication-checkpoint-v1",
        "at": stamp,
        "acceptedGateHead": EXPECTED_HEAD,
        "acceptedGateFreezeSha256": FREEZE_SHA,
        "acceptance_sha256": args.acceptance_sha,
        "helper_sha256": args.self_sha,
        "files": records,
        "backupDirectory": str(backup),
        "finiteProjectionAccepted": True,
        "wholeR11Accepted": False,
        "entryAccepted": False,
        "bulkSelectedPublicationComplete": True,
        "bulkPublicationSummary": {
            "path": str(publication_path),
            "sha256": args.publication_summary_sha,
        },
        "bulkOriginMain": EXPECTED_HEAD,
        "currentLateBookkeepingPublicationProof": {
            "path": FINAL_SMALL_PROOF,
            "status": "PendingAtWrite",
            "requiredBeforeNextWork": True,
        },
        "nextDesignReference": {
            "path": NEXT_DESIGN,
            "sha256": NEXT_DESIGN_SHA,
            "adopted": False,
            "claimDeferred": True,
        },
        "current945ExactBeforeLateBookkeeping": True,
        "all944NonHandoffUnchanged": True,
        "lateHandoffOnlyCheckpoint": True,
        "afterHandoffSha256": sha(updates[0]),
        "next": "commit lateHANDOFF+normalSYNC0; exact final small proof at recordedpath; only then review DESIGNONLY G1/G2 CeilingView/PaperSteps/canary mapping before any newclaim",
    }
    write_exclusive(receipt_path, (json.dumps(receipt, indent=2) + "\n").encode())
    print(
        json.dumps(
            {
                "receipt": str(receipt_path),
                "sha256": sha(receipt_path.read_bytes()),
                "finiteProjectionAccepted": True,
                "wholeR11Accepted": False,
                "bulkSelectedPublicationComplete": True,
                "currentLateBookkeepingPublicationProof": {
                    "path": FINAL_SMALL_PROOF,
                    "status": "PendingAtWrite",
                },
            }
        )
    )


if __name__ == "__main__":
    main()
