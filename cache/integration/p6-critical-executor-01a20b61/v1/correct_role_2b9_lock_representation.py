"""Preserve the consumed PRECHECK and fix only JSON/native identity representation."""
import ast
import hashlib
import json
from pathlib import Path

A=Path(__file__).parent
OLD=A/'installed-role-2b9-namespace-only'
NEW=A/'installed-role-2b9-namespace-only-r2'
assert not NEW.exists()
NEW.mkdir()
sources=json.loads((OLD/'SOURCES.json').read_bytes())
before=sources['resources']
needle="probe.require(lock == expected['lock_record_metadata'], 'CURRENT_ROLE_LOCK_RECORD_CHANGED')"
replacement="probe.require({**lock, 'stat': list(lock['stat'])} == expected['lock_record_metadata'], 'CURRENT_ROLE_LOCK_RECORD_CHANGED')"
assert before.count(needle)==1
sources['resources']=before.replace(needle,replacement)
assert ast.dump(ast.parse(sources['resources'].replace(replacement,needle)),include_attributes=False)==ast.dump(ast.parse(before),include_attributes=False)
expected=json.loads((OLD/'EXPECTED.json').read_bytes())
saved=expected['role_context']['lock_record_metadata']
native={**saved,'stat':tuple(saved['stat'])}
assert native!=saved and {**native,'stat':list(native['stat'])}==saved
for index in range(9):
    changed=list(native['stat']);changed[index]+=1
    assert {**native,'stat':changed}!=saved
for field,value in (('state','ABSENT'),('sha256','0'*64),('record_run_is_incident',False),('public',{})):
    assert {**saved,field:value}!=saved
proof=json.loads((OLD/'CONTEXT-PROOF.json').read_bytes())
proof['source_sha256']={key:hashlib.sha256(value.encode()).hexdigest() for key,value in sources.items()}
proof['prior_consumed_attempt']={'result':str(OLD/'one-output/RESULT.json'),'archive_sha256':'bd0f20e7f99296f019f5ff4260dc6b7fb2cfe77390c9e0bbaf778e2af54dce7d','actual_refusal':'CURRENT_ROLE_LOCK_RECORD_CHANGED','namespace_mutations':0,'directory_syncs':0,'marker':'PRESENT','actual_lock_change':'UNOBSERVED; deterministic tuple/list rejection independently proved'}
proof['only_successor_source_delta']={'module':'resources','expression':'list(native lock stat) equals JSON expected list; every field and all nine ordered integers preserved','inverse_AST_exact':True,'metadata_representation_proof_only_no_product_or_native_test':True}
for name,value in (('SOURCES.json',sources),('EXPECTED.json',expected),('CONTEXT-PROOF.json',proof)):
    with (NEW/name).open('x',encoding='utf-8',newline='\n') as stream: json.dump(value,stream,indent=2,sort_keys=True);stream.write('\n')
proof_sha=hashlib.sha256((NEW/'CONTEXT-PROOF.json').read_bytes()).hexdigest()
host=(OLD/'dispose_2b9_namespace_once.py').read_text()
host=host.replace("LABEL='RECOVER-P6-SBOX-ROLE-D134-2B9-NAMESPACE-20261126'","LABEL='RECOVER-P6-SBOX-ROLE-D134-2B9-NAMESPACE-R2-20261126'")
host=host.replace("PROOF_SHA='e67a0e2ad07f28e77143c29b4b32ed248b326e4915a19035933762c3d39ba862'",'PROOF_SHA='+repr(proof_sha))
host=host.replace("'ONE_GUARDED_CURRENT_2B9_NAMESPACE_ONLY_REMAINING_DISPOSITION'","'ONE_DISTINCT_2B9_NAMESPACE_ONLY_AFTER_PRECHECK_REPRESENTATION_CORRECTION'")
ast.parse(host)
(NEW/'dispose_2b9_namespace_once.py').write_text(host,encoding='utf-8',newline='\n')
print(json.dumps({'path':str(NEW/'dispose_2b9_namespace_once.py'),'host_sha256':hashlib.sha256(host.encode()).hexdigest(),'proof_sha256':proof_sha,'no_target_calls':True}))
