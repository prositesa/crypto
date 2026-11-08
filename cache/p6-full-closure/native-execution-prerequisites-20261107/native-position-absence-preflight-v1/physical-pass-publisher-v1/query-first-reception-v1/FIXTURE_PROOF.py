import ast
import hashlib
import json
import subprocess
from pathlib import Path

WT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
BASE='ba2a0bc041d508fe87ba94ba380a0a0b31efb704'
def original(path): return subprocess.check_output(['git','-C',str(WT),'show',BASE+':'+path])
def dump(n): return ast.dump(n,include_attributes=False)
test='tests/unit/execution/test_ownership_supplier.py'
b=ast.parse(original(test));c=ast.parse((WT/test).read_text(encoding='utf-8'))
name='test_actual_query_order_history_refuses_broken_physical_causal_rows'
bn=next(n for n in b.body if getattr(n,'name',None)==name)
cn=next(n for n in c.body if getattr(n,'name',None)==name)
c.body[c.body.index(cn)]=bn
assert dump(b)==dump(c)
source='src/trader/store/repos/execution.py'
assert (WT/source).read_bytes()==original(source)
schema='src/trader/store/migrations/0001_core.sql'
assert (WT/schema).read_bytes()==original(schema)
existing='tests/unit/paper/test_financial_restart.py'
text=(WT/existing).read_text(encoding='utf-8')
reference=next(n for n in ast.parse(text).body if getattr(n,'name',None)=='test_actual_native_or_financial_outbox_corruption_refuses_reader_and_reopen')
assert (Q/'SUP_PG_RECEIPT.json').is_file()
result={'grade':'TEST_ONLY_MEDIA_FAULT_PREPARATION_SOURCE_NOT_NATIVE',
 'before':BASE,'product_source_unchanged':True,'schema_unchanged':True,
 'only_test_node':name,'all_other_module_ast_exact':True,
 'original_trigger_source':schema,'original_schema_sha256':hashlib.sha256((WT/schema).read_bytes()).hexdigest(),
 'original_existing_fixture':existing+'::'+reference.name,
 'original_fixture_ast_sha256':hashlib.sha256(dump(reference).encode()).hexdigest(),
 'cause':'Native append-only update/delete triggers would refuse before intended consumer. No actual native product failure.',
 'correction':'First prove original trigger rejection, capture exact SQL; test-only drop selected original trigger, mutate one target with rowcount, restore captured SQL in finally and assert exact restored definition before actual ownership consumer refusal.',
 'preserved':'Original native consumer refusal and financial invariance oracle; all27 cases/34 old named nodes; no product/schema/permission/timeout change.',
 'native_after':'UNRUN','prior_pregate':'ba2 exactclean static GREEN159 only, not acceptance'}
(Q/'FIXTURE_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
