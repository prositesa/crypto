"""Does a second spelling of the DATABASE FILE NAME defeat the writer lock? Scratch only."""
import ctypes
import shutil
from pathlib import Path

from trader.store import Store, StoreError, DatabaseSettings, SynchronousMode
from trader_domain.clock import SystemClock

ROOT = Path(r"C:\Users\NSDAA\CRYPTO\.cache\rev-safety\store2")
if ROOT.exists():
    shutil.rmtree(ROOT)
ROOT.mkdir(parents=True)


def short(p: Path) -> str:
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(p), buf, 1024)
    return buf.value if n else ""


def second(spelling_name: str, base_name="core.db") -> str:
    d = ROOT / ("d" + str(abs(hash(spelling_name)) % 100000))
    d.mkdir()
    s1, s2 = Store(SystemClock()), Store(SystemClock())
    try:
        s1.open_writer(DatabaseSettings(path=d / base_name, synchronous=SynchronousMode.FULL)).execute(
            "CREATE TABLE IF NOT EXISTS t (id INTEGER PRIMARY KEY) STRICT")
        alt = d / spelling_name if spelling_name != "SHORT" else Path(short(d / base_name))
        if spelling_name == "SHORT" and not short(d / base_name):
            return "no 8.3 name available"
        try:
            w2 = s2.open_writer(DatabaseSettings(path=alt, synchronous=SynchronousMode.FULL))
            ver = w2.query("SELECT sqlite_version()")
            locks = sorted(p.name for p in d.iterdir())
            return f"SECOND WRITER OPENED via {alt.name!r}; files={locks}"
        except StoreError as e:
            return f"second refused: {type(e).__name__}"
    finally:
        s1.close()
        s2.close()


print("trailing dot :", second("core.db."))
print("trailing sp  :", second("core.db "))
print("short 8.3    :", second("SHORT", base_name="a_long_database_name.db"))
print("ads default  :", second("core.db::$DATA"))
