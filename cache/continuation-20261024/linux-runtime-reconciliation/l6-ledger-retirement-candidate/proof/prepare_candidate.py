import ast
import copy
import difflib
import hashlib
import json
import pprint
import subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
wt=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base=root/'.cache/continuation-20261024/linux-runtime-reconciliation'
proposal=base/'l6-ledger-retirement-proposal/proposal.json'
assert hashlib.sha256(proposal.read_bytes()).hexdigest()=='cd389866918212ee0d0a33011e29af85b07b5e5eabe3116ff0ce05902cd5a9c7'
plan=json.loads(proposal.read_text(encoding='utf-8'))
b=base/'l6-ledger-retirement-candidate'
(b/'proof').mkdir(parents=True,exist_ok=True)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(n): return ast.dump(n,include_attributes=False)
paths=['scripts/linux_ledger.json','tests/unit/scaffold/test_linux_gate.py']
for row in plan['exact_claim_paths']:
    p=wt/row['path']
    assert sha(p)==row['preimage_sha256'],row['path']
    saved=b/'before'/row['path']; saved.parent.mkdir(parents=True,exist_ok=True)
    assert not saved.exists()
    saved.write_bytes(p.read_bytes())
    target=b/'source'/row['path']; target.parent.mkdir(parents=True,exist_ok=True)
    assert not target.exists()
    target.write_bytes(p.read_bytes())
ledger=b/'source/scripts/linux_ledger.json'
data=json.loads(ledger.read_text(encoding='utf-8'))
removed_pytest=[r for r in data['pytest'] if r['owner']=='L6']
removed_mypy=[r for r in data['mypy'] if r['owner']=='L6']
assert len(removed_pytest)==14 and len(removed_mypy)==2
original=copy.deepcopy(data)
data['pytest']=[r for r in data['pytest'] if r['owner']!='L6']
data['mypy']=[r for r in data['mypy'] if r['owner']!='L6']
assert len(data['pytest'])==2 and len(data['mypy'])==2
change=(
 'L6 (2026-10-25): retire only the fourteen L6 pytest rows (ctl test_entry.py, '
 'test_key_model_wiring.py and test_market_entry.py collection; vault test_commands.py '
 'test_main_runs_a_command_with_the_pieces_it_composes, test_main_without_a_terminal_stores_nothing, '
 'test_python_dash_m_refuses_a_secret_from_a_pipe_and_stores_nothing and '
 'test_python_dash_m_without_arguments_prints_usage_and_exits_2; each in A and B), plus the two '
 'console.py msvcrt/unreachable mypy rows. Native collection on74b has the same62 named nodes '
 'in A and B, inner pytest exits0 (outer collect-only wrapper exits1 solely for the unchanged '
 'functional passed-floor; no functional credit), raw28db05e6/e5e8db7d. All four command nodes '
 'pass in A rawe6c7b5e0; B reuses the exact selected singleton command passes from the initial '
 '133PASS run on8fc plus genuine CLI13 on74b rawb3bf5000, without repeating133. The real39-target '
 'mypy check raw26212304 has no console diagnostics (its isolated primitive-contract annotation '
 'diagnostic was corrected separately). The historical planted L6/L7 policy fixture is now '
 'explicit in test_linux_gate.py; the operational ledger no longer supplies those planted '
 'mutation cases. No L7 entry, fingerprint, owner, count, skip ceiling or frozen baseline changes.'
)
data['changes'].append(change)
ledger.write_text(json.dumps(data,indent=1,ensure_ascii=False)+'\n',encoding='utf-8')
logical='tests/unit/scaffold/test_linux_gate.py'
p=b/'source'/logical
s=p.read_text(encoding='utf-8')
a=ast.parse(s)
old=next(n for n in a.body if isinstance(n,ast.FunctionDef) and n.name=='_repository_document')
fixture=plan['test_fixture_dependency_and_smallest_fix']['literal_historical_fixture']
text=pprint.pformat(fixture,width=88,sort_dicts=False)
replacement='''def _repository_document() -> dict[str, Any]:
    """Fresh historical L6/L7 data for planted policy faults, never live exceptions.

    The helper name/call sites stay stable for the original assertion oracles.
    This explicit accepted-baseline subset keeps both historical owners, four
    mypy shapes and both skip ceilings after the operational ledger shrinks.
    The real repository is still checked directly by load_ledger(LEDGER_PATH)
    and test_the_repository_ledger_is_well_formed_and_every_entry_has_an_owner.
    """
    loaded: dict[str, Any] = '''+text.replace('\n','\n    ')+'\n    return loaded\n'
