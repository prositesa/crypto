"""Apply one text mutation to a source file, run the named tests, restore the file, report."""
import os, re, shutil, subprocess, sys, json, tempfile
ROOT = r"C:/Users/NSDAA/CRYPTO"
PY = ROOT + "/.venv/Scripts/python.exe"

def run_mutation(label, path, old, new, tests, count=1):
    full = os.path.join(ROOT, path)
    original = open(full, "rb").read()
    text = original.decode("utf-8")
    if text.count(old) < 1:
        return f"{label}: ERROR old text not found"
    mutated = text.replace(old, new, count)
    pyc = tempfile.mkdtemp(prefix="pyc_", dir=ROOT + "/.cache/t12")
    try:
        open(full, "wb").write(mutated.encode("utf-8"))
        env = dict(os.environ, PYTHONPYCACHEPREFIX=pyc, PYTHONDONTWRITEBYTECODE="1")
        env.pop("PYTHONUTF8", None)
        proc = subprocess.run([PY, "-m", "pytest", *tests, "-x", "-q", "--no-header", "-p", "no:cacheprovider", "--timeout=120"] if False else [PY, "-m", "pytest", *tests, "-x", "-q", "--no-header", "-p", "no:cacheprovider"],
                              cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
        out = proc.stdout
        failed = re.findall(r"^FAILED (\S+)", out, re.M) + re.findall(r"^ERROR (\S+)", out, re.M)
        if failed:
            return f"{label}: KILLED by {failed[0]}"
        if proc.returncode == 0:
            return f"{label}: SURVIVED"
        return f"{label}: ?? rc={proc.returncode} {out[-200:]}"
    except subprocess.TimeoutExpired:
        return f"{label}: KILLED by timeout (hang)"
    finally:
        open(full, "wb").write(original)
        shutil.rmtree(pyc, ignore_errors=True)

if __name__ == "__main__":
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    only = sys.argv[2] if len(sys.argv) > 2 else None
    for m in spec:
        if only and not m["label"].startswith(only):
            continue
        print(run_mutation(m["label"], m["path"], m["old"], m["new"], m["tests"], m.get("count", 1)), flush=True)
