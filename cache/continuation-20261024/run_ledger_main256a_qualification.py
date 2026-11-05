from pathlib import Path
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/existing-ledger-startup'
ARCHIVE=ROOT/'.cache/continuation-20261024/linux-archives/P6-LEDGER-MAIN256A-QUALIFICATION-20261105'
nodes=[p.relative_to(ARCHIVE/'source').as_posix() for p in sorted((ARCHIVE/'source/tests/architecture').glob('test_*.py'))]
assert len(nodes)==11,nodes
nodes+=['tests/unit/store/test_single_writer.py','tests/unit/execution/test_crash_points.py::test_crash_at_every_journal_state_restarts_without_a_duplicate_or_a_lost_reservation[CP-3-host-reboot]']
if sys.argv[1:] == ['ARM']:
    args=[str(ROOT/'.cache/continuation-20261024/run_existing_tree_router.py'),str(WORK),str(ARCHIVE),'P6-LEDGER-MAIN256A-AFFECTED-ARM',*nodes]
elif sys.argv[1:] == ['X86']:
    args=[str(ROOT/'.cache/continuation-20261024/run_pinned_linux.py'),str(ARCHIVE),'P6-LEDGER-MAIN256A-AFFECTED-X86',*nodes]
else:raise SystemExit('ARM|X86 required')
raise SystemExit(subprocess.run([sys.executable,'-I','-X','utf8',*args],cwd=ROOT).returncode)
