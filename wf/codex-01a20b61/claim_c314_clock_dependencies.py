from pathlib import Path
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-coordination-01a20b61')
if subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD'],text=True).strip()!='76422b31c7ebe7251f88e41ba2822e04a870218c':
    raise RuntimeError('Coordination moved')
p=R/'docs/HANDOFF.md'
raw=p.read_bytes()
t=raw.decode('utf-8')
a='- **P5-P6-CURRENT-OBJECT-UNION-PREVIEW-20261124'
line='- **P7-C314-CENTRAL-CLOCK-DEVELOPMENT-DEPENDENCY-CLAIM-20261124 / TO P7:** Root owns bounded development-environment repair only: retain alreadyqualified b9/native5053/Clock2/helper72f/tool43acd and existing Medium-integrity C:/Python314/python.exe WindowsOpenSSH transport by installing its missing FIVE public development Clock dependencies at EXACT versions already in existing .venv: pydantic2.13.5/core2.46.5/annotated-types0.8.0/typing-extensions4.16.0/typing-inspection0.4.4. C314pipshow confirms all5 absent; actual isolated dryrun resolves exactly5, public files.pythonhosted.org wheels only, everySHA pinned in `.cache/integration/p6-phase-join-01a20b61/c314-clock-development-deps-v1/requirements.txt`, proposalSHA6e2c61b15061360706bbe29232e868d4cf5a55eb6c1d90c95e6dcfa522ccd6c6. This is Windows DEVELOPMENT TOOL dependency setup, no producttest/runtime, venv/key/ACL/integrity/credential/RouterOS/source/nativewire modification or rawclock waiver. Existing centralClock remains actual selectedsource; C314 ceases to be plainstdlib only. No package upgrade/downgrade if concurrentstate changed; actualinstallation/result stillpending. P7 solely validates official metadata operation/auth/census after this result, no Root networkprobe/ACK/retire. Prefer reuse unchangedqualified source over newwire delta if this narrow environment repair succeeds; P7 native-UTC proposal remains separateCACHE unadopted, not rejected on its merits. Reservationtest2 remainsHELD.\n\n'
if t.count(a)!=1 or 'P7-C314-CENTRAL-CLOCK-DEVELOPMENT-DEPENDENCY-CLAIM-20261124' in t:
    raise RuntimeError('Unexpected claim anchor')
if p.read_bytes()!=raw:
    raise RuntimeError('Concurrent writer')
p.write_bytes(t.replace(a,line+a,1).encode('utf-8'))
print('Prepared finite development dependency claim; no install yet')
