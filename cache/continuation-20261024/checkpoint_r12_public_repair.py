from pathlib import Path
import hashlib
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration'
pins={'src/trader/admin/ctl/risk_wiring.py':'2fe9418537c0878627479af3e75c432ed726b965da8eeedafc24882b2aee1fee','tests/unit/ctl/test_risk_command.py':'1b5f29ed3921cf06087fd2daf1980615c7f58899790ad548ce0c09a697848dfc','tests/unit/ctl/risk_support.py':'afa4bb8559f005fcc44fd772b2cc299b5ad6a3462fbf31ccfe91de80b0510a87'}
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert set(git('diff','--name-only').splitlines())==set(pins)
for name,digest in pins.items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==digest,name
p=tree/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8');marker=next(l for l in text.splitlines() if l.startswith('## Now ('))+'\n'
block='''
- 2026-10-24, Codex01a16a93 ROOT / kr4_review / win-naji: R12 concrete public boundary repair frozen.
  Native original4e6a59ac6 produced7callAssertionFAIL/2PASS, zeroINFRA and all1275unchanged,
  log78fc09edec93f7563a99b767d640d2b2b25af15e3cd8159ce12b0631103ae961. Six failures
  actualMarketRestError, one nontradingdepth actualValueError; original externalValueError
  still NOT attributed to that path. New2fe94185 catches only declared public-read absence,
  retains None/original facts and computes actual dry_run verdict; local argument refusal,
  unavailable native clock/guard/book/internal faults remainEXIT4. No synthetic result/exit3.
  Depth now requires native TRADING. Exact listing-loop extraction retains deadlines/budgets/
  sequential native authority; test routing extracted and ANDasserts split with ASTproof.
  ScopedRuff/format/strictmypy GREEN after saved firstRuffRED. Reviewdraft only; NEXT native13
  (new9 plus affected original3listingrecovery/1PAPERpositive), independent source review.
  KR12 source0691 final6selectors native84PASS/0FAIL/0SKIP, all1260unchanged;
  logfd8faa10df847dec926195e5a03ede4cc02e0c66eae97e97b92b407217479c7c.14mutants pending.
'''
assert 'R12 concrete public boundary repair frozen.' not in text
p.write_text(text.replace(marker,marker+block,1),encoding='utf-8',newline='\n')
names=[*pins,'docs/HANDOFF.md'];subprocess.run(['git','-c','core.fsmonitor=false','add','--',*names],cwd=tree,check=True)
assert set(git('diff','--cached','--name-only').splitlines())==set(names)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','fix: retain unknown public risk inputs and respect depth preconditions'],cwd=tree,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/phase4-integration'],cwd=tree,check=True)
print(git('rev-parse','HEAD'),flush=True)
