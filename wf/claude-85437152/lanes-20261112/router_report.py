"""Record one lane's native router leg (user decision ROUTER-WHILE-CODEX-STOPPED-20261116). argv: lane head worktree.
Appends ROUTER_LEGS.json, rewrites ROUTER_LEGS.md, prints one HANDOFF sentence."""
import datetime, json, os, sys
lane, head, wt = sys.argv[1:4]
out = "C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/lanes-20261112"
label = f"ROUTER-lane-{lane}-B"
d = os.path.join(wt, ".cache", "linux-gate", label, "run-0001")
row = {"lane": lane, "head": head, "label": label, "recorded": datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M UTC"),
       "verdict": "NOT_RUN", "outcomes": None, "seconds": None, "complete": None, "removed": None, "stale_lock": None,
       "router_run": None, "machine": None, "failures": [], "receipt": None, "findings": []}
if os.path.exists(d + "/summary.json"):
    s = json.load(open(d + "/summary.json", encoding="utf-8"))
    def _find(o, k):
        if isinstance(o, dict):
            if k in o: return o[k]
            for v in o.values():
                r = _find(v, k)
                if r is not None: return r
        return None
    row["verdict"] = s.get("verdict"); row["removed"] = _find(s, "removed"); row["findings"] = (s.get("findings") or [])[:10]
    row["machine"] = s.get("machine")
    st = (s.get("steps") or {}).get("pytest-B") or {}
    rep = st.get("report") or {}
    row.update(outcomes=rep.get("outcomes"), seconds=st.get("seconds"), failures=[f.get("id") for f in (rep.get("failures") or [])][:60])
if os.path.exists(d + "/router-result.json"):
    r = json.load(open(d + "/router-result.json", encoding="utf-8"))
    row["complete"] = r.get("complete"); row["router_run"] = (r.get("router") or {}).get("run"); row["stale_lock"] = (r.get("router") or {}).get("stale_lock")
    row["machine"] = row["machine"] or r.get("machine")
rec = f"C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/{label}.json"
if os.path.exists(rec):
    row["receipt"] = json.load(open(rec, encoding="utf-8")).get("identity")
jp = os.path.join(out, "ROUTER_LEGS.json")
rows = json.load(open(jp, encoding="utf-8")) if os.path.exists(jp) else []
rows = [x for x in rows if not (x["lane"] == lane and x["head"] == head)] + [row]
open(jp, "w", encoding="utf-8", newline="\n").write(json.dumps(rows, indent=1) + "\n")
md = ["# Native router legs of Claude's phase-lane branches (trader-test .3, leg B, measurement only)", "",
      "User decision ROUTER-WHILE-CODEX-STOPPED-20261116. One job at a time through run_with_receipt.py --diagnostic "
      "router-pytest --leg B from each lane's frozen worktree. Logs: linux-runs/<label>/; receipts: .cache/integration/receipts/.", "",
      "| lane | head | verdict | outcomes | seconds | complete | run dir removed | receipt |", "|---|---|---|---|---|---|---|---|"]
for x in rows:
    o = ", ".join(f"{k} {v}" for k, v in (x.get("outcomes") or {}).items())
    md.append(f"| {x['lane']} | {x['head'][:9]} | {x['verdict']} | {o} | {x['seconds']} | {x['complete']} | {x['removed']} | {x['receipt']} |")
md.append("")
for x in rows:
    if x.get("failures"):
        md.append(f"## {x['lane']} failed tests"); md += [f"- {t}" for t in x["failures"]]; md.append("")
open(os.path.join(out, "ROUTER_LEGS.md"), "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")
o = ", ".join(f"{k} {v}" for k, v in (row.get("outcomes") or {}).items())
print(f"ROUTER LEG {label} on {head[:9]} ({row['machine']}): {row['verdict']} {o}, {row['seconds']} s, complete={row['complete']}, "
      f"run dir removed={row['removed']}, stale lock={row['stale_lock'] or 'none'}, receipt {row['receipt']}")
