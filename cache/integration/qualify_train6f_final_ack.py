from pathlib import Path
import hashlib
import json
import subprocess

r = Path('C:/Users/NSDAA/CRYPTO')
carrier = '0e08569f62b716f52a305ff9e88f070657adff29'
q = r / '.cache/integration'
receipt_path = q / 'receipts/TRAIN6F-0e08569f6.json'
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
summary = json.loads((r/'.claude/worktrees/c85-train6f/.cache/linux-gate/TRAIN6F-0e08569f6/run-0001/summary.json').read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 0
for key in ['head','tree','status_porcelain','tracked_files','tracked_index_sha256']:
    assert receipt['before'][key] == receipt['after'][key], key
assert receipt['before']['head'] == carrier and not receipt['before']['status_porcelain']
assert summary['verdict'] == 'GREEN' and not summary['findings']
assert summary['policy']['mode'] == 'strict'
assert summary['counts'] == {'pytest-A': {'passed': 50318, 'skipped': 1}, 'pytest-B': {'passed': 50318, 'skipped': 1}}
assert len(summary['policy']['allowed_nonwindows_skips']) == 1
expected = json.loads((q/'ROOT_TRAIN6D_NATIVE_AND_EXACT_HEADS_20261107.json').read_text(encoding='utf-8'))['rows']
fields = 'number state isDraft headRefOid headRefName baseRefName url'
query = 'query { repository(owner:"prositesa",name:"crypto") { '+' '.join(f'pr{x["pr"]}:pullRequest(number:{x["pr"]}) {{ {fields} }}' for x in expected)+f' pr154:pullRequest(number:154) {{ {fields} }}'+' } }'
raw = json.loads(subprocess.check_output(['C:/Program Files/GitHub CLI/gh.exe','api','graphql','-f','query='+query],cwd=r,text=True,encoding='utf-8'))
assert not raw.get('errors')
actual = raw['data']['repository']
rows = []
for x in expected:
    p = actual[f'pr{x["pr"]}']
    assert p['headRefOid'] == x['exact_current_head'], p
    assert p['state'] == 'OPEN' and p['baseRefName'] == 'main', p
    subprocess.run(['git','merge-base','--is-ancestor',p['headRefOid'],carrier],cwd=r,check=True)
    rows.append({**p,'merge_ack':True,'carrier':carrier,'separate_merge_authorized':False})
assert actual['pr154']['headRefOid'] == carrier and actual['pr154']['state'] == 'OPEN'
subprocess.run(['git','fetch','origin','main'],cwd=r,check=True,capture_output=True)
main = subprocess.check_output(['git','rev-parse','origin/main'],cwd=r,text=True).strip()
base = subprocess.check_output(['git','merge-base',main,carrier],cwd=r,text=True).strip()
main_delta = subprocess.check_output(['git','diff','--name-only',base,main],cwd=r,text=True).splitlines()
assert all(p in {'AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'} for p in main_delta), main_delta
native = []
for label in ['train6c-final-arm','train6d-delta-arm','train6e-delta-arm','train6f-delta-arm']:
    p = q/f'receipts/{label}.json'
    v = json.loads(p.read_text(encoding='utf-8'))
    assert v['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and v['exit'] == 0
    assert v['before']['head'] == v['after']['head']
    assert v['before']['tree'] == v['after']['tree']
    assert not v['before']['status_porcelain'] and not v['after']['status_porcelain']
    subprocess.run(['git','merge-base','--is-ancestor',v['before']['head'],carrier],cwd=r,check=True)
    native.append({'label':label,'receipt_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'source':v['before']['head']})
proof = {'status':'PER_HEAD_ACK_TRUE_FOR_VERIFIED_PR154_CARRIER_ONLY','carrier':carrier,'current_main':main,'main_since_train_base':main_delta,'full_receipt_sha256':hashlib.sha256(receipt_path.read_bytes()).hexdigest(),'full_counts':summary['counts'],'native_receipts':native,'rows':rows,'carrier_pr':actual['pr154'],'review':'Reuse recorded train6c integrated3area+skeptic CLOSED0 plus original gate-budget/seeded/PAPER timing test-oracle/SI5/manifestrule delta reviews. Original RED/INFRA preserved.','phase_accepted':False,'deployment_authorized_by_this_ack':False,'legacy_port_supersession':'separate complete inclusion proof required before closing83/85/87/89/97'}
p = q/'ROOT_TRAIN6F_FINAL_EXACT_HEAD_ACKS_20261107.json'
p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'proof':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'rows':len(rows),'current_main':main,'main_delta':main_delta},indent=2))
