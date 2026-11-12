from pathlib import Path
import ast
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO')
S=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/startup-selection-20261112/startup-readiness-observer-20261112'
S=Path('\\\\?\\'+str(S))
p=R/'_wf/codex-01a187fc/run_startup_observer_bounded_diagnostic_20261112.py'
n=R/'_wf/codex-01a187fc/run_startup_failed2_bounded_diagnostic_20261112.py'
raw=p.read_text(encoding='utf-8')
replacements=[
    (r"\[(schedule)\]",r"\[(missing_risk)\]"),
    ("assert name == 'tests/unit/risk/test_market_source_quality_copy.py'", "assert name == 'tests/unit/service/test_native_paper_operating_recovery.py'"),
    ("assert parameter.group(1) == 'test_actual_owned_fresh_annotations_match_full_hints_and_avoid_repeated_resolution'", "assert parameter.group(1) == 'test_startup_selector_rejects_incomplete_census_and_post_selection_race_without_fallback'"),
    ("args[0].value == 'row'", "args[0].value == 'damage'"),
    ("assert ast.literal_eval(args[1]) == ['instrument', 'schedule']", "assert ast.literal_eval(args[1]) == ['missing_risk', 'root_race']"),
    ("{'parameter': 'row', 'literal_values': ['instrument', 'schedule'], 'selected_id': selected_parameter}", "{'parameter': 'damage', 'literal_values': ['missing_risk', 'root_race'], 'selected_id': selected_parameter}")
]
candidate=raw
for before,after in replacements:
    assert candidate.count(before)==1,before
    candidate=candidate.replace(before,after,1)
inverse=candidate
for before,after in reversed(replacements):
    inverse=inverse.replace(after,before,1)
assert inverse==raw
compile(candidate,str(n),'exec')
assert not n.exists()
n.write_text(candidate,encoding='utf-8',newline='\n')
path='tests/unit/service/test_native_paper_operating_recovery.py'
w=R/'.claude/worktrees/p5-startup-readiness-observer'
tree=ast.parse((w/path).read_text(encoding='utf-8'))
selectors=[path+'::test_startup_selector_rejects_incomplete_census_and_post_selection_race_without_fallback[missing_risk]',path+'::test_cancelled_startup_selector_retains_writer_until_original_quiescence']
for value in selectors:
    name=value.split('::')[1].split('[')[0]
    nodes=[x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name==name]
    assert len(nodes)==1
node=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name==selectors[0].split('::')[1].split('[')[0])
assert len(node.decorator_list)==1
call=node.decorator_list[0]
assert isinstance(call,ast.Call) and not call.keywords
assert [ast.literal_eval(arg) for arg in call.args]==['damage',['missing_risk','root_race']]
out=S/'ROOT_FAILED2_SELECTORS.json'
assert not out.exists()
out.write_text(json.dumps(selectors,indent=2)+'\n',encoding='utf-8',newline='\n')
proof=S/'ROOT_FAILED2_DISPATCHER_PROOF.json'
assert not proof.exists()
proof.write_text(json.dumps({'status':'SOURCE_PREPARATION_ONLY_RUNTIME_UNRUN','original_helper_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'helper_sha256':hashlib.sha256(n.read_bytes()).hexdigest(),'whole_text_inverse':True,'literal_parameter_AST_exact':True,'selectors':selectors,'preserved_passes':['actual pristine INITIAL','root_race'],'not_released':'Wait actual currentPG and first new4 diagnostic terminal before failed2 runtime.'},indent=2)+'\n',encoding='utf-8',newline='\n')
print('PREPARED_FAILED2_ONLY',hashlib.sha256(proof.read_bytes()).hexdigest())
