import asyncio, sys, time, platform, ssl, os
print("python", sys.version)
print("platform", platform.platform())
for n in ("monotonic", "perf_counter", "time", "process_time"):
    ci = time.get_clock_info(n)
    print(n, ci.implementation, "resolution", ci.resolution, "monotonic", ci.monotonic, "adjustable", ci.adjustable)
# measure the real granularity of monotonic_ns and perf_counter_ns
def gran(fn):
    seen = set(); last = fn(); deltas = []
    for _ in range(2_000_000):
        v = fn()
        if v != last:
            deltas.append(v - last); last = v
            if len(deltas) >= 200: break
    deltas.sort()
    return deltas[len(deltas)//2] if deltas else None, min(deltas) if deltas else None
print("monotonic_ns step median/min ns:", gran(time.monotonic_ns))
print("perf_counter_ns step median/min ns:", gran(time.perf_counter_ns))
print("time_ns step median/min ns:", gran(time.time_ns))
async def main():
    loop = asyncio.get_running_loop()
    print("running loop:", type(loop).__module__ + "." + type(loop).__name__)
    print("loop.time() is time.monotonic:", abs(loop.time() - time.monotonic()) < 0.05)
asyncio.run(main())
print("policy default (3.14):", [n for n in dir(asyncio) if "Policy" in n][:8])
print("ssl:", ssl.OPENSSL_VERSION)
print("env proxies in process:", {k: ("set" if v else "") for k, v in os.environ.items() if "proxy" in k.lower()})
import urllib.request
print("urllib.request.getproxies():", urllib.request.getproxies())
print("proxy_bypass fstream:", urllib.request.proxy_bypass("fstream.binance.com:443"))
