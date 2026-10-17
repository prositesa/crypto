import pathlib


def patch(path: str, pairs: list[tuple[str, str]]) -> None:
    p = pathlib.Path(path)
    t = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert old in t, old[:90]
        t = t.replace(old, new)
    p.write_text(t, encoding="utf-8", newline="\n")


patch(
    "src/trader/marketdata/history.py",
    [
        (
            """    def __init__(self, reason: str, *, stopped: bool = False) -> None:
        self.reason = reason""",
            """    def __init__(self, reason: str, *, stopped: bool = False) -> None:
        \"\"\"Describe the failure.\"\"\"
        self.reason = reason""",
        ),
        (
            "def _progress(run: RunState, clock: Clock) -> HistoryProgress:",
            "def _progress(run: RunState, now_ns: int) -> HistoryProgress:",
        ),
        ("elapsed_ns=clock.monotonic_ns() - run.started_ns,", "elapsed_ns=now_ns - run.started_ns,"),
        (
            "run.progress(_progress(run, self._clock))",
            "run.progress(_progress(run, self._clock.monotonic_ns()))",
        ),
        (
            "progress(_progress(run, self._clock))",
            "progress(_progress(run, self._clock.monotonic_ns()))",
        ),
    ],
)
patch(
    "src/trader/marketdata/session.py",
    [
        (
            """    def __init__(self, *listeners: LinkListener) -> None:
        self._listeners = list(listeners)""",
            """    def __init__(self, *listeners: LinkListener) -> None:
        \"\"\"Create a fan-out over ``listeners``.\"\"\"
        self._listeners = list(listeners)""",
        ),
        (
            """    def __init__(self, store: CandleStore) -> None:
        self._store = store
        self.links: dict[str, str] = {}""",
            """    def __init__(self, store: CandleStore) -> None:
        \"\"\"Create the view over the candle store; the hub fills ``links`` with every plan.\"\"\"
        self._store = store
        self.links: dict[str, str] = {}""",
        ),
    ],
)
print("ok")
