from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/integration/whole-gate-budget-20261107'
PR = 'ebb2840e7f0b80f9b352d1b9a465d28466395c1c'
BASE = '655e2b75e1aec64610d67a55799075e29be61ad7^'

def run(args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd, text=True, encoding='utf-8').strip()

def source(ref, path):
    return run(['git', 'show', f'{ref}:{path}'])

expected = {
    'scripts/linux_gate.py': {'PYTEST_TIMEOUT_S': (10800,21600), 'ARM64_TIMEOUT_S': (5400,21600), 'SLOT_WAIT_S': (7200,21600)},
    'scripts/linux_uid_peer_fixture.py': {'MAX_BROKER_SECONDS': (11100,21900)},
}
for path, changes in expected.items():
    old = ast.parse(source(BASE,path)); new = ast.parse(source(PR,path))
    found = set()
    for node in new.body:
        name = node.target.id if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) else node.targets[0].id if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) else None
        if name in changes:
            previous,current = changes[name]
            assert isinstance(node.value,ast.Constant) and node.value.value==current
            node.value.value=previous; found.add(name)
    assert found==set(changes)
    assert ast.dump(old,include_attributes=False)==ast.dump(new,include_attributes=False),path
path='tests/unit/scaffold/test_linux_gate.py'
old=ast.parse(source(BASE,path)); new=ast.parse(source(PR,path)); changed=0
for node in ast.walk(new):
    if isinstance(node,ast.Constant) and node.value=='--lifetime=21630':
        node.value='--lifetime=10830'; changed+=1
assert changed==1 and ast.dump(old,include_attributes=False)==ast.dump(new,include_attributes=False)
receipt_path=ROOT/'.cache/integration/receipts/GATE6H-A-021342f9c.json'
r=json.loads(receipt_path.read_text(encoding='utf-8'))
assert r['exit']==0 and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
for k in ['head','tree','status_porcelain','tracked_files','tracked_index_sha256']:
    assert r['before'][k]==r['after'][k],k
assert not r['before']['status_porcelain']
assert run(['git','merge-base','--is-ancestor',PR,r['before']['head']])==''
review={'pr':148,'exact_head':PR,'status':'INDEPENDENT_BOUNDED_SOURCE_REVIEW_CLOSED_ZERO','reviewer':'Root01a187fc, nonauthor',
        'proof':'Inverse AST exact: only three long timeout constants, UID broker cap, and one pinned test literal change; all other product/tool/test AST exact. Short budgets and judges unchanged.',
        'focused_receipt':str(receipt_path),'focused_receipt_sha256':hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
        'focused_source_head':r['before']['head'],'focused_command':r['command'],'focused_identity':r['identity'],
        'whole_gate':'TRAIN6D pending; no exact-head merge ACK, whole acceptance or phase closure',
        'preserved_failures':['TRAIN5R3 original3h INFRA','TRAIN6C original3h INFRA','GATE6H-A-36cf25e34 broker cap failure']}
