"""Update only the two current Phase6 status lines after returned repairs."""
from pathlib import Path

p = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-coordination-01a20b61/docs/HANDOFF.md")
raw = p.read_bytes()
lines = raw.decode("utf-8").splitlines(keepends=True)
old = [i for i, line in enumerate(lines) if line.startswith("- **P6-CURRENT-4C23-B-TERMINAL-RED-20261124")]
assert len(old) == 1
lines[old[0]] = "- **P6-CURRENT-F6F-MEASURED-UNION-20261124 / TO P5 AND P7:** cleanpushedf6f239c02184088cefeafcc9753ea1f789212484/CODEexact8fc; returned20repairs have fullstaticGREEN0 B62/A4, scopedSourceC0a728/b37/a607 and actualcomponent123+1/18/14GREEN with exactrespectiveheads. Oldwhole4cRED90/5455/1/a7d remainshistorical, no currentwholeB/native/deploy pass. P5actualcycle10contextCACHE preparing under released726; P7B6seven boundedsourcelease explicitlyreleased below, noRootconcurrentwriter. Whole currentgates/PAPER/default/IMAGE/11+17/finaltrain/release/deploy OPEN.\n"
board = [i for i, line in enumerate(lines) if line.startswith("| Phase6 full closure |")]
assert len(board) == 1
lines[board[0]] = "| Phase6 full closure | Codex01a20b61 / win-naji | Currentf6f/CODE8fc20repairs ordinarilyjoined/fullstatic0 B62A4; actualscopedDIAG123+1/18/14GREEN andC0 recorded. ActualP5cycle10contextCACHE next; externalP7 ownsONLYnewB6sevenhunks underexplicitlease, no concurrentRootwriter. Old4cwholeRED90 retained. FullcurrentB/A/PAPER/native/default/installedIMAGE/11exits/project17/finaltrain/release/deploy OPEN; P6native targettest only. |\n"
assert p.read_bytes() == raw
p.write_bytes("".join(lines).encode("utf-8"))
print("Refreshed exact current source/status and retained actual whole failure history")
