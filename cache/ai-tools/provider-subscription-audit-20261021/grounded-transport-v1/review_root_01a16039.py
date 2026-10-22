"""Independent complete-source/test and pinned raw audit; never execute author builders."""
import ast
import base64
import copy
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
dump = lambda n: ast.dump(n,include_attributes=False)
packet = here/'packet.json'
assert sha(packet) == '342fde3059dbc4fe2dbb905ea1283839b76a822e5070608e72519ebbf8b1f2d2'
p = load(packet)
assert len(p['source_pins']) == 31 and len(p['evidence_pins']) == 366 and len(p['external_pins']) == 8
for key,base in (('evidence_pins',here),('external_pins',root)):
    for name,row in p[key].items():
        path=base/name
        assert sha(path) == row['sha256'] and path.stat().st_size == row['bytes']
source,test=p['source'],p['tests']
for name,digest in p['source_pins'].items():
    assert sha(here/'source'/name) == digest
    if name not in (source,test):
        origin=here.parent/'provider-dispatch-v2/source'/name if name.endswith('providers/dispatch.py') else root/name
        assert sha(origin) == digest
assert not any(any(bad in name for bad in ('test_provider_dispatch','test_outputs','conftest')) for name in p['source_pins'])
# Restore only initial annotation initialization, retaining full source AST.
before=ast.parse((here/'runs/run0001/source'/source).read_bytes())
after=ast.parse((here/'source'/source).read_bytes())
oldfn=next(n for n in before.body if isinstance(n,ast.FunctionDef) and n.name=='validate_transport_output')
newfn=next(n for n in after.body if isinstance(n,ast.FunctionDef) and n.name=='validate_transport_output')
assert isinstance(newfn.body[1],ast.AnnAssign) and isinstance(newfn.body[2],ast.Assign)
newfn.body[1:3]=[copy.deepcopy(oldfn.body[1])]
assert dump(after)==dump(before)
# Whole previous75 test AST, with exactly the reviewed geometry-only fixture changes.
before=ast.parse((here/'runs/run0004/source'/test).read_bytes())
after=ast.parse((here/'source'/test).read_bytes())
oldfn=next(n for n in before.body if isinstance(n,ast.FunctionDef) and n.name=='test_real_b2_grounding_is_used')
newfn=next(n for n in after.body if isinstance(n,ast.FunctionDef) and n.name=='test_real_b2_grounding_is_used')
assert [dump(n) for n in newfn.body[5:]] == [dump(n) for n in oldfn.body[2:]]
newfn.decorator_list[0].args[1].elts[-1]=copy.deepcopy(oldfn.decorator_list[0].args[1].elts[-1])
newfn.body=copy.deepcopy(oldfn.body)
assert dump(after)==dump(before)
details={}
for run,machine,failures in (('run0004','x86_64',2),('run0005','x86_64',0),('run0006','x86_64',0),('run0007','aarch64',0)):
    directory=here/'runs'/run
    receipt=load(directory/'receipt.json')
    assert receipt['network']=='none' and not receipt['root_repo_mount'] and not receipt['account_mounts']
    expected=receipt['source_before']
    assert receipt['source_after']==expected
    if run!='run0004':
        assert expected==p['source_pins']
    checked=[]
    for row in receipt['results']:
        label=row['label'];stdout=(directory/(label+'.stdout.txt')).read_bytes();stderr=(directory/(label+'.stderr.txt')).read_bytes()
        assert hashlib.sha256(stdout).hexdigest()==row['stdout_sha256']
        assert hashlib.sha256(stderr).hexdigest()==row['stderr_sha256']
        markers=[s.removeprefix('DISPATCH_RESULT ') for s in stdout.decode().splitlines() if s.startswith('DISPATCH_RESULT ')]
        assert len(markers)==1
        proof=json.loads(markers[0]);assert proof==row['proof']
        assert proof['source_pins']==expected and proof['machine']==machine and proof['python'].startswith('3.14.8 ')
        assert proof['uid']==1000 and proof['home']=='/home/tester'
        assert not proof['external_account_network_or_model_access'] and not proof['old_suite_rerun']
        if label=='statics':
            assert row['exit']==0 and len(proof['tools'])==3 and all(v['exit']==0 for v in proof['tools'])
        else:
            assert proof['cases']==len(proof['collected'])==len(set(proof['collected']))==75
            assert proof['failures']==failures and proof['errors']==proof['skips']==0
            assert row['exit']==(1 if failures else 0)
            assert proof['utf8_mode']==(0 if label=='pytest-A' else 1)
            assert ('2 failed, 73 passed' if failures else '75 passed') in stdout.decode()
            if failures:
                assert 'PROV.INVALID_OUTPUT' in stdout.decode() and 'PROV.UNGROUNDED_OUTPUT' in stdout.decode()
        checked.append({'label':label,'exit':row['exit'],'cases':proof.get('cases'),'failures':proof.get('failures')})
    details[run]=checked
