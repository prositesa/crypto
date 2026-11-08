import ast
import json
import hashlib
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime';Q=Path(__file__).parent
p=WT/'tests/unit/service/test_native_recon_adoption.py';text=p.read_text(encoding='utf-8');tree=ast.parse(text)
name='test_native_query_fill_causal_join_refuses_individually_audited_inconsistent_data'
n=next(n for n in tree.body if getattr(n,'name',None)==name)
segment=ast.get_source_segment(text,n)
assert segment.count('runtime.core_writer')==4
new=segment.replace('runtime.core_writer','actual_writer')
assert new.count('        runtime = current.risk.runtime\n')==1
new=new.replace('        runtime = current.risk.runtime\n','        runtime = current.risk.runtime\n        actual_writer = runtime.core_writer\n',1)
assert text.count(segment)==1
p.write_text(text.replace(segment,new,1),encoding='utf-8')
raw=WT/'.cache/linux-gate/SOURCE-QUERY-OLD8-84af/run-0001/pytest-A.log'
assert 'runtime.py:133' in raw.read_text(encoding='utf-8')
r={'grade':'ACTUAL_NATIVE_AUTHOR_FIXTURE_GETTER_CAUSE_NOT_PRODUCT_FAILURE','before':'84afc1a41e21d5a0c55ccf8dbf716ba1ff6a70a1','actual':'CLEANRED1FAIL0PASS9.87s missing-original before directprimitive; other7UNRUN','raw_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),'cause':'ExecutionStoreRuntime.core_writer133 is a property that performs original bounded owner.call; inside actual writer assertion it correctly refuses itself.','fix':'Capture original actual_writer=runtime.core_writer once OUTSIDE callbacks; all4 owner/connection/call references use that exactcaptured nativeport. No getter/property access insideownedcallback; noSource/product/wait/guard/oracle change.'}
(Q/'OLD8_GETTER_CAUSE.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
print(json.dumps(r))
