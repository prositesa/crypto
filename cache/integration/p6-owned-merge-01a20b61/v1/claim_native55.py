"""Record the delegated bounded native55 source claim before source edits."""

from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], check=True, capture_output=True).stdout.decode().strip()
status = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], check=True, capture_output=True).stdout
if head != "2bef18ef11b2427c3e8e84553a976cd298f12029" or status:
    raise RuntimeError("Expected the delivered clean VERSION carrier")
path = REPO / "docs/HANDOFF.md"
before = path.read_bytes()
text = before.decode("utf-8")
anchor = "# HANDOFF: current work\n\n"
if text.count(anchor) != 1:
    raise RuntimeError("Expected actual branch HANDOFF title")
claim = "- **P6-NATIVE55-SHARED-ADOPTION-01a20b61 / 20261124:** READ Root P5 bounded RELEASE in main143dccebcb and Root01a20b61 delegation. Codex01a20b61 / helper p6_owned_merge_prepare / win-naji claims ONLY scripts/linux_gate.py, scripts/linux_si9_root_control.py and tests/unit/scaffold/test_linux_gate_precondition.py plus same-result HANDOFF/ledger on existing clean claude/p6-version2bef18ef11. Adopt current R4 VERSION-context manifest54ae80ba, never stale6b R1; capture fresh P5 source/diff and preserve its native dispatch/precondition/scope guards with current VERSION Root-release paths. Current actual P5 head2b19ceca6d has no working diff for these3 files; comparison6b-to2b19 shared3 is empty, but source pins still rechecked before writes. Claim commits and normal sync precede source. No other current P5/economic/Portal/CANARY/schema/market/server/bootstrap file is owned here. Full exact pre-gate/tool-selected B plus required A/current review remain required; native0 until qualification and queue claim. The legacy55 installer control grants no actual Root release.cli-install channel/default-listener or phase acceptance; refused4c2 frozen remains untouched.\n\n"
if "P6-NATIVE55-SHARED-ADOPTION-01a20b61" in text:
    raise RuntimeError("Preserve existing claim")
if path.read_bytes() != before:
    raise RuntimeError("Concurrent HANDOFF write")
path.write_bytes(text.replace(anchor, anchor + claim, 1).encode("utf-8"))
print("CLAIM_PREPARED_SOURCE_UNTOUCHED")
