"""Adopt the closed inherited TLS loader; real UID0/1002 controls remain native-only."""
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61"
P = "src/trader_dash/server.py"
BASE = "a4ab09c10644d54434e234ac699ab24e96ff8d07"
old = subprocess.run(["git", "-C", str(W), "show", BASE + ":" + P], check=True, capture_output=True).stdout
if (W / P).read_bytes() != old:
    raise RuntimeError("current protected Portal source differs")
proof = json.loads((O / "static-v4/result.json").read_bytes())
raw = (O / "candidate" / P).read_bytes()
if proof["results"] != {"ruff": 0, "format": 0, "mypy": 0} or hashlib.sha256(raw).hexdigest() != proof["files"][P]:
    raise RuntimeError("exact inherited loader static/input changed")
before = hashlib.sha256(old).hexdigest()
(W / P).write_bytes(raw)
(O / "fd-product-adopted-working.json").write_text(json.dumps({"base": BASE, "path": P,
    "before_sha256": before, "after_sha256": hashlib.sha256(raw).hexdigest(),
    "native_Root_controls": "REQUIRED_UNRUN_X86_UID1000_HARNESS_RED_NOT_PRODUCT_CAUSE",
    "ordinary_default_main": "REQUIRES_NATIVE_FD7_NO_LEGACY_PATH_FALLBACK",
    "full_Root_owner": "PENDING_SOURCE16_TAIL", "review": "OPEN"}, indent=2) + "\n", encoding="utf-8")
print("actual native-FD7 loader adopted; no native/runtime acceptance")
