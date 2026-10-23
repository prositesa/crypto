"""Reviewer check for L-2 (v2, after the SB-L2 review).

python -I check_l2.py <before.md> <after.md> <si-design PLAN.md> <linux-gate dir>
    <SI0 mutation-results.json> <repo>

Read only. Exit 0 = CHECK PASS, 1 = problems found. Every rule below reads its expectation
from the plan, the gate summaries or git, never from the ROADMAP under test:
  0. diff shape: insertions only, plus the B2 row changed in its Status cell only; every
     inserted line is an 8-cell task row with an SI/HSI/BR-AUTH id, inside section 2, before
     S13 GO LIVE, continuing a task table;
  1. numbering: '#' cells unique; 'x+n' counts 1, 2, 3 under the last plain #x; '=x' sits
     right under #x;
  2. per plan task: one row; size, Plan cell, gate letters and lane as the plan says; every
     'after' need sits earlier and is named in Needs; every 'before' target sits later and is
     named in Needs; unresolved names (FN, MV, FV, KR) appear verbatim; the plan's other
     placement texts (P5 AMENDMENT 5 order, PART B heading, SI AMENDMENT FV, the worktree
     merge point, BR-AUTH's shared change) hold;
  2b. every 'NAME (#n' or 'NAME (x+n)' citation in an inserted row names the row that really
     holds that number;
  3. Status cells: B2 and SI0 carry the evidence of their gate summaries; SI3 and SI7 say
     "not adopted"; every other inserted row claims nothing.
"""

from __future__ import annotations

import difflib
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

if isinstance(sys.stdout, io.TextIOWrapper):
    sys.stdout.reconfigure(encoding="utf-8")
before = Path(sys.argv[1]).read_text(encoding="utf-8").split("\n")
after = Path(sys.argv[2]).read_text(encoding="utf-8").split("\n")
plan = Path(sys.argv[3]).read_text(encoding="utf-8").split("\n")
gate = Path(sys.argv[4])
si0_mut = Path(sys.argv[5])
repo = Path(sys.argv[6])

P: list[str] = []
SEC2 = "## 2. EVERY REMAINING TASK, IN ONE ORDERED LIST"
SEC3 = "## 3. THE CRITICAL PATH TO GO LIVE"
S13 = "#### S13. GO LIVE"
NEW_ID = re.compile(r"SI\d+A?|SI-V2?|HSI\d|HSI-FIX|BR-AUTH")
NUM_ROW = re.compile(r"^\| ([=0-9+]+) \| ")
ROW_CELLS = 8  # | # | ID | Plan | Task | Size | Needs | Lane | Status |
SI6_NUMBER = 6  # a range SIa-SIb that covers SI6 also covers SI6A


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.split("|")[1:-1]]


def names(text: str, name: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text) is not None


def one(lines: list[str], text: str) -> int:
    hits = [i for i, ln in enumerate(lines) if ln == text or ln.startswith(text)]
    if len(hits) != 1:
        P.append(f"heading {text!r} found {len(hits)} times")
        return -1
    return hits[0]


# ---------------------------------------------------------------- 0. diff shape
sm = difflib.SequenceMatcher(a=before, b=after, autojunk=False)
ins: list[int] = []
b2_pairs: list[tuple[str, str]] = []
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    if tag == "insert":
        ins.extend(range(j1, j2))
    elif (
        tag == "replace"
        and i2 - i1 == 1
        and j2 - j1 == 1
        and before[i1].startswith("| 2 | BR-B2 |")
    ):
        b2_pairs.append((before[i1], after[j1]))
    else:
        P.append(f"diff: unexpected {tag} at before {i1 + 1}-{i2} after {j1 + 1}-{j2}")
if len(b2_pairs) != 1:
    P.append(f"diff: the B2 row changed {len(b2_pairs)} times (expected once)")
else:
    old, new = b2_pairs[0]
    if old.rsplit("|", 2)[0] != new.rsplit("|", 2)[0]:
        P.append("diff: the B2 row changed outside its Status cell")
