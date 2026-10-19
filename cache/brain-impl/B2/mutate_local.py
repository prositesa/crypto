"""Local pre-screen of the B2 mutations (laptop Python; the gate-container run is the record)."""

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
        "HYPOTHESIS_PROFILE": "dev",
    }
    for item in mutations:
        path = ROOT / item["file"]
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        assert text.count(item["old"]) == 1, item["id"]
        try:
            path.write_bytes(text.replace(item["old"], item["new"], 1).encode("utf-8"))
            done = subprocess.run(
                [PYTHON, "-m", "pytest", "-p", "no:cacheprovider", "-q", "-x", *item["tests"]],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env=environment,
                check=False,
            )
        finally:
            path.write_bytes(original)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        failed = [line for line in done.stdout.splitlines() if line.startswith("FAILED")]
        verdict = "KILLED" if done.returncode == 1 and failed else f"SURVIVED({done.returncode})"
        print(item["id"], verdict, failed[:1], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
