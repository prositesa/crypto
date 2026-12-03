"""Copy only the three released public Python sources into isolated candidate staging."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO")
STAGE = Path(__file__).resolve().parent
BASE = "2b8f2b10bad05c0a96b9827b72418de1a891bc8e"
PATHS = (
    "src/trader/store/store.py",
    "src/trader/store/writer_lock.py",
    "src/trader/store/connection.py",
)


def main() -> None:
    pins = []
    for name in PATHS:
        result = subprocess.run(
            ["git", "show", f"{BASE}:{name}"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
        path = STAGE / "candidate" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            raise RuntimeError(f"candidate already exists: {name}")
        path.write_bytes(result.stdout)
        pins.append({"path": name, "sha256": hashlib.sha256(result.stdout).hexdigest()})
    (STAGE / "before-pins.json").write_text(
        json.dumps({"base": BASE, "pins": pins}, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
