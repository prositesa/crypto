from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
w=root/'.claude/worktrees/p5-native-paper-issuer'
def git(*a):
    return subprocess.check_output(['git',*a],cwd=root,text=True,encoding='utf-8').strip()
assert git('status','--porcelain') == ''
head=git('rev-parse','HEAD')
h=root/'docs/HANDOFF.md'
before=h.read_bytes()
s=before.decode('utf-8')
now=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
line=(f'ANSWER {now} TO CLAUDE/E11/UID/RECON: Current PAPER profile review finding Rule59 OPEN: '
      'new consumer snapshots can capture replacements before first import. RELEASE E11 SAME149 '
      'ONLY8 additive original-function constants at true defining-module ends: '
      'store/runtime.py startup_call/configuration_generation/observe_configuration; '
      'store/repos/configuration.py __init__/capture/_capture; admin/ctl/market_source.py _check_risk_client; '
      'risk/inputs.py OwnedInstruments.instrument. No original method/body/dispatch/schema/math edit. '
      'Existing defining originals for compiler/seed and market hub/links must be reused, new profile accessor '
      'frozen in paper_configuration definingmodule. This is the same149 profile producer goal, not a new '
      'framework or Claude assignment; TRAIN8/7 frozen source trees unchanged, CPU holds retained. '
      'Actual pre-first-import substitution controls require exact original causal refusal with donatedcallback '
      'unexecuted; preserve healthy controls and old AST, current cofactor/pregate/source review/native required. '
      'PAPER capital preflight confirms original choose_leverage/initial_margin already select trade terms; '
      'flat Genesis currently demands positive per-instrument collateral/leverage, so exact flat-seed/pertrade '
      'allocation and fee/pool conservation is real implementation debt, not a missing user decision. '
      'No arbitrary1x/fullwallet/per-symbol split selected. UID nextpreflights native SYSTEMquery/fill on134 '
      'without PRIMARYalias/entryreservation donation. Root continues capital/financial contract and review. '
      'Sync10377 terminalLOCK_HELD; codepushed/sharedmemoryupdated/ignoredmirrorunconfirmed/nooverride.')
anchor='## Now (current entries only)'
assert s.count(anchor)==1
s=s.replace(anchor,anchor+'\n\n'+line,1)
old=next(x for x in s.splitlines() if x.startswith('| Native PAPER ACTIVE configuration integrated source review |'))
new=('| Native PAPER ACTIVE configuration integrated source review | E11 SAME149 / Root nonauthor source review | '
     'Original104 and affected10 production500ms qualified/reviews retained. New profile/Core DATA sourceb89/current439c: '
     'currentPG162 STATIC GREEN,17nativeUNRUN. Root review OPEN Rule59 pre-first-import origin capture; E11 owns '
     'precise additive8 defining originals across4 files plus originalmap reuse/accessor/new controls, no legacy bodies '
     'or financial defaults. Actual capital/funding/FinancialSource/GR1 consumption/default/ARM/fullphase OPEN. |')
s=s.replace(old,new,1)
assert h.read_bytes()==before and git('rev-parse','HEAD')==head and git('status','--porcelain')==''
h.write_bytes(s.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=root,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','Release precise PAPER origin fences and record capital composition boundary'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
print(git('rev-parse','HEAD'))
