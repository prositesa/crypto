import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "/src/src")
from trader_safebox.gate import bench, decoder  # noqa: E402

sys.setswitchinterval(0.001)


class NoLoad:
    documents = 0

    def __enter__(self) -> "NoLoad":
        return self

    def __exit__(self, *_: object) -> None:
        return None


class NoWal:
    def __init__(self, inner: sqlite3.Connection) -> None:
        self.inner = inner

    def execute(self, sql: str, *args: object) -> object:
        if sql.startswith("INSERT INTO bench_write"):
            return None
        return self.inner.execute(sql, *args)

    def close(self) -> None:
        self.inner.close()

    def __getattr__(self, name: str) -> object:
        return getattr(self.inner, name)


real_connect = sqlite3.connect


def run(label: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        report = bench.run(Path(folder))
    print(label, f"p50={report.p50_ms:.3f} p99={report.p99_ms:.3f} p999={report.p999_ms:.3f} max={report.max_ms:.3f}")


real_load = bench._Load
bench._Load = NoLoad  # type: ignore[misc]
run("no-load")
bench._Load = real_load  # type: ignore[misc]
bench.sqlite3.connect = lambda *a, **k: NoWal(real_connect(*a, **k))  # type: ignore[assignment]
run("no-wal")
bench.sqlite3.connect = real_connect  # type: ignore[assignment]
real_collect = decoder.gc.collect
decoder.gc.collect = lambda *a: 0  # type: ignore[assignment]
run("no-collect")
decoder.gc.collect = real_collect  # type: ignore[assignment]
