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
EXPECTED_HEAD = "586659c266d63133ecf1373b62e784654d696980"
FREEZE_NAME = "next-risk-projection-full-gate-freeze-v1.json"
FREEZE_SHA = "aca98a07c0644537e629a905437679d9d685c0b08c3a51a8d629a10daca75adf"
FINITE_NAME = "next-risk-projection-finite-checkpoint.json"
FINITE_SHA = "3994c2d102a24a49efa4ac875221b5e0f4e6fd928a19a542bb1eed22eb45dfca"
READER_SHA = "102669c1995d1e40b9ac34d8b74900b89af0f1554fb0756d7daa78a004658827"
MARKER = "ACTIVE SAME R11 configured-risk projection full-gate acceptance checkpoint"
BOARD_START = b"ACTIVE SAME configured-risk projection5applied+repair2/Codex01a15a21:"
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


def note_text(accepted, finite, stamp, receipt_sha):
    counts = accepted["counts"]
    assert set(counts) == {"pytest-A", "pytest-B"}
    rows = []
    for leg in ("pytest-A", "pytest-B"):
        row = counts[leg]
        assert set(row) == {"passed", "collect", "failed", "skipped"}
        assert all(type(value) is int and value >= 0 for value in row.values())
        assert row["passed"] > 0
        rows.append(
            f"  {leg}: {row['passed']}PASS/{row['collect']}knowncollect/"
            f"{row['failed']}knownfail/{row['skipped']}knownskip."
        )
    common, native = accepted["actualFreshCommonCaseIds"], accepted["actualFreshNativeCaseIds"]
    assert common and native and len(set(common)) == len(common) and len(set(native)) == len(native)
    assert accepted["actualAdditionalPassesEachLeg"] == len(common) + len(native)
    lines = [
        f"- {MARKER} {stamp}; win-naji/main/Codex01a15a21.",
        "  Configured RiskLimitSet/RiskMethod/eight-control projection ACCEPTED only in its",
        "  FINITE local configured-model custody scope. Authoritative R11-PAPER-RISK-PROJECTION",
        "  gate at exact source HEAD586659c2/full945freezeaca98a07 completed GREEN/outer0.",
        *rows,
        "  Existing ledger/locks/limits unchanged; known mypy6/failures/skips exactly retained.",
        f"  Reader102669c1 successful acceptance {receipt_sha}; current945 before/after exact.",
        f"  Actual new collected IDs: common{len(common)}/native{len(native)}; all old IDs retained.",
        f"  Saved original finite runs: Windows{finite['actualWindowsCases']}PASS/Linux{finite['actualLinuxCases']}PASS;",
        "  each original945 a700 exact. Gate5866 includes ONLY earlier HANDOFF checkpoint drift",
        "  from finite run HFad80 to HFe819; original proofs/XML and hashes remain unchanged.",
        "  THIS entry is a further late HANDOFF/SAME2 checkpoint AFTER the accepted gate.",
        "  Do not relabel gate5866/aca or finitea700 as the later checkpoint/commit epoch.",
        "  Repaired actualHTTP owner dispatch: healthyACTIVE/attackREJECTED/fake0; both named",
        "  ContractFamily.value/LimitOrdering.smaller source-property attacks REJECTED/donor0.",
        "  Genuine old e534 source-property RED/donor1+RuntimeACTIVE, Linux540/1 test-scopeRED,",
        "  and Windows Proactor stall19dots/raw4294967295/noPASS all remain preserved.",
        "  Original f954/fullmetadata -> b783/flat945 was representation-only correction191b;",
        "  b783 -> a700 is actual bounded native/test repair2. Neither epoch is relabeled.",
        "  Actual5 domainb607/risk3e032/nativee73/common1748/nativeTest954c unchanged.",
        "  Same Settings/seed/genesis/fees pairing, required Load12 and original model/slot",
        "  custody, held raw historical cloning, V13 dispatch/finalizer, SameRoot7/Book5,",
        "  financialCAS/tinyU/match[2]<cap_ns/duplicate-first/stickyclose all retained.",
        "  No defaults/limit changes; method3s differs from exec5s; actor/USER_SET are local",
        "  declared metadata, not authenticated human/store history or ENTRY authority.",
        "  NEXT commit late HANDOFF only +normalSYNC0, then bounded selected publication of",
        "  current source/evidence/SAME2 using immutable-origin blob proof. Publication PENDING.",
        "  FullR11/ENTRY/effective18P/FeeSource/feeage/GuardFacts/CeilingSource/recheck/durability",
        "  INCOMPLETE; same-loop postgenesis independent signing-negative/positiveABA remain DEBT.",
        "  No LIVE/routerdeploy; routerdrift5 existing. Continue SAME checkout/claim/sharedmemory.",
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--acceptance", required=True)
    parser.add_argument("--acceptance-sha", required=True)
    parser.add_argument("--self-sha", required=True)
    args = parser.parse_args()
    own = regular(Path(__file__)).read_bytes()
    assert sha(own) == args.self_sha
    accepted_path, accepted_raw, accepted = project_input(args.acceptance, args.acceptance_sha)
    assert accepted["schema"] == "same-r11-risk-projection-repaired-full-gate-review-v2"
    assert accepted["helper_sha256"] == READER_SHA
    assert (
        accepted["gateLedgerAccepted"] is accepted["configuredRiskModelProjectionAccepted"] is True
    )
    assert accepted["wholeR11Accepted"] is accepted["entryAccepted"] is False
    assert accepted["feeSourceAccepted"] is accepted["current18PRiskConfigurationAccepted"] is False
    assert accepted["current945BeforeAfterExact"] is accepted["oldCollectedIdsPreserved"] is True
    assert accepted["mypy6ExactlyKnown"] is True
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
    stamp = datetime.now(timezone.utc).isoformat()
    note = note_text(accepted, finite, stamp, args.acceptance_sha)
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
        f"FINITE configured-risk projection ACCEPTED/Codex01a15a21: gate5866 GREEN "
        f"A{a}/B{b} exactknownledger; actual{finite['actualWindowsCases']}W/"
        f"{finite['actualLinuxCases']}L+bothHTTP regressions zeroDonor; "
        "oldREDs/stall preserved; selectedpublication PENDING; fullR11/ENTRY INCOMPLETE;"
    ).encode()
    assert new_hf.count(line) == 1
    new_hf = new_hf.replace(line, line[:start] + clause + line[end:], 1)
    updates = [new_hf]
    for raw in originals[1:]:
        pos = raw.index(b"CURRENT ")
        prefix = f"CURRENT {stamp} SAME finite riskprojection accepted; selectedpublicationNEXT.\n".encode()
        updates.append(raw[:pos] + prefix + note + raw[pos:])
    receipt_path = HERE.parent / "next-risk-projection-fullgate-checkpoint.json"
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
        "schema": "same-r11-risk-projection-fullgate-checkpoint-v1",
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
        "selectedPublicationComplete": False,
        "current945ExactBeforeLateBookkeeping": True,
        "all944NonHandoffUnchanged": True,
        "lateHandoffOnlyCheckpoint": True,
        "afterHandoffSha256": sha(updates[0]),
        "next": "commit lateHANDOFF+normalSYNC0; bounded selected source/cache/SAME2 publication; continue SAME unfinishedR11",
    }
    write_exclusive(receipt_path, (json.dumps(receipt, indent=2) + "\n").encode())
    print(
        json.dumps(
            {
                "receipt": str(receipt_path),
                "sha256": sha(receipt_path.read_bytes()),
                "finiteProjectionAccepted": True,
                "wholeR11Accepted": False,
                "selectedPublicationComplete": False,
            }
        )
    )


if __name__ == "__main__":
    main()
