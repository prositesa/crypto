"""Measure committed source2543 and derive only its Root count guard."""
import hashlib
import json
import subprocess
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-disable"
H = "666535529600c3b90718638ba22c14b59cd53d60"
T = "b2caec98f996309613076fee7ad20febec41bdb3"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/disable-pregate-preparation-v1"
E.mkdir(parents=True, exist_ok=False)
def git(*args):
    return subprocess.check_output(["git", *args], cwd=W)
assert git("rev-parse", "HEAD").decode().strip() == H
assert git("rev-parse", "HEAD^{tree}").decode().strip() == T
assert not git("status", "--porcelain", "--untracked-files=no").strip()
entries = [item for item in git("ls-tree", "-r", "-z", H).split(b"\0") if item]
names = [item.split(b"\t", 1)[1].decode("utf-8") for item in entries]
assert len(names) == 2543 and "deploy/router/bootstrap.toml" not in names
sha = lambda raw: hashlib.sha256(raw).hexdigest()
original = R / "_wf/codex-01a187fc/run_p6_actual_source_count_http2542_20261114.py"
target = R / "_wf/codex-01a187fc/run_p6_actual_source_count_disable2543_20261114.py"
assert not target.exists()
raw = original.read_bytes()
old = b"2513, 2539, 2542, 2564"
new = b"2513, 2539, 2542, 2543, 2564"
assert raw.count(old) == 1
derived = raw.replace(old, new, 1)
assert derived.replace(new, old, 1) == raw
compile(derived, str(target), "exec")
target.write_bytes(derived)
(E / "DERIVATION.json").write_text(json.dumps({
    "head": H, "tree": T, "measured_metadata_count": len(names), "protected_name": "ABSENT_NO_PHYSICAL_ACCESS",
    "source7_review": "d580c537eb85f0ed979448f85b4a84e4f1124a648b576727df9cb62f035ca321",
    "original_wrapper_sha256": sha(raw), "derived_wrapper_sha256": sha(derived),
    "guard_only_inverse_exact": True, "actual_tool_unchanged": "3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7",
    "runtime_credit": False,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"head": H, "tree": T, "count": len(names), "wrapper_sha256": sha(derived)}))