i_sec2, i_sec3, i_s13 = one(after, SEC2), one(after, SEC3), one(after, S13)
ins_set = set(ins)
for j in ins:
    row = after[j]
    c = cells(row)
    if not (
        row.startswith("| ") and row.endswith(" |") and len(c) == ROW_CELLS and NUM_ROW.match(row)
    ):
        P.append(f"line {j + 1}: inserted line is not an 8-cell numbered task row: {row[:70]!r}")
        continue
    if not NEW_ID.fullmatch(c[1]):
        P.append(f"line {j + 1}: inserted row has id {c[1]!r}, which L-2 may not add")
    if not (i_sec2 < j < i_s13):
        P.append(f"line {j + 1}: {c[1]} is outside the ordered list (section 2 before S13 GO LIVE)")
    k = j - 1
    while k in ins_set:
        k -= 1
    if not (re.match(r"^\| \d+ \| ", after[k]) and len(cells(after[k])) == ROW_CELLS):
        P.append(f"line {j + 1}: {c[1]} does not continue a numbered 8-column task table")

# ---------------------------------------------------------------- 1. numbering
rows = [cells(ln) for ln in after[i_sec2:i_sec3] if NUM_ROW.match(ln)]
nums = [c[0] for c in rows]
P.extend(
    f"numbering: '#' cell {n} occurs {nums.count(n)} times"
    for n in sorted({n for n in nums if nums.count(n) > 1})
)
last, k = "", 0
for c in rows:
    n = c[0]
    if re.fullmatch(r"\d+", n):
        last, k = n, 0
    elif re.fullmatch(r"=\d+", n):
        if n[1:] != last or k != 0:
            P.append(f"numbering: {c[1]} is {n} but does not sit directly under #{n[1:]}")
    elif re.fullmatch(r"\d+\+\d+", n):
        x, y = n.split("+")
        k += 1
        if x != last or int(y) != k:
            P.append(f"numbering: {c[1]} is {n}, expected {last}+{k}")
    else:
        P.append(f"numbering: {c[1]} has a malformed '#' cell {n!r}")
pos = {c[1]: i for i, c in enumerate(rows)}
row_of = {c[1]: c for c in rows}
bynum = {c[0]: c[1] for c in rows}
all_ids = [cells(ln)[1] for ln in after if NUM_ROW.match(ln) and len(cells(ln)) == ROW_CELLS]

# ---------------------------------------------------------------- 2. the plan's tasks
ALIAS = {
    "brain B10": "BR-B10",
    "brain B7": "BR-B7",
    "brain B9": "BR-B9",
    "brain B11": "BR-B11",
    "B12": "BR-B12",
    "B13": "BR-B13",
    "B14": "BR-B14",
    "B8": "BR-B8",
    "learning LE4": "LE-4",
    "P10 OP5": "OP-5",
    "BT-20": "BT-20",
    "L10": "LX-L10",
}
UNRES = r"FN\d+|MV\d+|FV\d+|KR\d+"
TOK = re.compile(
    r"(?<![\w-])(?:SI\d+A?-SI\d+A?|HSI\d|SI\d+A?|P4-[A-Z0-9]+|P5-E\d+|LX-[A-Z]+\d+|MERGE-A|BR-AUTH|BR-[A-Z]+\d+|"
    r"LE-\d+|OP-\d+|"
    + "|".join(re.escape(a) for a in sorted(ALIAS, key=len, reverse=True))
    + "|"
    + UNRES
    + r")(?![\w-])|#\d+(?!\d)"
)
SIZE = re.compile(r"\((S|M|L|M\*|V)(?:[;)])")
GATES = re.compile(r"(?:\(|; )gates? ([a-z](?:, [a-z])*)[;)]")


def expand(tok: str) -> list[str]:
    m = re.fullmatch(r"SI(\d+)-SI(\d+)", tok)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        return [f"SI{i}" for i in range(lo, hi + 1)] + (["SI6A"] if lo <= SI6_NUMBER <= hi else [])
    if tok.startswith("#"):
        return [bynum.get(tok[1:], tok)]
    return [ALIAS.get(tok, tok)]


