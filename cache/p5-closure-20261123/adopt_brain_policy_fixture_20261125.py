from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
D=A/'paper-brain-policy-20261125/core'
CODE='23badcc74eb361c8c6d1c1d0af2a662e5a44bc01'
BEFORE='0240f4c53321f025bfcd8e69a5ea2da4daa51d6f'
def mod(name,path):
    s=importlib.util.spec_from_file_location(name,path)
    o=importlib.util.module_from_spec(s)
    s.loader.exec_module(o)
    return o
g=mod('brain_policy_adopt_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=mod('brain_policy_adopt_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BEFORE and not g.git(R,'status','--porcelain')
assert not g.git(R,'diff','--name-only',CODE,BEFORE,'--','.',':(exclude)docs/**')
raw=(D/'manifest.json').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='84e1aa7e5abc0bb68ebd848023be66fc3d3741d9fa8a6567ef261a2fa35fdaa3'
m=json.loads(raw)
assert m['lease']=='RETURNED_TEST3_CACHE_PACKET_TO_ROOT'
pending={}
for row in m['adopt_files']:
    name=row['target']
    raw=(D/Path(row['candidate']).name).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==row['sha256']
    ast.parse(raw)
    if row['before_sha256'] is None:
        assert not (R/name).exists()
    else:
        assert hashlib.sha256((R/name).read_bytes()).hexdigest()==row['before_sha256']
    pending[name]=raw
assert len(pending)==3 and all(n.startswith('tests/') for n in pending)
for name,raw in pending.items():
    (R/name).write_bytes(raw)
status='Root adopts returned brain service-POLICY fixture3 under D-P5-BRAIN-POLICY-FIXTURE-20261125. Real Admin/account/status-context/canary strict wire parsing/Runtime/journal→BrainJournalHealth→BoundAiHealth run through a deterministic modeled RunnerChannel. Release hash identifies the actual frozen test artifact; peer/status/lockdown inputs are explicitly modeled and prove no kernel/install/SafeBox/vendor/login readiness. No product or real AI gate is changed, no direct healthy facts/ProviderBook success/journal rows are injected. All317 execution and55 full-path original assertions and their lexical order remain; only positive setup opts in, negative/default unknown-AI setup remains. Actual fullPG/runtime/SAME fixture delta review are pending; five positive cases are not declared GREEN. Current product remains byte-equal23: fullPG B9/A0/e95f56ae and SAME C0/f284a2cf; genuine local/AI_UNKNOWN/LIVE refusal diagnostic PASS1/19.95s/c4bf1a3d remains valid in its unchanged default setup. Invalidation qualifying B33 still runs frozen c1af. Native original5s protection remains RED/a33/ae64e0e; bounded current cost/load diagnostic authoring only, no inferred gain or load. All18 phase exits/hardening/mutations/whole V/final exact source train/verifiedmerge/release/officialdeploy remain OPEN.'
def replace(path,prefix,value):
    old=path.read_text(encoding='utf-8')
    rows=old.splitlines(keepends=True)
    i,=[i for i,r in enumerate(rows) if r.startswith(prefix)]
    rows[i]=value+'\n'
    assert path.read_text(encoding='utf-8')==old
    path.write_text(''.join(rows),encoding='utf-8',newline='\n')
replace(R/'docs/HANDOFF.md','- **Current P5 source:**','- **Current P5 source:** '+status)
replace(R/'docs/evidence/phase-5/report.md','Current checkpoint (','Current checkpoint (2026-11-25): '+status)
replace(R/'docs/HANDOFF.md','| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 |','| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 | Root coordinator / Codex01a20925 / win-naji | Returned immutable brain policy fixture3/manifest84e1aa7e adopted, original372 assertions held. Actual canary/account/Runtime/journal health; modeled external seams claim no OS/vendor proof. Current combined fullPG/runtime/SAME delta review pending; actual production2/unknown-AI control unchanged. |')
replace(R/'docs/HANDOFF.md','| Phase5 full closure |','| Phase5 full closure | Root Codex01a20925 / win-naji | Brain policy fixture3 adopted; combined official PG/runtime/SAME delta review pending. Genuine local refusal PASS1 retained; invalidation B33 still running. Native5s protection/cost diagnostic and all18 full phase exits OPEN. |')
p=R/'docs/spec/mistakes-ledger.md'
old=p.read_text(encoding='utf-8')
marker='### P5-POSITIVE-SERVICE-FIXTURES-MUST-SUPPLY-THE-REAL-HEALTH-PRODUCER-20261125'
assert marker not in old
p.write_text(old+'\n\n'+marker+'\n\nThe original five service positives omitted the newly required quorum-one health producer. Their assertions remain unchanged. Supply genuine Runtime/Admin/account/status-context/canary strict wire parsing and durable journal transitions into BrainJournalHealth and BoundAiHealth through explicitly modeled deterministic external policy seams. A frozen test-artifact pin and modeled peer/status/lockdown input are not kernel/install/vendor/login proof; all real phase OS gates stay mandatory. A brain-owned ManualClock alone models the configured recover hold after one actual canary; the same runtime resets OK→CHECKING on every new probe, so an extra canary would restart that hold. Service/SystemClock and risk/protection/FJW limits are unchanged. Existing unknown-AI refusal control stays default and cannot inherit the opt-in positive profile. Source packet84e1aa7e proves all372 original assertions and outside-setup AST preserved; actual gates/runtime remain pending.\n',encoding='utf-8',newline='\n')
files=[*pending,'docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md']
c.pipeline(R,'test: supply real brain health folding to PAPER service policy cases',files,None,g.runner,expected_head=BEFORE)
head=g.git(R,'rev-parse','HEAD')
assert not g.git(R,'diff','--name-only',CODE,head,'--','src','scripts')
proof={'base':CODE,'head':head,'before':BEFORE,'clean':not g.git(R,'status','--porcelain'),'paths':[{'path':name,'sha256':hashlib.sha256(raw).hexdigest()} for name,raw in pending.items()],'manifest':str(D/'manifest.json'),'manifest_sha256':hashlib.sha256((D/'manifest.json').read_bytes()).hexdigest(),'product_unchanged':True,'all_original_assertions_held':372,'policy_only_no_kernel_install_vendor_proof':True,'runtime':False,'phase_acceptance':False}
(D.parent/'adopted-union-source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=A/'current-v7.json'
v=json.loads(p.read_text())
assert v['p5_root_head']==BEFORE and v['p5_current_root_code_head']==CODE
v.update(p5_root_head=head,p5_current_root_code_head=head,p5_brain_policy_fixture_union=proof,updated_utc=datetime.now(timezone.utc).isoformat())
v['p5_current_source_review']={'status':'OPEN_BRAIN_POLICY_FIXTURE3_DELTA_REVIEW','current_head':head,'previous_head':CODE,'previous_report_sha256':'f284a2cf2cafe44dd288b93eaf74d1ea4fb6cf69a95d71db169dae9486ae0fd5','product_unchanged':True}
v['p5_carrier_pr'].update(head=head,push_state='COMMITTED_PUSH_PENDING')
p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
g.runner(['git','-C',str(R),'push','origin','HEAD:claude/p5-path-merge'])
assert g.git(R,'ls-remote','origin','refs/heads/claude/p5-path-merge').split()[0]==head
v=json.loads(p.read_text())
v['p5_carrier_pr']['push_state']='PUSHED_VERIFIED'
p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'paths':3,'product_unchanged':True,'runtime':False,'phase_acceptance':False}))
