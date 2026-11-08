from pathlib import Path
import ast
import hashlib
import json

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'mixed-policy-fixture-remedy-v1';Q.mkdir(exist_ok=True)
N=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-flat19-fbba/.cache/linux-gate/ROOT-FLAT19-FBBA-ARM')
for name,path in [('ORIGINAL_NATIVE_RECEIPT.json',N/'receipt.json'),
                  ('ORIGINAL_NATIVE_SUMMARY.json',N/'run-0001/summary.json'),
                  ('ORIGINAL_NATIVE_FAILURES.json',N/'run-0001/failures.json'),
                  ('ORIGINAL_test_native_flat_pool.py',W/'tests/unit/paper/test_native_flat_pool.py'),
                  ('ORIGINAL_paper_financial.py',W/'src/trader_domain/paper_financial.py')]:
    (Q/name).write_bytes(path.read_bytes())
r=json.loads((Q/'ORIGINAL_NATIVE_RECEIPT.json').read_text(encoding='utf-8'))
s=json.loads((Q/'ORIGINAL_NATIVE_SUMMARY.json').read_text(encoding='utf-8'))
assert r['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and r['before']['head'].startswith('fbbabbcf')
assert s['steps']['pytest-A']['report']['outcomes']=={'failed':1,'passed':7}
tree=ast.parse((Q/'ORIGINAL_paper_financial.py').read_text(encoding='utf-8'))
kind=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='PaperFinancialPolicy')
guard=next(n for n in kind.body if isinstance(n,ast.FunctionDef) and n.name=='own')
files=['tests/unit/sim/test_native_allocation.py','tests/unit/paper/test_native_flat_pool.py',
       'tests/unit/service/test_native_paper_financial_source.py',
       'tests/unit/service/test_native_paper_fresh_bootstrap.py','tests/unit/store/test_native_paper_flat_root.py']
raw_copies=[]
for path in files:
    raw=(W/path).read_text(encoding='utf-8')
    if 'model_fields}' in raw or 'model_fields}' in raw.replace(' ',''):
        raw_copies.append(path)
proof={'status':'ACTUAL_NATIVE_INPUT_CONSTRUCTION_MASK_BEFORE_INTENDED_NEGATIVE_ORACLE',
       'original_native':r['before']['head'],'actual':'7PASS1FAIL11UNRUN; retain earlier3 ->10distinctGREEN',
       'receipt_sha256':hashlib.sha256((Q/'ORIGINAL_NATIVE_RECEIPT.json').read_bytes()).hexdigest(),
       'cause':'Raw extraction of already-validated policy fields sends its frozen PaperSteps mappingproxy through strict Python dataclass reconstruction, producing three steps dict_type failures before own() mixed-mode guard.',
       'guard_ast_sha256':hashlib.sha256(ast.dump(guard,include_attributes=False).encode()).hexdigest(),
       'remedy':'Original complete encode_financial/native JSON parse roundtrip; substitute only original validated second Legacy instrument JSON; assert one ValidationError with original FinancialError/CANNOT_MIX_FUNDED context. Product0.',
       'whole_new_scope_audit':'Only failing Policy uses raw already-validated policy projection. native_core VenueProfile projection is distinct model and all8 Core cases now actuallyPASS; allocation strict dict inputs alsoPASS. Remaining service/store tests do not reconstruct model_fields; fresh Source policy constructor is original fresh guard DATA, positive stillUNRUN not guessed fixed.',
       'next':'Failedmixed FIRST +11unrun ONLY12, no10replay; healthyGR1 positive separately to author on accepted Rootwire stack'}
(Q/'CAUSE.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof,indent=2))
