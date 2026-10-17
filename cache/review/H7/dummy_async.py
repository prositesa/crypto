"""Scratch (H7): harness check for ctrlc_launcher.py; no network. Sleeps 60 s in asyncio.run."""

import asyncio
import sys
import time


async def main() -> int:
    started = time.monotonic()
    try:
        await asyncio.sleep(60)
    except asyncio.CancelledError:
        task = asyncio.current_task()
        if task is not None:
            task.uncancel()
        await asyncio.sleep(0.1)
        print(f"cancelled after {time.monotonic() - started:.1f} s; loop {type(asyncio.get_running_loop()).__name__}")
        return 7
    print("not cancelled")
    return 0


sys.exit(asyncio.run(main()))
