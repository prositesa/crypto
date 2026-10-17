import subprocess, sys, os
files = """tests/unit/domain/test_market_quality.py
tests/unit/domain/test_market_quality_rules.py
tests/unit/domain/test_market_quality_aggregation.py
tests/unit/marketdata/test_hub_verdicts.py
tests/unit/marketdata/test_publisher.py
tests/unit/marketdata/test_session.py
tests/unit/marketdata/test_hub_startup.py
tests/unit/marketdata/test_snapshots.py
tests/unit/marketdata/test_link.py
tests/unit/marketdata/test_supervisor_lifecycle.py
tests/unit/marketdata/test_rotation.py
tests/unit/marketdata/test_ingest.py
tests/unit/marketdata/test_resync.py
tests/unit/marketdata/test_topcheck.py
tests/unit/marketdata/test_book_sync_core.py
tests/unit/marketdata/test_book_sync_generations.py
tests/unit/marketdata/test_reconcile.py
tests/unit/marketdata/test_hub_api.py
tests/unit/marketdata/test_candle_store_repair.py
tests/unit/marketdata/test_history_bootstrap.py
tests/unit/marketdata/test_candle_keeper.py
tests/unit/marketdata/test_universe.py
tests/unit/binance_market/test_market_client_failures.py""".split()
def count(base, src):
    env = dict(os.environ); env["PYTHONPATH"] = src; env["PYTHONDONTWRITEBYTECODE"]="1"
    res = {}
    for f in files:
        out = subprocess.run([r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe","-m","pytest","--collect-only","-q","-p","no:cacheprovider",f],cwd=base,env=env,capture_output=True,text=True,encoding="utf-8",errors="replace").stdout
        n = sum(1 for ln in out.splitlines() if "::" in ln)
        res[f] = n
    return res
new = count(r"C:/Users/NSDAA/CRYPTO", r"C:/Users/NSDAA/CRYPTO/src")
old = count(r"C:/Users/NSDAA/CRYPTO/.cache/review/B-mutation/work", r"C:/Users/NSDAA/CRYPTO/.cache/review/B-mutation/work/src")
tot_new = tot_old = 0
for f in files:
    print(f"{f.split('/')[-1]:45} old {old[f]:5} new {new[f]:5} +{new[f]-old[f]}")
    tot_new += new[f]; tot_old += old[f]
print("total", tot_old, tot_new, tot_new - tot_old)
