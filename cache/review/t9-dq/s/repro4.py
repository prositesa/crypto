import sys
sys.path.insert(0, ".")
from tests.unit.domain.quality_support import NOW, POLICY as P, S
from trader_domain.market_quality import RestRttWindow, evaluate_rest_rtt
for host in ("a" * 41, "a" * 42, "a" * 48, "中"):
    w = RestRttWindow()
    w.add(host, NOW, 100.0)
    try:
        v = evaluate_rest_rtt(w, P, NOW)
        print(len(host), "evaluates:", v.state.value)
    except Exception as exc:
        print(len(host), repr(host[:3]), "add() accepted; evaluate_rest_rtt raises", type(exc).__name__, exc)