tasks: dict[str, dict[str, str]] = {}
part_b = one(plan, "### PART B. THE SELF-IMPROVEMENT PIPELINE")
sec7 = next((i for i, ln in enumerate(plan) if ln.startswith("## 7. HARDENING ROUND (")), -1)
for i, ln in enumerate(plan):
    m = re.match(r"^\*\*(SI\d+A?|SI-V|HSI\d|HSI-FIX)\b(.*?)\*\*(.*)$", ln)
    if not m:
        continue
    zm = SIZE.search(m.group(2))
    gm = GATES.search(m.group(2))
    sl = re.search(r"Slot:\s*(.*?)(?:\.\s|\.$)", m.group(3))
    tasks[m.group(1)] = {
        "size": zm.group(1) if zm else "?",
        "gates": gm.group(1) if gm else "",
        "slot": sl.group(1) if sl else "",
        "line": ln,
        "partb": "y" if part_b < i < sec7 else "",
    }
    if m.group(1) == "HSI-FIX":
        v2 = re.search(r"then (SI-V2) \((V)\)", m.group(2))
        if v2 is None:
            P.append("plan: the HSI-FIX heading no longer names SI-V2 (V)")
        else:
            # the heading orders HSI-FIX then SI-V2, size V; GO LIVE opens only after SI-V2
            tasks["SI-V2"] = {
                "size": "V",
                "gates": "",
                "slot": "after HSI-FIX; before GO LIVE",
                "line": ln,
                "partb": "",
            }
# section 7's own heading is the slot of its adversaries; "A finding is fixed in HSI-FIX"
# orders HSI-FIX after them
h7 = re.match(r"^## 7\. HARDENING ROUND \((.*)\)$", plan[sec7]) if sec7 >= 0 else None
if h7 is None:
    P.append("plan: section 7 heading not found")
else:
    for hsi in [f"HSI{i}" for i in range(1, 8)]:
        tasks[hsi]["slot"] = h7.group(1)
    tasks["HSI-FIX"]["slot"] = (
        "after " + ", ".join(f"HSI{i}" for i in range(1, 8)) + "; before GO LIVE"
    )
# SI-V has no slot line: it verifies the SI tasks and is listed right after SI28 in PART B
tasks["SI-V"]["slot"] = "after SI28; before GO LIVE"
ba = next((ln for ln in plan if "**BR-AUTH (new, size " in ln), "")
bm = re.search(
    r"\*\*BR-AUTH \(new, size (S|M|L), brain lane, (main tree)\)\*\*.*?Slot:\s*(.*?)\.\s", ba
)
if bm is None:
    P.append("plan: the BR-AUTH hand-off line (6.C) not found")
else:
    tasks["BR-AUTH"] = {
        "size": bm.group(1),
        "gates": "",
        "slot": bm.group(3) + "; " + bm.group(2),
        "line": ba,
        "partb": "",
    }

