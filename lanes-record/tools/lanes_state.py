"""Record the current state of every Claude agent lane in the shared, mirrored cache.

Read-only over the workflow journals and git refs. Writes, under the output directory:
  LANES_STATE.json   machine-readable state (per lane: run, journal, branches and heads, every agent with its verdicts)
  LANES_STATE.md     the same for a reader: where each lane stands, what is merged, what is cut off and where, what is left
  results/<lane>.json  the FULL result of every finished agent, by label (the journals themselves are local to the laptop)
Prints: sha256(LANES_STATE.json) finished running-or-cut branches-on-origin primary-receiver-head
"""

import datetime
import hashlib
import json
import os
import subprocess
import sys

W, tasks, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(os.path.join(out_dir, "results"), exist_ok=True)
heads = {}
r = subprocess.run(
    ["git", "-C", "C:/Users/NSDAA/CRYPTO", "ls-remote", "--heads", "origin", "claude/p*"],
    capture_output=True, text=True, encoding="utf-8", env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
)
for line in r.stdout.split("\n"):
    if "\t" in line:
        sha, ref = line.split("\t")
        heads[ref.replace("refs/heads/", "")] = sha
KEYS = ("branch", "head_sha", "pushed", "host_tests", "pregate", "verdict", "lane_head", "merged", "skipped",
        "no_more_buildable_work", "blockers", "summary", "status_summary")
state = {"format": "claude.lanes-state.v2", "ls_remote_exit": r.returncode, "lanes": {}}
md = []
RUNS = {}
for row in open(tasks, encoding="utf-8").read().split("\n"):
    if row.strip():
        lane_name, _task, lane_run = row.split()
        RUNS.setdefault(lane_name, []).append(lane_run)
