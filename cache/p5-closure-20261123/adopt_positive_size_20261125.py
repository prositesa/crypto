from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124'
BASE='c6652ad0784cea67af22badef76c611ebaf85f16'
P='p5-default-positive-size-8b5fde-20261125';S=P+'-static-base'
manifest=R/'.cache'/S/'final-delivery.json';raw=manifest.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='f3cc6f7460bf09c12a1bbbcd649cbb4aff44c725e343370b162a7b974df58c57'
m=json.loads(raw);D=A/'positive-size-current-20261125/core'
files=dict(m['files']);files[str(manifest)]='f3cc6f7460bf09c12a1bbbcd649cbb4aff44c725e343370b162a7b974df58c57'
copy=[]
for source,digest in files.items():
    p=Path(source).resolve(strict=True);rel=p.relative_to((R/'.cache').resolve())
    assert rel.parts[0] in (P,S) and not p.is_symlink()
    body=p.read_bytes();assert hashlib.sha256(body).hexdigest()==digest
    target=D/rel;assert not target.exists() or target.read_bytes()==body
    copy.append((target,body))
for target,body in copy:target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(body)
def mod(name,path):
    s=importlib.util.spec_from_file_location(name,path);o=importlib.util.module_from_spec(s);s.loader.exec_module(o);return o
g=mod('positive_size_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=mod('positive_size_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BASE and not g.git(R,'status','--porcelain')
pending={}
for row in m['proposed_paths']:
    name=row['path'];new=(D/P/'candidate'/name).read_bytes()
    assert hashlib.sha256((R/name).read_bytes()).hexdigest()==row['before_sha256']
    assert hashlib.sha256(new).hexdigest()==row['candidate_sha256'];ast.parse(new);pending[name]=new
assert len(pending)==2
for name,new in pending.items():(R/name).write_bytes(new)
status='Root adopts positive-sizing fixture2 after measured listing fix removed the old three missing-input codes. Actual PAPER10000USD×0.00015 gives1.50USD risk; loss/unit1674.2786628 floors below lot0.001. The five explicit positive callers now request0.0003 (3USD risk, one valid0.001BTC lot/82.76USD above original50USD minimum), matching existing genuine actor recipe. All372 original assertions/order and negative/unknown inputs remain; no product cap/gate/source/clock/deadline change. Returned packetf3cc6f74 has exact candidate/static context proof. Current nine-path source1+test8 batch awaits one integrated review and exact changed controls, then one whole required train. B33 six-test controls run frozen c665, previous6402PASS8FAIL retained. Proper finite native observer/lifecycle unit authoring after invalid cProfile experiment; original native5s still unaccepted. All18 exits/hardening/mutations/verifiedmerge/release/officialdeploy OPEN; today full closure/deploy is priority, never inferred from component preparation.'
def replace(path,prefix,value):
    old=path.read_text(encoding='utf-8');rows=old.splitlines(keepends=True);i,=[i for i,row in enumerate(rows) if row.startswith(prefix)];rows[i]=value+'\n';assert path.read_text(encoding='utf-8')==old;path.write_text(''.join(rows),encoding='utf-8',newline='\n')
replace(R/'docs/HANDOFF.md','- **Current P5 source:**','- **Current P5 source:** '+status)
replace(R/'docs/evidence/phase-5/report.md','Current checkpoint (','Current checkpoint (2026-11-25): '+status)
replace(R/'docs/HANDOFF.md','| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 |','| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 | Root coordinator / Codex01a20925 / win-naji | Actual valid minimum-lot positive fixture2 adopted/f3cc6f74, all372 assertions/negative defaults held. Product/native listing/brain helper/limits unchanged. Changed five-case runtime and integrated source1+test8 review pending. |')
replace(R/'docs/HANDOFF.md','| Phase5 full closure |','| Phase5 full closure | Root Codex01a20925 / win-naji | Actual listing source1+B33 test6+valid-size positive fixture2 assembled. Next changed5 runtime, integrated review and one final required train; finite native measure control authoring. All18 full exits/merge/release/officialdeploy OPEN; today closure/deploy priority. |')
p=R/'docs/spec/mistakes-ledger.md';old=p.read_text(encoding='utf-8');marker='### P5-POSITIVE-REQUEST-MUST-COVER-A-REAL-MINIMUM-LOT-20261125';assert marker not in old
p.write_text(old+'\n\n'+marker+'\n\nActual listing-fixed five-case diagnostic still refused SIZE_BELOW_MINIMUM (0PASS5FAIL/66.22s/f7fc8909). Fixture entry fraction0.00015 at10000USD grants1.50USD; unchanged stop/fees/funding cost1674.2786628USD perBTC floors below0.001BTC minimum. Reuse the existing actual actor positive request0.0003 for only the five explicit positive callers. It requests3USD risk and permits one lot under the original engine/venue limits, without changing caps or admission. Preserve all372 original assertions and negative/default request sizing. Actual changed runtime remains pending; no forced approval/cancel or new healthy fact.\n',encoding='utf-8',newline='\n')
c.pipeline(R,'test: request an executable minimum lot in PAPER positive cases',[*pending,'docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md'],None,g.runner,expected_head=BASE)
head=g.git(R,'rev-parse','HEAD');assert not g.git(R,'diff','--name-only',BASE,head,'--','src','scripts')
proof={'base':BASE,'head':head,'clean':not g.git(R,'status','--porcelain'),'paths':[{'path':name,'sha256':hashlib.sha256(body).hexdigest()} for name,body in pending.items()],'manifest':str(D/S/'final-delivery.json'),'manifest_sha256':hashlib.sha256(raw).hexdigest(),'all_original_assertions_held':372,'product_unchanged':True,'runtime':False,'phase_acceptance':False}
(D.parent/'adopted-union-source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=A/'current-v7.json';v=json.loads(p.read_text());assert v['p5_current_root_code_head']==BASE
v.update(p5_root_head=head,p5_current_root_code_head=head,p5_positive_size_fixture_union=proof,updated_utc=datetime.now(timezone.utc).isoformat(),next='Run exact changed5 after combined official PG; same integrated source1+test8 review; wait existing B33 causal, finite observer Linux unit before native; one whole train after repairs.')
v['p5_current_source_review'].update(current_head=head,status='OPEN_COMBINED_SOURCE1_TEST8_DELTA_REVIEW')
v['p5_current_diagnostics'].update(all_terminal=False,B33_repair_controls={'head':BASE,'label':'DIAG-P5-B33-REPAIRS-c6652a-CAUSAL-B','session':75093,'state':'RUNNING_NOT_QUALIFYING'})
v['p5_carrier_pr'].update(head=head,push_state='COMMITTED_PUSH_PENDING');p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
g.runner(['git','-C',str(R),'push','origin','HEAD:claude/p5-path-merge'])
v=json.loads(p.read_text());v['p5_carrier_pr']['push_state']='PUSHED';p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'test_paths':2,'assertions_preserved':372,'phase_acceptance':False}))
