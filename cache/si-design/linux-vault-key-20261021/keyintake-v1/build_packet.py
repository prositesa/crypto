"""Bounded FIFO/registration proof; all predecessor cache snapshots remain immutable."""

import ast
import copy
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
parent=here.parent
source=here/'source'
full=json.loads((here/'runs/run0002/receipt.json').read_text())
tools=json.loads((here/'runs/run0004/receipt.json').read_text())
mutation=json.loads((here/'mutation-run0001/receipt.json').read_text())
targetA=json.loads((here/'targeted-A-run0001/receipt.json').read_text())
assert all(row['exit']==0 for row in tools['results'])
for row in full['results'][1:]:
    assert row['exit']==0 and row['proof']['cases']==553
assert mutation['exit']==targetA['exit']==0
assert mutation['proof']['rows'][0]['cases']==9
assert targetA['proof']['rows'][0]['cases']==9
assert all(row['failures']==1 and row['errors']==row['skips']==0 for row in mutation['proof']['rows'][1:])
pins={p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
      for p in sorted(source.rglob('*')) if p.is_file()}
for relative in pins:
    if relative.startswith('src/'):
        assert pins[relative]==full['source_before'][relative]
before=ast.parse((parent/'runs/run0004/source/src/trader_safebox/vault/vaultkey.py').read_bytes())
after=ast.parse((source/'src/trader_safebox/vault/vaultkey.py').read_bytes())
oldcls=next(n for n in before.body if isinstance(n,ast.ClassDef) and n.name=='VaultKey')
newcls=next(n for n in after.body if isinstance(n,ast.ClassDef) and n.name=='VaultKey')
oldmethods={n.name:n for n in oldcls.body if isinstance(n,ast.FunctionDef)}
newmethods={n.name:n for n in newcls.body if isinstance(n,ast.FunctionDef)}
assert set(newmethods)==set(oldmethods)|{'register_with'}
for name in oldmethods:
    if name!='render_text':assert ast.dump(oldmethods[name],include_attributes=False)==ast.dump(newmethods[name],include_attributes=False),name
oldreturn=next(n for n in ast.walk(oldmethods['render_text']) if isinstance(n,ast.Return))
helper=next(n for n in after.body if isinstance(n,ast.FunctionDef) and n.name=='_key_text')
assert ast.dump(oldreturn,include_attributes=False)==ast.dump(helper.body[0],include_attributes=False)
oldtests=ast.parse((parent/'runs/run0004/source/tests/safebox/vault/test_vault_key.py').read_bytes())
newtests=ast.parse((source/'tests/safebox/vault/test_vault_key.py').read_bytes())
oldf={n.name:n for n in oldtests.body if isinstance(n,ast.FunctionDef)}
newf={n.name:n for n in newtests.body if isinstance(n,ast.FunctionDef)}
oldboundary='test_foundation_imports_only_the_closed_stdlib_set_and_has_no_io'
newboundary='test_foundation_and_fifo_intake_keep_closed_imports_and_never_open_paths'
assert set(newf)==(set(oldf)-{oldboundary})|{newboundary}
for name in set(oldf)-{oldboundary}:
    assert ast.dump(oldf[name],include_attributes=False)==ast.dump(newf[name],include_attributes=False)
adapted=copy.deepcopy(oldf[oldboundary]);adapted.name=newboundary
expected=next(n.comparators[0] for n in ast.walk(adapted) if isinstance(n,ast.Compare)
              and isinstance(n.left,ast.Name) and n.left.id=='roots')
assert isinstance(expected,ast.Set)
expected.elts += [ast.Constant(value=n) for n in ['errno','os','stat','dataclasses','trader_safebox']]
assert ast.dump(adapted,include_attributes=False)==ast.dump(newf[newboundary],include_attributes=False)
changed={
 'test_already_closed_fd_and_negative_fd_give_key_missing',
 'test_cap_filling_or_overflow_payload_never_reads_more_than_one_kib',
 'test_a_valid_current_key_is_wiped_when_next_key_parse_fails',
}
prior={n.name:n for n in ast.parse((here/'runs/run0002/source/tests/safebox/vault/test_key_intake.py').read_bytes()).body if isinstance(n,ast.FunctionDef)}
latest={n.name:n for n in ast.parse((source/'tests/safebox/vault/test_key_intake.py').read_bytes()).body if isinstance(n,ast.FunctionDef)}
assert prior.keys()==latest.keys()
assert all(ast.dump(prior[n],include_attributes=False)==ast.dump(latest[n],include_attributes=False) for n in prior.keys()-changed)
initial=json.loads((here/'initial-combined-pins.json').read_text())
unchanged={n:d for n,d in initial.items() if n not in ['src/trader_safebox/vault/vaultkey.py','tests/safebox/vault/test_vault_key.py']}
assert all(pins[n]==d for n,d in unchanged.items())
adopt=['src/trader_safebox/vault/vaultkey.py','tests/safebox/vault/test_vault_key.py','tests/safebox/vault/test_key_intake.py']
raws=['runs/run0001/receipt.json','runs/run0001/statics.stdout.txt',
 'runs/run0002/receipt.json','runs/run0002/pytest-A.stdout.txt','runs/run0002/pytest-B.stdout.txt',
 'runs/run0003/receipt.json','runs/run0004/receipt.json','runs/run0004/statics.stdout.txt',
 'mutation-run0001/receipt.json','mutation-run0001/stdout.txt','mutation-run0001/plan.json',
 'targeted-A-run0001/receipt.json','targeted-A-run0001/stdout.txt']
