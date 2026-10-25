import hashlib
import json
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
wt=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
b=root/'.cache/continuation-20261024/linux-runtime-reconciliation/l6-ledger-retirement-proposal'
b.mkdir(parents=True,exist_ok=True)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
ledger=wt/'scripts/linux_ledger.json'
tests=wt/'tests/unit/scaffold/test_linux_gate.py'
gate=wt/'scripts/linux_gate.py'
data=json.loads(ledger.read_text(encoding='utf-8'))
collect_modules=['tests/unit/ctl/test_entry.py','tests/unit/ctl/test_key_model_wiring.py','tests/unit/ctl/test_market_entry.py']
l6pytest=[r for r in data['pytest'] if r['owner']=='L6']
l6mypy=[r for r in data['mypy'] if r['owner']=='L6']
assert len(l6pytest)==14 and len(l6mypy)==2
assert {r['id'] for r in l6pytest if r['kind']=='collect'}==set(collect_modules)
assert all({r['leg'] for r in l6pytest if r['id']==name}=={'A','B'} for name in collect_modules)
remaining={k:([r for r in data[k] if r['owner']!='L6'] if k in ('pytest','mypy') else data[k]) for k in ('pytest','mypy','skips')}
assert len(remaining['pytest'])==2 and len(remaining['mypy'])==2 and len(remaining['skips'])==2
# Exact historical data for planted generic policy tests, never a live operational exception.
fixture={'format':data['format'],'pytest':[next(r for r in data['pytest'] if r['owner']==owner and r['leg']=='A') for owner in ('L6','L7')],'mypy':data['mypy'],'skips':data['skips'],'changes':[]}
assert fixture['pytest'][0]['owner']=='L6' and fixture['pytest'][1]['owner']=='L7'
assert len(fixture['mypy'])==4 and fixture['mypy'][3]['count']==3
text=tests.read_text(encoding='utf-8')
assert text.count('_repository_document()')==5
assert 'document["mypy"][3]["count"] -= 1' in text
receipt={
 'status':'SOURCE_ONLY_TWO_PATH_L6_LEDGER_RETIREMENT_PROPOSAL_PROOF_PENDING',
 'authority':{'inventory_path':str(root/'.cache/continuation-20261024/linux-runtime-reconciliation/l7-remaining-inventory/proposal.json'),'inventory_sha256':'45ec4768328f932d060e00390c01f4ffffc1db8a2fce52619e2a83bd55c0b92f','requested_scope':'ROOT confirmed exact2 paths after concrete generic-fixture dependency; no implementation/source release inferred.'},
 'exact_claim_paths':[{'path':'scripts/linux_ledger.json','preimage_sha256':sha(ledger)},{'path':'tests/unit/scaffold/test_linux_gate.py','preimage_sha256':sha(tests)}],
 'unchanged_gate':{'path':'scripts/linux_gate.py','sha256':sha(gate),'baseline_digest':'41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb','preserve':'Do not change LEDGER_BASELINE, load/parse/compare, owner/fingerprint/count/ceiling equality, resource/timeouts/report validation or PASSED_FLOOR. This is L6 retirement; L7 strict deletion remains later.'},
 'old_collection_rows_to_retire_only_after_proof':[r for r in l6pytest if r['kind']=='collect'],
 'minimal_collection_proof':{
  'modules':collect_modules,'legs':['A','B'],
  'commands_template':[
    ['C:/Python314/python.exe','-I','<FRESH_IMMUTABLE_ARCHIVE>/source/scripts/linux_gate.py','pytest','--leg',leg,'--label','L6-COLLECT-'+leg,'--','--collect-only',*collect_modules] for leg in ('A','B')
  ],
  'cwd':'<FRESH_IMMUTABLE_ARCHIVE>/source',
  'actual_api':'scripts/linux_gate.py argparse pytest accepts --leg A/B and remainder after --; --collect-only is ordinary native pytest. No gate source/limit/profile changes. Existing run_pinned_linux.py hardcodes B and verifies every rest item as an existing path, so it cannot accept --collect-only unchanged; do not pretend that helper already supports this mode.',
  'proof_required':['Fresh final source/head/manifest ZIP and before/after all-file pins','Unchanged official runner image/resources/native Python3.14/locked dependencies','A UTF8=0 LC_ALL=C and B UTF8=1 LANG=C.UTF-8 TZ=UTC from existing LEGS','Actual native process exit0 for BOTH; no ERROR collecting, import/setup exception, or exit5 empty collection','Nonempty collected named-node list for EACH exact module; A/B node inventories equal','Raw stdout/stderr and actual collection count preserved; collected nodes are NOT functional PASS credit','No real credential/master descriptor, accounts, network override or production monkeypatch; collection only'],
  'no_replay':'No 133 prior successes, no new145/167 baseline, no ordinary test bodies. It proves disappearance of exactly three old import/collection causes in both profiles.'
 },
 'four_command_obligations':[
  {'node':'tests/unit/vault/test_commands.py::test_main_runs_a_command_with_the_pieces_it_composes','proof':'Actual CLI source8fc run was failed from invalid FileKeys fixture; V4 source peer3b212 retains all original assertions with valid typed KEY_MISSING. Required new native13 GREEN before retire; no source-only donation.'},
  {'node':'tests/unit/vault/test_commands.py::test_main_without_a_terminal_stores_nothing','proof':'V4 strengthens the previously false-cause pass with3 console-boundary assertions; new native13 must show actual interactive refusal, not composition failure, before retire.'},
  {'node':'tests/unit/vault/test_commands.py::test_python_dash_m_refuses_a_secret_from_a_pipe_and_stores_nothing','proof':'Included in original actual CLI native selected module with133 valid passes/12 known failed nodes; this node is not among failures. Bind its existing exact selected-node/inventory evidence and root impact qualification to final source; do not rerun an already valid ordinary command case gratuitously. If named execution cannot actually be proven from retained runner artifacts, mark exact evidence gap, not guessed PASS.'},
  {'node':'tests/unit/vault/test_commands.py::test_python_dash_m_without_arguments_prints_usage_and_exits_2','proof':'Same bounded retained-native133 proof/explicit node selection and final-source impact qualification requirement as pipe case; no invented assertion completion or repeated successful cohort.'}
 ],
 'old_command_rows_both_legs':[r for r in l6pytest if r['kind']=='failed'],
 'console_mypy_rows_to_retire':l6mypy,
 'console_mypy_evidence':{'ROOT_reported_coherent39_raw_sha256':'26212304b9226d9d0e96f436805fbb7072a27a5d455024846cff6a1c18d07958','observed':'ROOT reports only vault_crypto local assignment diagnostic, so old console msvcrt/unreachable diagnostics are absent. Annotation-only V3 source2e2bc is separate, no native167 replay.','before_removal':'ROOT binds actual selected-target list including console.py and final actualWT mypy result; this author performs no mypy or claimed new check.'},
 'test_fixture_dependency_and_smallest_fix':{
  'cause':'Planted policy tests consume live _repository_document(), assume first pytest ownerL6 and mypy[3] exists. L6 retirement leaves firstownerL7/only2mypy rows: owner-later mutation becomes no-op, expected earlier-owner message changes, shrinking indexes out of range.',
  'proposal':'Keep existing _repository_document helper name/call sites to preserve every test/assertion AST; replace only its body with a newly documented explicit historical L6/L7 policy fixture (fresh dict/list values or JSON-decoded immutable literal). The data below is frozen from the existing accepted baseline, not read from the shrinking live ledger or derived dynamically from current rows. Every generic planted mutation and all assertions remain unchanged. Actual repository well-formed/owner tests already call load_ledger(LEDGER_PATH) and read the live file directly, so retain those real checks unchanged.',
  'literal_historical_fixture':fixture,
  'expected_semantics':'First pytest row genuinelyL6, secondL7; four original mypy shapes keep index3 count3; original skip113/2; baseline recognises all exact IDs/fingerprints/counts. Initial _baseline_verdict=[] and all planted grow/owner/fingerprint/ceiling assertions still exercise their original invariants.',
  'exact_changed_existing_definition':'_repository_document only; adding its provenance docstring/frozen literal is allowed within test path. Do not modify _baseline_verdict, mutation helpers, generic compare, BASELINE_SHA256, test assertion conditions, or live-ledger validation.',
  'affected_later_native_selectors':['tests/unit/scaffold/test_linux_gate.py::test_the_repository_ledger_is_well_formed_and_every_entry_has_an_owner','tests/unit/scaffold/test_linux_gate.py::test_the_baseline_is_pinned','tests/unit/scaffold/test_linux_gate.py::test_a_ledger_that_grows_past_the_baseline_is_a_problem','tests/unit/scaffold/test_linux_gate.py::test_an_owner_move_or_a_fingerprint_refresh_recorded_in_changes_is_allowed','tests/unit/scaffold/test_linux_gate.py::test_shrinking_needs_no_record'],
  'not_executed_here':True
 },
 'ledger_edit_after_all_conditions':{'remove_exact_L6_pytest_rows':14,'remove_exact_L6_mypy_rows':2,'append_changes':'One precise L6 line naming retired nodes/console rows and actual native collectionA/B, native13/retained command and mypy evidence. No new owner/fingerprint/ceiling or stale row retention.','retain_BYTE_VALUES':remaining,'result_counts':{'pytest_rows':2,'distinct_pytest_nodes':1,'mypy_rows':2,'mypy_diagnostics':4,'skip_rows':2,'skip_ceiling_per_leg':115},'retained_meaning':'Only old L7 IMP-3 windows.py failure (A+B), test_windows_real unreachable/unused-ignore counts1+3, and two old Windows skip rows. This is still transitional L6, not strict L7/phase completion.'},
 'actions':{'product_imports_native_tests_mypy':0,'tracked_source_ledger_Git_docs_edits':0},
 'next':'ROOT publishes/syncs exact2-path claim, binds actual pending proof, author source-only fixture+ledger candidate under release; no actual prune before required collection/native13/mypy evidence. Then checkpoint and meaningful generic-policy affected native selectors, finally authoritative L6 whole gate with remaining exactL7 debt. Do not widen any surviving failure.'
}
p=b/'proposal.json'
p.write_text(json.dumps(receipt,indent=2,ensure_ascii=True)+'\n',encoding='utf-8')
print(json.dumps({'path':str(p),'sha256':sha(p),'claim_paths':2,'collection_modules':collect_modules,'conditional_retirement_pytest':14,'conditional_retirement_mypy':2},indent=2))
