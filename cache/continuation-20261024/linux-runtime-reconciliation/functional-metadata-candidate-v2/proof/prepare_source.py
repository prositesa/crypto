"""Assemble only the eight approved cache candidates; no project imports."""

import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/continuation-20261024/linux-runtime-reconciliation"
V1 = BASE / "functional-metadata-candidate"
V2 = BASE / "functional-metadata-candidate-v2"
PATHS = (
    "pyproject.toml",
    "tests/architecture/rules/contracts.py",
    "tests/architecture/rules/scope.py",
    "tests/architecture/test_tripwires.py",
    "tests/unit/boundary/test_scope_rule.py",
    "tests/architecture/rules/vault_crypto.py",
    "tests/architecture/rules/linter.py",
    "tests/architecture/test_import_contracts.py",
)
assert hashlib.sha256((V1 / "proof/source-ready.json").read_bytes()).hexdigest() == "b2f21df819afa94ab77bdac8f1ae79de915f6dce8aefd38d8de3253edf65fa69"
rows = []
for path in PATHS:
    before = ROOT / path
    if before.exists():
        saved = V2 / "before" / path
        saved.parent.mkdir(parents=True, exist_ok=True)
        assert not saved.exists(), saved
        saved.write_bytes(before.read_bytes())
    target = V2 / "source" / path
    target.parent.mkdir(parents=True, exist_ok=True)
    assert not target.exists(), target
    seed = V1 / "source" / path
    if seed.exists():
        target.write_bytes(seed.read_bytes())
    elif before.exists():
        target.write_bytes(before.read_bytes())
    rows.append({"path": path, "before_sha256": hashlib.sha256(before.read_bytes()).hexdigest() if before.exists() else None})
(V2 / "proof/preimages.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
print(json.dumps(rows, indent=2))
for path, start, end in (
    ("pyproject.toml", 290, 315),
    ("tests/architecture/rules/contracts.py", 98, 125),
    ("tests/architecture/rules/contracts.py", 330, 376),
    (".venv/Lib/site-packages/importlinter/application/output.py", 1, 150),
    (".venv/Lib/site-packages/importlinter/contracts/forbidden.py", 145, 172),
):
    print("READ", path)
    for no, line in enumerate((ROOT / path).read_text(encoding="utf-8").splitlines(), 1):
        if start <= no <= end:
            print(f"{no}: {line}")
