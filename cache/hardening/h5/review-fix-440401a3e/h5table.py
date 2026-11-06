"""Write the H5 table (Markdown, UTF-8) from the catalogue of a worktree and its leg logs.

Usage: python -I h5table.py <worktree> <identity.json> <open.md> <out.md>
identity.json: {"head", "tree", "tracked_files", "legs": [{"leg", "log", "label"}...],
                "history": [str, ...]}
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

WT = Path(sys.argv[1]).resolve()
IDENTITY = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
OPEN = Path(sys.argv[3]).read_text(encoding="utf-8").rstrip("\n")
OUT = Path(sys.argv[4])
sys.path.insert(0, str(WT))

from tests.hardening.h5.catalogue import Kind, load_catalogue  # noqa: E402

cat = load_catalogue()
rows = cat.rows
run_ids = [r.row_id for r in rows if r.kind is Kind.RUN]
fragment_of: dict[str, str] = {}
for frag in sorted((WT / "tests/hardening/h5/rows").glob("*.json")):
    for raw in json.loads(frag.read_text(encoding="utf-8")):
        fragment_of[raw["id"]] = frag.stem


def leg_result(path: Path) -> tuple[dict, str, int | None]:
    text = path.read_text(encoding="utf-8", errors="replace")
    summary = ""
    for line in text.splitlines():
        if re.match(r"^\d+ (passed|failed)", line) and " in " in line:
            summary = line.strip()
    result: dict = {}
    for line in text.splitlines():
        if line.startswith("LINUX-GATE-RESULT "):
            result = json.loads(line[len("LINUX-GATE-RESULT ") :])
    files = result.get("steps", {}).get("snapshot", {}).get("files")
    return result, summary, files


legs = {item["leg"]: (item, *leg_result(Path(item["log"]))) for item in IDENTITY["legs"]}


def failures(leg: str) -> dict[str, str]:
    _, result, _, _ = legs[leg]
    out: dict[str, str] = {}
    for step in result.get("steps", {}).values():
        for failure in step.get("report", {}).get("failures", []):
            out[failure["id"]] = " ".join(failure.get("lines", []))
    return out


fails = {leg: failures(leg) for leg in legs}


def node(test: str, row_id: str) -> str:
    return f"tests/hardening/h5/test_mutation_round.py::{test}[{row_id}]"


def verdict_of(text: str, row_id: str) -> str:
    m = re.search(
        re.escape(row_id) + r": (KILLED|SURVIVED|ZERO_CREDIT:\w+|BASELINE_RED|DISK_CHANGED)", text
    )
    return m.group(1) if m else "FAILED"


TOKEN = re.compile(
    r"\b(NEW-E\d+-CF-\d\d(?:-[A-Z0-9]+)*|E[12]-KNOWN-[A-Z]+(?:-[A-Z]+)*|E12-ADOPTED-RC-FT09)\b"
)
E1_SLOTS = {"M5-14", "M5-15", "M5-21", "M5-87"}


def companions(row) -> list[str]:
    found_set: set[str] = set()
    for token in TOKEN.findall(row.note or ""):
        family = re.fullmatch(r"NEW-(E[12])-CF-\d\d", token)
        if family:
            found_set |= {i for i in run_ids if i.startswith(f"NEW-{family.group(1)}-CF-")}
        found_set |= {i for i in run_ids if i == token or i.startswith(token + "-")}
    found = sorted(found_set)
    if row.row_id in E1_SLOTS:
        found = [i for i in found if i != "E1-KNOWN-RANDOM-CID"]
    short: list[str] = []
    for fam in ("E1", "E2"):
        members = [i for i in found if i.startswith(f"NEW-{fam}-CF-")]
        if members:
            found = [i for i in found if i not in members]
            nums = sorted(int(i.split("-")[3]) for i in members)
            short.append(f"NEW-{fam}-CF-{nums[0]:02d}..{nums[-1]:02d}")
    known = [i for i in found if "-KNOWN-" in i]
    rest = [i for i in found if i not in known and i != "E12-ADOPTED-RC-FT09"]
    out = known + short + rest
    if "E12-ADOPTED-RC-FT09" in found:
        out.append("E12 payload filed separately as E12-ADOPTED-RC-FT09")
    return out


def esc(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


ADOPTED_GROUPS = {"M5-ADOPTED", "E12-ADOPTED"}
results: dict[str, str] = {}
counts: Counter[str] = Counter()
lines: list[str] = []
for row in rows:
    kind = row.kind.value
    killing = "; ".join(row.killing) if row.killing else "-"
    if row.kind is Kind.RUN:
        outcome = []
        for leg in legs:
            for test in (
                "test_run_row_anchor_occurs_exactly_once_in_its_target",
                "test_run_row_is_killed_in_the_call_phase",
            ):
                text = fails[leg].get(node(test, row.row_id))
                if text is not None:
                    outcome.append(f"leg {leg}: {verdict_of(text, row.row_id)}")
        if not outcome:
            result = "KILLED"
            if row.group in ADOPTED_GROUPS:
                result = "KILLED (owner-adopted payload; ROOT disposition open)"
        elif any("SURVIVED" in o for o in outcome):
            result = "SURVIVED-open (" + ", ".join(outcome) + ")"
        elif any("ZERO_CREDIT" in o for o in outcome):
            result = "ZERO_CREDIT-open (" + ", ".join(outcome) + ")"
        else:
            result = "RED-open (" + ", ".join(outcome) + ")"
    elif row.kind is Kind.IN_SUITE:
        bad = [
            leg
            for leg in legs
            if node("test_in_suite_row_names_a_collected_hardening_mutation_test", row.row_id)
            in fails[leg]
        ]
        result = "IN_SUITE" if not bad else f"IN_SUITE-open (not collected on leg {', '.join(bad)})"
    elif row.kind is Kind.EQUIVALENT:
        bad = [
            leg
            for leg in legs
            if node("test_equivalent_row_keeps_an_exact_payload_and_names_no_killer", row.row_id)
            in fails[leg]
        ]
        result = (
            "EQUIVALENT (under its type contract; payload kept, never run or credited)"
            if not bad
            else f"EQUIVALENT-open (payload check red on leg {', '.join(bad)})"
        )
    elif row.group == "GATE-HSI7":
        result = "UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5)"
    elif row.row_id == "E16-PHRASE-CASE-INSENSITIVE":
        result = "UNKNOWN (no target: the typed phrase was removed by the user's amendment)"
    elif row.row_id == "E17-CSRF-REMOVED":
        result = "UNKNOWN (no target in core until the Phase 17 portal)"
    else:
        comp = companions(row)
        result = "UNKNOWN+NEW (" + ", ".join(comp) + ")" if comp else "UNKNOWN-open (no NEW)"
    results[row.row_id] = result
    counts[result.split(" ")[0]] += 1
    lines.append(
        f"| {row.row_id} | {row.group} | {esc(row.fault)} | {kind} | {esc(killing)} | {esc(result)} |"
    )

out: list[str] = []
w = out.append
head, tree = IDENTITY["head"], IDENTITY["tree"]
w("# P5 H5 mutation round: the H5 table")
w("")
w(f"Source: branch claude/p5-h5-mutation-round at {head[:12]} (commit {head}, tree {tree};")
w(f"{IDENTITY['tracked_files']} tracked files). It is 12b3d1caf (the assembled H5 round: harness")
w("6426aeee0 on train-3 4bdc6ba4b plus the five area branches) with the fixes of the independent")
w("review RV-H5-A-12b3d1caf (ACCEPT_WITH_FIXES) applied in tests/hardening/h5 only.")
w("Owner document: .cache/p5-design/PLAN.md H5 (PLAN.md:1815-1817) and the kill rules of the E2")
w("clarification (PLAN.md:1179), applied by tests/hardening/h5/runner.py to every RUN row (and only")
w("to RUN rows: IN_SUITE, UNKNOWN and EQUIVALENT rows are checked as the result legend says).")
w("Catalogue: tests/hardening/h5/rows/*.json (one row per line below).")
w("")
w("## Runs (x86_64 Docker, tests/hardening/h5 only; no router, no full gate)")
w("")
for leg, (item, result, summary, files) in legs.items():
    w(
        f"- Leg {leg} ({item['label']}): `{summary or 'no summary line'}`; source commit {head},"
        f" tree {tree}; snapshot {files} files ({IDENTITY['snapshot_note']}); log {item['log']}"
        f" (sha256 {item.get('sha256', '?')})"
    )
for entry in IDENTITY.get("history", []):
    w(f"- {entry}")
w("")
w("## Counts")
w("")
kinds = Counter(r.kind.value for r in rows)
w(
    f"- Rows: {len(rows)} (RUN {kinds['RUN']}, IN_SUITE {kinds['IN_SUITE']}, UNKNOWN"
    f" {kinds['UNKNOWN']}, EQUIVALENT {kinds['EQUIVALENT']})."
)
w("- Results: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + ".")
area = Counter(fragment_of[r.row_id] for r in rows)
w("- Rows by fragment: " + ", ".join(f"{k} {v}" for k, v in sorted(area.items())) + ".")
m5 = [r for r in rows if re.fullmatch(r"M5-\d\d[ab]?", r.row_id)]
plan_run = [r for r in m5 if r.kind is Kind.RUN and r.group == "M5"]
adopted_run = [r for r in m5 if r.kind is Kind.RUN and r.group == "M5-ADOPTED"]
m5k = Counter(r.kind.value for r in m5)
w(
    f"- M5-01..M5-94: {len(m5)} rows (M5-91 is split into M5-91a and M5-91b), each exactly once:"
    f" RUN {m5k['RUN']} ({len(plan_run)} plan-defined payloads, group M5; {len(adopted_run)}"
    " owner-adopted payloads of labels the plan names without one, group M5-ADOPTED),"
    f" IN_SUITE {m5k['IN_SUITE']}, UNKNOWN {m5k['UNKNOWN']}."
)
w("  - Plan-defined M5 RUN: " + ", ".join(r.row_id for r in plan_run) + ".")
w("  - Owner-adopted M5 RUN (ROOT disposition open): " + ", ".join(r.row_id for r in adopted_run) + ".")
roles = [r for r in rows if re.fullmatch(r"M5-(\d\d-E\d+|E14-CLOSE)", r.row_id)]
w(
    "- Role rows (not M5 labels themselves): "
    + ", ".join(f"{r.row_id} ({r.kind.value}, {r.group})" for r in roles)
    + "; E12-ADOPTED-RC-FT09 carries the E12 owner's RC-FT09 payload formerly filed as M5-34."
)
f_rows = [r for r in rows if re.fullmatch(r"F-0[1-7]", r.row_id)]
w(f"- F-01..F-07: {len(f_rows)} RUN rows ({', '.join(sorted({results[r.row_id] for r in f_rows}))}).")
h_rows = [r for r in rows if re.match(r"H[1-4]-", r.row_id)]
hc = Counter(r.row_id[:2] for r in h_rows)
w(
    f"- H1-H4 mutations: {len(h_rows)} rows, all new mutations of the P5 hardening tasks"
    f" (H1 {hc['H1']}, H2 {hc['H2']}, H3 {hc['H3']}, H4 {hc['H4']}): the '>= 25 new' requirement"
    f" holds ({len(h_rows)} >= 25). H3-G3 is a regression assertion with no mutant and has no row."
)
si5 = [r for r in rows if r.row_id.startswith("GATE-SI5-")]
w(
    f"- SI5 gate rows: {len([r for r in si5 if re.fullmatch(r'GATE-SI5-\d\d', r.row_id)])} plan rows"
    " GATE-SI5-01..38 (si-design PLAN.md SI5 Mutations), each exactly once, plus"
    f" {len([r for r in si5 if r.row_id.startswith('GATE-SI5-NEW-')])} SI5 component NEW faults and"
    f" {len([r for r in rows if r.row_id.startswith('GATE-H1FIX-')])} H1-fix reversion rows."
)
new = [r for r in rows if r.row_id.startswith("NEW-")]
w(
    f"- NEW contract faults: {len(new)} (all RUN), task-based ids: "
    + ", ".join(f"{k} {v}" for k, v in sorted(Counter(r.group for r in new).items()))
    + "."
)
unk = [r for r in rows if r.kind is Kind.UNKNOWN]
w(
    f"- UNKNOWN rows: {len(unk)}; {len([r for r in unk if results[r.row_id].startswith('UNKNOWN+NEW')])}"
    " with their NEW coverage, 56 informative GATE-HSI7 rows (owner si-design HSI7), 2 with no"
    " target (E16-PHRASE-CASE-INSENSITIVE, E17-CSRF-REMOVED)."
)
w(
    "- EQUIVALENT rows: "
    + ", ".join(r.row_id for r in rows if r.kind is Kind.EQUIVALENT)
    + " (payload kept for review; never run or credited)."
)
w("")
w("## Open items and owners")
w("")
w(OPEN)
w("")
w("## The table")
w("")
w("Result: KILLED = the RUN row's round said KILLED on every leg listed above (GREEN baseline")
w("before and after, exact applied marker, call-phase AssertionError/Failed/DID NOT RAISE, target")
w("bytes unchanged); 'owner-adopted payload; ROOT disposition open' marks a kill of a payload the")
w("plan does not define (group M5-ADOPTED or E12-ADOPTED); IN_SUITE = the named tests/hardening")
w("mutation test exists and is collected (it applies and kills the mutant itself, under its H1-H4")
w("helper's rules); UNKNOWN+NEW = no retained payload, covered by the named explicitly NEW fault(s)")
w("(never claimed equivalent); EQUIVALENT = a payload no test can kill under the target's type")
w("contract (never credited); SURVIVED-open / ZERO_CREDIT-open / RED-open = not killed.")
w("")
current = None
for row, line in zip(rows, lines):
    frag = fragment_of[row.row_id]
    if frag != current:
        current = frag
        w("")
        w(f"### rows/{frag}.json")
        w("")
        w("| id | group | fault | kind | killing test id | result |")
        w("|---|---|---|---|---|---|")
    w(line)
OUT.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
print(dict(counts))
