"""Commit a test-only first causal baseline through the guarded commit pipeline."""
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
HEAD = "0f7d4bd26bf161cb1a6ee0edd52fca9d2780b87f"
path = W / "docs/HANDOFF.md"
text = path.read_text(encoding="utf-8")
anchor = "# HANDOFF: current work\n\n"
row = (
    "- **P6-DEFAULT-PORTAL-FIRST-CAUSAL-BASELINE-20261124:** exacta4ab product trees held; only "
    "two original-API tests added on claimedSource16 branch: bound default must compose its opaque "
    "vault issuer, identicalCSR lost reply must recover one stored public leaf instead of RATE. "
    "Synthetic vault/CA/ledger DATA only, no nativeRole/trust credit. Actual Ruff/format/strictMypy1 "
    "GREEN after preserving first namespace-style refusal; LinuxRuntimeUNRUN. Shared official "
    "x86DIAG narrow2 plus original fixedprofile positive will measure first runtime cause before "
    "Source changes; no whole/default/phase/deploy acceptance.\n\n"
)
if text.count(anchor) != 1 or "P6-DEFAULT-PORTAL-FIRST-CAUSAL-BASELINE-20261124" in text:
    raise RuntimeError("HANDOFF exact one-time baseline anchor refused")
path.write_text(text.replace(anchor, anchor + row, 1), encoding="utf-8", newline="\n")
subprocess.run([
    "C:/Python314/python.exe", "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"),
    "--repo", str(W), "--expected-head", HEAD,
    "--preflight", str(C / "_wf/codex-01a20b61/prove_default_portal_baseline.py"),
    "--message", "test: expose original default Portal issuer and lost reply gaps",
    "--push", "codex/p6-default-portal-ca-01a20b61",
    "tests/unit/safebox/test_default_portal_ca.py", "docs/HANDOFF.md",
], cwd=C, check=True)
