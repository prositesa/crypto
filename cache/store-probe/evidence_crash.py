import hashlib, json, sys, tempfile
from pathlib import Path
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.unit.store.support import start_child
from trader.store import Store, core_database_settings, lock_path_for
from trader_domain.clock import SystemClock

def sha(p): 
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]

out = {}
with tempfile.TemporaryDirectory(dir="C:/Users/NSDAA/CRYPTO/.cache/store-probe") as tmp:
    data = Path(tmp)
    settings = core_database_settings(data)
    main = settings.path
    wal = main.with_name("core.db-wal")
    shm = main.with_name("core.db-shm")
    child = start_child("hold-open-txn", data)
    try:
        pid = child.read_ready()
        out["alive"] = {"real_pid": pid, "wal_size": wal.stat().st_size, "main_size": main.stat().st_size, "lock_record": lock_path_for(main).read_text(encoding="utf-8")}
        child.kill()
        out["after_kill"] = {"wal_exists": wal.exists(), "wal_size": wal.stat().st_size, "shm_exists": shm.exists(), "main_sha": sha(main), "wal_sha": sha(wal), "lock_record_still_present": lock_path_for(main).read_text(encoding="utf-8")}
        with Store(SystemClock()) as store:
            reader = store.open_reader(settings)
            rows = reader.query("SELECT v FROM kv ORDER BY id")
            reader.close()
        out["read_only_open_after_kill"] = {"rows": [r[0] for r in rows], "main_sha": sha(main), "wal_sha": sha(wal), "wal_exists": wal.exists(), "wal_size": wal.stat().st_size}
        with Store(SystemClock()) as store:
            writer = store.open_writer(settings)
            out["next_writer"] = {"previous_exit_unclean": writer.previous_exit_unclean, "previous_holder_pid": writer.lock_acquisition.previous_holder.pid, "rows": [r[0] for r in writer.query("SELECT v FROM kv ORDER BY id")], "integrity_check": writer.query("PRAGMA integrity_check")[0][0], "grade": store.grade().grade.value}
        out["after_clean_close"] = sorted(p.name for p in data.iterdir())
    finally:
        child.dispose()
print(json.dumps(out, indent=1))
