"""Fire a chain of GETs right after a UTC minute boundary so the used-weight counter is nearly fresh.
usage: chain.py OFFSET_S label|/path|k=v&k=v  label|/path|k=v ...   (OFFSET_S < 0 => no wait)"""
import sys, os, time, importlib.util, urllib.parse
from datetime import datetime, timezone
spec = importlib.util.spec_from_file_location("rest", os.path.join(os.path.dirname(os.path.abspath(__file__)), "rest.py"))
rest = importlib.util.module_from_spec(spec); spec.loader.exec_module(rest)
off = float(sys.argv[1])
if off >= 0:
    now = time.time()
    target = (int(now // 60) + 1) * 60 + off
    # local clock vs exchange offset is small (<~150 ms); no correction applied
    time.sleep(max(0, target - now))
prev = None
for a in sys.argv[2:]:
    label, path, q = a.split("|")
    params = dict(urllib.parse.parse_qsl(q))
    st, h, raw = rest.get(label, path, params)
    uw = h.get("x-mbx-used-weight-1m")
    uw = int(uw) if uw is not None else None
    if prev is not None and uw is not None:
        print(f"      delta vs previous reading = {uw - prev}")
    prev = uw