P.extend(
    f"{tid}: a row for an id that is not a task of the plan"
    for tid in all_ids
    if NEW_ID.fullmatch(tid) and tid not in tasks
)
for tid, t in tasks.items():
    n_rows = all_ids.count(tid)
    if n_rows != 1 or tid not in row_of:
        P.append(
            f"{tid}: {n_rows} rows in the file, {int(tid in row_of)} in the ordered list "
            "(expected 1 and 1)"
        )
        continue
    c = row_of[tid]
    me = pos[tid]
    need = c[5]
    if c[4] != t["size"]:
        P.append(f"{tid}: size {c[4]!r}, plan says {t['size']!r}")
    want_plan = "BR (si 6.C)" if tid == "BR-AUTH" else "SI"
    if c[2] != want_plan:
        P.append(f"{tid}: Plan cell {c[2]!r}, expected {want_plan!r}")
    rg = GATES.search(c[3])
    if (rg.group(1) if rg else "") != t["gates"]:
        P.append(
            f"{tid}: gates {rg.group(1) if rg else ''!r} in the Task cell, plan says {t['gates']!r}"
        )
    slot = t["slot"]
    # lane
    if "worktree-eligible" in slot:
        want_nfo = "(new files only)" in slot
        lm = re.fullmatch(
            r"worktree-eligible( \(new files only\))?, merged by the lead before (\S+)", c[6]
        )
        if lm is None:
            P.append(
                f"{tid}: lane {c[6]!r}; the plan says worktree-eligible, "
                "and the merge point must be named"
            )
        else:
            if bool(lm.group(1)) != want_nfo:
                P.append(f"{tid}: lane '(new files only)' does not match the plan slot")
            consumers = [
                o
                for o, ot in tasks.items()
                if o != tid and any(tid in expand(x) for x in TOK.findall(ot["slot"]))
            ]
            first = min(consumers, key=lambda o: pos.get(o, 10**6)) if consumers else None
            if lm.group(2) != first:
                P.append(
                    f"{tid}: merged before {lm.group(2)}, "
                    f"but its first consumer in the list is {first}"
                )
    elif t["gates"] == "r":
        if c[6] != "router, run by the lead (gate r)" or "The lead runs it" not in t["line"]:
            P.append(
                f"{tid}: lane {c[6]!r}; a gate-r-only task run by the lead is "
                "'router, run by the lead (gate r)'"
            )
    elif c[6] != "main tree":
        P.append(f"{tid}: lane {c[6]!r}, expected 'main tree'")
    # "ROADMAP #n" slots are the same task and gate slot as #n
    rm = re.match(r"ROADMAP #(\d+)", slot)
    if rm and c[0] != "=" + rm.group(1):
        P.append(f"{tid}: the plan slot is ROADMAP #{rm.group(1)}, but the row is numbered {c[0]}")
    # after / before
    for clause in slot.split(";"):
        mode = None
        for piece in re.split(r"\b(after|before)\b", clause):
            if piece in ("after", "before"):
                mode = piece
                continue
            if mode is None or "hand-off" in piece:
                continue
            if "GO LIVE" in piece and mode == "before" and me >= pos.get("BR-B18", -1):
                P.append(f"{tid}: placed at or after GO LIVE (BR-B18)")
            if "hardening round" in piece and mode == "before":
                P.extend(
                    f"{tid}: placed after the hardening task {h}"
                    for h in (f"HSI{i}" for i in range(1, 8))
                    if pos.get(h, 10**6) <= me
                )
                if not names(need, "hardening round"):
                    P.append(f"{tid}: Needs does not name the hardening round")
            if "P17 section-7 round" in piece and "P17 section-7 round" not in need:
                P.append(f"{tid}: Needs lacks 'P17 section-7 round'")
            for tok in TOK.findall(piece):
                if re.fullmatch(r"SI\d+A?-SI\d+A?", tok) and names(need, tok):
                    named_by_range = True
                else:
                    named_by_range = False
                for dep in expand(tok):
                    if re.fullmatch(UNRES, dep):
                        if not names(need, dep):
                            P.append(f"{tid}: Needs lacks the unresolved name {dep}")
                        continue
                    if dep not in pos:
                        P.append(f"{tid}: '{dep}' from the plan slot has no row")
                        continue
                    if dep == tid:
                        continue
                    if mode == "after" and pos[dep] >= me:
                        P.append(f"{tid}: placed before its need {dep}")
                    if mode == "before" and pos[dep] <= me:
                        P.append(f"{tid}: placed after {dep}, the plan says before")
                    num = row_of[dep][0].lstrip("=")
                    ok = (
                        named_by_range
                        or names(need, dep)
                        or re.search(rf"#{re.escape(num)}(?!\d)", need) is not None
                        or (dep.startswith("HSI") and "HSI1-HSI7" in need)
                    )
                    if not ok:
                        P.append(f"{tid}: Needs does not name {dep} ({mode})")
    m_needs = re.search(r"Needs his RouterOS act and the P0 result \((E\d+)\)", t["line"])
    if m_needs and not ("RouterOS" in need and names(need, m_needs.group(1))):
        P.append(f"{tid}: Needs lacks his RouterOS act or the P0 result {m_needs.group(1)}")
    if "in the same change" in slot and "adds no gate slot" not in c[3]:
        P.append(
            f"{tid}: the plan lands it in another task's change; "
            "the row must say it adds no gate slot"
        )
    # PART B heading: after Phase 20 parts (unless the slot names an earlier point);
    # before the hardening rounds
    if t["partb"]:
        if not ("any time after" in slot or "worktree-eligible" in slot) and me <= pos.get(
            "LE-14b", 10**6
        ):
            P.append(f"{tid}: a PART B task placed before the Phase 17-20 block (LE-14b)")
        P.extend(
            f"{tid}: a PART B task placed after the hardening task {h}"
            for h in (f"HSI{i}" for i in range(1, 8))
            if pos.get(h, -1) <= me
        )

