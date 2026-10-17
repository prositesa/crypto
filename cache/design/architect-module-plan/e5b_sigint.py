import asyncio, signal, threading, time, os, sys
def watchdog():
    time.sleep(8); print("WATCHDOG: still hung after 8 s -> exit 3", flush=True); os._exit(3)
threading.Thread(target=watchdog, daemon=True).start()
t0 = time.perf_counter()
async def main():
    handler = signal.getsignal(signal.SIGINT)
    print("SIGINT handler inside run():", handler, flush=True)
    old = signal.set_wakeup_fd(-1)
    print("wakeup fd registered by the loop:", old, flush=True)
    if old != -1:
        signal.set_wakeup_fd(old)
    q = asyncio.Queue()
    try:
        await q.get()
    except asyncio.CancelledError:
        print(f"CancelledError after {time.perf_counter()-t0:.2f}s", flush=True)
        raise
mode = sys.argv[1]
if mode == "thread_raise":
    threading.Timer(0.6, lambda: signal.raise_signal(signal.SIGINT)).start()
elif mode == "thread_interrupt_main":
    import _thread
    threading.Timer(0.6, _thread.interrupt_main).start()
try:
    asyncio.run(main())
except KeyboardInterrupt:
    print(f"KeyboardInterrupt after {time.perf_counter()-t0:.2f}s", flush=True)
