from pathlib import Path
import ast,hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');branch='codex/p5-bybit-margin-facts';tree=root/'.claude/worktrees/bybit-margin-facts'
assert not tree.exists()
for ref in ('refs/heads/'+branch,'refs/remotes/origin/'+branch):
 r=subprocess.run(['git','show-ref','--verify','--quiet',ref],cwd=root);assert r.returncode==1,ref
assert not subprocess.check_output(['git','status','--porcelain'],cwd=root,text=True).strip()
packet=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104';ready=json.loads((packet/'SOURCE_READY.json').read_text(encoding='utf-8'))
for name,row in ready['files'].items():
 if row['before_sha256']!='ABSENT':assert hashlib.sha256((root/name).read_bytes()).hexdigest()==row['before_sha256'],name
subprocess.run(['git','worktree','add','-b',branch,str(tree),'main'],cwd=root,check=True)
name='tests/unit/adapters/bybit/test_bybit_position_margin.py';data=(packet/'files'/name).read_bytes();assert hashlib.sha256(data).hexdigest()==ready['files'][name]['sha256']
syntax=ast.parse(data.decode('utf-8'));assert len([n for n in syntax.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')])==6
for n in ast.walk(syntax):
 if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
  value=ast.literal_eval(n.args[0]);assert 'request' not in (value.split(',') if isinstance(value,str) else value)
(tree/name).write_bytes(data)
p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();result=' ACTUALBASELINE_ONLY: ONLYwholeNEW152test adopted, all3productionBybit files andALLoldtests remainbyte-exactclaimbeforepins. SourceproducerNOTadopted. Native oldAPI23 next (newAPI1 deliberatelyunrun untilmethodexists); actualRED expected/preserved, no inferred cause/count/acceptance. Independentproducersource reviewd956closed0, source231/WSpositive/atomicity/budget/gates/full5/6 limits remainasclaimed. Manualsync69478stillpending/livewatcher175264 retained; directclaim/sourcepush complete, no mirror-completeness claim.';hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5 Bybit position margin correctness B2 CLAIM'):lines[i]=line+result;hits+=1
 elif line.startswith('| P5 Bybit position margin correctness B2 |'):
  c=line.split('|');c[3]=c[3].rstrip()+result+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+result;hits+=1
assert hits==3
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','add',name,'docs/HANDOFF.md'],cwd=tree,check=True);subprocess.run(['git','commit','-m','test(bybit): preserve actual old API margin baseline before repair'],cwd=tree,check=True);subprocess.run(['git','push','-u','origin',branch],cwd=tree,check=True)
proof={'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip(),'production_source_unchanged':True,'old_tests_unchanged':True,'new_test_sha256':hashlib.sha256(data).hexdigest(),'existing_api_cases_pending':23,'new_api_unrun':1,'state':'DELIBERATE_CAUSAL_BASELINE_ONLY','phase_closed':False}
(packet/'baseline-adoption-20261105.json').write_bytes(json.dumps(proof,indent=2).encode('utf-8'))
body=packet/'PR-baseline-body-20261105.txt';body.write_bytes(('Continues the claimed Bybit B2 producer goal: actual signed account margin facts and conservative deprecated-field refusal. Planned source packet231 lines has independent bounded source review; full B2 and positive WebSocket/runtime freshness composition remain open.\n\nThis commit is deliberately TEST-ONLY causal baseline: the whole new152-line module is preserved and all three production files/all original tests are unchanged. The23 existing-API cases will run before the remedy; the one new-API case is reserved until that actual method exists. No counts or acceptance are inferred from planned tests.\n\nOfficial account/position/private-position/account-mode contracts were rechecked2026-11-05. No exchange/model/credential request was made. Sequential account and position reads are not an atomic snapshot; no initial-margin-as-wallet assumption or mode cache is authorized. Native causal results, old fixture dispositions, runtime composition, gates, final all-tracked size and verified merge remain pending. Draft, not ready for auto-merge or whole-phase closure.\n').encode('utf-8'))
subprocess.run(['C:/Program Files/GitHub CLI/gh.exe','pr','create','--repo','prositesa/crypto','--base','main','--head',branch,'--draft','--title','Bybit: read actual account margin facts and refuse deprecated field guesses','--body-file',str(body)],cwd=root,check=True)
print(json.dumps(proof))
