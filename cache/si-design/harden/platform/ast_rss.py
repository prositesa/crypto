import ast, os, sys, time, ctypes
from ctypes import wintypes
class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
k32 = ctypes.WinDLL("kernel32"); psapi = ctypes.WinDLL("psapi")
k32.GetCurrentProcess.restype = wintypes.HANDLE
psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
def rss():
    c = PMC(); c.cb = ctypes.sizeof(c)
    psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return c.WorkingSetSize/2**20, c.PeakWorkingSetSize/2**20
root = sys.argv[1]
files = []
for top in ("src", "tests", "scripts"):
    for dp, dn, fn in os.walk(os.path.join(root, top)):
        for f in fn:
            if f.endswith(".py"):
                files.append(os.path.join(dp, f))
print("start rss/peak MB", rss())
t0 = time.perf_counter()
keep = [ast.parse(open(p, "rb").read(), p) for p in files]
print(f"one tree retained: {time.perf_counter()-t0:.2f}s rss/peak MB", rss())
keep2 = [ast.parse(open(p, "rb").read(), p) for p in files]
print("two trees retained: rss/peak MB", rss())
