"""Local pre-screen of the B4 mutations (laptop Python; the gate-container run is the record).

Usage: C:/Python314/python.exe -I .cache/brain-impl/B4/mutate_local.py <mutations.json>
"""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PYTHON = r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"


def main() -> int:
    mutations = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    environment = {
        **os.environ,
        "PYTHONPATH": f"{ROOT / 'src'};{ROOT}",
        "PYTHONDONTWRITEBYTECODE": "1",
        "HYPOTHESIS_PROFILE": "ci",
    }
    survivors = 0
    for item in mutations:
        path = ROOT / item["file"]
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        assert text.count(item["old"]) == 1, item["id"]
        try:
            path.write_bytes(text.replace(item["old"], item["new"], 1).encode("utf-8"))
            done = subprocess.run(
                [PYTHON, "-m", "pytest", "-p", "no:cacheprovider", "-q", *item["tests"]],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env=environment,
                check=False,
            )
        finally:
            path.write_bytes(original)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        failed = [line for line in done.stdout.splitlines() if line.startswith("FAILED")]
        killed = done.returncode == 1 and bool(failed)
        survivors += not killed
        verdict = "KILLED" if killed else f"SURVIVED({done.returncode})"
        print(item["id"], verdict, len(failed), failed[:2], flush=True)
    return 1 if survivors else 0


if __name__ == "__main__":
    raise SystemExit(main())
