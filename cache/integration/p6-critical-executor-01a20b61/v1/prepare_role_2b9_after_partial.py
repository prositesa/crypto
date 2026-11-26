"""Original remaining-only contract after this case's measured namespace partial."""
import ast
import copy
import hashlib
import json
from pathlib import Path

A=Path(__file__).parent
OLD=A/'installed-role-2b9-namespace-only-r2'
NEW=A/'installed-role-2b9-namespace-only-r3'
assert not NEW.exists()
NEW.mkdir()
partial=OLD/'one-output'
result=json.loads((partial/'RESULT.json').read_bytes())
assert result['exit']==1 and result['source_held'] and result['tool_source_held']
rows=[json.loads(line) for line in (partial/'stdout.txt').read_text().splitlines() if line.startswith('{')]
last=next(row for row in reversed(rows) if row.get('phase')=='PARTIAL_OR_REFUSED')
assert last['failed_phase']=='NAMESPACE_ENTRIES' and last['namespace_removed'] is False and last['uncertainty']=='PRESENT'
assert last['namespace_progress']['in_flight']=='NONE' and last['namespace_progress']['pending_durability'] is True
prepared=next(row for row in rows if row.get('phase')=='RESTORED_REMAINING_NAMESPACE_PREPARED')
for name in ('before_preparation','after_preparation'):
    basis=prepared['prefixes_and_DATA'][name]
    assert len(basis['prefixes_absent'])==7 and all(v=={'state':'ABSENT'} for v in basis['prefixes_absent'].values())
    assert basis['original_role_births_verified_before_namespace_deletion'] is True
    assert basis['lock_record_unchanged'] is True and basis['DATA_not_owned_or_restored'] is True
archive=json.loads((partial/'ARCHIVE.json').read_bytes())
assert archive['sha256']=='037275d1b0a4b382cea9c4e0eff99beca61b9ac127f4603abbe31661fe0d7997'
assert hashlib.sha256(Path(archive['archive']).read_bytes()).hexdigest()==archive['sha256']
sources=json.loads((OLD/'SOURCES.json').read_bytes())
before=ast.parse(sources['resources'])
tree=copy.deepcopy(before)
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='observe')
index=next(i for i,n in enumerate(fn.body) if isinstance(n,ast.If) and isinstance(n.test,ast.UnaryOp) and isinstance(n.test.operand,ast.Attribute) and n.test.operand.attr=='namespace_removed')
removed=fn.body.pop(index)
ret=next(n for n in fn.body if isinstance(n,ast.Return))
slot=next(i for i,k in enumerate(ret.value.keys) if isinstance(k,ast.Constant) and k.value=='original_role_births_verified_before_namespace_deletion')
old_key,old_value=copy.deepcopy(ret.value.keys[slot]),copy.deepcopy(ret.value.values[slot])
ret.value.keys[slot]=ast.Constant('original_role_births_basis')
ret.value.values[slot]=ast.Constant('IMMUTABLE_ACTUAL_R2_PRE_AND_POST_PREPARATION_READS; NOT_REMOTE_RECORD_PREREQUISITE_AFTER_OWN_PARTIAL')
sources['resources']=ast.unparse(ast.fix_missing_locations(tree))
fn.body.insert(index,removed);ret.value.keys[slot]=old_key;ret.value.values[slot]=old_value
assert ast.dump(tree,include_attributes=False)==ast.dump(before,include_attributes=False)
proof=json.loads((OLD/'CONTEXT-PROOF.json').read_bytes())
proof['source_sha256']={key:hashlib.sha256(value.encode()).hexdigest() for key,value in sources.items()}
proof['prior_actual_controlled_partial']={'archive':archive,'result':result,'phase':last,'prepared_actual':prepared,'remaining_count':'UNOBSERVED_UNTIL_FRESH_CAPTURE; NO_SUBTRACTION','original_role_births_provenance':'actual R2 successful pre/post preparation; original READ archive5f3d retained'}
proof['only_successor_source_delta']={'resources':'remove stale remote-record loop after actual owned namespace partial; return truthful immutable birth provenance','inverse_AST_exact_after_reinsertion_and_metadata_restoration':True,'physical_W_boot_owner_FD_flock_marker_current_full9_debt_and_deadline_guards':'unchanged original remaining-only mechanics','no_remote_record_reconstruction_or_fake_census':True}
proof['prior_file_pins']={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (partial/'RESULT.json',partial/'stdout.txt',Path(archive['archive']))}
for name,value in (('SOURCES.json',sources),('EXPECTED.json',json.loads((OLD/'EXPECTED.json').read_bytes())),('CONTEXT-PROOF.json',proof)):
    with (NEW/name).open('x',encoding='utf-8',newline='\n') as stream: json.dump(value,stream,indent=2,sort_keys=True);stream.write('\n')
pin=hashlib.sha256((NEW/'CONTEXT-PROOF.json').read_bytes()).hexdigest()
host=(OLD/'dispose_2b9_namespace_once.py').read_text()
host=host.replace('RECOVER-P6-SBOX-ROLE-D134-2B9-NAMESPACE-R2-20261126','RECOVER-P6-SBOX-ROLE-D134-2B9-NAMESPACE-R3-20261126')
host=host.replace('4748369dfae72074b1cf5441c23c091d6ba3bcc02d00708a5dadc1e14f49c8c4',pin)
host=host.replace("    sources=json.loads((A/'SOURCES.json').read_bytes())","    for path,pin in proof['prior_file_pins'].items():\n        assert sha(Path(path))==pin,'Prior actual controlled partial changed'\n    sources=json.loads((A/'SOURCES.json').read_bytes())")
host=host.replace('ONE_DISTINCT_2B9_NAMESPACE_ONLY_AFTER_PRECHECK_REPRESENTATION_CORRECTION','ONE_DISTINCT_2B9_REMAINING_ONLY_AFTER_ACTUAL_CONTROLLED_R2_PARTIAL')
host=host.replace("'prefix_and_DATA_effects':False,","'prior_actual_controlled_partial_archive_sha256':'037275d1b0a4b382cea9c4e0eff99beca61b9ac127f4603abbe31661fe0d7997','prefix_and_DATA_effects':False,")
ast.parse(host)
(NEW/'dispose_2b9_namespace_once.py').write_text(host,encoding='utf-8',newline='\n')
print(json.dumps({'host':str(NEW/'dispose_2b9_namespace_once.py'),'host_sha256':hashlib.sha256(host.encode()).hexdigest(),'context_proof_sha256':pin,'target_calls':0}))
