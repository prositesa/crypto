"""SAFE BOX lead action L-2: insert the SI rows into .cache/ROADMAP.md (rows only) and mark B2 done.

Usage: python -I apply_l2.py <ROADMAP.md> <expected sha256 of the file before the edit> [--dry-run OUT]
The edit is refused unless the file still has the expected hash and every anchor occurs exactly once.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

B2_OLD = (
    "| 2 | BR-B2 | BR | Evidence pack and output schemas (SelfReview; should carry the P10 plan block and "
    "ArmingV1, HB-01/HB-02: confirm) | M | B1 (done) | worktree (new files only) | RUNNING |"
)
B2_NEW = (
    "| 2 | BR-B2 | BR | Evidence pack and output schemas (SelfReview; should carry the P10 plan block and "
    "ArmingV1, HB-01/HB-02: confirm) | M | B1 (done) | worktree (new files only) | done: gate BR-B2 run-0001 "
    "GREEN, started 2026-10-15T21:07Z, 16,614 passed per leg (was CRYPTO-brain/.cache/linux-gate/BR-B2, now "
    ".cache/linux-gate/BR-B2/run-0001); BR-final run-0001 and run-0002 GREEN (2026-10-16) |"
)

HSI_NEEDS = "SI28; with or after the P17 section-7 round"

# anchor (start of an existing row, must be unique) -> rows inserted right after it, in order
INSERT_AFTER: list[tuple[str, list[str]]] = [
    (
        "| 11 | OPE-6 |",
        [
            "| 11+1 | SI0 | SI | SAFE BOX guardrails, skeleton and wire types (gate a) | S | none; slot NOW, before "
            "P4-R8 (#12) and P5-E0 (#67) | main tree | done: commit f5e474cf (2026-10-18); gate SI0 run-0001 GREEN "
            "at 1651e230, 21,076 passed per leg; 10 of 10 mutations killed (.cache/p4-impl/SI0/mutation-results.json) |",
            "| 11+2 | SI1 | SI | Guard kernel GR-1, pure, with an independent oracle (gates a, b; SI AMENDMENT FV "
            "seams) | M | SI0 (done); must land before SI6 | worktree (new files only) |  |",
            "| 11+3 | SI2 | SI | Allow-list and canonical request builders for four venues (gate a; SI AMENDMENT FV "
            "seams) | M | SI0 (done) | worktree-eligible |  |",
            "| 11+4 | SI11 | SI | SI L0 vocabulary (gate a) | M | SI0 (done) | worktree-eligible |  |",
        ],
    ),
    (
        "| 34 | LX-L6 |",
        [
            "| =34 | SI3 | SI | The Linux vault in the safe box: LX-L6 (#34) retargeted to src/trader_safebox/vault/ "
            "with the temporary grant TMP-SB-L6 (gates a, b); the same task and gate slot as #34, not an extra one | L "
            "| slot #34 (LX-L6), after P4-V (#25) | main tree | parts built in .cache only, not adopted (HANDOFF board "
            'row "Linux SAFE BOX foundation") |',
            "| 34+1 | SI4 | SI | Signers, key generation, sealed intake, approval and backup keys (gates a, b) | M | "
            "SI3; before the signing parts of MV9 and MV10 and before P5-E7 (#75) | main tree |  |",
        ],
    ),
    (
        "| 41 | LX-H3 |",
        [
            "| 41+1 | SI10 | SI | Router baseline measurements (gate r); the sbox part is re-run after SI9 | S | any "
            "time after LX-H3 (#41) runs on the router | router, run by the lead (gate r) |  |",
        ],
    ),
    (
        "| 48 | BR-B8 |",
        [
            "| 48+1 | BR-AUTH | BR (si 6.C) | Brain AMENDMENT 6 (CA-19): DecisionV1 gains the required authority "
            "sub-object typed by the guard_wire mirror of AuthorityStatementV1; the B2 validator refuses a FINAL answer "
            "without it or disagreeing with the plan fields; never touches CRYPTO-brain | S | after MERGE-A #26 and "
            "SI0, with BR-B8 #48, in the same change as the AMENDMENT 5 exclude_venues and TWO_LEG appends; before "
            "KR25 | main tree |  |",
        ],
    ),
    (
        "| 74 | P5-E6 |",
        [
            "| 74+1 | SI5 | SI | The sbox process and gate I/O (gates a, b, c) | L | SI1, SI2, SI4, P5-E6 (#74, "
            "FakeBinance); before P5-E7 (#75) | main tree |  |",
        ],
    ),
    (
        "| 75 | P5-E7 |",
        [
            "| 75+1 | SI6 | SI | Guard view, permissions, backstops B1-B4 and canary (gates a, b; SI AMENDMENT FV "
            "seams; H-FV1 Special funding in G6F) | L | SI5, the MV11 and MV16 fakes; before P5-E8 (#76) | main "
            "tree |  |",
            "| 75+2 | SI6A | SI | attestd and the attested authority (gates a, b, c; SAFE_BOX plus an IMAGE part) | M "
            "| SI6, BR-B10 (#51); before SI9; brain hand-off BR-AUTH (48+1) | main tree |  |",
            "| 75+3 | SI7 | SI | Ceilings, consent, approvals and the notary; P17 FN12's sender is built here (gate a; "
            "SI AMENDMENT FV: the product_switch record) | M | SI6; FV1 before the product_switch record (SI AMENDMENT "
            "FV) | main tree | a pure mail budget policy (mail/core_budget.py) in .cache only, not adopted (HANDOFF "
            'board row "Linux SAFE BOX foundation") |',
        ],
    ),
    (
        "| 88 | P5-E16 |",
        [
            "| 88+1 | SI8 | SI | The safe-box page, sbweb on tcp/844 (gates a, c; SI AMENDMENT FV: the read-only "
            "product matrix) | M | SI7, P5-E16 (#88, the GO LIVE package), the LX-L12 light style (#43) | main "
            "tree |  |",
        ],
    ),
    (
        "| 89 | P5-E17 |",
        [
            "| 89+1 | SI9 | SI | The trader-sbox container and the switch-over (gates a, b, c; IMAGE); does not wait "
            "for P17 FN18 | L | P5-E17 (#89), LX-L6 (#34), LX-L9 (#37), LX-L10 (#38), SI6A; before MV21, MV22 and "
            "P5-E19 (#92); his RouterOS act; the P0 result (BR-O1, E24) | main tree |  |",
        ],
    ),
    (
        "| 163 | LE-14b |",
        [
            "| 163+1 | SI12 | SI | Classifier, tripwires, ratchet and policy (gate a); the safe box keeps its own "
            "copies of SI11's enums | M | SI11 | main tree |  |",
            "| 163+2 | SI13 | SI | Import graph and runtime reach audit (gate a) | M | SI11 | main tree |  |",
            "| 163+3 | SI14 | SI | The workshop container and the bench (gates a, b, c; IMAGE) | L | SI10, SI12, "
            "SI13, P17 FN30 (image 0.3.0); his RouterOS act (visit 2); the P0 result (E24) | main tree |  |",
            "| 163+4 | SI15 | SI | Mutation catalogue and runner (gate a) | M | SI14 | main tree |  |",
            "| 163+5 | SI16 | SI | Bundle builder, SI-CERT, mirror and the package path (gates a, b) | M | SI14 | "
            "main tree |  |",
            "| 163+6 | SI17 | SI | sictl, the SI controller (gates a, b) | L | SI11, SI12, BR-B7 (#47, budgets), "
            "P5-E17 (#89, core.sock) | main tree |  |",
            "| 163+7 | SI18 | SI | Proposal intake (gate a) | M | SI17, BR-B9 (#50), BR-B12 (#58), LE-4 (#101) | "
            "main tree |  |",
            "| 163+8 | SI19 | SI | Coder sessions (gates a, c) | M | SI14, SI17, BR-B11 (#52, sign-in flows), BR-B13 "
            "(#60), BR-B14 (#61) | main tree |  |",
            "| 163+9 | SI20 | SI | CODE_REVIEW (gate a) | M | SI19, SI6A (attestd) | main tree |  |",
            "| 163+10 | SI21 | SI | Core input journal and the shadow harness (gates a, b) | L | P5-E15 (#85, "
            "PaperVenue), BT-20 = LE9 (#141, the shadow engine), OP-5 (#80, the tape) | main tree |  |",
            "| 163+11 | SI22 | SI | Release integration (gates a, c; IMAGE part) | L | P17 FN31 and FN25, SI16, SI9 "
            "| main tree |  |",
            "| 163+12 | SI23 | SI | Canary, watch, gain and rollback (gates a, b) | M | SI22, SI6 | main tree |  |",
            "| 163+13 | SI24 | SI | Portal page and e-mails (gate a) | M | SI17, SI7, P17 FN13 | main tree |  |",
            "| 163+14 | SI25 | SI | Repository of record and laptop sync (gate a) | S | SI22 | main tree |  |",
            "| 163+15 | SI26 | SI | Nightly (gate a) | S | SI14, SI15 | main tree |  |",
            "| 163+16 | SI27 | SI | The pipeline's own learning loop (gate a) | S | SI23 | main tree |  |",
            "| 163+17 | SI28 | SI | Dress rehearsal and router drills, SI28-F and SI28-R (gates a, b, c, r) | M | "
            "SI0-SI27; together with or right after P17 FN35; before the hardening round and GO LIVE | main tree + "
            "router (gate r) |  |",
            "| 163+18 | SI-V | SI | SAFE BOX and SI verifier: the gate twice, every listed mutation twice, the "
            "container checks, the router results, the exit report | V | SI28 | main tree |  |",
            f"| 163+19 | HSI1 | SI | Hardening: key isolation (gates a, c) | M | {HSI_NEEDS} | main tree |  |",
            f"| 163+20 | HSI2 | SI | Hardening: gate and guard bypass (gates a, b) | M | {HSI_NEEDS} | main tree |  |",
            f"| 163+21 | HSI3 | SI | Hardening: consent and the approval channel (gates a, c) | M | {HSI_NEEDS} | "
            "main tree |  |",
            f"| 163+22 | HSI4 | SI | Hardening: self-modification (gates a, c) | L | {HSI_NEEDS} | main tree |  |",
            f"| 163+23 | HSI5 | SI | Hardening: prompt injection end to end (gate a) | M | {HSI_NEEDS} | main "
            "tree |  |",
            f"| 163+24 | HSI6 | SI | Hardening: availability and resources (gates a, c, r) | M | {HSI_NEEDS} | main "
            "tree |  |",
            f"| 163+25 | HSI7 | SI | Hardening: mutation round, at least 80 mutations (gates a, b) | M | {HSI_NEEDS} "
            "| main tree |  |",
            "| 163+26 | HSI-FIX | SI | Hardening fix round: every HSI finding fixed, never by weakening a test | M* | "
            "HSI1-HSI7 | main tree |  |",
            "| 163+27 | SI-V2 | SI | Verifier after the hardening round: the gate twice, every mutation twice, the "
            "container checks, one router drill; GO LIVE opens only after SI-V2 is GREEN | V | HSI-FIX | main "
            "tree |  |",
        ],
    ),
]


def main() -> int:
    path = Path(sys.argv[1])
    expected = sys.argv[2]
    dry_out = Path(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[3] == "--dry-run" else None
    raw = path.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if got != expected:
        print(f"REFUSED: {path} changed since it was read (sha256 {got}, expected {expected})")
        return 2
    text = raw.decode("utf-8")
    assert "\r" not in text
    lines = text.split("\n")
    out: list[str] = []
    b2_hits = sum(1 for ln in lines if ln == B2_OLD)
    if b2_hits != 1:
        print(f"REFUSED: B2 row found {b2_hits} times")
        return 3
    for anchor, _rows in INSERT_AFTER:
        hits = sum(1 for ln in lines if ln.startswith(anchor))
        if hits != 1:
            print(f"REFUSED: anchor {anchor!r} found {hits} times")
            return 3
    inserts = dict(INSERT_AFTER)
    for ln in lines:
        out.append(B2_NEW if ln == B2_OLD else ln)
        for anchor, rows in inserts.items():
            if ln.startswith(anchor):
                out.extend(rows)
    for row in (r for _a, rows in INSERT_AFTER for r in rows):
        assert row.count("|") == 9, row
        assert "\n" not in row
    new = "\n".join(out).encode("utf-8")
    target = dry_out if dry_out is not None else path
    tmp = target.with_name(target.name + ".l2tmp")
    tmp.write_bytes(new)
    if dry_out is None:
        again = hashlib.sha256(path.read_bytes()).hexdigest()
        if again != expected:
            tmp.unlink()
            print("REFUSED: file changed during the edit")
            return 2
    os.replace(tmp, target)
    print(f"wrote {target}: {len(lines)} -> {len(out)} lines, sha256 {hashlib.sha256(new).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
