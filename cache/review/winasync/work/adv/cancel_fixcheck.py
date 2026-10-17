import sys
from adv.common import *  # noqa
import trader.adapters.base.transport.ws_transport as wt
from adv.cancel_connect import scenario
wt.HAPPY_EYEBALLS_DELAY_S = None
run_isolated(lambda: scenario("plain", 5), name="warmup")
for kind in ("plain", "wss", "deflate"):
    bad = 0; n = 0
    for k in range(0, 40):
        out = run_isolated(lambda: scenario(kind, k), name=f"{kind}/{k}")
        res = out.get("result", {})
        n += 1
        if out.get("warnings") or out.get("unraisables") or out.get("tasks_left") or res.get("unfinished") or res.get("server_stop_timeout") or out.get("open_transports"):
            bad += 1
            print("BAD", kind, k, res.get("outcome"), [w[:60] for w in out.get("warnings", [])][:1])
    print(kind, n, "runs", bad, "bad (happy_eyeballs_delay=None)")
