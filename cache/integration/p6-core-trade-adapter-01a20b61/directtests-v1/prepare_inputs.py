"""Copy existing immutable test DATA for static resolution only."""

import hashlib
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/directtests-v1"
for name in ("tests/__init__.py", "tests/unit/__init__.py", "tests/unit/service/__init__.py"):
    target = ROOT / name
    if target.exists():
        raise RuntimeError("preserve prior package context")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"")
target = ROOT / "tests/unit/service/test_trade_wire_page_capacity.py"
if target.exists():
    raise RuntimeError("preserve existing copied fixture")
source = subprocess.run(["git", "-C", str(CANON), "show", "7199ce179dd07f99a7b2a889dd6ae715e57195c7:tests/unit/service/test_trade_wire_page_capacity.py"], check=True, capture_output=True).stdout
if hashlib.sha256(source).hexdigest() != "e2dedb134f622ad14151e0adefae9f45753207786ed3432857412705c5cc7655":
    raise RuntimeError("immutable page fixture mismatch")
target.write_bytes(source)
print("Immutable existing page fixture prepared for static lookup only")
