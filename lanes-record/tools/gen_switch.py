"""Generate one self-contained continuation script per lane for the model switch.

Measured (resume-cache-probe, 2026-11-12): the workflow resume cache is a prefix (after the first miss every later
agent call runs live, even with an unchanged key) and the model is part of the key. So the switch does not use resume:
each generated script embeds the finished agents' results (DONE, by label) and runs only the unfinished labels live on
the new model, telling a cut-off agent's successor where the predecessor's worktree is.
"""

import json
import os
import re
import sys

W, tasks, lanes_args, out_dir, model = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
SP = os.path.dirname(os.path.abspath(lanes_args)).replace("\\", "/")
SCR = W.replace("\\", "/").replace("/subagents/workflows", "/workflows/scripts")
SOURCES = {
    "primary-build": f"{SCR}/p5-primary-completion-build-wf_716d3a0b-6d1.js.fable-original",
    "primary-stage2": f"{SCR}/p5-primary-stage2-design-wf_fef38dc6-9c6.js.fable-original",
    "protection-abi": f"{SCR}/p5-protection-abi-answer-wf_286521ea-485.js.fable-original",
}
LANE_SOURCE = f"{SP}/phase_loop.fable-original.js"
cfg = json.load(open(lanes_args, encoding="utf-8"))
os.makedirs(out_dir, exist_ok=True)
CALL = re.compile(r"(?<![A-Za-z0-9_.$])agent\(")
HINT = (
    "\\nPREDECESSOR: an agent with this exact task was cut off before it finished (the lane moved to another model). "
    "Its worktree still exists at ${SALV[label]} and may hold uncommitted or unpushed work for this same task. First "
    "inspect it read-only (git -C that-path status; git -C that-path log --oneline -5; git -C that-path diff) and check "
    "whether origin already has your branch; reuse what is sound after verifying it yourself (copy files into YOUR "
    "worktree; if your branch already exists on origin, continue from it instead of creating it). Never edit, commit, "
    "clean or switch inside that other worktree."
)
RUNS = {}
for row in open(tasks, encoding="utf-8").read().split("\n"):
    if row.strip():
        lane_name, lane_task, lane_run = row.split()
        RUNS.setdefault(lane_name, []).append((lane_task, lane_run))
for name, lane_runs in RUNS.items():
    task = lane_runs[-1][0]
    lane = cfg["lanes"].get(name)
    source = LANE_SOURCE if lane else SOURCES.get(name)
    if not source:
        continue
    started, results, bases = {}, {}, {}
    for _task, one in lane_runs:
        base = os.path.join(W, one)
        for line in open(os.path.join(base, "journal.jsonl"), encoding="utf-8"):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get("type") == "started":
                started[o["agentId"]] = o.get("label")
                bases[o["agentId"]] = base
            elif o.get("type") == "result":
                results[o["agentId"]] = o.get("result")
    done, salvage = {}, {}
    for agent, label in started.items():
        if results.get(agent) is not None:
            done[label] = results[agent]
    for agent, label in started.items():  # later runs come last, so the newest cut-off worktree wins
        if label in done:
            continue
        try:
            path = json.load(open(os.path.join(bases[agent], f"agent-{agent}.meta.json"), encoding="utf-8")).get("worktreePath")
        except (FileNotFoundError, ValueError):
            path = None
        if path and os.path.isdir(path):
            salvage[label] = path.replace("\\", "/")
    text = open(source, encoding="utf-8").read()
    start = text.index("export const meta = {")
    end = text.index("\n}\n", start) + 3
    body, sites = CALL.subn("A(", text[end:])
    helpers = ""
    if lane:
        args = dict(cfg["common"], model=model, lane=lane)
        body = re.sub(r"\bargs\.", "ARGS.", body)
        helpers += "const ARGS = " + json.dumps(args, ensure_ascii=False) + "\n"
    helpers += (
        "const DONE = " + json.dumps(done, ensure_ascii=False) + "\n"
        "const SALV = " + json.dumps(salvage, ensure_ascii=False) + "\n"
        f"const SWITCH_MODEL = '{model}'\n"
        "const salvHint = (label) => (SALV[label] ? `" + HINT + "` : '')\n"
        "const A = (prompt, opts) => (Object.prototype.hasOwnProperty.call(DONE, opts.label)\n"
        "  ? Promise.resolve(DONE[opts.label])\n"
        "  : agent(prompt + salvHint(opts.label), { ...opts, model: SWITCH_MODEL }))\n"
    )
    out = os.path.join(out_dir, f"{name}.js").replace("\\", "/")
    open(out, "w", encoding="utf-8", newline="\n").write(text[:end] + helpers + body)
    running = sorted(label for agent, label in started.items() if label not in done)
    print(f"{name} {task} sites={sites} done={len(done)} cut={len(running)} salvage={len(salvage)} bytes={os.path.getsize(out)} {out}")
