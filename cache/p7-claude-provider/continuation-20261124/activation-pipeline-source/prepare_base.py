"""Copy exact tracked source as data for the bounded CACHE proposal only."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "4177daafeb8bc5ec4c1b5c1b890641a857508b29"
PRIOR = OUT.parent / "activation-producer-source/source"
PATHS = [
    "deploy/router/supervisor.py", "deploy/router/supervisor_image.py",
    "deploy/router/brain_release.py", "deploy/router/safebox_state.py",
    "src/trader_safebox/sbx.py", "src/trader_safebox/gate/server.py",
    "src/trader_safebox/gate/rootsock.py", "src/trader_safebox/gate/conn.py",
    "src/trader_safebox/gate/peers.py", "src/trader_safebox/data/peers.toml",
    "src/trader_safebox/ledger.py", "src/trader_safebox/data/MANIFEST.toml",
]
rows = []
for relative in PATHS:
    original = subprocess.run(["git", "show", BASE + ":" + relative], cwd=ROOT, capture_output=True, check=True).stdout
    candidate = (PRIOR / relative).read_bytes() if (PRIOR / relative).is_file() else original
    if relative in {"src/trader_safebox/ledger.py", "src/trader_safebox/data/MANIFEST.toml"}:
        before = subprocess.run(["git", "show", "81dd5fdb01092ad4d593bc51253680e5f6a1044a:" + relative], cwd=ROOT, capture_output=True, check=True).stdout
        assert original == before
    path = OUT / "source" / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(candidate)
    rows.append({"path": relative, "base_sha256": hashlib.sha256(original).hexdigest()})
for relative in ["src/trader_safebox/attestd/export_owner.py", "tests/safebox/attestd/test_export_owner.py"]:
    path = OUT / "source" / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes((PRIOR / relative).read_bytes())
(OUT / "base.json").write_text(json.dumps({"base": BASE, "paths": rows, "scope": "CACHE only; prior packet immutable"}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"base": BASE, "copied_paths": len(PATHS) + 2}))
