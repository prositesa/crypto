import ast,json,hashlib,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
C=Path(__file__).parent
test='tests/unit/service/test_native_recon_adoption.py'
old=ast.parse(subprocess.check_output(['git','show','HEAD:'+test],cwd=W).decode('utf-8'))
new=ast.parse((W/test).read_text(encoding='utf-8'))
nodes={n.name:ast.dump(n,include_attributes=False) for n in new.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
held=[]
for n in old.body:
 if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
  assert nodes[n.name]==ast.dump(n,include_attributes=False),n.name
  held.append(n.name)
selection=[test+'::'+name for name in ['test_native_source_refuses_derived_financial_absence_without_owned_checkpoint','test_native_local_source_reads_own_store_and_refuses_equal_reading_foreign_clock']]
for selector in selection:
 name=selector.split('::')[1]
 assert sum(isinstance(n,ast.FunctionDef) and n.name==name for n in new.body)==1
 for n in ast.walk(new):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
   names=ast.literal_eval(n.args[0]);names=names.split(',') if isinstance(names,str) else names
   assert 'request' not in names
proof={'status':'SOURCE_WIP_NATIVE_UNRUN','old_test_nodes_exact':held,'selectors':selection,'new':1,'affected_old':1,'files':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in ['src/trader/sys/service/recon_runtime.py',test]},'statics':'Ruff/format/strict mypy2 PASS','limits':'No complete Source adoption or genuine derived-positive checkpoint acceptance; declared FULL DATA must not create exchange observation'}
(C/'SOURCE_PROVENANCE_PREFLIGHT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
h=W/'docs/HANDOFF.md';s=h.read_text(encoding='utf-8');a=s.index('P6 append-only absence FIRST23');b=s.index('\n\n',a)
prior=s[a:b]
s=s[:a]+'P6 is RUNNING, NOT READY. Native Source now distinguishes current audited derived financial absence from actual exchange position observations. Missing or conflicting durable checkpoint refuses; derived keys remain tracked and no VenuePosition zero/update-time is fabricated. New real-Source refusal1 and genuinely affected original own-Store read1 are prepared but UNRUN; old whole-test nodes are exact and static2 passes. Complete native FULL pass/financial/account/Guard custody and publisher remain unfinished. '+prior+s[b:]
lines=s.splitlines()
for i,line in enumerate(lines):
 if line.startswith('| E13/E17 native reconciliation runtime |'):
  lines[i]='| E13/E17 native reconciliation runtime | P6 / p6_parent_failure_cleanup / win-naji | RUNNING, NOT READY. Absence mechanics23 qualified; Source provenance distinguishes financial projection from exchange observation. New1+affected1 UNRUN/static2 PASS. Full captured-pass publisher and integrated acceptance remain open. |'
 elif line.startswith('- P6 absence FIRST23'):
  lines[i]='- P6 absence mechanics23 qualified with all guards. Source provenance companion authored/static2 PASS; new1+affected1 UNRUN. No native full financial adoption or phase acceptance.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({'old_nodes':len(held),'selectors':selection}))
