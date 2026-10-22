"""Classify completed v2 as exact old debt plus sole new VEN-1; no source/test execution."""
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[4]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
v2=BASE/'combined-whole-independent-completed-peer-r11-v2.json'
assert sha(v2)=='fc106567a80f42fe418fdcd6f6b110c7eaa21e3be89abf0b84a45e07887ffd1e'
prior=read(v2)
assert prior['gate_verdict']=='RED' and not prior['acceptance_eligible']
assert prior['source980_SAME2_inventory981_hashonly_HEAD_origin_clean_exact_before_after']
assert prior['original_mypy6_exact'] and prior['original_image_locks_ledger_baseline_exact']
ledger=read(ROOT/'scripts/linux_ledger.json')
expected_id='tests/architecture/test_venue_static.py::test_every_binary_branch_over_the_segments_is_listed_and_guarded'
expected_fp='5947950318e603a59a6fe5e74acb8248833b4e19423f8936c3b6dbd468b5d506'
details={}
for leg in ('A','B'):
    row=prior['pytest'][leg]
    actual={(f['id'],f['kind']):f['fingerprint'] for f in row['full_E_reconstructions']}
    known={(f['id'],f['kind']):f['fingerprint'] for f in ledger['pytest'] if f['leg']==leg}
    assert len(known)==8 and len(actual)==9
    assert all(actual.get(k)==fp for k,fp in known.items())
    new={k:fp for k,fp in actual.items() if k not in known}
    assert new=={(expected_id,'failed'):expected_fp}
    error=next(f for f in row['full_E_reconstructions'] if f['id']==expected_id)
    assert all('unlisted branch in _instrument' in line or 'E'==line or line.startswith('E ') for line in error['full_E_lines'])
    assert any('src/trader_domain/funding_history.py:N [VEN-1] unlisted branch in _instrument' in line for line in error['full_E_lines'])
    assert row['observed_outcomes']=={'collect':3,'failed':6,'passed':24561,'skipped':115}
    assert row['deselected']==0
    details[leg]={'known8_identity_kind_full_E_fingerprint_exact':True,'sole_additional_failure':error,'observed_outcomes':row['observed_outcomes'],'skip_reasons115_exact':True,'deselected':0}
run=ROOT/'.cache/linux-gate/R11-QUALITY-FUNDING-CANONICAL/run-0001'
summary=read(run/'summary.json')
assert summary['findings']==['new pytest failed in leg '+leg+': '+expected_id for leg in ('A','B')]
observed=read(run/'observed-ledger.json')
expected_new=[{'leg':leg,'id':expected_id,'kind':'failed','fingerprint':expected_fp} for leg in ('A','B')]
# Observed rows preserve all original ledger fields; compare the stable key projection.
key=lambda f:(f['leg'],f['id'],f['kind'],f['fingerprint'])
assert Counter(map(key,observed['pytest']))==Counter(map(key,ledger['pytest']+expected_new))
source=ROOT/'src/trader_domain/funding_history.py'
tree=ast.parse(source.read_bytes())
function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_instrument')
condition=function.body[1]
assert isinstance(condition,ast.If) and condition.lineno==26
assert ast.unparse(condition.test)=='type(venue) is not ContractVenue or venue is not ContractVenue.COIN_M'
venue_tree=ast.parse((ROOT/'tests/architecture/test_venue_static.py').read_bytes())
guarded=next(n for n in venue_tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='GUARDED_BRANCHES')
assert isinstance(guarded.value,ast.Call) and isinstance(guarded.value.args[0],ast.Set)
assert len(guarded.value.args[0].elts)==14
assert not any('funding_history' in ast.unparse(n) for n in guarded.value.args[0].elts)
freeze=read(BASE/'combined-whole-before.json')
assert len(freeze['pins'])==980
assert all(sha(ROOT/p)==h for p,h in freeze['pins'].items())
assert all(sha(Path(p))==h for p,h in freeze['shared_memory_pins'].items())
assert all(sha(ROOT/p)==h for p,h in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())
out={'status':'CLOSED_EXACT_RED_INDEPENDENT_COMPLETED_AUDIT','reviewer':'/root/r11_feasibility','completed_v2_raw_freeze_audit_sha256':sha(v2),'v1_original_auditor_preserved_unmodified':True,'v1_metadata_stop_sha256':sha(BASE/'combined-whole-independent-v1-metadata-stop.json'),'v2_metadata_only_patch_sha256':sha(BASE/'combined-whole-independent-auditor-v2-metadata-only.diff'),'audit_infrastructure_complete':True,'gate_verdict':'RED','acceptance_eligible':False,'per_leg':details,'original8_each_leg_preserved_as_exact_subset':True,'new_failure_count_each_leg':1,'original_mypy6_image_locks_baseline_ledger115skip_exact':True,'source980_SAME2_inventory981_HEAD_origin_clean_before_after_v2_and_rehashed_now':True,'source_finding':{'path':'src/trader_domain/funding_history.py','sha256':sha(source),'function':'_instrument','line':26,'expression':ast.unparse(condition.test),'architecture_rule_source_sha256':sha(ROOT/'tests/architecture/test_venue_static.py'),'architecture_location':'GUARDED_BRANCHES14 omits funding_history._instrument; scan_branches reports unlisted site before its guard check. Codec already rejects foreign/non-CM values; this audit does not relabel that exact type/CM predicate as an absent financial guard or claim any live authority.','full_E_fingerprint_each_leg':expected_fp},'clarification':'v2 equality-style original8 fields are false because its GREEN expectation compares the entire9-row set to8. This addendum proves all8 original identities/kinds/fingerprints preserved exactly PLUS only the single VEN-1. It does not alter v2/raw/ledger or grant acceptance.','review_operations':'Stdlib source AST and terminal artifact reads/hashes; no product import, test/collect/container/rerun or source/HF/SAME2/Git/sync write.','whole_or_full_R11_acceptance':False,'auditor_sha256':sha(Path(__file__))}
target=BASE/'combined-whole-RED-independent-completed-peer-r11-v3.json'
assert not target.exists()
target.write_bytes((json.dumps(out,indent=2)+'\n').encode())
print(json.dumps({'path':str(target),'sha256':sha(target),'status':out['status'],'acceptance_eligible':False}))
