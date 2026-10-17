import time, asyncio, sys, platform, statistics
for name in ("time", "monotonic", "perf_counter"):
    i = time.get_clock_info(name)
    print(name, i.implementation, "resolution", i.resolution, "monotonic", i.monotonic, "adjustable", i.adjustable)
# step distribution
def steps(fn, n=200000):
    out = set()
    last = fn()
    for _ in range(n):
        cur = fn()
        if cur != last:
            out.add(cur - last)
            last = cur
    return sorted(out)[:5], len(out)
print("monotonic_ns smallest steps:", steps(time.monotonic_ns))
print("time_ns smallest steps:", steps(time.time_ns))
print("perf_counter_ns smallest steps:", steps(time.perf_counter_ns))
async def main():
    loop = asyncio.get_running_loop()
    print("loop class", type(loop).__name__, "loop.time res", time.get_clock_info("monotonic").resolution)
    for target in (0.001, 0.005, 0.010, 0.050):
        samples = []
        for _ in range(40):
            t0 = time.perf_counter_ns()
            await asyncio.sleep(target)
            samples.append((time.perf_counter_ns() - t0) / 1e6)
        print(f"sleep({target*1000:.0f} ms): min {min(samples):.2f} median {statistics.median(samples):.2f} p95 {sorted(samples)[int(.95*len(samples))]:.2f} max {max(samples):.2f} ms")
asyncio.run(main())
print(sys.version)
