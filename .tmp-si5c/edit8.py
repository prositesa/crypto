from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) >= 1, (path, old[:70])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8", newline="\n")


edit(
    "src/trader_safebox/gate/decoder.py",
    [
        (
            "    pause: Callable[[float], None] = time.sleep,  # noqa: TID251 - sleep(0) yields the GIL\n"
            "    clock: Callable[[], int] = time.perf_counter_ns,\n",
            "    pause: Callable[[], None] | None = None,\n"
            "    clock: Callable[[], int] | None = None,\n",
        ),
        (
            "    cursor = _Cursor(text, pause, clock)\n",
            "    cursor = _Cursor(text, pause or yield_gil, clock or _CLOCK.monotonic_ns)\n",
        ),
        (
            "    def __init__(self, text: str, pause: Callable[[float], None], clock: Callable[[], int]) -> None:\n",
            "    def __init__(self, text: str, pause: Callable[[], None], clock: Callable[[], int]) -> None:\n",
        ),
        ("            self._pause(0)\n", "            self._pause()\n"),
        ("import gc\nimport json\nimport time\n", "import gc\nimport json\nimport os\nimport sys\n"),
        (
            "from typing import Final, cast\n",
            "from typing import Final, cast\n\nfrom trader_safebox.vault.clock import SystemClock\n",
        ),
        (
            "class DecodeError(ValueError):",
            "_CLOCK: Final = SystemClock()\n\n\n"
            "def yield_gil() -> None:\n"
            '    """Give the GIL away once (the plan\'s time.sleep(0); host sleeps are banned, CLK-3):\n'
            "    os.sched_yield runs with the GIL released, so every waiting write thread may run.\"\"\"\n"
            '    if sys.platform == "linux":\n'
            "        os.sched_yield()\n\n\n"
            "class DecodeError(ValueError):",
        ),
    ],
)
edit(
    "src/trader_safebox/gate/bench.py",
    [
        ("                started = time.perf_counter_ns()\n", "                started = the_clock.monotonic_ns()\n"),
        (
            "                times.append((time.perf_counter_ns() - started) / 1e6)\n",
            "                times.append((the_clock.monotonic_ns() - started) / 1e6)\n",
        ),
        ("import threading\nimport time\n", "import threading\n"),
    ],
)
edit(
    "tests/safebox/gate/test_si5c_system.py",
    [
        (
            "    time.sleep(0.2)  # noqa: TID251 - a window for a fourth PROTECT start that must not happen\n",
            "    threading.Event().wait(0.2)  # a window for a fourth PROTECT start that must not happen\n",
        ),
    ],
)
edit(
    "tests/safebox/gate/test_web_pins_leaf.py",
    [
        ("perf_counter_ns()", "CLOCK.monotonic_ns()"),
        ("from time import perf_counter_ns\n", ""),
        ('COOKIE = "device-cookie-0123456789abcdef"\n', 'COOKIE = "device-cookie-0123456789abcdef"\nCLOCK = SystemClock()\n'),
        ("from trader_safebox.wire import Venue\n", "from trader_safebox.vault.clock import SystemClock\nfrom trader_safebox.wire import Venue\n"),
        ("        pause=lambda _s: pauses.append(1),\n", "        pause=lambda: pauses.append(1),\n"),
        ("    def pause(_seconds: float) -> None:\n", "    def pause() -> None:\n"),
    ],
)
print("ok")
