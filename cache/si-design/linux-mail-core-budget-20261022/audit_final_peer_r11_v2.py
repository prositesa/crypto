"""Independent closed mail-budget packet review; stdlib only, no tests/imports."""
import ast
import base64
import copy
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
dump=lambda n:ast.dump(n,include_attributes=False)
packet_path=HERE/'packet.json'
assert sha(packet_path)=='b10fac25c7ecaa51c35285d5a05b96241b9da948cd35e8bf01d7d26d1645f383'
packet=json.loads(packet_path.read_text())
evidence=packet['evidence_pins']
assert len(evidence)==160
for name,row in evidence.items():
 p=HERE/name
 assert p.is_file() and sha(p)==row['sha256'] and p.stat().st_size==row['bytes'],name
source_pins=packet['source_pins']
assert len(source_pins)==8
assert source_pins=={p.relative_to(HERE/'source').as_posix():sha(p) for p in (HERE/'source').rglob('*') if p.is_file()}
assert source_pins['src/trader_safebox/mail/core_budget.py']=='aa5984761d4f8db03a89b4545b8ebd01032ba7e0b23d14a37542e2ef643fe44d'
assert source_pins['tests/safebox/mail/test_core_budget.py']=='a54ae0aa863e0a79948fadad245937413dc6a1750cc5a5237cdce40c1e153f2e'
old_tree=ast.parse((HERE/'runs/run0003/source/tests/safebox/mail/test_core_budget.py').read_text())
new_tree=ast.parse((HERE/'source/tests/safebox/mail/test_core_budget.py').read_text())
new_names={'test_expired_metadata_is_checked_before_window_filtering','test_repeated_normal_pair_is_not_suppressed_for_six_hours'}
appended=[n for n in new_tree.body if isinstance(n,ast.FunctionDef) and n.name in new_names]
assert len(appended)==2 and {n.name for n in appended}==new_names
normalized=copy.deepcopy(new_tree)
normalized.body=[n for n in normalized.body if not isinstance(n,ast.FunctionDef) or n.name not in new_names]
assert dump(normalized)==dump(old_tree)
for number in (3,4,5,6):
 folder=HERE/'runs'/f'run{number:04d}'
 actual={p.relative_to(folder/'source').as_posix():sha(p) for p in (folder/'source').rglob('*') if p.is_file()}
 expected=dict(source_pins)
 if number in (3,4):expected['tests/safebox/mail/test_core_budget.py']='8198c898ead61f0f3dca30e45f9f2afff4cb071b59573475ea97a76b6b0b2561'
 assert actual==expected==json.loads((folder/'pins.json').read_text())

