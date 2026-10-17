import sys, time
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.integration.marketdata import matrix as M
total=time.perf_counter()
for case in M.CASES:
    t=time.perf_counter()
    run = M.run_case(case.key)
    d = M.detect(run)
    col = M.collateral(run)
    print(f"{case.key:28s} detected={d.detected!s:5s} at={d.at_ms} {d.signal:45s} desyncs={M.desyncs(run)} back={M.book_is_back(run, run.fault.facts['onset_ms'], 6000) if case.victim in run.recording.watch else '-'} eq={M.book_equals_truth(run) if case.victim in run.recording.watch else '-'} collateral={col} ({time.perf_counter()-t:.2f}s)")
print("total", round(time.perf_counter()-total,1))
