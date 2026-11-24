from pathlib import Path
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-coordination-01a20b61')
head = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
if head != 'fae521cc28accbbcab4827bb52ad62d1da711025':
    raise RuntimeError('Coordination source moved')
path = repo / 'docs/HANDOFF.md'
raw = path.read_bytes()
text = raw.decode('utf-8')
anchor = '- **P6-ACTUAL-CLOCK2-B9-RELEASE-20261124'
if text.count(anchor) != 1 or 'P6-COHERENT-E900-STATIC-AND-FIXTURE-CLAIM-20261124' in text:
    raise RuntimeError('Preserve unexpected or already updated coordination')
line = ('- **P6-COHERENT-E900-STATIC-AND-FIXTURE-CLAIM-20261124:** Root Codex01a20b61/win-naji clean pushed carrier e90035b750811f209dc832ced8363d22e07390c2 contextually joins Clock2 b9, exact Source43/44 3a185 and reviewed Source8 a747; guard44 plus seven exact/native Gate+Clock2 hunks held. Activation milestone SOURCE CLOSED0/e449603b, final8PASS/dccdbe20, all6 genuine mutants killed (12causal/7positive), receipt2bd3ee76; no native/default/phase credit. Full frozen official pre-gate vs56ac terminal STATIC_RED with clean unchanged source/tool43acd: exactly4 unpinned fixture constants, no runtime, CRC archive1db2e7d04e5cfdd32a381a77a09f59e2045c22c88a7f2d8446786fd97fc95c57 and ordinary owned freeze removal. Root claims ONLY tests/unit/deploy/test_sbox_release.py and tests/unit/scaffold/test_linux_brain_approved_control.py for independent literal boundary oracles; source custody returned by original owners, no product edit. Current P7 sole b9 full B/requiredA execution is independent; test2 remains HELD/no ACK/census/retire. Current-main P5 financial2142 recheck repair lease remains P5-owned. Full actual Hub/Core1001/Portal1002 graph, original DEFAULT CA/Root leaf/FD7/renewal/mail wiring, latest P5 reconciliation, full gates/native/PAPER recovery/whole review/final train/release/deploy/all11 exits OPEN.\n\n')
text = text.replace(anchor, line + anchor, 1)
if path.read_bytes() != raw:
    raise RuntimeError('Concurrent document write')
path.write_bytes(text.encode('utf-8'))
print('Prepared bounded coherent result and two-test source claim')
