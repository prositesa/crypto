"""Claim only the measured four-cause repair after shared execution finished."""

from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], check=True, capture_output=True).stdout.decode().strip()
status = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], check=True, capture_output=True).stdout
if head != "9ada5008ac5024f96bc3654c92333e44ee00a881" or status:
    raise RuntimeError("Expected clean returned current source")
path = REPO / "docs/HANDOFF.md"
before = path.read_bytes()
source = before.decode()
title = "# HANDOFF: current work\n\n"
if source.count(title) != 1 or "P6-NATIVE55-FOUR-REPAIR-CLAIM-20261124" in source:
    raise RuntimeError("Preserve actual claim/title")
claim = "- **P6-NATIVE55-FOUR-REPAIR-CLAIM-20261124:** Root01a20b61 / helper p6_owned_merge_prepare / win-naji owns ONLY the four measured causes on VERSION9ada after Root's explicit bounded extension; P7-01a20b62 owns shared qualification execution, never a second source writer. Exact source9ada/basea47 official P7 A1167PASS/4FAIL/B2620PASS/4FAIL, both clean unchanged/byte archives dd9ebfff/9d3c2784/owned freezes removed. Fix only actual missing IMAGE brain_cli_install.py0644 library/courier row in scripts/linux_si9_root_control.py; actual AST marker-construction classification in tests/unit/scaffold/test_linux_gate.py (no helper path waiver/expanded skip allowset); the reviewed9ada router_main literal pin in test_linux_gate_precondition.py and reviewed3 function/class pins in test_linux_gate_retire.py; directly affected independent library row/source-set oracle in test_linux_si9_root_control.py as needed. Claim commits and normal sync precede source. Other native guards/current original3 declarations/caps/peer/source11 pins unchanged, no schema/Portal/CANARY/producer edits. No duplicate9ada runs/native; current final user mapping P5=test3, P6=test(.3), P7=test2 supersedes all earlier planning assignments. Immutable old publication/review remain historical with target-successor3479fd97; no remapping of actual old test2 profiles. Review/current exact Linux acceptance remain OPEN; frozen4c2 untouched.\n\n"
source = source.replace(title, title + claim, 1)
old = "Future native target is explicit test2 (.4), globalmax2, no RouterOS changes."
if source.count(old) != 1:
    raise RuntimeError("Expected the one superseded current-target sentence")
source = source.replace(old, "Future P6 native target is explicit test (.3), superseding the earlier planning assignment; globalmax2, no RouterOS changes.", 1)
if path.read_bytes() != before:
    raise RuntimeError("Concurrent HANDOFF write")
path.write_bytes(source.encode())
print("FOUR_CAUSE_CLAIM_PREPARED_SOURCE_UNTOUCHED")