# 2d. no dependency the plan does not give: every task name or '#n' in an inserted row's Needs
# comes from its own slot line, from another task's 'before <it>' edge, from an evidence row its
# plan line cites (E24 names BR-O1), or from the placement texts checked in 2c and 2c'
extra_ok: dict[str, set[str]] = {"SI7": {"FV1", "P5-E16"}, "SI8": {"P5-E16"}}
for tid, t in tasks.items():
    if tid not in row_of:
        continue
    ok_names = {d for tok in TOK.findall(t["slot"]) for d in expand(tok)} | extra_ok.get(tid, set())
    for o, ot in tasks.items():
        for clause in ot["slot"].split(";"):
            parts = re.split(r"\b(before)\b", clause)
            if "before" in parts:
                tail = "".join(parts[parts.index("before") + 1 :])
                if any(tid in expand(x) for x in TOK.findall(tail)):
                    ok_names.add(o)
    for ev in re.findall(r"\((E\d+)\)", t["line"]):
        ev_row = next((ln for ln in plan if ln.startswith(f"| {ev} | ")), "")
        ok_names |= {d for tok in TOK.findall(ev_row) for d in expand(tok)}
    P.extend(
        f"{tid}: Needs names {d}, which the plan does not give as its dependency"
        for tok in TOK.findall(row_of[tid][5])
        for d in expand(tok)
        if d not in ok_names
    )

# 2c. P5 AMENDMENT 5 order (si PLAN 6.B)
order = next(
    (
        ln
        for ln in plan
        if ln.startswith("- Order: safe-box tasks SI0-SI5 of that plan land before E7")
    ),
    "",
)
want = (
    "SI0-SI5 of that plan land before E7",
    "SI6 before E8",
    "SI7 and SI8 around E16",
    "SI9 (the switch-over) comes after E17 and before E19",
)
if not all(w in order for w in want):
    P.append("plan: the P5 AMENDMENT 5 order line changed; re-derive the order checks")
elif all(x in pos for x in ("P5-E7", "P5-E8", "P5-E16", "P5-E17", "P5-E19")):
    P.extend(
        f"{tid}: P5 AMENDMENT 5 puts it before P5-E7"
        for tid in ("SI0", "SI1", "SI2", "SI3", "SI4", "SI5")
        if pos.get(tid, 10**6) >= pos["P5-E7"]
    )
    if pos.get("SI6", 10**6) >= pos["P5-E8"]:
        P.append("SI6: P5 AMENDMENT 5 puts it before P5-E8")
    for tid in ("SI7", "SI8"):
        if tid not in pos:
            continue
        lo, hi = sorted((pos[tid], pos["P5-E16"]))
        between = [rows[i] for i in range(lo + 1, hi)]
        if any(not re.fullmatch(r"\d+\+\d+", r[0]) or not NEW_ID.fullmatch(r[1]) for r in between):
            P.append(
                f"{tid}: P5 AMENDMENT 5 puts it around P5-E16; "
                "only inserted SI rows may stand between them"
            )
    if not (pos["P5-E17"] < pos.get("SI9", -1) < pos["P5-E19"]):
        P.append("SI9: P5 AMENDMENT 5 puts it after P5-E17 and before P5-E19")
# 2c'. SI AMENDMENT FV: "FV1 lands before the SI7 owner adds the record"
if any("FV1 lands before the SI7 owner adds the record" in ln for ln in plan):
    if "SI7" in row_of and not names(row_of["SI7"][5], "FV1"):
        P.append("SI7: Needs lacks FV1 (SI AMENDMENT FV)")