lines=s.splitlines(keepends=True)
lines[old.lineno-1:old.end_lineno]=[replacement]
p.write_text(''.join(lines),encoding='utf-8')
fmt=subprocess.run([str(root/'.venv/Scripts/ruff.exe'),'format','--stdin-filename',logical,'-'],input=p.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root,check=False)
(b/'proof/format-binary-stdin.log').write_bytes(fmt.stderr)
assert fmt.returncode==0
p.write_bytes(fmt.stdout)
checked=subprocess.run([str(root/'.venv/Scripts/ruff.exe'),'check','--stdin-filename',logical,'-'],input=p.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root,check=False)
(b/'proof/ruff-binary-stdin.log').write_bytes(checked.stdout+checked.stderr)
print((checked.stdout+checked.stderr).decode('utf-8'))
z=ast.parse(p.read_text(encoding='utf-8'))
new=next(n for n in z.body if isinstance(n,ast.FunctionDef) and n.name=='_repository_document')
normalized=copy.deepcopy(z)
index=next(i for i,n in enumerate(normalized.body) if isinstance(n,ast.FunctionDef) and n.name=='_repository_document')
normalized.body[index]=copy.deepcopy(old)
assert dump(a)==dump(normalized)
assert [dump(n) for n in ast.walk(a) if isinstance(n,ast.Assert)]==[dump(n) for n in ast.walk(z) if isinstance(n,ast.Assert)]
fixture_node=next(n for n in new.body if isinstance(n,ast.AnnAssign))
assert ast.literal_eval(fixture_node.value)==fixture
assert len(fixture['mypy'])==4 and fixture['pytest'][0]['owner']=='L6' and fixture['pytest'][1]['owner']=='L7'
assert data['pytest']==plan['ledger_edit_after_all_conditions']['retain_BYTE_VALUES']['pytest']
assert data['mypy']==plan['ledger_edit_after_all_conditions']['retain_BYTE_VALUES']['mypy']
assert data['skips']==original['skips']
for key in original:
    if key not in ('pytest','mypy','changes'): assert data[key]==original[key]
assert data['changes'][:-1]==original['changes']
patch=[]
files=[]
for name in paths:
    before=b/'before'/name; after=b/'source'/name
    files.append({'path':name,'before_sha256':sha(before),'sha256':sha(after),'bytes':after.stat().st_size})
    patch.extend(difflib.unified_diff(before.read_text(encoding='utf-8').splitlines(keepends=True),after.read_text(encoding='utf-8').splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
(b/'proof/changes.patch').write_text(''.join(patch),encoding='utf-8')
selection={'status':'PROPOSED_ONLY_NOT_EXECUTED','selectors':['tests/unit/scaffold/test_linux_gate.py::test_the_repository_ledger_is_well_formed_and_every_entry_has_an_owner','tests/unit/scaffold/test_linux_gate.py::test_a_ledger_that_grows_past_the_baseline_is_a_problem','tests/unit/scaffold/test_linux_gate.py::test_an_owner_move_or_a_fingerprint_refresh_recorded_in_changes_is_allowed','tests/unit/scaffold/test_linux_gate.py::test_shrinking_needs_no_record'],'source_expected_cases':11,'qualification':'Four affected functions, including original eight planted fault parameters. Actual native collection governs. All other test functions/assertions and baseline/gate bytes are exact; no whole scaffold replay is proposed.'}
(b/'proof/native-selection-proposed.json').write_text(json.dumps(selection,indent=2)+'\n',encoding='utf-8')
r={'status':'CACHE_TWO_PATH_CANDIDATE_STATIC_PENDING_IF_ANY_NONZERO_FINAL_ROOT_MYPY_GATE_REQUIRED','source_root':str(b/'source'),'files':files,'release':{'task':'3c80d8f28c0e00558c798eb3e501beeffe40774c','canonical':'07790dfba','sync':'9543 actual EXIT0 at25dd/up12/down0/conflicts0/wip2/backup4; router inventory unreachable kept explicit, no deploy.','source_preimages_rechecked':True},'retirement':{'removed_L6_pytest':14,'removed_L6_mypy':2,'retained_L7_pytest':2,'retained_L7_mypy':2,'retained_mypy_diagnostic_count':4,'retained_skip_rows':2,'retained_skip_ceiling':115,'all_retained_row_values_exact':True,'original_history_preserved':True},'test_delta':'Only _repository_document body/docstring changes to explicit historical accepted-baseline fixture. Every original test/function/call/assertion AST, all other helper AST, imports and baseline digest remain exact. No operational L6 row retained to manufacture planted tests. Real live-ledger validation remains unchanged.','unchanged_gate_sha256':sha(wt/'scripts/linux_gate.py'),'baseline_digest':'41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb','checks':{'format':fmt.returncode,'Ruff':checked.returncode,'AST_only_changed_helper':True,'all_assertions_AST_exact':True,'retained_JSON_values_exact':True,'mypy_native_pytest':0},'evidence_qualification':'Actual A/B collection and command A+B proof reported by ROOT; current candidate applies only after ROOT binds final coherent mypy GREEN. Collection outer wrapper RED/floor history and initial133PASS/12FAIL remain untouched; no new functional passes counted here.','patch_sha256':sha(b/'proof/changes.patch'),'native_selection_sha256':sha(b/'proof/native-selection-proposed.json'),'next':'If static nonzero, fix only the proven style diagnostics then freeze. ROOT independent peer/apply/checkpoint only after final actualWT mypy GREEN; run only11affected scaffold cases, preserve baseline/generic compare/resources/L7 debt.','actions':{'tracked_edits_Git_docs':0,'product_imports_mypy_native_tests':0}}
ready=b/'proof/source-ready-initial.json'
ready.write_text(json.dumps(r,indent=2,ensure_ascii=True)+'\n',encoding='utf-8')
print(json.dumps({'path':str(ready),'sha256':sha(ready),'Ruff':checked.returncode,'files':files},indent=2))
