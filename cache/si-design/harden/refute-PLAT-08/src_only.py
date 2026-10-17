# Retained AST RSS for src/ only (what the L10 project wheel carries), one and two trees, plus the largest real file.
import ast, os, sys, ctypes
from ctypes import wintypes
class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t), ("a", ctypes.c_size_t), ("b", ctypes.c_size_t), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
k32 = ctypes.WinDLL("kernel32"); psapi = ctypes.WinDLL("psapi")
k32.GetCurrentProcess.restype = wintypes.HANDLE
psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
def mem():
    c = PMC(); c.cb = ctypes.sizeof(c)
    psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return round(c.WorkingSetSize/2**20,1), round(c.PeakWorkingSetSize/2**20,1)
root = sys.argv[1]
mode = sys.argv[2]
files = []
for dp, dn, fn in os.walk(os.path.join(root, "src")):
    files += [os.path.join(dp, f) for f in fn if f.endswith(".py")]
if mode == "largest":
    p = os.path.join(root, "src", "trader_domain", "market_quality.py")
    print("start", mem()); t = ast.parse(open(p, "rb").read()); print("largest real file", os.path.getsize(p), mem()); sys.exit()
nbytes = sum(os.path.getsize(p) for p in files)
lines = sum(open(p, "rb").read().count(b"\n") for p in files)
print("files", len(files), "bytes", nbytes, "lines", lines, "start", mem())
k1 = [ast.parse(open(p, "rb").read(), p) for p in files]
print("one src tree", mem())
k2 = [ast.parse(open(p, "rb").read(), p) for p in files]
print("two src trees", mem())
