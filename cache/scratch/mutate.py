"""Apply one textual mutation, run named tests, report which fail, always restore the file."""
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO")
PY = ROOT / ".venv/Scripts/python.exe"
BACKUPS = ROOT / ".cache/scratch/mutants"


def run(label: str, rel: str, old: str, new: str, tests: list[str], timeout: int = 180) -> str:
    path = ROOT / rel
    original = path.read_text(encoding="utf-8")
    if original.count(old) != 1:
        return f"{label}: BAD MUTATION ({original.count(old)} occurrences of the old text)"
    digest = hashlib.sha256(original.encode("utf-8")).hexdigest()
    backup = BACKUPS / (rel.replace("/", "__") + ".orig")
    backup.write_text(original, encoding="utf-8")
    try:
        path.write_bytes(original.replace(old, new).encode("utf-8"))
        try:
            done = subprocess.run(
                [str(PY), "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider",
                 "--no-header", "-o", "faulthandler_timeout=100", "--tb=no", "-rf"],
                cwd=ROOT, capture_output=True, text=True, timeout=timeout, encoding="utf-8",
            )
            out = done.stdout
        except subprocess.TimeoutExpired as exc:
            out = "TIMEOUT (killed) " + str(exc.stdout)[-200:]
            done = None
    finally:
        path.write_bytes(original.encode("utf-8"))
    assert hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest() == digest
    failed = [line.split(" - ")[0].replace("FAILED ", "") for line in out.splitlines() if line.startswith("FAILED")]
    if done is not None and done.returncode == 0:
        return f"{label}: SURVIVED"
    return f"{label}: killed by " + (", ".join(failed[:3]) if failed else out[-200:])


if __name__ == "__main__":
    spec = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    for item in spec:
        print(run(**item), flush=True)