images={'x86_64':'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba','aarch64':'sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e'}
contexts={}
raws={}
statics=[]
for number in (3,4,5,6):
 folder=HERE/'runs'/f'run{number:04d}'
 receipt=json.loads((folder/'receipt.json').read_text())
 expected=json.loads((folder/'pins.json').read_text())
 assert receipt['source_before']==receipt['source_after']==expected
 assert receipt['network']=='none' and not receipt['account_mounts'] and not receipt['root_repo_mount']
 machine='x86_64' if number in (3,5) else 'aarch64'
 assert receipt['image']==images[machine]
 assert receipt['platform_requested']==('linux/amd64' if machine=='x86_64' else 'linux/arm64')
 for row in receipt['results']:
  label=row['label']
  raw=folder/(label+'.stdout.txt')
  err=folder/(label+'.stderr.txt')
  assert sha(raw)==row['stdout_sha256'] and sha(err)==row['stderr_sha256'] and err.read_bytes()==b''
  text=raw.read_text()
  markers=[json.loads(line.split(' ',1)[1]) for line in text.splitlines() if line.startswith('MAIL_BUDGET_RESULT ')]
  assert len(markers)==1 and markers[0]==row['proof']
  proof=row['proof']
  assert row['exit']==0 and proof['source_pins']==expected
  assert proof['machine']==machine and proof['python'].startswith('3.14.8 ') and proof['uid']==1000 and proof['home']=='/home/tester'
  command=row['command']
  assert command[:4]==['docker','run','--rm','--pull=never']
  assert command[command.index('--network')+1]=='none' and '--read-only' in command
  assert command[command.index('--memory')+1]=='512m' and command[command.index('--user')+1]=='1000:1000'
  assert command[command.index('--cap-drop')+1]=='ALL' and command[command.index('--security-opt')+1]=='no-new-privileges'
  mounts=[command[i+1] for i,x in enumerate(command) if x=='--mount']
  assert mounts==['type=bind,source='+str(folder/'source')+',target=/prototype,readonly','type=bind,source='+str(folder)+',target=/control,readonly']
  assert receipt['image'] in command and '-I' in command and '-B' in command
  raws[raw.relative_to(HERE).as_posix()]=sha(raw)
  raws[err.relative_to(HERE).as_posix()]=sha(err)
  if label=='statics':
   assert proof['kind']=='statics' and len(proof['tools'])==3 and all(t['exit']==0 and not t['stderr'] for t in proof['tools'])
   assert [t['command'][1] for t in proof['tools'][:2]]==['check','format'] and '--check' in proof['tools'][1]['command']
   assert '--strict' in proof['tools'][2]['command'] and '--no-incremental' in proof['tools'][2]['command']
   statics.append(number)
  else:
   leg=label[-1]
   assert leg in ('A','B') and proof['leg']==leg and proof['exit']==0
   assert proof['cases']==(53 if number in (3,4) else 2)
   assert proof['failures']==proof['errors']==proof['skips']==0
   assert proof['utf8_mode']==(0 if leg=='A' else 1)
   assert proof['hypothesis']=={'max_examples':500,'derandomize':True,'database':None,'deadline':None}
   ids=proof['collected']
   assert len(ids)==len(set(ids))==proof['cases'] and proof['cases_by_file']=={'test_core_budget.py':proof['cases']}
   assert str(proof['cases'])+' passed, 2 warnings in ' in text
   assert text.count('PytestAssertRewriteWarning: Module already imported so cannot be rewritten; ')==2
   assert 'cannot be rewritten; _hypothesis_globals' in text and 'cannot be rewritten; hypothesis' in text
   contexts[machine,leg,proof['cases']]=set(ids)
assert statics==[3,5]
unions={}
for machine in images:
 for leg in ('A','B'):
  old,new=contexts[machine,leg,53],contexts[machine,leg,2]
  assert old.isdisjoint(new) and len(old|new)==55
  assert {p.split('::')[-1] for p in new}==new_names
  unions[machine+'-'+leg]=sorted(old|new)
assert all(ids==unions['x86_64-A'] for ids in unions.values())
for row in packet['runtime']:
 path=HERE/'runs'/row['run']/'receipt.json'
 assert sha(path)==row['receipt_sha256']

