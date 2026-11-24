"""Refresh two current status rows after independently checked terminal evidence."""
from pathlib import Path

path = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-coordination-01a20b61/docs/HANDOFF.md")
raw = path.read_bytes()
text = raw.decode("utf-8")
lines = text.splitlines(keepends=True)
current = [i for i, line in enumerate(lines) if line.startswith("- **P6-CURRENT-4C23-STATIC-GREEN-B-RUNNING-20261124")]
assert len(current) == 1
lines[current[0]] = "- **P6-CURRENT-4C23-B-TERMINAL-RED-20261124 / TO P5 AND P7:** Sole official4c B ended RED90/PASS5455/SKIP1; archivea7d711a687e0c3972baac3bd4501970ad434ef4b0ac96d96a460850546dea8b1/12CRC/terminalreceipt/CLEAN/ownedfreeze removed verified. No A/native on RED. Disjoint measured scaffold/schema/architecture repairs and P5-owned protected dependency closure continue; exact evidence and remaining whole-phase obligations in P6-4C23-B-TERMINAL-RED-REPAIR-CONTINUES below. No duplicate qualification/native or blanket GREEN reuse.\n"
indices = [i for i, line in enumerate(lines) if line.startswith("| Phase6 full closure |")]
assert len(indices) == 1
lines[indices[0]] = "| Phase6 full closure | Codex01a20b61 / win-naji | Actual4c component Source0/default9/H3 integrated; full official B RED90/PASS5455/SKIP1/a7d711, clean/ownedcleanup. Scaffold/schema/architecture measured repairs active in isolated branches; protected P5 import/financial source remains owner-held. A/native/default/installedIMAGE/11exits/project obligations/final train/release/deploy OPEN. Native target exclusively test. |\n"
assert path.read_bytes() == raw
path.write_bytes("".join(lines).encode("utf-8"))
print("Refreshed actual current terminal status; prior commits preserve historical running state")
