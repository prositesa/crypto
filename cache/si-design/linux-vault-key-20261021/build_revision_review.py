"""Preserve v1 and describe the peer-found buffer-length repair as its own epoch."""

import ast
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
prior=here.parent/'linux-mail-review-01a16039.json'
report=json.loads(prior.read_text(encoding='utf-8'))
runtime=json.loads((here/'runs/run0004/receipt.json').read_text())
red=json.loads((here/'constructor-regression-run0001/receipt.json').read_text())
paths=report['proposed_claim_after_independent_review']['new_source_test_paths']
pins={name:hashlib.sha256((here/'source'/name).read_bytes()).hexdigest() for name in paths}
old_source=(here/'runs/run0003/source/src/trader_safebox/vault/vaultkey.py').read_bytes()
new_source=(here/'source/src/trader_safebox/vault/vaultkey.py').read_bytes()
old_tree=ast.parse(old_source)
new_tree=ast.parse(new_source)
old_ctor=next(item for node in old_tree.body if isinstance(node,ast.ClassDef) and node.name=='VaultKey'
              for item in node.body if isinstance(item,ast.FunctionDef) and item.name=='__init__')
new_cls=next(node for node in new_tree.body if isinstance(node,ast.ClassDef) and node.name=='VaultKey')
for index,node in enumerate(new_cls.body):
    if isinstance(node,ast.FunctionDef) and node.name=='__init__':
        new_cls.body[index]=old_ctor
        break
assert ast.dump(old_tree,include_attributes=False)==ast.dump(new_tree,include_attributes=False)
assert red['new_tests_preserve_all_previous_test_AST']
assert all(row['exit']==0 for row in runtime['results'])
for row in runtime['results'][1:]:
    assert row['proof']['cases']==385
    assert row['proof']['failures']==row['proof']['errors']==row['proof']['skips']==0
report['format']=2
report['previous_review']={'path':str(prior),'sha256':hashlib.sha256(prior.read_bytes()).hexdigest(),
 'status':'Preserved original focused epoch; independent review found constructor invariant defect, so v1 is not accepted for adoption.',
 'old_source':'414aa3998c69a13f243164cf560dcb89278b033830f10d931a1351e0f51c2549',
 'old_test':'ba27ed58adf8e94be271a04f2517817011c6fb3f1692680ad9d4bda3054916f0'}
report['independent_finding_repair']={
 'finder':'worker_failure_review peer, builtin-only reproduction before candidate execution',
 'problem':'bytes/bytearray subclasses can report len32 with a64byte buffer; old constructor trusted len and copied64 bytes.',
 'repair':'For all supported buffer inputs create a fresh memoryview, check true nbytes32, copy from it, release in finally. Delete caller input local before refusal; do not release the caller memoryview itself.',
 'constructor_only_AST_change':True,
 'all379_previous_tests_AST_unchanged':True,
 'new_cases':6,
 'regressions':'bytes and bytearray fake-len64=>32 refusal, accepted32byte subclasses, temporary view release after acceptance/refusal and caller view lifetime.',
 'old_source_actual_RED':{'receipt':'constructor-regression-run0001/receipt.json',
                          'exit':red['exit'],'failures':red['proof']['failures'],
                          'errors':red['proof']['errors'],'skips':red['proof']['skips']},
 'new_source_full_module':'runs/run0004/receipt.json',
 'review_status':'Awaiting independent exact revised-source/test/raw review; no tracked adoption.',
}
prototype=report['prototype']
prototype['source_and_test_pins']=pins
prototype['status']='REPAIRED CACHE PROTOTYPE focused GREEN385/leg; independent review pending; not adopted/full SI3/L6/mail acceptance'
prototype['linux']={
 'image':runtime['image'],'python':'3.14.8','uid_gid':'1000:1000','network':'none',
 'account_mounts':False,'root_repo_mount':False,
 'runtime_run':'runs/run0004/receipt.json',
 'legA':runtime['results'][2]['proof'],'legB':runtime['results'][1]['proof'],
 'statics':runtime['results'][0]['proof']['tools'],
 'current_source_after_exact':runtime['source_before']==runtime['source_after'],
 'current_mutation_claim':'No credit transferred from old epoch10/10; preserved old414/newtest regression independently exposed the defect in2 cases, both pass in new385 module.',
 'historical_mutation_run':'mutation-run0001/receipt.json',
}
prototype['preserved_original_failures'].append(
 'Peer constructor finding reproduced on exact old414source with new tests: actual2FAIL/no errors/skips, preserved constructor-regression-run0001. It is not relabeled GREEN; host helper0 only verifies the expectedRED.')
report['proposed_claim_after_independent_review']['manifest_entries']=[
 {'path':name,'kind':'FILE','sha256':digest} for name,digest in pins.items()]
new_evidence=[
 'runs/run0004/receipt.json','runs/run0004/statics.stdout.txt',
 'runs/run0004/pytest-A.stdout.txt','runs/run0004/pytest-B.stdout.txt',
 'runs/run0004/run_inner.py','constructor-regression-run0001/receipt.json',
 'constructor-regression-run0001/stdout.txt','constructor-regression-run0001/stderr.txt',
]
for relative in new_evidence:
    report['evidence_pins'][relative]=hashlib.sha256((here/relative).read_bytes()).hexdigest()
output=here.parent/'linux-mail-review-01a16039-v2.json'
with output.open('x',encoding='utf-8',newline='\n') as stream:
    json.dump(report,stream,indent=2,ensure_ascii=False)
    stream.write('\n')
print(json.dumps({'path':str(output),'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
                  'source_and_tests':pins},indent=2))
