"""Apply one text mutation at a time to the MUTATION COPY (.cache/review/h2-ob/work_mut), run the
named tests there, restore the file. The real tree is never touched.

Usage: python -I -X utf8 mut_runner.py SPEC.py LOG [label-prefix ...]
SPEC.py defines MUTANTS = [(label, path, old, new, tests)] and optional EXTRA_TESTS.
"""

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

MUT = "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/work_mut"
PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"


def load(spec_path):
    spec = importlib.util.spec_from_file_location("spec", spec_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pytest(tests, timeout):
    pyc = tempfile.mkdtemp(prefix="pyc_", dir="C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob")
    env = dict(os.environ, PYTHONPATH=MUT + "/src", PYTHONDONTWRITEBYTECODE="1", PYTHONPYCACHEPREFIX=pyc)
    env.pop("PYTHONUTF8", None)
    try:
        proc = subprocess.run([PY, "-m", "pytest", *tests, "-x", "-q", "--no-header", "-p", "no:cacheprovider"],
                              cwd=MUT, env=env, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return "TIMEOUT", ""
    finally:
        shutil.rmtree(pyc, ignore_errors=True)
    out = proc.stdout + proc.stderr
    failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", out, re.M)
    if failed:
        return "KILLED", failed[0]
    if proc.returncode == 0:
        return "SURVIVED", out.strip().splitlines()[-1] if out.strip() else ""
    return f"RC{proc.returncode}", out[-300:].replace("\n", " | ")


def main():
    spec = load(sys.argv[1])
    log = open(sys.argv[2], "a", encoding="utf-8")
    prefixes = tuple(sys.argv[3:])
    timeout = getattr(spec, "TIMEOUT", 900)
    for label, path, old, new, tests in spec.MUTANTS:
        if prefixes and not label.startswith(prefixes):
            continue
        full = os.path.join(MUT, path)
        original = open(full, "rb").read()
        text = original.decode("utf-8")
        count = text.count(old)
        if count != 1:
            line = f"{label}: NOT APPLICABLE (pattern found {count} times)"
            print(line, flush=True)
            log.write(line + "\n")
            log.flush()
            continue
        t0 = time.time()
        try:
            open(full, "wb").write(text.replace(old, new).encode("utf-8"))
            verdict, detail = pytest(tests, timeout)
        finally:
            open(full, "wb").write(original)
        line = f"{label}: {verdict} {detail} ({time.time() - t0:.0f}s)"
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()


if __name__ == "__main__":
    main()
