"""Claim the finite reviewed native-control proposal before tracked adoption."""
from pathlib import Path
import hashlib,json,subprocess
C=Path('C:/Users/NSDAA/CRYPTO');R=C/'.claude/worktrees/p6-coordination-01a20b61'
def git(*args):return subprocess.check_output(['git','-C',str(R),*args])
assert not git('status','--porcelain')
head=git('rev-parse','HEAD').decode().strip()
p=C/'.cache/integration/p6-default-native-control-01a20b61/v1/DELIVERY.json'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='8c20bb4270f21e87f3b2e37fa8ead53aa33238b74370324eb3579f819aba1adf'
m=json.loads(p.read_bytes());assert len(m['paths'])==9
paths=[p for p in m['paths'] if p!='scripts/linux_trade_portal_control.py']
row='- **P6-NATIVE-DEFAULT-FINITE-SOURCE-CLAIM-20261124 / Root Codex01a20b61 win-naji:** Claim contextual tracked adoption of CACHE delivery8c20/patch2f442/CRC175 ZIPc366 into current carrier52218090 after normal sync terminal. Immediate EIGHT paths: '+', '.join(paths)+'. scripts/linux_trade_portal_control.py remains canary-owned ONLY exact91c8→reviewedc7f2 consumer pin until explicit terminal return; Root WILL NOT write that path before return, then claim/adopt the ninth contextual delta preserving c7f2. Reuse original Root/Graph180s case and current170 bootstrap/4 locked wheels; no Source17 production edits or budget value grant, no new gate verb/role/target. New source tests exercise actual external sockets/FD cleanup; same integrated review reads real exact adopted head, ordinary affected Linux first, later one biting semantic mutant. Sharedpregate is still P5-owned, so no full qualification now; no native/SSH until current source review/full affectedB/requiredA/closure/pins and actual P6=test profile. Preserve real Root/UID1010/FD7/UID1002/retained pidfd group ownership, cancellation/restart/recovery, primary/debt and protected windows. CAP_DAC_OVERRIDE/sshd/profile requirements are UNMEASURED preconditions, not asserted failures or permission to change capabilities. Production budgetsNone/HOLD, installedIMAGE/default/watch/timing/PAPER/whole11+17/finaltrain/release/deploy remain OPEN.\n\n'
hf=R/'docs/HANDOFF.md';old=hf.read_text(encoding='utf-8');anchor='- **P6-P5-PUBLIC-DEPENDENCY-CLOSURE-V3-20261124'
assert old.count(anchor)==1 and 'P6-NATIVE-DEFAULT-FINITE-SOURCE-CLAIM-20261124' not in old
hf.write_bytes(old.replace(anchor,row+anchor,1).encode())
print(head)
