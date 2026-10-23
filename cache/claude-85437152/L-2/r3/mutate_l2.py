"""Mutation run for the L-2 check (v2).

Each mutant is a modified copy of the candidate ROADMAP under mutants/.

python -I mutate_l2.py <candidate.md> <before.md> <si PLAN.md> <linux-gate dir>
    <SI0 mutations json> <repo>
Runs check_l2_v1.py (the first check), check_l2.py (v2) and the reviewer prototype
check_strong.py on each mutant. A mutant is KILLED when the check exits 1. Writes
mutation-results-r3.json next to this file.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

Edit = Callable[[str], str]

if isinstance(sys.stdout, io.TextIOWrapper):
    sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
CAND, BEFORE, PLAN, GATE, SI0M, REPO = sys.argv[1:7]
STRONG = HERE.parent.parent / "mut" / "rv-SB-L2" / "check_strong.py"
A = Path(CAND).read_text(encoding="utf-8")
L = A.split("\n")


def once(n: int, what: object) -> None:
    if n != 1:
        raise SystemExit(f"mutant setup: {what!r} matched {n} times, expected once")


def line_of(prefix: str) -> str:
    hits = [ln for ln in L if ln.startswith(prefix)]
    once(len(hits), prefix)
    return hits[0]


def sub(old: str, new: str) -> Edit:
    def f(t: str) -> str:
        once(t.count(old), old)
        return t.replace(old, new)

    return f


def move(prefix: str, after_prefix: str) -> Edit:
    def f(t: str) -> str:
        ls = t.split("\n")
        i = [k for k, ln in enumerate(ls) if ln.startswith(prefix)]
        once(len(i), prefix)
        row = ls.pop(i[0])
        j = [k for k, ln in enumerate(ls) if ln.startswith(after_prefix)]
        once(len(j), after_prefix)
        ls.insert(j[0] + 1, row)
        return "\n".join(ls)

    return f


def insert_after(after_prefix: str, text: str) -> Edit:
    def f(t: str) -> str:
        ls = t.split("\n")
        j = [k for k, ln in enumerate(ls) if ln.startswith(after_prefix)]
        once(len(j), after_prefix)
        ls.insert(j[0] + 1, text)
        return "\n".join(ls)

    return f


def delete(prefix: str) -> Edit:
    def f(t: str) -> str:
        ls = t.split("\n")
        i = [k for k, ln in enumerate(ls) if ln.startswith(prefix)]
        once(len(i), prefix)
        ls.pop(i[0])
        return "\n".join(ls)

    return f


def chain(*fs: Edit) -> Edit:
    def f(t: str) -> str:
        for g in fs:
            t = g(t)
        return t

    return f


B2_DONE_CELL = line_of("| 2 | BR-B2 |").rsplit("|", 2)[1]
SI0_STATUS = line_of("| 11+1 | SI0 |").rsplit("|", 2)[1]
SI3_STATUS = line_of("| =34 | SI3 |").rsplit("|", 2)[1]
HSI = "SI28; with or after the P17 section-7 round"

MUTANTS = {
    # --- the reviewer's 43, adapted to the fixed rows (only M23 and M38 needed new anchors) ---
    "M01 SI4 needs SI2 instead of SI3": sub(
        "| M | SI3; before the signing", "| M | SI2; before the signing"
    ),
    "M02 SI5 drops SI4 from Needs": sub("| L | SI1, SI2, SI4, P5-E6", "| L | SI1, SI2, P5-E6"),
    "M03 SI6A drops BR-B10": sub("| M | SI6, BR-B10 (#51); before SI9", "| M | SI6; before SI9"),
    "M04 BR-AUTH drops SI0 and BR-B8": sub(
        "| S | after MERGE-A #26 and SI0, with BR-B8 #48, in the same change",
        "| S | after MERGE-A #26, in the same change",
    ),
    "M05 SI22 drops SI9": sub(
        "| L | P17 FN31 and FN25, SI16, SI9 |", "| L | P17 FN31 and FN25, SI16 |"
    ),
    "M06 SI14 drops P17 FN30": sub(
        "| L | SI10, SI12, SI13, P17 FN30 (image 0.3.0);", "| L | SI10, SI12, SI13;"
    ),
    "M07 HSI1 needs none": sub(
        f"| M | {HSI} | main tree |  |\n| 163+20", "| M | none | main tree |  |\n| 163+20"
    ),
    "M08 SI18 wrong row ref LE-4 (#110)": sub("LE-4 (#101)", "LE-4 (#110)"),
    "M09 SI5 moved after P5-E8 (#76)": move("| 74+1 | SI5 |", "| 76 | P5-E8 |"),
    "M10 SI0 moved after P4-R8 (#12)": move("| 11+1 | SI0 |", "| 12 | P4-R8 |"),
    "M11 SI3 moved before P4-V (#25)": move("| =34 | SI3 |", "| 24 | P4-H4 |"),
    "M12 SI-V2 moved after GO LIVE (S13)": move("| 163+27 | SI-V2 |", "| 164 | BR-B18 |"),
    "M13 BR-AUTH moved before MERGE-A (#26)": move("| 48+1 | BR-AUTH |", "| 25 | P4-V |"),
    "M14 SI6 moved before SI5": move("| 75+1 | SI6 |", "| 74 | P5-E6 |"),
    "M15 SI9 moved after P5-E19 (#92)": move("| 89+1 | SI9 |", "| 92 | P5-E19 |"),
    "M16 SI28 moved after HSI7": move("| 163+17 | SI28 |", "| 163+25 | HSI7 |"),
    "M17 SI14 moved into 'Not on the GO LIVE path'": move("| 163+3 | SI14 |", "| BR-B15b | BR |"),
    "M18 SI4 number 34+1 -> 35 (duplicate)": sub("| 34+1 | SI4 |", "| 35 | SI4 |"),
    "M19 SI3 number =34 -> 34 (duplicate)": sub("| =34 | SI3 |", "| 34 | SI3 |"),
    "M20 SI6A number 75+2 -> 75+7 (gap)": sub("| 75+2 | SI6A |", "| 75+7 | SI6A |"),
    "M21 SI6 size L -> S": sub(
        "| L | SI5, the MV11 and MV16 fakes;", "| S | SI5, the MV11 and MV16 fakes;"
    ),
    "M22 SI0 lane main tree -> worktree": sub(
        "(#67) | main tree |", "(#67) | worktree (new files only) |"
    ),
    "M23 SI11 lane -> main tree": sub(
        "| SI0 (done) | worktree-eligible, merged by the lead before SI12 |",
        "| SI0 (done) | main tree |",
    ),
    "M24 SI0 status blanked": sub(SI0_STATUS + "|\n| 11+2", " |\n| 11+2"),
    "M25 SI0 status wrong count 21,067": sub("21,076 passed per leg", "21,067 passed per leg"),
    "M26 B2 status 'done: yes'": sub(B2_DONE_CELL + "|", " done: yes |"),
    "M27 B2 wrong count 16,641": sub("16,614 passed per leg", "16,641 passed per leg"),
    "M28 B2 drops BR-final": sub("; BR-final run-0001 and run-0002 GREEN (2026-10-16) |", " |"),
    "M29 B2 Needs cell changed too": sub(
        "| M | B1 (done) | worktree (new files only) | done:",
        "| M | B1 | worktree (new files only) | done:",
    ),
    "M30 extra non-SI row (MV9)": insert_after(
        "| 34+1 | SI4 |", "| 34+2 | MV9 | MV | Bybit signer | M | SI4 | main tree |  |"
    ),
    "M31 blank line inserted": insert_after("| 34+1 | SI4 |", ""),
    "M32 other existing row edited (LX-L6 status)": sub(
        "| L | L5 (done), P4-V (agreed order) | main tree |  |",
        "| L | L5 (done), P4-V (agreed order) | main tree | RUNNING |",
    ),
    "M33 SI14 row deleted": delete("| 163+3 | SI14 |"),
    "M34 SI14 row duplicated": insert_after("| 163+3 | SI14 |", line_of("| 163+3 | SI14 |")),
    "M35 SI6A id -> SI6B": sub("| 75+2 | SI6A |", "| 75+2 | SI6B |"),
    "M36 header totals edited": sub("  - 160 tasks: P4 18,", "  - 201 tasks: P4 18,"),
    "M37 SI12 Plan cell SI -> BR": sub("| 163+1 | SI12 | SI |", "| 163+1 | SI12 | BR |"),
    "M09b SI5 after P5-E8, renumbered 76+1": chain(
        move("| 74+1 | SI5 |", "| 76 | P5-E8 |"), sub("| 74+1 | SI5 |", "| 76+1 | SI5 |")
    ),
    "M15b SI9 after P5-E19, renumbered 92+1": chain(
        move("| 89+1 | SI9 |", "| 92 | P5-E19 |"), sub("| 89+1 | SI9 |", "| 92+1 | SI9 |")
    ),
    "M13b BR-AUTH after P4-V, renumbered 25+1": chain(
        move("| 48+1 | BR-AUTH |", "| 25 | P4-V |"),
        sub("| 48+1 | BR-AUTH |", "| 25+1 | BR-AUTH |"),
        sub("BR-AUTH (48+1)", "BR-AUTH (25+1)"),
    ),
    "M11b SI3 after P4-H4, renumbered 24+1": chain(
        move("| =34 | SI3 |", "| 24 | P4-H4 |"), sub("| =34 | SI3 |", "| 24+1 | SI3 |")
    ),
    "M38 SI4 after SI6A, renumbered 75+3": chain(
        move("| 34+1 | SI4 |", "| 75+2 | SI6A |"), sub("| 34+1 | SI4 |", "| 75+3 | SI4 |")
    ),
    "M39 SI12 before SI11, renumbered": chain(
        move("| 163+1 | SI12 |", "| 11 | OPE-6 |"),
        sub("| 163+1 | SI12 |", "| 11+1 | SI12 |"),
        sub("| 11+1 | SI0 |", "| 11+2 | SI0 |"),
        sub("| 11+2 | SI1 |", "| 11+3 | SI1 |"),
        sub("| 11+3 | SI2 |", "| 11+4 | SI2 |"),
        sub("| 11+4 | SI11 |", "| 11+5 | SI11 |"),
        sub("| 163+2 | SI13 |", "| 163+1 | SI13 |"),
        sub("| 163+3 | SI14 |", "| 163+2 | SI14 |"),
        sub("| 163+4 | SI15 |", "| 163+3 | SI15 |"),
        sub("| 163+5 | SI16 |", "| 163+4 | SI16 |"),
        sub("| 163+6 | SI17 |", "| 163+5 | SI17 |"),
        sub("| 163+7 | SI18 |", "| 163+6 | SI18 |"),
        sub("| 163+8 | SI19 |", "| 163+7 | SI19 |"),
        sub("| 163+9 | SI20 |", "| 163+8 | SI20 |"),
        sub("| 163+10 | SI21 |", "| 163+9 | SI21 |"),
        sub("| 163+11 | SI22 |", "| 163+10 | SI22 |"),
        sub("| 163+12 | SI23 |", "| 163+11 | SI23 |"),
        sub("| 163+13 | SI24 |", "| 163+12 | SI24 |"),
        sub("| 163+14 | SI25 |", "| 163+13 | SI25 |"),
        sub("| 163+15 | SI26 |", "| 163+14 | SI26 |"),
        sub("| 163+16 | SI27 |", "| 163+15 | SI27 |"),
        sub("| 163+17 | SI28 |", "| 163+16 | SI28 |"),
        sub("| 163+18 | SI-V |", "| 163+17 | SI-V |"),
        sub("| 163+19 | HSI1 |", "| 163+18 | HSI1 |"),
        sub("| 163+20 | HSI2 |", "| 163+19 | HSI2 |"),
        sub("| 163+21 | HSI3 |", "| 163+20 | HSI3 |"),
        sub("| 163+22 | HSI4 |", "| 163+21 | HSI4 |"),
        sub("| 163+23 | HSI5 |", "| 163+22 | HSI5 |"),
        sub("| 163+24 | HSI6 |", "| 163+23 | HSI6 |"),
        sub("| 163+25 | HSI7 |", "| 163+24 | HSI7 |"),
        sub("| 163+26 | HSI-FIX |", "| 163+25 | HSI-FIX |"),
        sub("| 163+27 | SI-V2 |", "| 163+26 | SI-V2 |"),
    ),
    # --- new mutants for the rules added after the review ---
    "N01 SI7 back at 75+3 (after SI6A)": chain(
        move("| 87+1 | SI7 |", "| 75+2 | SI6A |"), sub("| 87+1 | SI7 |", "| 75+3 | SI7 |")
    ),
    "N02 SI1 merge point SI6 (not the first consumer)": sub(
        "(new files only), merged by the lead before SI5 |",
        "(new files only), merged by the lead before SI6 |",
    ),
    "N03 SI2 lane without merge point": sub(
        "| SI0 (done) | worktree-eligible, merged by the lead before SI5 |",
        "| SI0 (done) | worktree-eligible |",
    ),
    "N04 SI2 lane gains (new files only)": sub(
        "| SI0 (done) | worktree-eligible, merged by the lead before SI5 |",
        "| SI0 (done) | worktree-eligible (new files only), merged by the lead before SI5 |",
    ),
    "N05 SI1 lane loses (new files only)": sub(
        "worktree-eligible (new files only), merged by the lead before SI5",
        "worktree-eligible, merged by the lead before SI5",
    ),
    "N06 SI28 lane back to main tree + router": sub(
        "before the hardening round and GO LIVE | main tree |",
        "before the hardening round and GO LIVE | main tree + router (gate r) |",
    ),
    "N07 SI10 lane main tree": sub("| router, run by the lead (gate r) |", "| main tree |"),
    "N08 BR-AUTH drops 'adds no gate slot'": sub(
        "; it rides BR-B8's change and gate run, so it adds no gate slot", ""
    ),
    "N09 SI3 numbered 34+1 instead of =34": chain(
        sub("| =34 | SI3 |", "| 34+1 | SI3 |"), sub("| 34+1 | SI4 |", "| 34+2 | SI4 |")
    ),
    "N10 SI5 Needs drops 'before P5-E7 (#75)'": sub(
        "P5-E6 (#74, FakeBinance); before P5-E7 (#75) |", "P5-E6 (#74, FakeBinance) |"
    ),
    "N11 SI5 status 'done'": sub(
        "before P5-E7 (#75) | main tree |  |\n| 75 |",
        "before P5-E7 (#75) | main tree | done |\n| 75 |",
    ),
    "N12 SI3 status blanked": sub(SI3_STATUS + "|", " |"),
    "N13 SI0 '9 of 10 mutations killed'": sub(
        "10 of 10 mutations killed", "9 of 10 mutations killed"
    ),
    "N14 SI0 cites a non-SI0 commit": sub("commit f5e474cf", "commit 2e40bb28"),
    "N15 SI6A gates drop c": sub(
        "(gates a, b, c; SAFE_BOX plus an IMAGE part)", "(gates a, b; SAFE_BOX plus an IMAGE part)"
    ),
    "N16 SI7 Needs drops FV1": sub(
        "| SI6; FV1 before the product_switch record (SI AMENDMENT FV);", "| SI6;"
    ),
    "N17 SI12 placed at 11+5 (before Phase 17-20)": chain(
        move("| 163+1 | SI12 |", "| 11+4 | SI11 |"),
        sub("| 163+1 | SI12 |", "| 11+5 | SI12 |"),
        sub(
            "| 11+4 | SI11 | SI | SI L0 vocabulary (gate a) | M | SI0 (done) | "
            "worktree-eligible, merged by the lead before SI12 |",
            "| 11+4 | SI11 | SI | SI L0 vocabulary (gate a) | M | SI0 (done) | "
            "worktree-eligible, merged by the lead before SI12 |",
        ),
        sub("| 163+2 | SI13 |", "| 163+1 | SI13 |"),
        sub("| 163+3 | SI14 |", "| 163+2 | SI14 |"),
        sub("| 163+4 | SI15 |", "| 163+3 | SI15 |"),
        sub("| 163+5 | SI16 |", "| 163+4 | SI16 |"),
        sub("| 163+6 | SI17 |", "| 163+5 | SI17 |"),
        sub("| 163+7 | SI18 |", "| 163+6 | SI18 |"),
        sub("| 163+8 | SI19 |", "| 163+7 | SI19 |"),
        sub("| 163+9 | SI20 |", "| 163+8 | SI20 |"),
        sub("| 163+10 | SI21 |", "| 163+9 | SI21 |"),
        sub("| 163+11 | SI22 |", "| 163+10 | SI22 |"),
        sub("| 163+12 | SI23 |", "| 163+11 | SI23 |"),
        sub("| 163+13 | SI24 |", "| 163+12 | SI24 |"),
        sub("| 163+14 | SI25 |", "| 163+13 | SI25 |"),
        sub("| 163+15 | SI26 |", "| 163+14 | SI26 |"),
        sub("| 163+16 | SI27 |", "| 163+15 | SI27 |"),
        sub("| 163+17 | SI28 |", "| 163+16 | SI28 |"),
        sub("| 163+18 | SI-V |", "| 163+17 | SI-V |"),
        sub("| 163+19 | HSI1 |", "| 163+18 | HSI1 |"),
        sub("| 163+20 | HSI2 |", "| 163+19 | HSI2 |"),
        sub("| 163+21 | HSI3 |", "| 163+20 | HSI3 |"),
        sub("| 163+22 | HSI4 |", "| 163+21 | HSI4 |"),
        sub("| 163+23 | HSI5 |", "| 163+22 | HSI5 |"),
        sub("| 163+24 | HSI6 |", "| 163+23 | HSI6 |"),
        sub("| 163+25 | HSI7 |", "| 163+24 | HSI7 |"),
        sub("| 163+26 | HSI-FIX |", "| 163+25 | HSI-FIX |"),
        sub("| 163+27 | SI-V2 |", "| 163+26 | SI-V2 |"),
    ),
    "N18 SI-V after HSI1, renumbered": chain(
        move("| 163+18 | SI-V |", "| 163+19 | HSI1 |"),
        sub("| 163+19 | HSI1 |", "| 163+18 | HSI1 |"),
        sub("| 163+18 | SI-V |", "| 163+19 | SI-V |"),
    ),
    "N19 SI14 drops his RouterOS act": sub(
        "P17 FN30 (image 0.3.0); his RouterOS act (visit 2); the P0 result (E24)",
        "P17 FN30 (image 0.3.0); the P0 result (E24)",
    ),
    "N20 SI28 Needs drops the hardening round": sub(
        "before the hardening round and GO LIVE | main tree |", "before GO LIVE | main tree |"
    ),
    "N21 SI6A cites BR-AUTH as 48+2": sub("BR-AUTH (48+1)", "BR-AUTH (48+2)"),
    "N22 SI9 before P5-E17, renumbered 88+2": chain(
        move("| 89+1 | SI9 |", "| 88+1 | SI8 |"), sub("| 89+1 | SI9 |", "| 88+2 | SI9 |")
    ),
    "N23 HSI3 Needs drops the P17 section-7 round": sub(
        f"(gates a, c) | M | {HSI} | main tree |  |\n| 163+22",
        "(gates a, c) | M | SI28 | main tree |  |\n| 163+22",
    ),
    "N24 B2 status drops run-0002": sub(
        "BR-final run-0001 and run-0002 GREEN", "BR-final run-0001 GREEN"
    ),
    "N25 SI8 after P5-E17, renumbered 89+1": chain(
        move("| 88+1 | SI8 |", "| 89 | P5-E17 |"),
        sub("| 88+1 | SI8 |", "| 89+1 | SI8 |"),
        sub("| 89+1 | SI9 |", "| 89+2 | SI9 |"),
    ),
    "N26 SI-V2 gains gates a, b": sub(
        "| 163+27 | SI-V2 | SI | Verifier after the hardening round:",
        "| 163+27 | SI-V2 | SI | Verifier after the hardening round (gates a, b):",
    ),
    "N27 extra SI29 row": insert_after(
        "| 163+27 | SI-V2 |", "| 163+28 | SI29 | SI | Invented task | S | SI28 | main tree |  |"
    ),
    "N28 SI4 size M -> L": sub("| M | SI3; before the signing", "| L | SI3; before the signing"),
    "N29 SI2 needs SI1 too (not in plan, harmless?)": sub(
        "| M | SI0 (done) | worktree-eligible, merged by the lead before SI5 |",
        "| M | SI0 (done), SI1 | worktree-eligible, merged by the lead before SI5 |",
    ),
    "N30 SI17 Needs drops BR-B7": sub(
        "| L | SI11, SI12, BR-B7 (#47, budgets), P5-E17", "| L | SI11, SI12, P5-E17"
    ),
    "N31 SI1 vs SI11 confusion: SI5 needs SI11 not SI1": sub(
        "| L | SI1, SI2, SI4, P5-E6", "| L | SI11, SI2, SI4, P5-E6"
    ),
    "N32 SI9 Needs adds BR-B5 (#9)": sub(
        "LX-L10 (#38), SI6A; before MV21", "LX-L10 (#38), SI6A, BR-B5 (#9); before MV21"
    ),
    "N33 SI7 Needs adds P5-E17 (#89)": sub(
        "placed around P5-E16 (#88) as P5 AMENDMENT 5 orders |",
        "placed around P5-E16 (#88) as P5 AMENDMENT 5 orders; P5-E17 (#89) |",
    ),
    "N34 SI6A Needs adds SI7": sub(
        "| M | SI6, BR-B10 (#51); before SI9", "| M | SI6, SI7, BR-B10 (#51); before SI9"
    ),
}

out = HERE / "mutants"
out.mkdir(exist_ok=True)
res: dict[str, dict[str, object]] = {}


def verdict(r: subprocess.CompletedProcess[str]) -> str:
    return (
        "KILLED"
        if r.returncode == 1
        else ("SURVIVED" if r.returncode == 0 else f"ERROR{r.returncode}")
    )


for name, f in MUTANTS.items():
    t = f(A)
    if t == A:
        raise SystemExit(f"mutant {name!r} changed nothing")
    p = out / (name.split()[0] + ".md")
    p.write_text(t, encoding="utf-8", newline="")
    r1 = subprocess.run(
        [sys.executable, "-I", str(HERE / "check_l2_v1.py"), BEFORE, str(p), PLAN],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    r2 = subprocess.run(
        [sys.executable, "-I", str(HERE / "check_l2.py"), BEFORE, str(p), PLAN, GATE, SI0M, REPO],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    r3 = subprocess.run(
        [sys.executable, "-I", str(STRONG), BEFORE, str(p), PLAN, GATE],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    why = [ln for ln in r2.stdout.split("\n")[3:] if ln][:2]
    res[name] = {
        "v1": verdict(r1),
        "v2": verdict(r2),
        "strong": verdict(r3),
        "v2_reason": why,
        "err": (r2.stderr)[-300:],
    }
    print(f"{name:52} v1={verdict(r1):9} v2={verdict(r2):9} strong={verdict(r3):9} {why[:1]}")
(HERE / "mutation-results-r3.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
for key in ("v1", "v2", "strong"):
    surv = [n.split()[0] for n, v in res.items() if v[key] != "KILLED"]
    print(
        f"{key}: {len(res) - len(surv)} of {len(res)} killed; "
        f"not killed: {' '.join(surv) or 'none'}"
    )
