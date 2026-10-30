"""Where does a bench write's time go? (scratch profiling, never committed)."""

import cProfile
import pstats
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "/src/src")
from trader_safebox.gate import bench  # noqa: E402
from trader_safebox.ledger import Ledger  # noqa: E402

sys.setswitchinterval(0.001)


def run(label: str, **patches: object) -> None:
    saved = {name: getattr(bench, name) for name in patches}
    for name, value in patches.items():
        setattr(bench, name, value)
    try:
        with tempfile.TemporaryDirectory() as folder:
            report = bench.run(Path(folder), writes=1500)
        print(label, f"p50={report.p50_ms:.3f} p99={report.p99_ms:.3f} p999={report.p999_ms:.3f} max={report.max_ms:.3f}")
    finally:
        for name, value in saved.items():
            setattr(bench, name, value)


class NoLoad:
    documents = 0

    def __enter__(self) -> "NoLoad":
        return self

    def __exit__(self, *_: object) -> None:
        return None


class NoWal(Ledger):
    def record(self, kind, fields):  # type: ignore[no-untyped-def]
        if fields.get("reason") == "BENCH_WAL_COMMIT":
            return 0
        return super().record(kind, fields)


run("full")
run("no-load", _Load=NoLoad)
run("no-wal", Ledger=NoWal)
run("no-load-no-wal", _Load=NoLoad, Ledger=NoWal)
profile = cProfile.Profile()
profile.enable()
run("profiled-no-load", _Load=NoLoad)
profile.disable()
pstats.Stats(profile).sort_stats("cumulative").print_stats(25)