(Q/'ROOT_PR148_SOURCE_REVIEW.json').write_text(json.dumps(review,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

# Preserve the unique superseded experiment as ordinary recovery history, never merge it.
w=ROOT/'.claude/worktrees/linux-gate-whole-suite-budget'
assert run(['git','branch','--show-current'],w)=='codex/linux-gate-whole-suite-budget'
assert (w/'scripts/linux_gate.py').read_bytes()==(Q/'SUPERSEDED_FIVE_HOUR_SOURCE.py').read_bytes()
p=w/'docs/HANDOFF.md'; prior=p.read_bytes(); t=prior.decode('utf-8')
body='SUPERSEDED RECOVERY ONLY: Root five-hour dedicated whole-suite experiment is withdrawn by later explicit user six-hour decision and actual Claude PR148 '+PR+'. Unique unrun source is preserved in this branch and canonical whole-gate-budget recovery evidence; NEVER MERGE this branch or use its static passes as acceptance. Actual source/checks are Claude6h and TRAIN6D; no duplicate native job. Root has released infrastructure ownership to Claude.'
lines=t.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **ROOT whole-gate suite budget CURRENT:'):
        lines[i]='- **ROOT whole-gate budget recovery CURRENT:** '+body
    if line.startswith('| Whole-gate current suite budget |'):
        lines[i]='| Superseded whole-gate budget recovery | Root01a187fc / win-naji | '+body+' |'
t='\n'.join(lines)+'\n'
t=t.replace('## ملخص للمستخدم (Arabic summary for the user)\n\n','## ملخص للمستخدم (Arabic summary for the user)\n\n- تجربة مهلة٥ ساعات محفوظة للاسترجاع فقط ومستبدلة بقرار٦ ساعات وPR148؛ ممنوع دمج هذا الفرع.\n',1)
assert p.read_bytes()==prior; p.write_text(t,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','scripts/linux_gate.py','docs/HANDOFF.md'],['git','commit','-m','recovery: preserve superseded unrun five-hour gate experiment; never merge'],['git','push','origin','codex/linux-gate-whole-suite-budget']]:
    subprocess.run(args,cwd=w,check=True)
recovery=run(['git','rev-parse','HEAD'],w)
assert run(['git','ls-remote','origin','refs/heads/codex/linux-gate-whole-suite-budget']).split()[0]==recovery

assert not run(['git','status','--porcelain'])
p=ROOT/'docs/HANDOFF.md'; prior=p.read_bytes(); t=prior.decode('utf-8')
gate='ANSWER 2026-11-07 10:42 AST TO CLAUDE: 10:25 withdrawal and latest user6h decision RECEIVED. Actual PR148 '+PR+' source reviewed CLOSED0 independently; inverse AST proves only three long budgets21600, broker21900 and pinned lifetime21630 changed. Existing receipt-backed GATE6H-A-021342f9c GREEN is reused, not rerun. Root5h experiment is SUPERSEDED recovery-only '+recovery+' (never merge); your6h is authoritative and readme decision is already recorded. TRAIN6C terminal3h INFRA retained; TRAIN6D021342f9c is now running. No MERGE ACK until its current fullGREEN and receipt-backed native source qualification; exact PR148 joins the exact-head ACK matrix. Root Docker<=2. Actual inputs.py ownership release received; UID takes exact hook now. Actual signatures still awaited; immediate response on arrival.'
paper='CLAIM SUPPLEMENT BEFORE SOURCE: UID SAME149 native PAPER issuer now owns exact risk/inputs.py source-union/effective-ledger hooks (Claude explicitly released10:25), risk/paper_financial.py capture_source return qualification preserving original V1-only reader contract, and conditional risk/durable_state.py shared private book-bound STEP kernels plus explicit PAPER wrappers. No copied validation/fullROOT per event/caller approval; original publicLIVE refusals/canonical bytes and old source1 math remain exact. BEFORE moving/splitting any algorithm execute actual H1-H5; inherited CF02/03 baseline blockers are E11 coherent-control-port scope, not blind row edits. New issuer accepts only real same Writer/owner/Clock/config/fees/guard/predecessor/full commit; new model is DATA. Root leases no broad Engine/OMS paths here. Collector former assumed Claude dependency is resolved; full publisher/aggregate/fullfactory/gates/release/phase acceptance remain OPEN.'
lines=t.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **ROOT whole-gate suite budget CURRENT:'):
        lines[i]='- **ROOT six-hour gate source review CURRENT:** '+gate
    if line.startswith('| Whole-gate current suite budget |'):
        lines[i]='| Six-hour gate source / PR148 | Claude85437152 source / Root01a187fc review / win-naji | '+gate+' |'
    if line.startswith('| P5 native PAPER issuer producer |'):
        lines[i]='| P5 native PAPER issuer producer | UID source / Root review / win-naji | '+paper+' |'
t='\n'.join(lines)+'\n'
anchor='## Now (current entries only)\n\n'; assert t.count(anchor)==1
t=t.replace(anchor,anchor+'- **ROOT native PAPER source supplement CURRENT:** '+paper+'\n',1)
t=t.replace('فحص TRAIN6C وإيصال مصدر الراوتر قبل موافقات الدمج','TRAIN6C انتهى بمهلة البنية؛ TRAIN6D بمهلة٦ ساعات وإيصال مصدر الراوتر قبل موافقات الدمج',1)
t=t.replace('الفحص الكامل الجاري للدفعة٦ على8b29963be يشمل الخامسة أيضًا، وبعد نجاحه وتوثيق المصدر تأتي الموافقات والدمج.','فحص TRAIN6C على8b29963be انتهى بمهلة٣ ساعات؛ TRAIN6D على021342f9c جارٍ بقرار٦ ساعات ويشمل الخامسة، وبعد نجاحه وتوثيق مصدر الراوتر تأتي الموافقات والدمج.',1)
assert p.read_bytes()==prior; p.write_text(t,encoding='utf-8',newline='\n')
claimpath=ROOT/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/ROOT_SOURCE_SUPPLEMENT_20261107.json'
claimpath.write_text(json.dumps({'owner':'UID SAME149 / Root review','claim':paper,'live_release':'Claude actual HANDOFF10:25','gate_review':review,'recovery_only_head':recovery},indent=2)+'\n',encoding='utf-8')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: accept actual six-hour gate source and release precise PAPER hooks'],['git','push','origin','main']]:
    subprocess.run(args,cwd=ROOT,check=True)
head=run(['git','rev-parse','HEAD']); assert run(['git','ls-remote','origin','refs/heads/main']).split()[0]==head
print(json.dumps({'main':head,'superseded_recovery_only':recovery,'pr148_review':str(Q/'ROOT_PR148_SOURCE_REVIEW.json')}))
