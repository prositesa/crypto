import asyncio, ctypes, gc, sys, time
from ctypes import wintypes
from adv.common import *

class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

def ws():
    pmc = PMC(); pmc.cb = ctypes.sizeof(pmc)
    k32 = ctypes.windll.kernel32; psapi = ctypes.windll.psapi
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), wintypes.DWORD]
    psapi.GetProcessMemoryInfo(ctypes.c_void_p(k32.GetCurrentProcess()), ctypes.byref(pmc), pmc.cb)
    return pmc.WorkingSetSize / 2**20, pmc.PeakWorkingSetSize / 2**20

async def main(cap, n_msgs, compression):
    server = ScriptedWsServer(compression=compression, max_size=None)
    await server.start()
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(server.origin, max_frame_bytes=cap, compression=compression), clock)
    session = await transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
    peer = server.latest
    text = "0" * (cap - 1)
    gc.collect()
    base, _ = ws()
    sent = 0
    async def blast():
        nonlocal sent
        for _ in range(n_msgs):
            await peer.send_text(text)
            sent += 1
    b = asyncio.create_task(blast())
    await asyncio.sleep(2.0)
    cur, peak = ws()
    stalled_sent = sent
    # now drain
    got = 0
    while got < n_msgs:
        await session.receive(); got += 1
    await b
    print(f"cap={cap/2**20:.0f}MiB compression={compression}: sent-before-stall={stalled_sent} of {n_msgs}; working set base={base:.0f}MiB during stall={cur:.0f}MiB (+{cur-base:.0f}); peak={peak:.0f}MiB")
    await transport.aclose(); await server.stop()

cap = int(float(sys.argv[1]) * 2**20); n = int(sys.argv[2]); comp = sys.argv[3] == "1"
asyncio.run(main(cap, n, comp))
