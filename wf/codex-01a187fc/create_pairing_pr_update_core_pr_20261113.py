"""Create the source-only pairing draft and publish measured Core validation."""
from pathlib import Path
import hashlib
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
GH = "C:/Program Files/GitHub CLI/gh.exe"
E = R / ".cache/p6-full-closure/early-portal-20261113/current-pr-validation-v1"
E.mkdir()
pair_branch = "codex/p6-portal-pairing"
W = R / ".claude/worktrees/p6-portal-pairing"
pair_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip()
assert pair_head == "55596c6d63f497acac0e83afba924d6f8bd43c4e"
existing = json.loads(subprocess.check_output([GH, "pr", "list", "--repo", "prositesa/crypto", "--head", pair_branch, "--state", "open", "--json", "number,url,headRefOid,isDraft"], cwd=R))
assert existing == []
body = """Adds one portal-owned Unix operator transport over the existing persistent device custody. The fixed local protocol authenticates the actual Linux process and kernel peer before decoding, issuing/revoking, and returning private data. It keeps separate listener/path identities, bounded framing and deadlines, owned shutdown, and committed lost-reply semantics.

The four source files are frozen at 55596c6d63f497acac0e83afba924d6f8bd43c4e. Ruff, formatting and strict Mypy passed. All 51 new runtime controls are UNRUN; independent integrated source review is in progress.

Draft scope only: precise architecture network registrations, actual native UID1002/1003 qualification, SSH client/IMAGE/default service, HTTPS/device/CSRF/SSE integration, final gates and release remain open. This does not close Phase 6.
"""
pair_body = E / "PAIRING_BODY.md"
pair_body.write_text(body, encoding="utf-8", newline="\n")
url = subprocess.check_output([GH, "pr", "create", "--repo", "prositesa/crypto", "--base", "main", "--head", pair_branch, "--draft", "--title", "Add portal operator pairing with native Unix peer custody", "--body-file", str(pair_body)], cwd=R, text=True).strip()
pair_actual_raw = subprocess.check_output([GH, "pr", "view", url, "--repo", "prositesa/crypto", "--json", "number,url,headRefOid,isDraft,body"], cwd=R)
(E / "PAIRING_CREATED.json").write_bytes(pair_actual_raw)
pair_actual = json.loads(pair_actual_raw)
assert pair_actual["headRefOid"] == pair_head and pair_actual["isDraft"] is True
assert pair_actual["body"].replace("\r\n", "\n") == body
print("PAIRING_DRAFT_CREATED", json.dumps({key: pair_actual[key] for key in ("number", "url", "headRefOid")}), flush=True)

C = R / ".claude/worktrees/p6-brain-private-view"
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=C, text=True).strip()
before_raw = subprocess.check_output([GH, "pr", "view", "186", "--repo", "prositesa/crypto", "--json", "headRefOid,isDraft,body,url"], cwd=R)
(E / "CORE_PR_BEFORE.json").write_bytes(before_raw)
before = json.loads(before_raw)
assert before["headRefOid"] == head and before["isDraft"] is True
result = R / ".cache/p6-full-closure/early-portal-20261113/PRE-P6-CORE-VIEW-A/ROOT_ACTUAL_RESULT.json"
assert hashlib.sha256(result.read_bytes()).hexdigest() == "7c948ddb413042202cf2dc0a757f72bd5e20c7efd6837c81d97531657d4ff1f6"
core_body = """Projects private account, configured model and sign-in state from the original Core runtime, settings file, journal and Clock. Closed bounded pages preserve all source rows; absent official identity stays UNKNOWN. Expired challenges are suppressed without mutating sign-in. Reads and serialization preserve native owner/currentness and redacted failure handling.

Validation on source c63f88b8cacc9d6e6a12aa703f2bdace1f2b57b3: canonical pre-gate GREEN on all 2,496 tracked files; independent integrated source review and its three-condition repair delta CLOSED0; healthy-first two controls passed. The original formal Linux A then passed all 7,699 tests across the five actual affected paths, including all 90 new cases, with CLEAN unchanged-source receipt and no skips or deselections. Evidence: .cache/p6-full-closure/early-portal-20261113/PRE-P6-CORE-VIEW-A/ROOT_ACTUAL_RESULT.json (SHA256 7c948ddb413042202cf2dc0a757f72bd5e20c7efd6837c81d97531657d4ff1f6). Original findings and WIPs remain preserved.

This remains draft and unhooked from the private Admin ABI/HTTP/default service. Actual UID1002/native identity collection, current capability/release integration, final train gates, verified merge and deployment remain open. This bounded Linux pass does not close Phase 6.
"""
core_path = E / "CORE_BODY.md"
core_path.write_text(core_body, encoding="utf-8", newline="\n")
subprocess.run([GH, "pr", "edit", "186", "--repo", "prositesa/crypto", "--body-file", str(core_path)], cwd=R, check=True)
after_raw = subprocess.check_output([GH, "pr", "view", "186", "--repo", "prositesa/crypto", "--json", "headRefOid,isDraft,body,url"], cwd=R)
(E / "CORE_PR_AFTER.json").write_bytes(after_raw)
after = json.loads(after_raw)
assert after["headRefOid"] == head and after["isDraft"] is True
assert after["body"].replace("\r\n", "\n") == core_body
print("CORE_PR186_MEASURED_VALIDATION_UPDATED_HEAD_VERIFIED", head)
