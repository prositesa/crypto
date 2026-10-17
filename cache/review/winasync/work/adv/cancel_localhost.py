import sys
from adv.common import *  # noqa
from adv.cancel_connect import scenario

run_isolated(lambda: scenario("plain", 5), name="warmup")
bad = 0
total = 0
for sleep in (0.20, 0.25, 0.255, 0.26, 0.265, 0.27, 0.28, 0.30):
    for k in range(0, 9):
        out = run_isolated(lambda: scenario("localhost", k, sleep), name=f"{sleep}/{k}")
        res = out.get("result", {})
        total += 1
        problems = bool(out.get("warnings") or out.get("unraisables") or out.get("tasks_left") or res.get("unfinished") or res.get("server_stop_timeout") or out.get("open_transports"))
        if problems:
            bad += 1
            print("BAD", sleep, k, res.get("outcome"), [w[:80] for w in out.get("warnings", [])][:2], res.get("server_stop_timeout"))
print("localhost", total, "runs", bad, "bad")
