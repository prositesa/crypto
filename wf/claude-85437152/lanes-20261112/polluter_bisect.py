"""Locate the test that leaves NativePaperFinancialSource broken on 1b8d70c3c (user 2026-11-13). Docker legs only,
--diagnostic, frozen W c85-prim-1b8 (clean, detached at 1b8d70c3c). Writes POLLUTER_BISECT.json/.md in the PRIMARY folder."""
import concurrent.futures, datetime, json, os, re, subprocess, sys
ROOT = "C:/Users/NSDAA/CRYPTO"
W = ROOT + "/.claude/worktrees/c85-prim-1b8"
OUT = ROOT + "/.cache/claude-85437152/p5-primary-receiver"
T = "tests/unit/service/test_native_paper_fresh_bootstrap.py::test_genuine_wire_fresh_flat_gr1_precedes_original_risk_and_seeds_one_pool"
FB = "tests/unit/service/test_native_paper_fresh_bootstrap.py"
GROUPS = [("financial_source", ["tests/unit/service/test_native_paper_financial_source.py"]), ("architecture", ["tests/architecture"]), ("fresh_bootstrap_whole", [FB])]
log = []
state = {"target": T, "started": datetime.datetime.now(datetime.UTC).isoformat(), "rounds": log}
def save():
    open(OUT + "/POLLUTER_BISECT.json", "w", encoding="utf-8", newline="\n").write(json.dumps(state, indent=1) + "\n")
n = [0]
def run(label, args):
    env = dict(os.environ, MSYS_NO_PATHCONV="1")
    cmd = ["C:/Python314/python.exe", "-I", ROOT + "/_wf/claude-85437152/run_with_receipt.py", W, label, "--diagnostic",
           "pytest", "--leg", "A", "--label", label, "--", "-vv", "--tb=short", *args]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    d = os.path.join(W, ".cache", "linux-gate", label, "run-0001")
    summ = json.load(open(d + "/summary.json", encoding="utf-8")) if os.path.exists(d + "/summary.json") else {}
    st = (summ.get("steps") or {}).get("pytest-A") or {}
    rep = st.get("report") or {}
    failed = [f.get("id") for f in (rep.get("failures") or [])]
    order = []
    if os.path.exists(d + "/pytest-A.log"):
        for line in open(d + "/pytest-A.log", encoding="utf-8", errors="replace"):
            m = re.match(r"^(tests/\S+::\S+)", line)
            if m and m.group(1) not in order:
                order.append(m.group(1))
    receipt = "PROVEN_CLEAN_AND_UNCHANGED" in p.stdout
    return {"label": label, "args_count": len(args), "target_failed": T in failed, "outcomes": rep.get("outcomes"),
            "exit": st.get("exit"), "receipt_clean": receipt, "order": order, "first_args": args[:3]}
def pair(jobs):
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = []
        for label, args in jobs:
            n[0] += 1
            futs.append(ex.submit(run, f"DIAG-pol-{n[0]:02d}", args))
        return [f.result() for f in futs]
# round 0: which group, run before the target, reproduces the failure
res = pair([(None, GROUPS[0][1] + [T]), (None, GROUPS[1][1] + [T])])
res += pair([(None, GROUPS[2][1])])
for (g, _), r in zip(GROUPS, res):
    r["group"] = g
log.append({"round": 0, "runs": [{k: v for k, v in r.items() if k != "order"} for r in res]}); save()
hit = next((r for r in res if r["target_failed"]), None)
if hit is None:
    state["result"] = "NOT_REPRODUCED: the target passed after each single group; the polluter needs more than one group or a later file"
    save(); print(state["result"]); sys.exit(0)
cands = [t for t in hit["order"] if t != T]
if hit["group"] == "fresh_bootstrap_whole":
    cands = cands[: cands.index(T)] if T in cands else cands
state["group"] = hit["group"]; state["initial_candidates"] = len(cands); save()
rnd = 0
while len(cands) > 1:
    rnd += 1
    h1, h2 = cands[: len(cands) // 2], cands[len(cands) // 2:]
    r1, r2 = pair([(None, h1 + [T]), (None, h2 + [T])])
    log.append({"round": rnd, "halves": [len(h1), len(h2)], "h1_target_failed": r1["target_failed"], "h2_target_failed": r2["target_failed"],
                "labels": [r1["label"], r2["label"]], "receipts_clean": [r1["receipt_clean"], r2["receipt_clean"]]}); save()
    if r1["target_failed"]:
        cands = h1
        if r2["target_failed"]:
            state.setdefault("notes", []).append(f"round {rnd}: both halves reproduce; followed the first")
    elif r2["target_failed"]:
        cands = h2
    else:
        state["result"] = "COMBINATION: neither half alone reproduces"; state["remaining"] = cands; save(); print(state["result"]); sys.exit(0)
state["result"] = "POLLUTER_FOUND"; state["polluter"] = cands[0]
state["finished"] = datetime.datetime.now(datetime.UTC).isoformat(); save()
print("POLLUTER", cands[0])
