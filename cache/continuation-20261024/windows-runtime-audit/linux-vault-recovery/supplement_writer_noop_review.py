"""One independent source-derived generation/no-op boundary; no runtime import."""
from pathlib import Path
import ast
import hashlib
import json

BASE=Path(__file__).with_name('transaction-owner-candidate')
path=BASE/'src/trader/admin/vault/filevault.py'
raw=path.read_bytes()
sha=lambda v:hashlib.sha256(v).hexdigest()
assert sha(raw)=='108b2fa444eebc3320b9e12138c7286aece46f99f1dc86bc7b457477d066b1de'
t=ast.parse(raw)
f=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='_prepare_update')
allocate=next(n for n in f.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=='_next_generation' for x in ast.walk(n)))
noop=next(n for n in ast.walk(f) if isinstance(n,ast.Return) and isinstance(n.value,ast.Constant) and n.value.value is None)
assert allocate.lineno<noop.lineno
receipt={'status':'BOUNDED_SOURCE_REVIEW_SUPPLEMENT_FINDING_03_OPEN','reviewer':'/root/kr4_review','source_sha256':sha(raw),
 'preserved_primary_review':{'path':'proof/kr4-independent-review.json','sha256':'d9227ba5f553d2dd527a7574fe6792f5fc00eef7c4e08ed5411269ae8dd68443'},
 'finding':{'id':'L6-WRITER-REVIEW-03','priority':'P2','function':'_prepare_update','allocation_line':allocate.lineno,'missing_delete_return_line':noop.lineno,
 'issue':'A valid OPEN file at UINT64_MAX cannot perform the specified no-op missing delete: _next_generation refuses before the missing-name branch can return None, so FileVault.delete raises Storage instead of False despite no required mutation.',
 'contract':'Existing Vault Protocol delete returns True if entry existed; approved ownerlifecycle explicitly says missing delete is no-op. The existing normal missing-delete test also asserts unchanged generation.',
 'source_derivation':'Native _next_generation refuses largest==UINT64_MAX; it unconditionally runs before the delete records equality/no-op check. No invalid constructor/import/fixture assumptions are needed for this control-flow result.',
 'minimal_repair':'Determine absent-delete no-op before allocating a new generation. Preserve exhaustion refusal before entropy/publication for actual store/delete/rotate mutations.',
 'meaningful_control':'Write a complete authenticated generationMAX empty/index fixture through existing sealer, then assert delete(missing)==False, unchanged generation/ciphertext and no nonce/publication; existing actualmutation overflow controls retained.'},
 'actions':{'imports_tests_native_source_edits':0},'next':'ROOT/author classify with original2findings before bounded repair; no oldproof replay.'}
out=BASE/'proof/kr4-independent-review-noop-supplement.json'
assert not out.exists()
out.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes())}))
