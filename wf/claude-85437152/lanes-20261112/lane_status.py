import json, sys, os
W, tasks = sys.argv[1], sys.argv[2]
RUNS = {}
for row in open(tasks, encoding="utf-8").read().split("\n"):
    if row.strip():
        name, task, run = row.split()
        RUNS.setdefault(name, []).append(run)
for name, runs in RUNS.items():
    started, done = {}, set()
    for run in runs:
        try:
            for line in open(os.path.join(W, run, "journal.jsonl"), encoding="utf-8"):
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                if o.get("type") == "started":
                    started[o["agentId"]] = (o.get("label"), run)
                elif o.get("type") == "result":
                    done.add(o["agentId"])
        except FileNotFoundError:
            pass
    finished = {label for agent, (label, run) in started.items() if agent in done}
    running = [label for agent, (label, run) in started.items() if agent not in done and run == runs[-1]]
    short = " ".join(x.split(":", 1)[0] + ":" + x.split(":")[-1] for x in running)[:110]
    print(f"{name:15} done={len(finished):2} running={len(running):2} {short}")