report={
 'format':1,'status':'CACHE_FOCUSED_553_UNIQUE_EACH_A_B_FINAL_TOOLS_GREEN_NEW7_MUTANTS_KILLED_NOT_ADOPTED',
 'scope':'Documented KeyIntake/FIFO1KiB/alwaysclose/EBADF=>KEY_MISSING and VaultKey.register_with only',
 'no_tracked_docs_memory_MANIFEST_git_sync_router_account_mail_action':True,
 'frozen_predecessors':['key269d/test3484 and full original proof snapshots',
                      'secret-masker-v1 packet de8b92c6/root review1299f27f; own4 production+125 tests'],
 'current_candidate_pins':pins,'later_exact_three_path_extension':{n:pins[n] for n in adopt},
 'documented_behavior':[
  'FIFO only via fstat; physical total read at most1024 bytes; owned fd closed on success/refusal/OSError; EBADF=>literalKEY_MISSING; no environment/path fallback.',
  'Fixed ASCII current=<tvk1 or empty> LF next=<tvk1 or empty> LF. Whole cap-filling buffer is refused: valid fixed grammar is at most125bytes, so no valid1024byte frame is rejected. No invented extra byte probe or read deadline.',
  'Current/next problems are closed enum records without OS exception text, payload or key fragments. Any malformed field returns no partial keys; parsed current wiped explicitly on badnext.',
  'Mutable payload wiped after parse/refusal; returned keys remain caller-owned for future derivation. The inherited writer must complete and close the pipe; no deadline added, supervisor/runtime integration remains future work.',
  'register_with adds raw+complete tvk1 forms to own Masker before output; private helper preserves exact original serialization formula; public render_text is not used by registration.',
 ],
 'AST_proof':{'old_key_methods':'All source269d methods AST exact except render_text; register_with is the sole new key method.',
  'render_text':'Original return expression AST exact to new private helper return.',
  'old_key_tests':'Every old function/assertion exact except one non-frozen no-IO boundary control adapted only by name and five legitimate import roots; all original path/env/exec/eval/print bans remain, new os-access test restricts fstat/read/close.',
  'unchanged_secret_foundation_raw':unchanged},
 'focused_runtime':{'whole_run':'runs/run0002/receipt.json','whole_cases_each_leg':553,
  'final_source_raw_exact_to_whole_run':True,'finalstatics':'runs/run0004/receipt.json',
  'latest_test_change':'Three intake test functions strengthened: explicitKEY_MISSING wire literal; independent1024byte oracle; external key reference prevents destructor hiding a missing explicit wipe.',
  'latest_targeted_A':'targeted-A-run0001/receipt.json9PASS/0errors/skip',
  'latest_targeted_B':'mutation-run0001 BASELINE9PASS/0errors/skip',
  'unique_coverage':'Current553 per leg is the union of unchanged548 full-run cases plus5 strengthened cases covered in each final9. This is not a new all-at-once full553 current-test-byte epoch.',
  'image':full['image'],'python':'3.14.8','network':'none','HOME':'Default /home/tester',
  'root_repo_mount':False,'account_mounts':False,'raw_hash_semantics':'literal subprocess byte streams'},
 'new_mutations':{'receipt':'mutation-run0001/receipt.json','genuine_behavioral_kills':7,
  'baseline_cases':9,'each_mutant':'1 actual failed case,0collection errors/skips, isolated fresh imported mutant SHA',
  'covered':['FIFO type guard','owned fd close','documented1024cap','payload wipe','explicit partial-key wipe with retained reference','raw registration','complete tvk1 registration'],
  'old10key_mutants':'Preserved previous epoch only, not rerun or credited here.'},
 'preserved_failures':['run0001:552 A/B pass, staticsRED formatting/style only.',
  'run0002:553 A/B pass, mypyRED invalid explanatory suffix on type-ignore; corrected only the comment and preserved raw failure.',
  'run0003 toolsGREEN; later reviewer-strength controls justified finalrun0004 toolsGREEN plus targeted9 eachleg.'],
 'remaining':['Independent exact intake source/test/raw review before any claim/adoption.',
  'ARM64 focused proof for this combined intake extension remains pending; old key385 and Secret125 ARM64 proofs do not cover new FD code.',
  'No root wrapper/shim/TMP-SB-L6/frozen invariant edit, file vault/AEAD/rotation, signing, mail sender/queue/delivery or external heartbeat integration. No wholeSI3 acceptance.',
  'No new read timeout is invented. Trusted inherited writer close and existing supervisor startup bounds must be reconciled during actual runtime wiring.'],
 'evidence_raw_pins':{n:hashlib.sha256((here/n).read_bytes()).hexdigest() for n in raws},
}
output=here/'packet.json'
with output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2);f.write('\n')
print(json.dumps({'packet':str(output),'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
                  'extension_pins':report['later_exact_three_path_extension']},indent=2))