for name, runs in RUNS.items():
    run = runs[-1]
    started, results, bases, later = {}, {}, {}, {}
    for index, one in enumerate(runs):
        base = os.path.join(W, one)
        try:
            for line in open(os.path.join(base, "journal.jsonl"), encoding="utf-8"):
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get("type") == "started":
                    started[o["agentId"]] = o.get("label")
                    bases[o["agentId"]] = (base, index)
                    later[o.get("label")] = index
                elif o.get("type") == "result":
                    results[o["agentId"]] = o.get("result")
        except FileNotFoundError:
            pass
    journal = ";".join(os.path.join(W, one, "journal.jsonl").replace("\\", "/") for one in runs)
    full, agents, latest_plan = {}, [], None
    for agent, label in started.items():
        res = results.get(agent)
        base, index = bases[agent]
        if res is None and later.get(label, 0) > index:
            continue  # cut off in an earlier run and restarted in a later one: the later entry is the current one
        done = res is not None
        entry = {"label": label, "state": "DONE" if done else "RUNNING_OR_CUT"}
        if done:
            full[label] = res
        else:
            try:
                path = json.load(open(os.path.join(base, f"agent-{agent}.meta.json"), encoding="utf-8")).get("worktreePath")
            except (FileNotFoundError, ValueError):
                path = None
            if path:
                entry["worktree"] = path.replace("\\", "/")
                entry["worktree_exists"] = os.path.isdir(path)
        if isinstance(res, dict):
            for key in KEYS:
                if key in res:
                    value = res[key]
                    entry[key] = value[:1500] if isinstance(value, str) else value
            if "findings" in res:
                found = res["findings"]
                entry["findings"] = (
                    [f"{f.get('severity')}: {str(f.get('issue'))[:400]}" if isinstance(f, dict) else str(f)[:400] for f in found]
                    if isinstance(found, list)
                    else str(found)[:800]
                )
            if isinstance(res.get("remaining"), list):
                entry["remaining"] = res["remaining"]
            if isinstance(label, str) and label.startswith("plan:"):
                latest_plan = res
        agents.append(entry)
    json.dump(full, open(os.path.join(out_dir, "results", f"{name}.json"), "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False, indent=1)
    num = name[1:].zfill(2) if name.startswith("p") and name[1:].isdigit() else None
    lane = {
        "workflow_run": run,
        "workflow_runs": runs,
        "journal_local": journal,
        "full_results": f"results/{name}.json",
        "lane_branch": f"claude/p{num}-lane" if num else None,
        "lane_head_on_origin": heads.get(f"claude/p{num}-lane") if num else None,
        "branches_on_origin": {b: s for b, s in sorted(heads.items()) if num and b.startswith(f"claude/p{num}-")},
        "agents": agents,
    }
    state["lanes"][name] = lane
    md.append("\n## " + name + "  (runs " + ", ".join(runs) + ")")
    if num:
        md.append(f"- Lane branch `claude/p{num}-lane` on origin: `{lane['lane_head_on_origin']}`")
        for branch, sha in lane["branches_on_origin"].items():
            if not branch.endswith("-lane"):
                md.append(f"  - slice branch `{branch}` `{sha[:12]}`")
    for a in agents:
        bits = [a["state"]]
        for key in ("verdict", "branch", "head_sha", "pushed", "merged", "skipped"):
            if key in a and a[key] not in (None, "", []):
                bits.append(f"{key}={a[key]}")
        if a["state"] != "DONE" and a.get("worktree"):
            bits.append(f"UNFINISHED WORK MAY BE IN {a['worktree']} (exists={a.get('worktree_exists')})")
        md.append(f"- `{a['label']}`: " + "; ".join(str(b) for b in bits))
        for finding in a.get("findings", []) if isinstance(a.get("findings"), list) else []:
            md.append(f"  - finding {finding}")
    if isinstance(latest_plan, dict):
        md.append("- Latest planner status: " + str(latest_plan.get("status_summary", ""))[:900].replace("\n", " "))
        for item in latest_plan.get("remaining", []) or []:
            if isinstance(item, dict):
                md.append(f"  - remaining [{item.get('state')}] {str(item.get('task'))[:300]} | blocked by: {str(item.get('blocked_by'))[:200]}")
state["primary_receiver_branch_on_origin"] = heads.get("claude/p5-primary-receiver")
text = json.dumps(state, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
open(os.path.join(out_dir, "LANES_STATE.json"), "w", encoding="utf-8", newline="\n").write(text)
done = sum(1 for lane in state["lanes"].values() for a in lane["agents"] if a["state"] == "DONE")
run_n = sum(1 for lane in state["lanes"].values() for a in lane["agents"] if a["state"] != "DONE")
pushed = sum(len(lane["branches_on_origin"]) for lane in state["lanes"].values())
stamp = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M UTC")
header = [
    "# Claude 85437152 agent lanes: state record",
    "",
    f"Refreshed {stamp}. {done} agents finished, {run_n} running or cut off, {pushed} branches on origin. "
    f"P5 PRIMARY receiver branch `claude/p5-primary-receiver` on origin: `{state['primary_receiver_branch_on_origin']}`.",
    "",
    "This is a record, not a handover (readme-answers NO-HANDOVER-NOW-20261112). How to read it and how to continue a "
    "lane from its exact stopping point: README.md in this folder. Evidence level of every lane: the pre-gate static part "
    "only. Any Windows host test run an agent made before the 18:10 UTC restart is UNQUALIFIED and never cited (AGENTS "
    "lesson 82, readme-answers NO-WINDOWS-TESTS-20261112); since the restart lane tests are UNRUN-PENDING-LINUX. Nothing "
    "merged to main, no Docker leg, no native run.",
]
open(os.path.join(out_dir, "LANES_STATE.md"), "w", encoding="utf-8", newline="\n").write("\n".join(header + md) + "\n")
print(hashlib.sha256(text.encode("utf-8")).hexdigest(), done, run_n, pushed, state["primary_receiver_branch_on_origin"])
