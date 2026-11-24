"""Refresh actual IMAGE and released relay row together after contextual Kernel edits."""
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/final-repair-v1"
OLD = b"da03a2552c1423131cc5c983b9c3965e68202e2d11a859edadaac2be51b1970d"
kernel = W / "deploy/router/supervisor.py"
digest = hashlib.sha256(kernel.read_bytes()).hexdigest().encode("ascii")
image = W / "deploy/router/supervisor_image.py"
relay = W / "tests/unit/deploy/test_brain_clock_daemon_relay.py"
before_relay = subprocess.run(["git", "-C", str(W), "show", "HEAD:tests/unit/deploy/test_brain_clock_daemon_relay.py"], check=True, capture_output=True).stdout
if relay.read_bytes() != before_relay:
    raise RuntimeError("only released relay pin row may change")
for path, prefix in ((image, b'KERNEL_SHA: Final = "'), (relay, b'_KERNEL_SHA = "')):
    raw = path.read_bytes()
    old = prefix + OLD + b'"'
    new = prefix + digest + b'"'
    if raw.count(old) != 1 or old == new:
        raise RuntimeError("exact one old actual Kernel pin required")
    path.write_bytes(raw.replace(old, new, 1))
if relay.read_bytes().replace(digest, OLD, 1) != before_relay:
    raise RuntimeError("all other relay bytes must remain held")
(O / "final-pin-refresh.json").write_text(json.dumps({"kernel_sha256": digest.decode(), "IMAGE_sha256": hashlib.sha256(image.read_bytes()).hexdigest(), "relay_sha256": hashlib.sha256(relay.read_bytes()).hexdigest(), "relay_other_bytes_held": True, "source_native_cleanup2_review": "08bdd55d", "native_default": "OPEN"}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"actual_Kernel": digest.decode(), "IMAGE_and_relay_current": True}))
