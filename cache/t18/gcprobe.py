import gc, sys, time, os
sys.path.insert(0, ".")
sys.path.insert(0, "src")
import tracemalloc
from tests.integration.marketdata.matrix import CASES, run_case
from tests.integration.marketdata import test_replay_no_flap as nf
def rss():
    import ctypes
    from ctypes import wintypes
    class PMC(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
    p = PMC(); p.cb = ctypes.sizeof(p)
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(p), p.cb)
    return p.WorkingSetSize // (1024*1024)
print("rss", rss())
for c in CASES[:6]:
    t = time.perf_counter(); run_case(c.key); print(c.key, round(time.perf_counter()-t, 2), "rss", rss())
t = time.perf_counter(); gc.collect(); print("gc", round(time.perf_counter()-t, 3), "objects", len(gc.get_objects()))
t = time.perf_counter(); nf.shipped(); print("shipped", round(time.perf_counter()-t, 2), "rss", rss())
t = time.perf_counter(); gc.collect(); print("gc", round(time.perf_counter()-t, 3), "objects", len(gc.get_objects()))
t = time.perf_counter(); nf.scaled(); print("scaled", round(time.perf_counter()-t, 2), "rss", rss())
t = time.perf_counter(); gc.collect(); print("gc", round(time.perf_counter()-t, 3), "objects", len(gc.get_objects()))
