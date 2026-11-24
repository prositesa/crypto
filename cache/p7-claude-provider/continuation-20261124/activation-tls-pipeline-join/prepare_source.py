"""CACHE successor only. Preserve and byte-verify the frozen 35-path predecessor."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
PREVIOUS = OUT.parent / "activation-pipeline-source"
EXPECTED = "1c60bcaac00e3db7b258d95898d6b148483460a754e1633e3a5cc25ed2b85aa0"
raw = (PREVIOUS / "FINAL_PACKAGE.json").read_bytes()
assert hashlib.sha256(raw).hexdigest() == EXPECTED
packet = json.loads(raw)
manifest = json.loads((PREVIOUS / "source-package.json").read_bytes())
assert hashlib.sha256((PREVIOUS / "source-package.json").read_bytes()).hexdigest() == packet["source_package_sha256"]
for row in manifest["paths"]:
    data = (PREVIOUS / "candidate" / row["path"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == row["target_sha256"]
    path = OUT / "dependency-source" / row["path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)

owned = [
    "src/trader_safebox/bootstrap.py", "src/trader_safebox/sbx.py",
    "src/trader_safebox/gate/conn.py", "src/trader_safebox/gate/rootsock.py",
    "src/trader_safebox/gate/server.py", "src/trader_safebox/data/MANIFEST.toml",
    "deploy/router/supervisor.py", "deploy/router/supervisor_image.py",
    "deploy/router/sbox_release.py",
]
for name in owned:
    predecessor = OUT / "dependency-source" / name
    data = predecessor.read_bytes() if predecessor.exists() else subprocess.run(["git", "show", manifest["base"] + ":" + name], cwd=ROOT, capture_output=True, check=True).stdout
    path = OUT / "source" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
(OUT / "predecessor-proof.json").write_text(json.dumps({"base": manifest["base"], "frozen_predecessor_manifest_sha256": EXPECTED, "frozen_predecessor_patch_sha256": packet["patch_sha256"], "source_rows": manifest["paths"], "runtime": "UNRUN"}, indent=2) + "\n", encoding="utf-8")
