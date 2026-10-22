"""Independent root source/tests/raw epoch audit; no repeated candidate execution."""
import ast
import base64
import copy
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
root=here.parents[3]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
packet=here/'packet.json'
assert sha(packet)=='1452ef2c1f98a49c515ce3f7b7faf18d1c8fd6bfa6997c8e2b4bd35f91a02adf'
p=json.loads(packet.read_text())
pins=p['source_pins']
assert len(pins)==36
assert {f.relative_to(here/'source').as_posix() for f in (here/'source').rglob('*') if f.is_file()}==set(pins)
for name,digest in pins.items():assert sha(here/'source'/name)==digest,name
base_dir=here.parent/'index-codec-v1'
base=json.loads((base_dir/'packet.json').read_text())['source_pins']
assert len(base)==34
for name,digest in base.items():
    assert pins[name]==sha(base_dir/'source'/name)==digest
    assert (here/'source'/name).read_bytes()==(base_dir/'source'/name).read_bytes()
for rel,record in p['evidence_pins'].items():
    file=here/rel
    assert file.resolve().is_relative_to(here)
    assert file.stat().st_size==record['bytes'] and sha(file)==record['sha256'],rel
assert len(p['evidence_pins'])==466
for rel,record in p['external_pins'].items():
    file=root/rel
    assert file.stat().st_size==record['bytes'] and sha(file)==record['sha256'],rel
runtime=[]
ids=None
for run,machine in [('run0007','x86_64'),('run0008','aarch64')]:
    receipt=json.loads((here/'runs'/run/'receipt.json').read_text())
    assert receipt['source_before']==receipt['source_after']==pins
    assert receipt['network']=='none' and receipt['account_mounts'] is receipt['root_repo_mount'] is False
    for leg in ['A','B']:
        row,=[json.loads(s.removeprefix('SECRET_MASKER_RESULT ')) for s in (here/'runs'/run/('pytest-'+leg+'.stdout.txt')).read_text().splitlines() if s.startswith('SECRET_MASKER_RESULT ')]
        assert row['cases']==133 and row['cases_by_file']=={'test_composition.py':133}
        assert row['exit']==row['failures']==row['errors']==row['skips']==0
        assert row['source_pins']==pins and len(set(row['collected']))==133
        if ids is None:ids=set(row['collected'])
        assert ids==set(row['collected'])
        assert row['uid']==1000 and row['home']=='/home/tester' and row['machine']==machine
        assert row['python'].startswith('3.14.8 ') and row['utf8_mode']==(leg=='B')
        runtime.append({'machine':machine,'leg':leg,'cases':133})
row,=[json.loads(s.removeprefix('SECRET_MASKER_RESULT ')) for s in (here/'runs/run0006/statics.stdout.txt').read_text().splitlines() if s.startswith('SECRET_MASKER_RESULT ')]
assert row['source_pins']==pins and len(row['tools'])==3 and all(t['exit']==0 for t in row['tools'])
old=ast.parse((here/'runs/run0005/source'/p['tests']).read_text())
new=ast.parse((here/'source'/p['tests']).read_text())
helper,=[n for n in new.body if isinstance(n,ast.FunctionDef) and n.name=='assert_private']
loop,=[n for n in ast.walk(helper) if isinstance(n,ast.For) and isinstance(n.target,ast.Name) and n.target.id=='parameter']
assert len(loop.body)==1 and isinstance(loop.body[0],ast.Assert)
assert ast.dump(loop.body[0].test,include_attributes=False)==ast.dump(ast.parse('local[parameter] is None',mode='eval').body,include_attributes=False)
old_helper,=[n for n in old.body if isinstance(n,ast.FunctionDef) and n.name=='assert_private']
old_guard,=[n for n in ast.walk(old_helper) if isinstance(n,ast.Assert) and isinstance(n.test,ast.UnaryOp) and isinstance(n.test.op,ast.Not) and isinstance(n.test.operand,ast.BinOp) and isinstance(n.test.operand.op,ast.BitAnd)]
parent,=[n for n in ast.walk(helper) if hasattr(n,'body') and isinstance(n.body,list) and loop in n.body]
parent.body[parent.body.index(loop)]=copy.deepcopy(old_guard)
assert ast.dump(old,include_attributes=False)==ast.dump(new,include_attributes=False)
assert sha(here/'runs/run0005/source'/p['source'])==pins[p['source']]
mutation=json.loads((here/p['mutations']['path']).read_text())
assert mutation['exit']==0 and mutation['source_before']==mutation['source_after']==pins
assert mutation['network']=='none' and mutation['account_mounts'] is mutation['root_repo_mount'] is False
assert mutation['proof']['original_source_exact']
rows=mutation['proof']['rows'];assert len(rows)==14
baseline,*mutants=rows
assert baseline['id']=='BASELINE' and baseline['cases']==9
assert baseline['exit']==baseline['failures']==baseline['errors']==baseline['skips']==0
assert baseline['source_sha256']==pins[p['source']]
assert [r['id'] for r in mutants]==p['mutations']['ids']
plan=json.loads((here/'mutation-run0001/plan.json').read_text())
source=(here/'source'/p['source']).read_text()
for index,item in enumerate(rows):
    if index:
        assert item['cases']==item['exit']==item['failures']==1 and item['errors']==item['skips']==0
        change=plan['mutants'][index-1]
        assert change['id']==item['id'] and source.count(change['before'])==1
        assert hashlib.sha256(source.replace(change['before'],change['after']).encode()).hexdigest()==item['source_sha256']
    for stream in ['stdout','stderr']:
        raw=base64.b64decode(item[stream+'_b64'],validate=True)
        assert hashlib.sha256(raw).hexdigest()==item[stream+'_sha256']
        if stream=='stdout':
            assert (b'1 failed' if index else b'9 passed') in raw
            observed,=[json.loads(s.removeprefix('SOURCE_PROOF ')) for s in raw.decode().splitlines() if s.startswith('SOURCE_PROOF ')]
            assert observed['sha256']==item['source_sha256']
