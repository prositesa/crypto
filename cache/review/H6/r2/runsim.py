import sys
import runpy
sys.argv = ["h6_sim.py", *sys.argv[1:]]
import simcore  # noqa: F401  (the corrected sim core)
src = open(r"C:/Users/NSDAA/CRYPTO/.cache/review/H6/work/audit/h6_sim.py", encoding="utf-8").read()
tail = src.split("def pretty(report", 1)[1]
code = "from simcore import *\nfrom simcore import Sim, S, WATCH\nimport sys, time\nfrom collections import Counter\nfrom tests.unit.marketdata.support import run_async\n\ndef pretty(report" + tail
exec(compile(code, "h6_sim_tail", "exec"), {"__name__": "__main__"})
