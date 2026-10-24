"""Narrow root-reviewed 418/success repair; preserve every prior frozen receipt."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/phase5-continuation/E1-outcomes')
WT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e1-vocabulary')
prior = HERE/'final/source-ready.json'
prior_bytes = prior.read_bytes()
assert hashlib.sha256(prior_bytes).hexdigest() == '522d6427a39b38843dd9c0679838c01b0b7b9ccd52d1f0b3a247a84904cdceaa'
source = (HERE/'seal_source.py').read_text(encoding='utf-8')
derived = source.replace("HERE/'final/", "HERE/'final-v2/")
assert derived != source
assert "HERE/'final/" not in derived
compiled = compile(derived, str(HERE/'seal_source.py')+'[v2-output-only]', 'exec')
exec(compiled, {'__name__':'__main__'})
assert prior.read_bytes() == prior_bytes

original = json.loads(prior_bytes)
current_path = HERE/'final-v2/source-ready.json'
current = json.loads(current_path.read_text(encoding='utf-8'))
changed = [name for name in original['paths'] if original['paths'][name] != current['paths'][name]]
assert changed == ['src/trader_domain/outcomes.py','tests/unit/execution/test_write_outcome.py']

def defs(data):
    tree = ast.parse(data.decode('utf-8'))
    return {node.name:ast.dump(node,include_attributes=False) for node in tree.body if isinstance(node,(ast.FunctionDef,ast.ClassDef))}

patch = []
functions = {}
for name in changed:
    before = HERE/'final/source'/name
    after = HERE/'final-v2/source'/name
    before_bytes, after_bytes = before.read_bytes(),after.read_bytes()
    a,b=defs(before_bytes),defs(after_bytes)
    functions[name] = {'changed':[key for key in a if a[key]!=b[key]],
                       'added':[key for key in b if key not in a],
                       'old_unchanged':[key for key in a if a[key]==b[key]]}
    patch.extend(difflib.unified_diff(before_bytes.decode('utf-8').splitlines(keepends=True),
                                     after_bytes.decode('utf-8').splitlines(keepends=True),
                                     fromfile='a/'+name,tofile='b/'+name))
expected_changed = {'_write_unknown','_ack_shape_valid','_write_sent','_write_gate','_write_raw','classify_write_outcome'}
assert set(functions[changed[0]]['changed']) == expected_changed
assert set(functions[changed[0]]['added']) == {'_validated_write_status','_write_evidence_status'}
assert functions[changed[1]]['changed'] == ['test_native_sent_unparsed_or_unverified_status_never_grants_success']
(HERE/'final-v2/repair-only.patch').write_text(''.join(patch),encoding='utf-8')

evidence = {
    'status':'NARROW_REPAIR_SOURCE_FROZEN_STATIC_TWO_GREEN_NATIVE_ZERO',
    'prior_source_receipt':{'path':str(prior),'sha256':hashlib.sha256(prior_bytes).hexdigest()},
    'prior_static_six':{'path':str(HERE/'final/static-verification.json'),
                       'sha256':hashlib.sha256((HERE/'final/static-verification.json').read_bytes()).hexdigest()},
    'current_source_receipt':{'path':str(current_path),'sha256':hashlib.sha256(current_path.read_bytes()).hexdigest()},
    'changed_exact_paths':changed,'unchanged_other_four_byteexact':True,
    'function_delta':functions,
    'root_findings_closed_source_only':[
        'validated HTTP418 survives malformed JSON/code/msg and unverified REJECTED acknowledgement',
        'validated HTTP418 survives contradictory raw/gate evidence without gaining verdict trust',
        'only validated integer HTTP100..599 retained; malformed status never promoted to 418',
        'explicit success requires native bool True',
        'ack state or success with non-success native code remains INDETERMINATE even on 4XX',
    ],
    'static':{
        'tool_chunk_format_ruff':'89ff22','tool_chunk_mypy':'d448bc',
        'format_stdout':'2 files reformatted\nAll checks passed!\n',
        'mypy_stdout':'Success: no issues found in 2 source files\n',
        'ruff_exit':0,'mypy_exit':0,
        'exact_paths':changed,
        'mypy_flags':['--strict'],
        'other_four_static_reused_exact_from_prior_six':True,
    },
    'repair_patch':{'path':str(HERE/'final-v2/repair-only.patch'),
                    'sha256':hashlib.sha256((HERE/'final-v2/repair-only.patch').read_bytes()).hexdigest()},
    'old_read_definitions_tables_oracles_exact':True,
    'new_property_file_unchanged':'011c2e395537b71ba4dba9816510b91e5d2d4c47915173f516a3d3e02025e63d',
    'native_tests_executed':0,'no_Git_actions':True,
    'required_native':'ROOT checkpoint/coherent integration, then exact selection once with thorough; no default OP4 run',
}
out = HERE/'final-v2/repair-verification.json'
out.write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'repair_receipt':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),
                  'current_source_sha256':evidence['current_source_receipt']['sha256'],
                  'source_pins':current['paths']},indent=2))
