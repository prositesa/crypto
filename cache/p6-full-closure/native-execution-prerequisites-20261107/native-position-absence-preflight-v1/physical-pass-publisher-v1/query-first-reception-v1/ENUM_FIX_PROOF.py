import ast
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
BASE='421305441e56e6b3245aad69ae9fe861f9e33cde'
def original(path):return subprocess.check_output(['git','-C',str(WT),'show',BASE+':'+path])
def dump(n):return ast.dump(n,include_attributes=False)
test='tests/unit/execution/test_ownership_supplier.py'
b=ast.parse(original(test));c=ast.parse((WT/test).read_text(encoding='utf-8'))
new={n.name:n for n in c.body if hasattr(n,'name')}
old={n.name:n for n in b.body if hasattr(n,'name')}
changed={k for k in old if dump(old[k])!=dump(new[k])}
assert changed=={'test_actual_query_order_history_requires_its_native_producer_protocol','test_actual_query_order_history_refuses_broken_physical_causal_rows'}
enum_path='src/trader_domain/exec_machine.py'
enum_tree=ast.parse((WT/enum_path).read_text(encoding='utf-8'))
enum=next(n for n in enum_tree.body if getattr(n,'name',None)=='EvidenceSource')
values={n.targets[0].id:ast.literal_eval(n.value)for n in enum.body if isinstance(n,ast.Assign)}
assert values['QUERY']=='Q' and values['STREAM']=='S'
for p in ['src/trader/store/repos/execution.py',enum_path]:assert (WT/p).read_bytes()==original(p)
raw=WT/'.cache/linux-gate/SOURCE-QUERY-SUP28-42130/run-0001/pytest-A.log'
text=raw.read_text(encoding='utf-8');assert "assert 'Q' == 'QUERY'" in text and '1 failed in 9.78s' in text
assert not any(isinstance(n,ast.Constant)and n.value=='QUERY'for k in changed for n in ast.walk(new[k]))
result={'grade':'ACTUAL_NATIVE_FIXTURE_ENUM_VALUE_CAUSE_ONLY_NOT_PRODUCT_FAILURE',
 'before':BASE,'native':'CLEAN RED1FAIL0PASS9.78s firstpartial after actual ownershipsnapshot completed;27UNRUN/no Sourceadoptionearliest result',
 'raw_path':str(raw),'raw_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),
 'original_enum':enum_path+'::EvidenceSource','original_values':values,
 'changed_test_nodes':sorted(changed),'all_other_old_nodes_exact':True,
 'product_and_domain_bytes_exact':True,'correction':'Healthy persisted source assertion uses QUERY.value; only2event corruption SQLpredicates bind QUERY.value and STREAM.value. Originalappend-onlytrigger/rowcount/restore/consumer/financialoracles remain intact.',
 'native_after':'UNRUN; source421 codeccorrection sourceconsumerreached but no testGREENclaim'}
(Q/'ENUM_FIX_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(hashlib.sha256((Q/'ENUM_FIX_PROOF.json').read_bytes()).hexdigest())
