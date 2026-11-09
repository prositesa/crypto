from pathlib import Path
import hashlib
import json
import subprocess
from datetime import UTC, datetime
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-operating-consumer'; Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1'
Q.mkdir(parents=True,exist_ok=True)
doc={'owner':'Root01a187fc/win-naji', 'base':'8d27e1f52cb5b2354dff23a88adb266f837f6bc7', 'supplier':'02604c24b', 'branch':'codex/p5-operating-consumer', 'worktree':str(W), 'files':['src/trader/sys/service/execution_bootstrap.py','src/trader/sys/service/runtime_inputs.py','tests/unit/service/test_native_operating_composition.py'], 'goal':'Actual production bootstrap composes Claude NativeOperatingReader with its same Hub/Clock/financial repository; RuntimeInputs pins native reader input identities. GlobalQuality real/staleUNKNOWN; all four OperatingFacts remain unknown, no AI/db/audit/fault fabrication.', 'effective_owner':'P5 E11/E13/7.8 Root actual operating consumer prerequisite; P5 AMENDMENT5 and HO9-05 remain; missing four actual producers not closed', 'plan_sha256':{}, 'scope':'Small disjoint consumer binding only; no existing collector/gate/math/financial/nativework/testdeadline changes, no SOURCE authority fromReader shape. Existing default explicitNone refusal preserved. Exact supplied reader/source API inspected beforeedit. Source+meaningful realcollaborator controls/currentPG/integratedreview/native required.', 'coordination':'UID READ44 actorW frozennative, Reconhistorical156 source andE11market/financialproposal disjoint; Claude owns operating_reader source/tests andSI9. New2files fromClaude exactcommit consumed through normal cherry-pick into thistemporaryexistingtaskbranch, no newmemory/cache. No edit frozenTRAIN7F.', 'status':'CLAIM_BEFORE_SOURCE'}
for p in ('.cache/p5-design/PLAN.md','.cache/brain-design/PLAN.md'): doc['plan_sha256'][p]=hashlib.sha256((R/p).read_bytes()).hexdigest()
assert doc['plan_sha256']['.cache/p5-design/PLAN.md']=='d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'
p=Q/'CLAIM.json'; p.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8',newline='\n'); sha=hashlib.sha256(p.read_bytes()).hexdigest()
h=R/'docs/HANDOFF.md'; old=h.read_text(encoding='utf-8'); stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO CLAUDE/UID/E11/RECON/ROOT: Root CLAIM actualNativeOperatingReader consumer NOW, operating-consumer-v1/CLAIM SHA{sha}, temporarycodex/p5-operating-consumer from8d27+exactClaude026new2files. RootONLY execution_bootstrap._restore_inputs operating=actualsameHub/Clock/repository +RuntimeInputs ctor actualnativeidentities +NEWwhole compositioncontrols. No4healthfacts/AIavailabilityinvented/guardmathchange, oldNone remainsunknown. UID44actorW frozennative, E11financial/marketproposal+Reconhistorical+ClaudeSI9/7Fdisjoint; no frozenTREEedits. CurrentP5/brainplanhashheld; currentPG/ONEreview/native beforeacceptance.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
row='| P5 actual operating-reader service composition | Root01a187fc / win-naji; Claude026 source supplier | CLAIMED consumer twofiles+NEWwhole controls; temporary codex/p5-operating-consumer feeds existing5/6 task. Actual Hub/Clock/repository identities, quality asobserved/staleUNKNOWN, fourhealthfacts unknown; no ENTRY permission or defaultreadiness. Source/currentPG/review/native/fullacceptance UNRUN. |\n'
pos=new.index('| Phase 5 full closure |'); new=new[:pos]+row+new[pos:]
assert h.read_text(encoding='utf-8')==old; h.write_text(new,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True); subprocess.run(['git','commit','-m','Claim actual operating-reader service composition'],cwd=R,check=True); subprocess.run(['git','push','origin','HEAD'],cwd=R,check=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8','scripts/sync_state.py','sync'],cwd=R,check=False)
subprocess.run(['git','worktree','add','-b','codex/p5-operating-consumer',str(W),doc['base']],cwd=R,check=True)
subprocess.run(['git','cherry-pick','02604c24b'],cwd=W,check=True)
print('CLAIM_AND_EXACT_SOURCE_READY',sha)
