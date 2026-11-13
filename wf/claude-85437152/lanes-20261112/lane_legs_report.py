"""Record one lane's Linux legs (user 2026-11-13: run every phase 7-20 lane's checks that need no quota, and document
them). argv: lane head affected_count pregate_word worktree. Reads the run summaries, appends LINUX_LEGS.json, rewrites
LINUX_LEGS.md and prints one HANDOFF sentence on stdout."""
import datetime, json, os, sys
lane, head, n_aff, pregate, wt = sys.argv[1:6]
out = "C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/lanes-20261112"
now = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M UTC")
legs = {}
for leg in ("A", "B"):
    label = f"PRE-lane-{lane}-{leg}"
    p = os.path.join(wt, ".cache", "linux-gate", label, "run-0001", "summary.json")
    rec = os.path.join("C:/Users/NSDAA/CRYPTO/.cache/integration/receipts", label + ".json")
    entry = {"label": label, "verdict": "NOT_RUN", "outcomes": None, "seconds": None, "receipt": None}
    if os.path.exists(p):
        s = json.load(open(p, encoding="utf-8"))
        step = (s.get("steps") or {}).get(f"pytest-{leg}") or {}
        rep = step.get("report") or {}
        entry.update(verdict=s.get("verdict"), outcomes=rep.get("outcomes"), seconds=step.get("seconds"),
                     exit=step.get("exit"), failures=[f.get("id") for f in (rep.get("failures") or [])][:60],
                     findings=(s.get("findings") or [])[:10])
    if os.path.exists(rec):
        r = json.load(open(rec, encoding="utf-8"))
        entry["receipt"] = r.get("identity")
    legs[leg] = entry
row = {"lane": lane, "head": head, "affected_paths": int(n_aff), "pregate": pregate, "recorded": now, "legs": legs}
jp = os.path.join(out, "LINUX_LEGS.json")
rows = json.load(open(jp, encoding="utf-8")) if os.path.exists(jp) else []
rows = [x for x in rows if not (x["lane"] == lane and x["head"] == head)] + [row]
open(jp, "w", encoding="utf-8", newline="\n").write(json.dumps(rows, indent=1) + "\n")
md = ["# Linux legs of Claude's phase-lane branches (first runs; measurement only, no commit)", "",
      "User request 2026-11-13: run every lane's checks that need no quota and document them. Each lane: detached frozen "
      "worktree .claude/worktrees/c85-lane-<lane> at the exact origin head, the pre-gate's affected set, legs A and B "
      "through run_with_receipt.py. Logs: linux-runs/<label>/ in this folder; receipts: .cache/integration/receipts/.", "",
      "| lane | head | pre-gate | affected | leg A | leg B |", "|---|---|---|---|---|---|"]
def cell(e):
    o = e.get("outcomes") or {}
    return f"{e.get('verdict')} {', '.join(f'{k} {v}' for k, v in o.items())} ({e.get('receipt') or 'no receipt'})"
for x in rows:
    md.append(f"| {x['lane']} | {x['head'][:9]} | {x['pregate']} | {x['affected_paths']} | {cell(x['legs']['A'])} | {cell(x['legs']['B'])} |")
md.append("")
for x in rows:
    for leg in ("A", "B"):
        f = x["legs"][leg].get("failures") or []
        if f:
            md.append(f"## {x['lane']} leg {leg} failed tests ({len(f)} listed, max 60)")
            md += [f"- {t}" for t in f]
            md.append("")
open(os.path.join(out, "LINUX_LEGS.md"), "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")
print(f"lane {lane} at {head[:9]}: pre-gate {pregate}, {n_aff} affected paths; leg A {cell(legs['A'])}; leg B {cell(legs['B'])}")