mutation=load(here/'mutation-run0001/receipt.json')
assert mutation['exit']==0 and mutation['source_before']==mutation['source_after']==p['source_pins']
plan=load(here/'mutation-run0001/plan.json')
rows=mutation['proof']['rows'];assert len(rows)==11 and len(plan['mutants'])==10
for i,row in enumerate(rows):
    for stream in ('stdout','stderr'):
        data=base64.b64decode(row[stream+'_b64'],validate=True)
        assert hashlib.sha256(data).hexdigest()==row[stream+'_sha256']
        assert data==(here/'mutation-run0001'/(row['id']+'.'+stream+'.txt')).read_bytes()
    assert row['errors']==row['skips']==0
    assert row['cases']==(10 if i==0 else 1) and row['failures']==(0 if i==0 else 1) and row['exit']==(0 if i==0 else 1)
    text=(here/'source'/source).read_text(encoding='utf-8')
    if i:
        spec=plan['mutants'][i-1];assert spec['id']==row['id'] and text.count(spec['before'])==1
        text=text.replace(spec['before'],spec['after'])
    assert hashlib.sha256(text.encode()).hexdigest()==row['source_sha256']
    raw=base64.b64decode(row['stdout_b64']).decode()
    if i == 0:
        assert '10 passed' in raw
    else:
        assert '1 failed' in raw
        if row['id'] in ('G06-required-candidate-bypass','G07-deadline-bypass'):
            assert 'E       Failed: DID NOT RAISE GroundingContractError' in raw
        else:
            assert 'AssertionError' in raw
out=here/'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({'status':'CLOSED_BOUNDED_CACHE_B2_COMPOSITION', 'reviewer':'/root',
    'packet_sha256':sha(packet),'source31_base29_exact':True,'evidence366_external8_exact':True,
    'source_and_all584_test_lines_read':True,'history_whole_module_AST_preserved_except_reviewed_annotation_and_geometry_fixtures':True,
    'raw_runtime':details,'fresh_causal':'10baselinePASS;10separatefunctional1FAIL/0error/skip; all mutant source hashes reconstructed from final source',
    'review':'Actual existing parse_output and EvidencePack reused. Strict detached B1 identities and deadline precede parse; nested pack domain revalidation, explicit candidate and fixed own exception cleanup checked. NO_TRADE remains valid. Existing parser internal repair messages retain bounded answer samples.',
    'limits':'Pure post-call validator requires owner-held original pre-call context. No original source-time or role-visible bytes attestation; packSHA excludes SelfReview/sections. Owner-trusted graph, serialization may execute repr, no arbitrary isolation/forged-model allocation guarantee. Parsed is schema/grounding only, never READY/STRONG/quorum/semantic truth/risk/execution/economic authority.',
    'actual_source_or_schema_or_grants_or_router_or_provider_or_account_or_modelcall':False,
    'next':'Existing B6/B8 owner must establish original acquisition, pre-call context/journal/prompt integration and actual adapter lifecycle under normal claims/gates; cache placement is not adoption.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'status':'CLOSED_CACHE_ONLY'}))
