# Peak working set (RSS) of one ast.parse on a hostile file under 1 MiB, plus a 256 KiB variant.
import ast, sys, ctypes
from ctypes import wintypes
class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t), ("a", ctypes.c_size_t), ("b", ctypes.c_size_t), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
k32 = ctypes.WinDLL("kernel32"); psapi = ctypes.WinDLL("psapi")
k32.GetCurrentProcess.restype = wintypes.HANDLE
psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
def mem():
    c = PMC(); c.cb = ctypes.sizeof(c)
    psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return round(c.WorkingSetSize/2**20,1), round(c.PeakWorkingSetSize/2**20,1), round(c.PeakPagefileUsage/2**20,1)
kind, size = sys.argv[1], int(sys.argv[2])
if kind == "calls":
    src = ("f()\n" * (size // 4)).encode()
else:
    src = ("x=[" + "a," * ((size - 4) // 2) + "]\n").encode()
print(kind, len(src), "before ws/peak_ws/peak_commit MB", mem())
tree = ast.parse(src)
print("after  ws/peak_ws/peak_commit MB", mem())
