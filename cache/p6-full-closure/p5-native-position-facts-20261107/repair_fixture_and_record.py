from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); WORK=ROOT/'.claude/worktrees/p5-native-position-facts'; Q=Path(__file__).resolve().parent
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK,encoding='utf-8').strip()
assert git('rev-parse','HEAD')=='822b908c2a2f78ae846016a672e8308fadf533c0'
assert set(git('diff','--name-only').splitlines()) <= {'tests/unit/recon/test_account_reader.py'}
result=json.loads((Q/'RESULT.json').read_text(encoding='utf-8'))
assert result['actual_report']['outcomes']=={'failed':11,'passed':110}
assert result['after']==[] and result['own_remaining_containers']==[]
assert result['raw_log_sha256']=='fb27630fdf8323a8b74455fe49cc60c8489b31e3212478f327e1bc4829a6657a'
p=WORK/'tests/unit/recon/test_account_reader.py'
backup=Q/'INITIAL_NATIVE_FAILED_TEST_FIXTURE.py'
if backup.exists():
    original=backup.read_bytes()
else:
    original=p.read_bytes()
    backup.write_bytes(original)
text=original.decode('utf-8')
old='            **row.model_dump(mode="python"),\n'
assert text.count(old)==1
text=text.replace(old,old+'            "key": row.key,\n')
old='{**row.model_dump(mode="python"), "signed_quantity": row.signed_quantity + 1}'
assert text.count(old)==1
text=text.replace(old,'{**row.model_dump(mode="python"), "key": row.key, "signed_quantity": row.signed_quantity + 1}')
p.write_bytes(text.encode('utf-8'))
inverse=ast.parse(text)
for node in ast.walk(inverse):
    if isinstance(node,ast.Dict):
        pairs=[(k,v) for k,v in zip(node.keys,node.values,strict=True) if not (isinstance(k,ast.Constant) and k.value=='key' and isinstance(v,ast.Attribute) and isinstance(v.value,ast.Name) and v.value.id=='row' and v.attr=='key')]
        node.keys=[k for k,v in pairs];node.values=[v for k,v in pairs]
assert ast.dump(inverse,include_attributes=False)==ast.dump(ast.parse(original.decode('utf-8')),include_attributes=False)
for args in [
 [str(ROOT/'.venv/Scripts/python.exe'),'-I','-B','-m','ruff','format',str(p)],
 [str(ROOT/'.venv/Scripts/python.exe'),'-I','-B','-m','ruff','check',str(p)],
 [str(ROOT/'.venv/Scripts/python.exe'),'-I','-B','-m','mypy',str(p)],
]:subprocess.run(args,cwd=WORK,check=True)
proof={'status':'FIXTURE_ONLY_STRICT_NATIVE_DATACLASS_INPUT_REPAIR_NATIVE_UNRUN','original_source':'822b908c2a2f78ae846016a672e8308fadf533c0','original_outcomes':result['actual_report']['outcomes'],'original_raw':result['raw_log_sha256'],'original_failure':'Eleven new domain cases fail at strict VenuePosition construction before tested target because model_dump serializes native InstrumentKey to dict. No intended config/model assertion reached.','repair':'Retain actual original row.key instance explicitly in the two new model_validate input dictionaries; original validation/model/production/test assertions untouched.','inverse_ast_exact':True,'source_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'original_fixture_sha256':hashlib.sha256(original).hexdigest(),'checks':'Ruff/format/strict mypy1 GREEN','next':'Only failed11 functions/cases; do not replay110 genuine passes.','phase_accepted':False}
(Q/'FIXTURE_REPAIR_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
status=('FIRST actual original Linux B on822b908c2/full2206 ZIP832e4ca1 ended110 PASS/11 FAIL, rawfb27630fdf8323a8b74455fe49cc60c8489b31e3212478f327e1bc4829a6657a. All HEAD/index/physical/source/ZIP/image/caller guards held, ownCID retired/label0. Adapter new15, old scopes/decision/H5 controls passed; no full GREEN. Eleven new domain cases failed BEFORE target at strict VenuePosition input: model_dump serialized native InstrumentKey to dict. Only new fixture now passes its original row.key instance explicitly at two constructions; inverse whole-file AST exact after removing these two entries, every assertion/production byte unchanged. Ruff/format/mypy1 GREEN; failed11 remedy UNRUN. P6 source review030a5361 CLOSED0 remains source-only; fixture review/actual failed11 next. Public helper/native account consumer handback remains same PR134; no defaults/GET/TTL/budget/authority changes. Evidence .cache/p6-full-closure/p5-native-position-facts-20261107/RESULT.json and FIXTURE_REPAIR_PROOF.json; original raw and fixture retained. No110 replay, full runtime/phase acceptance remains open.')
h=WORK/'docs/HANDOFF.md'; prior=h.read_text(encoding='utf-8'); lines=prior.splitlines()
for prefix,value in [('- **P5 native Binance position facts CURRENT:','- **P5 native Binance position facts CURRENT:** '+status),('| P5 native Binance position facts |','| P5 native Binance position facts | Root01a187fc author / P6 reviewer / UID consumer / win-naji | '+status+' |')]:
    ids=[i for i,l in enumerate(lines) if l.startswith(prefix)];assert len(ids)==1;lines[ids[0]]=value
i=lines.index('## Summary for the user');end=next(j for j in range(i+1,len(lines)) if lines[j].startswith('## '))
lines[i+1:end]=[l for l in lines[i+1:end] if not l.startswith('- ROOT ')]
lines.insert(i+2,'- ROOT فحص المراكز انتهى110 نجاحات و11 إخفاقًا في إعداد الاختبارات الجديدة قبل الوصول للشرط المقصود. أصلحت إدخال المفتاح الأصلي في fixture فقط؛ كود المنتج والاختبارات القديمة ثابتة، وسأعيد الإحدى عشرة وحدها.')
assert h.read_text(encoding='utf-8')==prior
h.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [['git','diff','--check'],['git','add','tests/unit/recon/test_account_reader.py','docs/HANDOFF.md'],['git','commit','-m','test: preserve native InstrumentKey in V3 projection fixtures'],['git','push','origin','codex/p5-native-position-facts']]:subprocess.run(args,cwd=WORK,check=True)
head=git('rev-parse','HEAD');assert git('ls-remote','origin','refs/heads/codex/p5-native-position-facts').split()[0]==head
print(json.dumps({'head':head,'status':'PUSH_VERIFIED_FIXTURE_REPAIR_NATIVE11_UNRUN','proof_sha256':hashlib.sha256((Q/'FIXTURE_REPAIR_PROOF.json').read_bytes()).hexdigest()}),flush=True)
