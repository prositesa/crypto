import pathlib
import shutil
import subprocess

ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO")
target = ROOT / "src/trader/store/store.py"
orig = target.read_text(encoding="utf-8")
old = "            *self._readers,\n            *self._writers.values(),\n"
new = "            *self._writers.values(),\n            *self._readers,\n"
assert old in orig
shutil.copy(target, ROOT / ".cache/store-probe/store.py.bak")
try:
    target.write_text(orig.replace(old, new, 1), encoding="utf-8", newline="\n")
    done = subprocess.run(
        [
            str(ROOT / ".venv/Scripts/python.exe"),
            "-m",
            "pytest",
            "tests/unit/store",
            "-p",
            "no:cacheprovider",
            "-q",
            "-x",
            "--no-header",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    print("KILLED" if done.returncode else "SURVIVED", done.stdout.strip().splitlines()[-1])
finally:
    shutil.copy(ROOT / ".cache/store-probe/store.py.bak", target)
