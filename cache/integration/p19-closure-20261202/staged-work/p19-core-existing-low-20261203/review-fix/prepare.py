"""Copy the exact reviewed low receiver; writes stay in this review child."""

import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-core-existing-source/CRYPTO")
STAGE = Path(__file__).resolve().parent
EXPECTED = {
    "store.py": "a425998914d3e98ea5cfb009a955e39b5e2401d23c1232f5ea5497b0f3384a9c",
    "writer_lock.py": "4ede13ef8aba415507fd57193aa1e02012187f3e888153d083538ad22e16a3b4",
    "connection.py": "d9b1ea6836aa93d70c8ae9b4783c9f6bf2e2dbee627d4fb60b24c346ce42520b",
}

pins = []
for name, expected in EXPECTED.items():
    relative = "src/trader/store/" + name
    content = (ROOT / relative).read_bytes()
    assert hashlib.sha256(content).hexdigest() == expected, relative
    target = STAGE / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    assert not target.exists(), target
    target.write_bytes(content)
    pins.append({"path": relative, "sha256": expected})
(STAGE / "before-pins.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
