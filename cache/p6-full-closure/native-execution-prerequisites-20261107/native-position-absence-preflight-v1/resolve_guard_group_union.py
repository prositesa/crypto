import hashlib,json,re,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime');C=Path(__file__).parent/'guard-group-current-union';C.mkdir(exist_ok=True)
stages={}
for n in (1,2,3):
 b=subprocess.check_output(['git','show',f':{n}:docs/HANDOFF.md'],cwd=W)
 p=C/f'HANDOFF-stage{n}.md';assert not p.exists();p.write_bytes(b);stages[str(n)]=hashlib.sha256(b).hexdigest()
h=W/'docs/HANDOFF.md';raw=h.read_bytes();(C/'HANDOFF-conflicted.md').write_bytes(raw);s=raw.decode('utf-8')
pattern=re.compile(r'^<<<<<<< HEAD\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]+\n',re.M|re.S)
s,count=pattern.subn(lambda m:m[1].rstrip()+'\n\n'+m[2].rstrip()+'\n',s);assert count==2,count
control='The released E11 control-prefix dependency is ordinarily integrated with the GuardGroup ancestry. Original H1-H5 baseline1305 PASS/19 FAIL and failed19+affected4 strict23 PASS remain separate qualified receipts; no current union whole-hardening GREEN is inferred. All original failures and wrong-scope preparation evidence are preserved. The current control, native SQL witness, exact N13 eight-order-plus-STP matrix and CF02/03 anchors are retained. Evidence: .cache/hist227/control-port-current/failed23/ACTUAL_REMEDY_QUALIFICATION.json. Current-input architecture and integrated gates remain required.'
group='The exact released GuardGroup3554 source is ordinarily integrated. Root integrated review is CLOSED0 at .cache/hist227/guard-group/ROOT_INTEGRATED_GUARD_GROUP_REVIEW.json. Actual ecfc successor7 PASS covers live-waiter result delivery and before-each-handler owner checks; original9 and fixture-remedy27 remain separate receipts. No passes are replayed or relabeled as a new whole36. Actual primitive Guards retain one coordinator, immutable full scopes and original work/debt. Source must still authenticate every real scope/desk/writer/Clock and complete native obligations; empty group metadata is not restoration or native factory/PAPER/ARM/full-phase acceptance.'
lines=s.splitlines()
for i,line in enumerate(lines):
 if line.startswith('- **P5 control source integration:**'):
  lines[i]='- **P5 control dependency:** '+control
 elif line.startswith('- **P5 finite Guard group:**'):
  lines[i]='- **P5 finite Guard group:** '+group
 elif line.startswith('- E11 owns the coherent eight-file control-prefix'):
  lines[i]='- '+control
 elif line.startswith('- E11 owns the finite scoped Guard group'):
  lines[i]='- '+group
 elif line.startswith('| E13/E17 native reconciliation runtime |'):
  lines[i]='| E13/E17 native reconciliation runtime | P6 / p6_parent_failure_cleanup / win-naji | RUNNING, NOT READY. Released3554 GuardGroup/control dependency ordinary union. Absence23/Source2 retain exact scope. Source6/batch and actual complete Guard owner authentication remain UNRUN/unfinished. Full publisher/integrated acceptance remain open. |'
s='\n'.join(lines)+'\n';s=s.replace('Next: ordinary released GuardGroup integration, authenticate all actual scopes/owners, then complete genuine query/full publisher.','The released3554 GuardGroup/control dependency is ordinarily integrated with all HANDOFF stages preserved. Next: authenticate all actual scopes/owners and qualify changed current inputs, then complete genuine QUERY/full publisher.')
assert not any(marker in s for marker in ('<<<<<<<','=======\n','>>>>>>>'))
h.write_text(s,encoding='utf-8')
paths=subprocess.check_output(['git','diff','--cached','--name-only'],cwd=W).decode('utf-8').splitlines();digests={p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths if p!='docs/HANDOFF.md'}
q={'status':'ORDINARY_DEVELOPMENT_UNION_NOT_READY','ours':'8b43bdb23','incoming':'3554f177450cd70cc421cc772c5896f3395ecfcd','conflicts':['docs/HANDOFF.md'],'stages':stages,'actual_paths':digests,'source_conflicts':[],'native':'No replay; current source checks pending','limits':['Includes released control/H1-H5 repair ancestry','No current union full gate/hardening/Source adoption/phase acceptance']}
(C/'MERGE_DISPOSITION.json').write_text(json.dumps(q,indent=2)+'\n',encoding='utf-8');print(json.dumps({'conflicts':1,'source_paths':len(digests)}))
