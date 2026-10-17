"""Second batch of mutations (see mut.py)."""

S = "src/trader/marketdata/"

EXTRA = [
    (
        "M41 snapshot loop does not cancel its requests on exit",
        S + "snapshots.py",
        "            for task in running:\n                task.cancel()\n            if running:\n                await asyncio.wait(running)",
        "            pass",
        "book",
    ),
    (
        "M42 closing a feed does not wake the getters",
        S + "feeds.py",
        "        self._closed = True\n        while self._getters:\n            waiter = self._getters.popleft()\n            if not waiter.done():\n                waiter.set_result(None)",
        "        self._closed = True",
        "feeds",
    ),
    (
        "M43 rotation never due for the watchdog",
        S + "supervisor.py",
        "                and conn.watch.rotation_due(now)\n",
        "                and False\n",
        "link",
    ),
    (
        "M44 no wait after an abandoned rotation",
        S + "rotation.py",
        "ROTATION_RETRY_NS: Final = 300 * NS_PER_S",
        "ROTATION_RETRY_NS: Final = 0 * NS_PER_S",
        "link",
    ),
    (
        "M45 rotation takes no turn in the host budget",
        S + "supervisor.py",
        "            if not await self._reserve_slot(cycle):\n                return False\n",
        "",
        "link",
    ),
    (
        "M46 hand-over ignores a connection that died meanwhile",
        S + "supervisor.py",
        "        if not ready or old.done() or new.done():",
        "        if not ready:",
        "link",
    ),
    (
        "M47 after a hand-over the new connection is not the one watched",
        S + "supervisor.py",
        "                elif self._current is not active:\n                    continue  # the rotation switched while we waited: watch the new connection\n",
        "",
        "link",
    ),
    (
        "M48 a crashed task is not recorded",
        S + "supervisor.py",
        "            self._crashes.record(_crash_text(task))",
        "            pass",
        "link",
    ),
    (
        "M49 a cancelled link leaves its data in the store",
        S + "supervisor.py",
        "        self.policy.stop()\n        self._s.parts.store.mark_connection_down(self.name)",
        "        self.policy.stop()",
        "link",
    ),
    (
        "M50 commit leaves the active marker on the old generation",
        S + "book_sync.py",
        "        self._counters.generations_committed += 1\n        return True",
        "        self._counters.generations_committed += 1\n        self._active[link] = generation - 1\n        return True",
        "book",
    ),
    (
        "M51 snapshot request issued while one is in flight",
        S + "book_sync.py",
        "        if build is None or build.ticket is not None:\n            return\n        generation = entry.generation",
        "        if build is None:\n            return\n        generation = entry.generation",
        "book",
    ),
    (
        "M52 rebuild after resync cap ignores the cool-off",
        S + "resync.py",
        "            until = max(now_ns + self._settings.cooloff_ns, window[len(window) - allowed] + HOUR_NS)",
        "            until = window[len(window) - allowed] + HOUR_NS",
        "book",
    ),
]
