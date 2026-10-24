from pathlib import Path
import hashlib
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration'
pins={'tests/unit/ctl/test_risk_command.py':'864f1d7dc455e4286255ffd489578f5a62287e7ef959ef40f063f76ac51938cc','tests/unit/ctl/risk_support.py':'851d34c49af96da3a848c5edcad99464628d397b7fd163b747a4770653cb6a78'}
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert set(git('diff','--name-only').splitlines())==set(pins)
for name,digest in pins.items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==digest,name
assert hashlib.sha256((tree/'src/trader/admin/ctl/risk_wiring.py').read_bytes()).hexdigest()=='9799ca8b87f3c2cef01e573977073d759ac56f240dffcd35ecf9b6157f8cb67b'
p=tree/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8');marker=next(l for l in text.splitlines() if l.startswith('## Now ('))+'\n'
block='''
- 2026-10-24, Codex01a16a93 ROOT / kr4_review / win-naji: R12 nine native boundary regressions frozen.
  Original risk_wiring9799ca8b unchanged. New2testfiles864f1d7d/851d34c4 cover6 optional
  declared public-read faults,1 nontrading-depth precondition,2 clock/internal-fault controls.
  Windows collection hit native fcntl platform dependency: zero actualcases, INFRA only,
  originald3e9ab90 receipt retained plus corrected derivative; no fabricated assertionRED.
  NEXT one nativeLinux9 baseline on this test-only checkpoint, classify actual causes, then
  minimal3path repair and affected native checks. No new public network run before review.
'''
assert 'R12 nine native boundary regressions frozen.' not in text
p.write_text(text.replace(marker,marker+block,1),encoding='utf-8',newline='\n')
names=[*pins,'docs/HANDOFF.md'];subprocess.run(['git','-c','core.fsmonitor=false','add','--',*names],cwd=tree,check=True)
assert set(git('diff','--cached','--name-only').splitlines())==set(names)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','test: expose public risk-check read failures and depth precondition'],cwd=tree,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/phase4-integration'],cwd=tree,check=True)
print(git('rev-parse','HEAD'),flush=True)