else:
    P.append("plan: the SI AMENDMENT FV line on FV1 and SI7 changed; re-derive the check")

# ---------------------------------------------------------------- 2b. citations in inserted rows
for c in rows:
    if not NEW_ID.fullmatch(c[1]):
        continue
    text = c[3] + " " + c[5]
    P.extend(
        f"{c[1]}: cites {m.group(1)} as #{m.group(2)}, but #{m.group(2)} is {bynum.get(m.group(2))}"
        for m in re.finditer(
            r"([A-Z][A-Z0-9]*-[A-Z]*\d+[a-z]?|MERGE-A)(?: = [A-Z0-9-]+)? \(?#(\d+)(?!\d)", text
        )
        if bynum.get(m.group(2)) != m.group(1)
    )
    P.extend(
        f"{c[1]}: cites {m.group(1)} as {m.group(2)}, but {m.group(2)} is {bynum.get(m.group(2))}"
        for m in re.finditer(r"([A-Z][A-Z0-9-]*) \((\d+\+\d+)\)", text)
        if bynum.get(m.group(2)) != m.group(1)
    )


# ---------------------------------------------------------------- 3. Status cells
def summary(rel: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((gate / rel / "summary.json").read_text(encoding="utf-8"))
    return data


b2 = row_of.get("BR-B2", [""] * 8)[7]
s = summary("BR-B2/run-0001")
start = s["containers"]["pytest-A"]["started_utc"][:16]
P.extend(
    f"BR-B2: Status lacks {word!r} (gate summary BR-B2/run-0001)"
    for word in (
        "done:",
        "BR-B2",
        "run-0001",
        start,
        "BR-final",
        "run-0002",
        "GREEN",
        f"{s['counts']['pytest-A']['passed']:,}",
    )
    if word not in b2
)
if (
    s["verdict"] != "GREEN"
    or s["counts"]["pytest-A"]["passed"] != s["counts"]["pytest-B"]["passed"]
):
    P.append("BR-B2/run-0001 is not GREEN with equal legs")
P.extend(
    f"{rel}: not GREEN"
    for rel in ("BR-final/run-0001", "BR-final/run-0002")
    if summary(rel)["verdict"] != "GREEN"
)
si0 = row_of.get("SI0", [""] * 8)[7]
s = summary("SI0/run-0001")
muts = json.loads(si0_mut.read_text(encoding="utf-8"))
killed = sum(1 for x in muts if str(x.get("outcome", "")).startswith("KILLED"))
cm = re.search(r"commit ([0-9a-f]{8})", si0)
if not si0.startswith("done") or s["verdict"] != "GREEN":
    P.append("SI0: Status is not 'done' with a GREEN gate")
P.extend(
    f"SI0: Status lacks {word!r}"
    for word in (
        s["head"][:8],
        f"{s['counts']['pytest-A']['passed']:,}",
        f"{killed} of {len(muts)} mutations killed",
    )
    if word not in si0
)
if cm is None:
    P.append("SI0: Status names no commit")
else:
    r = subprocess.run(
        ["git", "-C", str(repo), "log", "-1", "--format=%s", cm.group(1)],
        capture_output=True,
        text=True,
        check=False,
    )
    if r.returncode != 0 or not r.stdout.startswith("SI0:"):
        P.append(f"SI0: commit {cm.group(1)} is not an SI0 commit")
for c in rows:
    if not NEW_ID.fullmatch(c[1]) or c[1] == "SI0":
        continue
    if c[1] in ("SI3", "SI7"):
        if ".cache only, not adopted" not in c[7]:
            P.append(f"{c[1]}: Status must say its parts are in .cache only, not adopted")
    elif c[7]:
        P.append(f"{c[1]}: Status {c[7]!r} claims progress the lane state does not show")

print(f"plan tasks ({len(tasks)}): {' '.join(tasks)}")
print(f"inserted rows: {len(ins)}; B2 lines replaced: {len(b2_pairs)}; ordered rows: {len(rows)}")
print("PROBLEMS:" if P else "CHECK PASS", *P, sep="\n")
raise SystemExit(1 if P else 0)
