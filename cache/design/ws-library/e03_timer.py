import asyncio, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
async def main():
    loop = asyncio.get_running_loop()
    out = {"loop": type(loop).__name__}
    for want_ms in (1, 2, 5, 10, 20, 100):
        errs = []
        for _ in range(60 if want_ms < 50 else 15):
            t0 = time.monotonic_ns(); await asyncio.sleep(want_ms / 1000); d = time.monotonic_ns() - t0
            errs.append(d - want_ms * 1_000_000)
        out[f"sleep_{want_ms}ms_overshoot_us"] = {"min": round(min(errs)/1e3), "p50": round(common.pct(errs,50)/1e3), "max": round(max(errs)/1e3)}
    # call_later accuracy
    print(json.dumps(out))
common.run(main, sys.argv[1])
