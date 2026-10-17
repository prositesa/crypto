"""A virtual-time asyncio event loop for tests with real loopback sockets (Windows Selector loop).

Virtual time jumps to the next timer only when no I/O is ready after a short REAL grace wait, so library timers
(open_timeout, close_timeout, ping_interval/ping_timeout, asyncio.sleep, asyncio.timeout) run on a fake clock.
"""
import asyncio
import os

REAL_GRACE_S = float(os.environ.get("REAL_GRACE_S", "0.003"))


class VirtualTimeLoop(asyncio.SelectorEventLoop):
    def __init__(self, grace_s: float = REAL_GRACE_S):
        super().__init__()
        self._virtual_now = 1000.0
        real = self._selector
        outer = self

        class Gate:
            def __getattr__(self, name):
                return getattr(real, name)

            def select(self, timeout=None):
                ready = real.select(0)
                if ready or timeout is None or timeout <= 0:
                    return ready if (ready or timeout is not None) else real.select(None)
                ready = real.select(min(timeout, grace_s))
                if ready:
                    return ready
                outer._virtual_now += timeout
                return []

        self._selector = Gate()

    def time(self):
        return self._virtual_now

    def advance(self, seconds: float) -> None:
        """Move virtual time forward by hand (rarely needed; timers fire on the next iteration)."""
        self._virtual_now += seconds
