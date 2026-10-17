"""Reviewer probes of the Store on Windows: odd paths, aliasing, killed writer. Scratch only."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from trader.store import (
    Store, StoreError, WriterLockHeldError, core_database_settings, market_database_settings,
    DatabaseSettings, SynchronousMode, lock_path_for,
)
from trader_domain.clock import SystemClock

ROOT = Path(r"C:\Users\NSDAA\CRYPTO\.cache\rev-safety\store")
if ROOT.exists():
    shutil.rmtree(ROOT)
ROOT.mkdir(parents=True)


def attempt(label, fn):
    try:
        out = fn()
        print("OK     ", label, "|", out)
    except StoreError as e:
        print("REFUSED", label, "|", type(e).__name__, str(e)[:200])
    except Exception as e:  # noqa
        print("EXC    ", label, "|", type(e).__name__, str(e)[:200])


def open_close(d: Path, name="core.db"):
    d.mkdir(parents=True, exist_ok=True)
    with Store(SystemClock()) as st:
        w = st.open_writer(DatabaseSettings(path=d / name, synchronous=SynchronousMode.FULL))
        w.execute("CREATE TABLE IF NOT EXISTS t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        w.execute("INSERT INTO t(v) VALUES (?)", ("x",))
        return st.latest_grade.grade.value, w.query("SELECT count(*) FROM t")


attempt("plain", lambda: open_close(ROOT / "plain"))
attempt("arabic dir", lambda: open_close(ROOT / "\u0628\u064a\u0627\u0646\u0627\u062a"))
attempt("special chars", lambda: open_close(ROOT / "a b#c%d&e'f;g"))
attempt("percent-encoded lookalike", lambda: open_close(ROOT / "x%41y"))
attempt("question mark in db name (invalid on win)", lambda: open_close(ROOT / "q", name="co?re.db"))
attempt("db name with space and hash", lambda: open_close(ROOT / "n", name="core #1.db"))
attempt("ads name", lambda: open_close(ROOT / "ads", name="core.db:evil"))
attempt("device name", lambda: open_close(ROOT / "dev", name="NUL"))
attempt("trailing dot name", lambda: open_close(ROOT / "dot", name="core.db."))
attempt("trailing space name", lambda: open_close(ROOT / "sp", name="core.db "))
attempt("8.3 spelling twice", lambda: None)

# long path
def longpath(total):
    base = ROOT / "lp"
    pad = total - len(str(base / "core.db")) - 1
    d = base / ("p" * max(pad, 1))
    return open_close(d)
for total in (230, 246, 247, 250, 255):
    attempt(f"path len {total}", lambda t=total: longpath(t))

# settings validator vs actual: len(text)+12 < 260 allowed; try the maximum accepted
def max_accepted():
    for total in range(259, 230, -1):
        base = ROOT / "mx"
        pad = total - len(str(base / "core.db")) - 1
        d = base / ("m" * pad)
        try:
            DatabaseSettings(path=d / "core.db", synchronous=SynchronousMode.FULL)
        except Exception:
            continue
        return total, len(str(d / "core.db")), open_close(d)
attempt("max accepted by validator", max_accepted)

# same file via hard link under another name -> two lock sidecars
def hardlink():
    d = ROOT / "hl"
    d.mkdir()
    with Store(SystemClock()) as st:
        w1 = st.open_writer(DatabaseSettings(path=d / "core.db", synchronous=SynchronousMode.FULL))
        w1.execute("CREATE TABLE t (id INTEGER PRIMARY KEY) STRICT")
    os.link(d / "core.db", d / "alias.db")
    s1 = Store(SystemClock())
    s2 = Store(SystemClock())
    try:
        a = s1.open_writer(DatabaseSettings(path=d / "core.db", synchronous=SynchronousMode.FULL))
        try:
            b = s2.open_writer(DatabaseSettings(path=d / "alias.db", synchronous=SynchronousMode.FULL))
            return "BOTH writers opened on one inode via hardlink"
        except StoreError as e:
            return f"second refused: {e}"
    finally:
        s1.close(); s2.close()
attempt("hardlink alias", hardlink)

def symlink_file():
    d = ROOT / "sl"
    d.mkdir()
    real = d / "real.db"
    with Store(SystemClock()) as st:
        st.open_writer(DatabaseSettings(path=real, synchronous=SynchronousMode.FULL)).execute(
            "CREATE TABLE t (id INTEGER PRIMARY KEY) STRICT")
    try:
        os.symlink(real, d / "link.db")
    except OSError as e:
        return f"symlink not creatable without privilege: {e}"
    s1 = Store(SystemClock()); s2 = Store(SystemClock())
    try:
        s1.open_writer(DatabaseSettings(path=real, synchronous=SynchronousMode.FULL))
        try:
            s2.open_writer(DatabaseSettings(path=d / "link.db", synchronous=SynchronousMode.FULL))
            return "BOTH writers opened via symlink"
        except StoreError as e:
            return f"second refused: {e}"
    finally:
        s1.close(); s2.close()
attempt("symlink alias", symlink_file)

def junction_dir():
    d = ROOT / "jn"
    d.mkdir()
    real = d / "real"
    real.mkdir()
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(d / "alias"), str(real)], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        return "junction not creatable: " + r.stdout + r.stderr
    s1 = Store(SystemClock()); s2 = Store(SystemClock())
    try:
        s1.open_writer(DatabaseSettings(path=real / "core.db", synchronous=SynchronousMode.FULL))
        try:
            s2.open_writer(DatabaseSettings(path=d / "alias" / "core.db", synchronous=SynchronousMode.FULL))
            return "BOTH writers opened via junction"
        except StoreError as e:
            return f"second refused: {type(e).__name__}"
    finally:
        s1.close(); s2.close()
attempt("junction alias", junction_dir)

def short_name_and_case():
    d = ROOT / "CaseDir"
    d.mkdir()
    s1 = Store(SystemClock()); s2 = Store(SystemClock())
    try:
        s1.open_writer(DatabaseSettings(path=d / "core.db", synchronous=SynchronousMode.FULL))
        try:
            s2.open_writer(DatabaseSettings(path=Path(str(d).lower()) / "CORE.DB", synchronous=SynchronousMode.FULL))
            return "BOTH writers opened via case-variant spelling"
        except StoreError as e:
            return f"second refused: {type(e).__name__}"
    finally:
        s1.close(); s2.close()
attempt("case variant", short_name_and_case)

# forward slash / dotted path spelling
def odd_spelling():
    d = ROOT / "OS"
    d.mkdir()
    s1 = Store(SystemClock()); s2 = Store(SystemClock())
    try:
        s1.open_writer(DatabaseSettings(path=d / "core.db", synchronous=SynchronousMode.FULL))
        try:
            p = Path(str(d).replace("\\", "/") + "/./sub/../core.db")
            s2.open_writer(DatabaseSettings(path=p, synchronous=SynchronousMode.FULL))
            return "BOTH writers via ./sub/../ spelling"
        except StoreError as e:
            return f"second refused: {type(e).__name__}: {str(e)[:100]}"
    finally:
        s1.close(); s2.close()
attempt("dotdot spelling", odd_spelling)

# extended-length prefix spelling
def extended_prefix():
    d = ROOT / "EP"
    d.mkdir()
    s1 = Store(SystemClock()); s2 = Store(SystemClock())
    try:
        s1.open_writer(DatabaseSettings(path=d / "core.db", synchronous=SynchronousMode.FULL))
        try:
            p = Path("\\\\?\\" + str(d) + "\\core.db")
            s2.open_writer(DatabaseSettings(path=p, synchronous=SynchronousMode.FULL))
            return "BOTH writers via \\\\?\\ prefix"
        except StoreError as e:
            return f"second refused: {type(e).__name__}: {str(e)[:100]}"
    finally:
        s1.close(); s2.close()
attempt("extended prefix spelling", extended_prefix)
print("done")
