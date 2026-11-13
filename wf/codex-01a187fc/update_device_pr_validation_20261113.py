"""Publish the measured bounded result to the existing draft PR."""
from pathlib import Path
import hashlib
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-device-custody"
E = R / ".cache/p6-full-closure/early-portal-20261113/pr184-validation-current"
E.mkdir()
GH = "C:/Program Files/GitHub CLI/gh.exe"
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip()
original = subprocess.check_output([GH, "pr", "view", "184", "--repo", "prositesa/crypto", "--json", "headRefOid,isDraft,body,url"], cwd=R)
(E / "PR_BEFORE.json").write_bytes(original)
before = json.loads(original)
assert before["headRefOid"] == head and before["isDraft"] is True
actual_path = R / ".cache/p6-full-closure/early-portal-20261113/PRE-P6-PORTAL-DEVICE-A/ROOT_ACTUAL_RESULT.json"
assert hashlib.sha256(actual_path.read_bytes()).hexdigest() == "db5efb251a9a1636c8f8a605b7cccbb8134be8d73f7657df661b08762de01bc7"
body = """Persists the existing portal pairing, device, CSRF and targeted revocation policy in a portal-owned hash-only store. Native file custody and original clock/random-source checks refuse replaced sources and preserve original failures; the architecture registration adds only the early portal package.

Validation on source cc5f2684ed50518ff891cb483dadd519442f0ab4: canonical pre-gate GREEN on all 2,499 tracked files; independent source review CLOSED0; original formal Linux A passed all 3,162 tests across the six actual affected paths, with CLEAN unchanged-source receipt and no skips or deselections. The focused 22-case result and original failing baselines remain preserved. Evidence: .cache/p6-full-closure/early-portal-20261113/PRE-P6-PORTAL-DEVICE-A/ROOT_ACTUAL_RESULT.json (SHA256 db5efb251a9a1636c8f8a605b7cccbb8134be8d73f7657df661b08762de01bc7).

This remains draft. Actual native portal UID1002 qualification, operator pairing transport, HTTPS/current-device/CSRF/SSE integration, default service, final train gates, verified merge and release remain open. This bounded Linux pass does not close Phase 6.
"""
body_path = E / "BODY.md"
body_path.write_text(body, encoding="utf-8", newline="\n")
subprocess.run([GH, "pr", "edit", "184", "--repo", "prositesa/crypto", "--body-file", str(body_path)], cwd=R, check=True)
verified = subprocess.check_output([GH, "pr", "view", "184", "--repo", "prositesa/crypto", "--json", "headRefOid,isDraft,body,url"], cwd=R)
(E / "PR_AFTER.json").write_bytes(verified)
after = json.loads(verified)
assert after["headRefOid"] == head and after["isDraft"] is True
assert after["body"].replace("\r\n", "\n") == body
(E / "HOST_TEMPLATE_PREPARATION_REFUSAL.json").write_text(json.dumps({
    "result": "Earlier functions.exec ReferenceError p6 is not defined before nested tool invocation",
    "cause": "Unescaped Markdown backticks ended a JavaScript String.raw template",
    "project_or_PR_effect_from_refused_call": "NONE",
    "correction": "Avoid nested literal backticks in tool template source; this Python workflow was parsed before execution",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("PR184_BOUNDED_VALIDATION_UPDATED_DRAFT_HEAD_VERIFIED", head)
