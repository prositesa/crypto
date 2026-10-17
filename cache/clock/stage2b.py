"""Stage 2b: the survivors against every test directory the wide stage did not cover, one directory
at a time with a time limit, Credential-Manager tests excluded. Mutants already exist in m/<id>."""

import concurrent.futures
import json
import os
import subprocess
import time

ROOT = r"C:\Users\NSDAA\CRYPTO\.cache\clock"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
DIRS = [
    "tests/architecture",
    "tests/security",
    "tests/unit/boundary",
    "tests/unit/domain",
    "tests/unit/exchange_core",
    "tests/unit/scaffold",
    "tests/unit/store",
    "tests/unit/ctl",
]
IDS = ["A09", "S05", "S09"]
LIMIT_S = 900


def job(ident: str, target: str) -> dict[str, object]:
    cwd = os.path.join(ROOT, "m", ident)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(cwd, "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONUTF8", None)
    cmd = [PY, "-m", "pytest", target, "-p", "no:cacheprovider", "-q", "-x", "--no-header",
           "-m", "not probes and not soak and not windows_credman"]
    started = time.time()
    try:
        done = subprocess.run(  # noqa: S603
            cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=LIMIT_S,
        )
    except subprocess.TimeoutExpired:
        return {"id": ident, "dir": target, "verdict": "NOT COMPLETED (time limit)", "secs": LIMIT_S}
    out = done.stdout + done.stderr
    failed = [x for x in out.splitlines() if x.startswith(("FAILED", "ERROR"))]
    return {
        "id": ident, "dir": target,
        "verdict": "SURVIVED(dir)" if done.returncode == 0 else "KILLED",
        "detail": failed[0][:260] if failed else out.strip().splitlines()[-1][:260],
        "secs": round(time.time() - started),
    }


def main() -> None:
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(job, i, d) for i in IDS for d in DIRS]
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            results.append(result)
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