golden_dir=here/'literal-golden-run0002'
golden=json.loads((golden_dir/'receipt.json').read_text())
assert golden['exit']==0 and golden['candidate_import'] is False and golden['network']=='none'
assert sha(golden_dir/'stdout.txt')==golden['stdout_sha256'] and sha(golden_dir/'stderr.txt')==golden['stderr_sha256']
assert json.loads((golden_dir/'stdout.txt').read_text())==golden['result']
tree=ast.parse((here/'source'/p['tests']).read_text())
node,=[n.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='GOLDEN' for t in n.targets)]
assert isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='fromhex'
literal=bytes.fromhex(ast.literal_eval(node.args[0]))
assert literal==bytes.fromhex(golden['result']['sealed_hex']) and len(literal)==golden['result']['sealed_bytes']==126
assert hashlib.sha256(literal).hexdigest()==golden['result']['sealed_sha256']==p['golden']['sha256_bytes']
out=here/'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({
 'status':'CLEAR_COMPOSITION133_FOCUSED_CACHE_ONLY','packet_sha256':sha(packet),
 'source_sha256':pins[p['source']],'test_sha256':pins[p['tests']],
 'source36_base34_raw_exact':True,'evidence466_external6_checked':True,
 'runtime':runtime,'statics3_all0':True,'fresh13_functional_mutants_final_epoch':p['mutations']['ids'],
 'oracle_correction_entire_module_AST_only_one_guard_statement_replaced':True,
 'golden126_sha256':hashlib.sha256(literal).hexdigest(),
 'manual_review':'Read complete source before finalization (source b0f stayed exact), then all final tests and independent HMAC/manualheader/literalJSON builder. Four stage-closed wrappers; correct pre-nonce native context/time/physical checks, detached held metadata/keyrefs, parser/auth before configured namespace, exactlyone indexdecrypt and no privatevalue decrypt during fileopen, selectedcandidate identity/newcallerSecret ownership. Exact whole test AST returns oldepoch by replacing the one new for-parameter/identityNone guard statement with its one original assert-not-intersection statement; not merely replacing its loop body. Fresh C09 still rejects retained payload, C10 context. All13 mutants reconstructed and literal raw functionalfailures checked, not collection errors. Root initial audit normalized the wrong AST node granularity and stopped before output; original helper preserved, audit-only normalization corrected. No source import/test rerun or candidate alteration in root review.',
 'limits':'Cache only, bytes/model composition. Same AESbackend golden, not independent AES. No actualSI3/source/grants/MANIFEST, file persistence/flock/permissions/generationcommit/rotation/state/runtime/signing/mail/outageheartbeat completion. No nonce uniqueness or arbitrarysameprocess/immutable/library copy erasure guarantee.'
},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'cases_each_arch_leg':133,'functional_mutants':13}))
