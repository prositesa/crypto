import sys, time
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO/.cache/review/B-mutation")
import mut
targets = sys.argv[1:]
for t in targets:
    s = time.monotonic()
    code, out = mut.run_pytest([t], timeout=600)
    last = out.strip().splitlines()[-1] if out.strip() else ""
    print(f"{t:75} code={code} {time.monotonic()-s:6.1f}s  {last[:100]}", flush=True)
