"""AR-VP-03 measurements. Throwaway: runs only inside .cache/apsw-throwaway/venv, nothing is installed
in the project. Run: venv/Scripts/python.exe -I measure_apsw.py DIRECTORY
"""

import hashlib
import json
import pathlib
import sqlite3
import sys
import time
import traceback

import apsw

work = pathlib.Path(sys.argv[1])
work.mkdir(parents=True, exist_ok=True)
out: dict[str, object] = {}


def step(name):
    def decorator(func):
        try:
            out[name] = func()
        except BaseException as exc:  # noqa: BLE001
            out[name] = {"EXCEPTION": f"{type(exc).__module__}.{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-800:]}
        return func

    return decorator


def sha(path):
    p = pathlib.Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.exists() else None


@step("identity")
def _():
    package_dir = pathlib.Path(apsw.__file__).parent
    return {
        "apsw_version": apsw.apsw_version(),
        "sqlite_lib_version": apsw.sqlite_lib_version(),
        "sqlite_source_id": apsw.sqlite3_sourceid(),
        "using_amalgamation": getattr(apsw, "using_amalgamation", "attribute missing"),
        "stdlib_sqlite3_version_in_same_interpreter": sqlite3.sqlite_version,
        "python": sys.version.split()[0],
        "package_files": sorted(f"{p.name} {p.stat().st_size}" for p in package_dir.iterdir() if p.is_file() and p.suffix in {".pyd", ".dll", ".py", ".pyi"}),
        "sqlite3_dll_shipped_in_package": any(p.name.lower().startswith("sqlite3") and p.suffix == ".dll" for p in package_dir.rglob("*")),
        "threadsafety": getattr(apsw, "threadsafety", None),
        "compile_options_subset": [o for o in apsw.compile_options if o.startswith(("THREADSAFE", "ENABLE_", "DEFAULT_WAL", "DEFAULT_SYNC", "OMIT_", "SECURE_DELETE", "SOUNDEX", "MAX_"))][:40],
        "has_dbapi_module": hasattr(apsw, "dbapi"),
    }


@step("grade_by_AR_D_07")
def _():
    major, minor, patch = (int(x) for x in apsw.sqlite_lib_version().split(".")[:3])
    fixed = (major, minor, patch) >= (3, 51, 3) or (major, minor) == (3, 50) and patch >= 7 or (major, minor) == (3, 44) and patch >= 6
    return {"measured": apsw.sqlite_lib_version(), "fixed_release": fixed, "grade": "PASS" if fixed else "WARN or BLOCKER"}


@step("api_surface")
def _():
    conn = apsw.Connection(":memory:")
    names = ["config", "authorizer", "set_authorizer", "pragma", "cursor", "execute", "backup", "wal_checkpoint", "readonly", "filename", "db_filename", "set_busy_timeout", "limit"]
    result = {n: hasattr(conn, n) for n in names}
    result["DBCONFIG_constants"] = {n: getattr(apsw, n) for n in ("SQLITE_DBCONFIG_DEFENSIVE", "SQLITE_DBCONFIG_TRUSTED_SCHEMA", "SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE") if hasattr(apsw, n)}
    conn.close()
    return result


@step("dbconfig_and_authorizer")
def _():
    conn = apsw.Connection(":memory:")
    result = {}
    result["config(DEFENSIVE, 1)"] = conn.config(apsw.SQLITE_DBCONFIG_DEFENSIVE, 1)
    result["config(DEFENSIVE) read back"] = conn.config(apsw.SQLITE_DBCONFIG_DEFENSIVE, -1)
    result["config(TRUSTED_SCHEMA, 0)"] = conn.config(apsw.SQLITE_DBCONFIG_TRUSTED_SCHEMA, 0)
    result["config(TRUSTED_SCHEMA) read back"] = conn.config(apsw.SQLITE_DBCONFIG_TRUSTED_SCHEMA, -1)
    seen = []

    def deny_all(action, p1, p2, dbname, trigger):
        seen.append(action)
        return apsw.SQLITE_DENY

    conn.authorizer = deny_all
    try:
        conn.execute("select 1")
        result["authorizer_denies"] = False
    except apsw.Error as exc:
        result["authorizer_denies"] = f"{type(exc).__name__}: {exc}"
    result["authorizer_actions_seen"] = seen[:3]
    conn.authorizer = None
    conn.close()
    return result


@step("wal_strict_pragmas")
def _():
    path = work / "pragmas.db"
    conn = apsw.Connection(str(path))
    result = {
        "journal_mode=wal": conn.pragma("journal_mode", "wal"),
        "synchronous=FULL": conn.pragma("synchronous", "FULL"),
        "foreign_keys=ON": conn.pragma("foreign_keys", "ON"),
        "busy_timeout": conn.pragma("busy_timeout", 5000),
    }
    conn.execute("create table t (id integer primary key, v text not null) strict")
    try:
        conn.execute("insert into t (v) values (?)", (5,))
        conn.execute("insert into t (v) values (?)", ("text",))
        result["strict_accepts_text"] = list(conn.execute("select v from t"))
    except apsw.Error as exc:
        result["strict_insert"] = f"{type(exc).__name__}: {exc}"
    conn.close()
    return result


@step("ar_vp01_on_apsw_sqlite_3_53")
def _():
    path = work / "vp01.db"
    w = apsw.Connection(str(path))
    w.pragma("journal_mode", "wal")
    w.pragma("wal_autocheckpoint", 0)
    w.execute("create table t (id integer primary key, v text not null) strict")
    with w:
        for _i in range(200):
            w.execute("insert into t (v) values (?)", ("x" * 100,))
    wal = path.with_name(path.name + "-wal")
    rows = []
    for mode in ("PASSIVE", "FULL", "RESTART", "TRUNCATE"):
        r = apsw.Connection(str(path), flags=apsw.SQLITE_OPEN_READONLY)
        r.pragma("query_only", "on")
        before = (sha(path), path.stat().st_size, sha(wal), wal.stat().st_size)
        t0 = time.perf_counter()
        try:
            res = list(r.execute(f"pragma wal_checkpoint({mode})"))
            outcome = f"rows={res}"
        except apsw.Error as exc:
            outcome = f"{type(exc).__name__}: {exc}"
        seconds = round(time.perf_counter() - t0, 2)
        after = (sha(path), path.stat().st_size, sha(wal), wal.stat().st_size)
        still = list(r.execute("select count(*) from t"))
        r.close()
        rows.append({"mode": mode, "outcome": outcome, "seconds": seconds, "main_changed": before[0] != after[0], "wal_changed": before[2:] != after[2:], "still_reads": still})
    # contrast: read-write + query_only
    rw = apsw.Connection(str(path))
    rw.pragma("query_only", "on")
    before = (sha(path), path.stat().st_size, sha(wal), wal.stat().st_size)
    contrast_res = list(rw.execute("pragma wal_checkpoint(TRUNCATE)"))
    after = (sha(path), path.stat().st_size, sha(wal), wal.stat().st_size)
    rw.close()
    w.close()
    return {"ro_attempts": rows, "rw_query_only_truncate": {"rows": contrast_res, "main_changed": before[0] != after[0], "wal_size_before_after": [before[3], after[3]]}}


@step("sqlalchemy_core_through_apsw_dbapi")
def _():
    import sqlalchemy as sa

    result = {"sqlalchemy": sa.__version__}
    path = work / "sa.db"
    attempts = {}
    for label, url, kwargs in (
        ("pysqlite dialect with module=apsw.dbapi", f"sqlite:///{path.as_posix()}", {"module": apsw.dbapi}),
    ):
        try:
            engine = sa.create_engine(url, **kwargs)
            with engine.begin() as cx:
                cx.execute(sa.text("create table if not exists t (id integer primary key, v text not null) strict"))
                cx.execute(sa.text("insert into t (v) values (:v)"), {"v": "hello"})
            with engine.connect() as cx:
                got = cx.execute(sa.text("select v from t")).fetchall()
                version = cx.execute(sa.text("select sqlite_version()")).scalar()
            attempts[label] = {"ok": True, "rows": [tuple(r) for r in got], "engine_sqlite_version": version, "dialect": engine.dialect.name + "+" + engine.dialect.driver}
            engine.dispose()
        except BaseException as exc:  # noqa: BLE001
            attempts[label] = {"ok": False, "error": f"{type(exc).__module__}.{type(exc).__name__}: {str(exc)[:400]}"}
    result["attempts"] = attempts
    result["bundled_dialects"] = sorted(__import__("sqlalchemy.dialects.sqlite", fromlist=["x"]).__dict__.get("__all__", []) or [])
    return result


print(json.dumps(out, indent=1, default=str))
