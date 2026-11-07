from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); Q=R/'.cache/p6-full-closure/phase56-pr-closure-20261107/legacy-port-inclusion-v1'
GH='C:/Program Files/GitHub CLI/gh.exe'; TARGET='a8203b766bf9a986e695e1bd34bcd52568b2c4b0'
GATED='0e08569f62b716f52a305ff9e88f070657adff29'
HEADS={85:'94a3be69749e0ae7f64433031f49971f7149d1ea',89:'cba0d47a45c69c9ee6c73ae7dc1d04db8f8baa2d',97:'b8d3827ad503f953f129b3a42e1ff7b34f690a8e'}
raw=json.loads((Q/'RAW_CHANGED_NODE_INCLUSION.json').read_text(encoding='utf-8'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def cmd(args):return subprocess.check_output(args,cwd=R,encoding='utf-8').strip()
def source(ref,path):return cmd(['git','show',f'{ref}:{path}'])
def nodes(ref,path):
    result={}
    def visit(body,prefix=''):
        for n in body:
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):result[prefix+n.name]=n
            elif isinstance(n,ast.ClassDef):visit(n.body,prefix+n.name+'.')
    visit(ast.parse(source(ref,path)).body);return result
def dump(n):return ast.dump(n,include_attributes=False)

assert not cmd(['git','diff','--name-only',TARGET,'HEAD','--','src','tests','scripts','pyproject.toml','requirements.lock','requirements-dev.lock'])
assert not cmd(['git','diff','--name-only',GATED,TARGET,'--','src','tests','scripts','pyproject.toml','requirements.lock','requirements-dev.lock'])
gate_path=R/'.cache/integration/receipts/TRAIN6F-0e08569f6.json';gate=json.loads(gate_path.read_text(encoding='utf-8'))
assert gate['exit']==0 and gate['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert gate['before']['head']==gate['after']['head']==GATED
verified=json.loads((R/'.cache/integration/ROOT_TRAIN6F_VERIFIED_MERGE_20261107.json').read_text(encoding='utf-8'))
ack_path=R/'.cache/integration/ROOT_TRAIN6F_FINAL_EXACT_HEAD_ACKS_20261107.json'
ack=json.loads(ack_path.read_text(encoding='utf-8'))
assert 'CLOSED0' in ack['review']
tests={85:'tests/unit/service/test_control_fallback_codec.py',89:'tests/unit/service/test_admin_live_status.py',97:'tests/unit/service/test_admin_risk_status.py'}
retained=[]
for n,path in tests.items():
    old=nodes(HEADS[n],path);new=nodes(TARGET,path)
    # Every original named positive/refusal test still exists. Changed fixtures/async ports and
    # intentional reviewed stored-time semantics are separately dispositioned below, not called byte equality.
    names=[k for k in old if k.startswith('test_')]
    assert all(k in new for k in names),(n,names)
    retained.append({'pr':n,'test_path':path,'all_original_named_test_functions_retained':names,'original_sha256':hashlib.sha256(source(HEADS[n],path).encode()).hexdigest(),'merged_sha256':hashlib.sha256(source(TARGET,path).encode()).hexdigest()})

old_risk=nodes(HEADS[97],'src/trader/sys/service/admin_reads.py');new_risk=nodes(TARGET,'src/trader/sys/service/admin_reads.py')
assert dump(old_risk['_native_bool'])==dump(new_risk['_native_bool'])
assert dump(old_risk['_risk_facts_are_native'])==dump(new_risk['_risk_facts_are_native'])
codec_old=nodes(HEADS[85],'src/trader/sys/service/control_fallback_codec.py');codec_new=nodes(TARGET,'src/trader/sys/service/control_fallback_codec.py')
assert dump(codec_old['initial'])==dump(codec_new['initial']) and dump(codec_old['encode_note'])==dump(codec_new['encode_note'])
assert 'publication=self._publication' in source('aaf98729cc5e10d4fa8a7a95ccc410a68572917b','src/trader/sys/service/admin_composition.py')

proof={
'utc':datetime.datetime.now(datetime.UTC).isoformat(),'reviewer':'Root01a187fc original author now nonauthor of Claude replacement ports',
'status':'COMPLETE_BOUNDED_GOAL_REPLACEMENT_INCLUSION_PROVEN_85_89_97',
'actual_verified_carrier':154,'merged_source':TARGET,'gated_source':GATED,
'source_identity':'All current main src/tests/scripts/packages byte exact actual merged154, and all merged154 non-doc source byte exact gated0e. No gate repeated.',
'raw_changed_node_inventory_sha256':sha(Q/'RAW_CHANGED_NODE_INCLUSION.json'),
'heads':HEADS,'original_named_test_functions':retained,
'semantic_dispositions':{
'85':{'goal':'Closed control note/anchor DATA codec and tests, not native custody/lifecycle','same_original_functions':['initial','encode_note'],'replacement':'Original closed actions/actor/token/payload4096/native-int/canonical row/hash/previous/seq/head/device/inode/capacity/padding preserved or strengthened. New _closed_note/_stored unify stored faults into exact SinkFailureError CONTROL_FALLBACK_CHAIN. New notes still time-bounded; stored valid notes intentionally remain readable after backward UTC step. Original old future stored-note refusal replaced by explicit regression proving new-note refusal and intact historical journal reading. No filesystem/UID/auth/effect claim.','tests':'All original named positive/damage tests retained, two-row single-fault controls and exact refusal-family/4096-bound cases added. Already reviewed mutation evidence and whole/native train reused; not rerun.'},
'89':{'goal':'Optional actual AuthorityState readonly projection through existing service/API','replacement':'Exact native AuthorityState required; _authority reads same three actual booleans with strict bool check. stop/emergency field names intentionally made process-lifetime explicit. _status is reached through original request revalidation/book restrictions/whole timeout/frame encoding; None owner unavailable, no runID/consent/permission minted. All original named tests retained with functional wait helper and _flags tuple helper; real restored-lva projection/no privateID and malformed-bool controls added.','production_binding':'Original PR is optional readonly projection; actual production/Safety publication wiring remains separate native E17 scope, including source aaf existing _AdminLifetime. Not whole E17 or phase acceptance.'},
'97':{'goal':'Typed detached optional risk.status command projection; real producer/runtime binding explicitly separate in original PR body','replacement':'Original _native_bool and _risk_facts_are_native AST exact. Projection preserves same book/scope/venue/durable/status/day/trip/count/time fields and duplicate-scope/row-count/no-rebuilt-working rules. checked alias removed only; states/_risk become async to keep Core loop bounded. Original API/readonly paths union, no synchronous source accepted, missing/malformed/duplicate unknown stays unavailable. Original tests retained and adapted only async fixture/functional waits/pure local binding, with stalled-source heartbeat/cancel and integrity-observer cases added.','production_binding':'Native real producer/default binding/current graph acceptance stays separate OPEN, exactly as original PR scope says.'}},
'other_changed_files':'Changes inherited into these old branches from fills/journal/live/risk reads are covered by the same complete read-surface replacement: bounded ReaderThread snapshots, verified audit/materialized row linkage, stable bounded order/fill/journal projection, peer-before-read and original readonly API/runtime fields. Raw inventory lists each old changed node; risk/live union + codec replacement reviewed as ONE surface, not equality inferred from class/function names.',
'review_reused':{'train6c_integrated_batch_and_skeptic':ack['review'],'root_final_ack_sha256':sha(ack_path)},
'gates_reused':{'whole_receipt_sha256':sha(gate_path),'whole':'A/B50318PASS+1 approved SI5 skip each on exact0e','native':'Already qualified original5223/9b +261/021 +1449/f8 +264/0e; no changed-source acceptance transfer outside those qualified deltas'},
'kept_open':{'83':'Complete original native Core/Portal witness source retained; actual witness registration/execution and real production binding acceptance still OPEN, no closure from pytest count that never collected script.','87':'Old PR is deliberate baseline preservation pointer; actual current repaired native-read producer/default binding acceptance kept OPEN while original failed native evidence and branch remain preserved.'},
'phase5':'OPEN','phase6':'OPEN','branches_deleted':False}
proof_path=Q/'ROOT_BOUNDED_PORT_INCLUSION_85_89_97.json';assert not proof_path.exists()
proof_path.write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def record(closed,ready=False):
    p=R/'docs/HANDOFF.md';old=p.read_bytes();text=old.decode('utf-8')
    stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
    disposition='INCLUSION PROOF COMPLETE; close85/89/97 next' if ready else 'VERIFIED ACTUAL CLOSED AS SUPERSEDED: '+','.join(map(str,closed))
    line=f'ANSWER {stamp} TO CLAUDE: Root personally completed bounded legacy read-surface inclusion audit against actual merged154/a8203b766 andgated0e; {disposition}. Proof legacy-port-inclusion-v1/ROOT_BOUNDED_PORT_INCLUSION_85_89_97.json contains exactheads/alloldnamedtests/semanticreplacement+intentionalreviewfixes/reusedfull+native+batchreview, not old-head ancestry. Codec85 and optionalreadonly89/97 goals included, production/nativeproducer/Safety/defaultbinding remainsseparateOPEN. PR83 retainedOPEN foractual nativeCore/Portal witness registration/execution andfullbinding; PR87 oldbaselinepointer retainedOPEN pending realnativeproducer/default acceptance, oldRED preserved. No newtest/GREENreplay, no branchdeletion/falseMERGED, no extraClaude task, Root0TRAIN7.\n'
    marker='## Now (current entries only)\n\n';assert text.count(marker)==1;text=text.replace(marker,marker+line,1)
    row='| Legacy read-surface port inclusion | Root01a187fc / win-naji | '+disposition+'; exact85=94a3be697/89=cba0d47a4/97=b8d3827ad semanticgoals included in verifiedcarrier154 a820/gated0e. Complete per-goal mapping and original named test retention in ROOT_BOUNDED_PORT_INCLUSION_85_89_97.json; whole50318each/native qualifieddelta/batchreview reused, no replay. PR83 nativewitness/defaultbinding andPR87 baseline/actualnativeproducer acceptance remainOPEN. Components only, all5/6acceptance OPEN; no refs deleted. |'
    lines=text.splitlines();matches=[i for i,x in enumerate(lines) if x.startswith('| Legacy read-surface port inclusion |')]
    assert len(matches)<=1
    if matches:lines[matches[0]]=row
    else:
        at=next(i for i,x in enumerate(lines) if x.startswith('| Current Phase5/6 external-component qualification |'));lines.insert(at+1,row)
    text='\n'.join(lines)+'\n'
    if not ready:
        oldsummary='- كلاودي أنجز دمجTRAIN6F؛ النتيجة٥٠٬٣١٨ اختبارًا بكل جزء وتحقق الدمج الفعليPR154.'
        newsummary=oldsummary+' كوديكس تحقق من شمول المكوّنات وأقفل فعليًا الطلبات'+','.join(map(str,closed))+' كطلبات استُبدلت بالمصدر المدموج؛٨٣و٨٧ باقيان لالتزاماتهما المفتوحة.'
        if oldsummary in text:
            # A previous closure from this same batch may already have appended its status.
            text='\n'.join(newsummary + x[x.index(' الآن '):] if x.startswith(oldsummary) and ' الآن ' in x else newsummary if x.startswith(oldsummary) else x for x in text.splitlines())+'\n'
    assert p.read_bytes()==old;p.write_text(text,encoding='utf-8',newline='\n')
    for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: '+('qualify bounded legacy read port replacements' if ready else 'record verified supersession closure '+','.join(map(str,closed)))],['git','push','origin','main']]:subprocess.run(args,cwd=R,check=True)

record([],ready=True)
closed=[]
for n in [85,89,97]:
    before=json.loads(cmd([GH,'pr','view',str(n),'--repo','prositesa/crypto','--json','number,state,headRefOid,url']))
    assert before['state']=='OPEN' and before['headRefOid']==HEADS[n]
    comment=(f'Superseded by the reviewed read-surface port included in #154 (verified merge {TARGET}, gated source {GATED}). '
    f'Original head {HEADS[n]} and its evidence/branch remain preserved. Root verified the complete bounded goal replacement, original named controls and intentional review fixes in docs/HANDOFF.md and .cache/p6-full-closure/phase56-pr-closure-20261107/legacy-port-inclusion-v1/ROOT_BOUNDED_PORT_INCLUSION_85_89_97.json. '
    'The full gate passed 50,318 tests in each leg; qualified native receipts and integrated batch review are reused. This closes the superseded component PR only; real native producer/default binding and full Phases 5/6 acceptance remain OPEN.')
    subprocess.run([GH,'pr','close',str(n),'--repo','prositesa/crypto','--comment',comment],cwd=R,check=True)
    after=json.loads(cmd([GH,'pr','view',str(n),'--repo','prositesa/crypto','--json','number,state,headRefOid,closedAt,url']))
    assert after['state']=='CLOSED' and after['headRefOid']==HEADS[n]
    (Q/f'ACTUAL_SUPERSESSION_CLOSE_PR{n}.json').write_text(json.dumps({'before':before,'after':after,'proof_sha256':sha(proof_path),'branches_deleted':False},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    closed.append(n);record(closed)
    print(json.dumps({'pr':n,'verified_state':after['state'],'head':HEADS[n],'closed_at':after['closedAt']}),flush=True)