folder=HERE/'mutation-run0001'
mut=json.loads((folder/'receipt.json').read_text())
plan=json.loads((folder/'plan.json').read_text())
assert sha(folder/'receipt.json')=='f57a2752afab0bd9811c52b8308552242a6e6de06fb8f206da8de95d41ac2236'
assert mut['source_before']==mut['source_after']==source_pins and mut['exit']==0 and mut['network']=='none'
assert mut['image']==images['x86_64'] and not mut['root_repo_mount']
assert not mut['account_mounts']
assert sha(folder/'stdout.txt')==mut['stdout_sha256'] and sha(folder/'stderr.txt')==mut['stderr_sha256'] and (folder/'stderr.txt').read_bytes()==b''
markers=[json.loads(line.split(' ',1)[1]) for line in (folder/'stdout.txt').read_text().splitlines() if line.startswith('MAIL_BUDGET_MUTATION_RESULT ')]
assert len(markers)==1 and markers[0]==mut['proof'] and mut['proof']['original_source_exact']
rows=mut['proof']['rows']
assert len(rows)==9 and rows[0]['id']=='BASELINE' and len(plan['mutants'])==8
assert rows[0]['cases']==8 and rows[0]['exit']==rows[0]['failures']==rows[0]['errors']==rows[0]['skips']==0
original=(HERE/'source/src/trader_safebox/mail/core_budget.py').read_text()
mutations=[]
for row in rows:
 for stream in ('stdout','stderr'):
  raw=base64.b64decode(row[stream+'_b64'],validate=True)
  assert raw==(folder/(row['id']+'.'+stream+'.txt')).read_bytes()
  assert hashlib.sha256(raw).hexdigest()==row[stream+'_sha256']
 text=base64.b64decode(row['stdout_b64']).decode()
 proofs=[json.loads(line.split(' ',1)[1]) for line in text.splitlines() if line.startswith('SOURCE_PROOF ')]
 assert len(proofs)==1 and proofs[0]['sha256']==row['source_sha256']
 assert proofs[0]['path']=='/tmp/'+row['id']+'/src/trader_safebox/mail/core_budget.py'
 assert row['errors']==row['skips']==0
 if row['id']=='BASELINE':assert row['source_sha256']==source_pins['src/trader_safebox/mail/core_budget.py']
 else:
  change=next(c for c in plan['mutants'] if c['id']==row['id'])
  assert original.count(change['before'])==1
  altered=original.replace(change['before'],change['after']).encode()
  assert hashlib.sha256(altered).hexdigest()==row['source_sha256']
  assert row['cases']==row['failures']==row['exit']==1
  assert ('E       AssertionError:' in text or 'E       Failed: DID NOT RAISE MailBudgetInputError' in text) and '1 failed in ' in text
  assert row['tests']==change['tests']
  mutations.append({'id':row['id'],'functional_failure':True,'source_sha256':row['source_sha256'],'stdout_sha256':row['stdout_sha256']})

for number in (1,2):
 receipt=json.loads((HERE/'runs'/f'run{number:04d}'/'receipt.json').read_text())
 assert len(receipt['results'])==1 and receipt['results'][0]['exit']==1
 assert [r['exit'] for r in receipt['results'][0]['proof']['tools']]==([1,0,1] if number==1 else [0,0,1])
assert sha(packet_path)=='b10fac25c7ecaa51c35285d5a05b96241b9da948cd35e8bf01d7d26d1645f383'
for name,row in evidence.items():assert sha(HERE/name)==row['sha256']
for name,value in source_pins.items():assert sha(HERE/'source'/name)==value
result={'schema':'same-si-core-mail-budget-final-independent-cache-peer-v1','reviewer':'/root/r11_feasibility','status':'CLEAR_CACHE_POLICY_PRIMITIVE55_UNIQUE_AND_CAUSAL8_ONLY','packet_sha256':sha(packet_path),'evidence160_raw_hashes_and_sizes_exact_before_after':True,'final_source8_snapshot_raw_exact':source_pins,'whole_old53_module_AST_exact_except_two_appended_tests':True,'source_unchanged_across_53_plus_2_and_mutations':True,'four_arch_leg_unions55_disjoint':unions,'single55_run_or_rerun_claim':False,'statics_final_run5_three_tools_zero':True,'eight_mutants_functional_RED_and_baseline8_PASS':mutations,'initial_statics_RED_runs1_2_preserved':True,'two_harness_assertrewrite_warnings_per_pytest_stream_retained':['preimported _hypothesis_globals','preimported hypothesis'],'auditor_v1_metadata_stop':'Expected bare N passed in; actual terminal includes exact2 known harness warnings. Original helper retained; no product/test rerun or raw change.','literal_raw_streams_and_proof_markers_exact':raws,'harness_scope':'Own8file package snapshot through ordinary namespace imports under isolated immutable AMD64/ARM64 images, uid1000/networknone/readonly/512m; no account/rootrepo mounts. Independently read runner code and raw mutation assertions; no tests or product imports executed by reviewer.','business_review_sha256':sha(HERE/'peer-business-review-r11-01a16039-v1.json'),'business_findings':[],'scope':'Pure core/sictl10hour100day30reserve/urgent6h decision only. Future trusted classification/history/clock and atomic queue transaction required. No actual adoption/fullgate/SMTP/mail/SI7/other budget lanes or account completion.','auditor_sha256':sha(Path(__file__))}
out=HERE/'peer-final-review-r11-01a16039-v2.json'
assert not out.exists()
out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'status':result['status'],'tests_or_source_edits':False}))
