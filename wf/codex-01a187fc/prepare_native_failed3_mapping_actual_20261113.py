from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-remaining235-v1/failed3-mapping-actual-v1'
C = B / 'root-remaining235-v1/failed3-mapping-repair-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
s = json.loads((B / 'root-remaining235-v1/failed3-mapping-preservation-v1/RESULT.json').read_text(encoding='utf-8'))
q = json.loads((C / 'CHECKPOINT.json').read_text(encoding='utf-8'))
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == s['head']
assert subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=W).decode().strip() == s['tree']
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
pins = json.loads((B / 'root-homes-pin-repair-v1/rpc-observation-source-commit-v1/RESULT.json').read_text(encoding='utf-8'))['source_pins']
for name, row in q['sources'].items():
    pins[name] = row['sha256']
pins['src/trader_safebox/data/MANIFEST.toml'] = s['MF']
assert len(pins) == 33
assert all(sha((W / name).read_bytes()) == pin for name, pin in pins.items())
selectors_raw = (C / 'SELECTORS.json').read_bytes()
assert sha(selectors_raw) == q['selectors_sha256']
catalogue = json.loads(selectors_raw)
assert type(catalogue) is list and all(type(row) is dict for row in catalogue)
selectors = q['failed_selectors']
assert len(selectors) == 2
selected = {row['selector']: row for row in catalogue if row['selector'] in selectors}
assert set(selected) == set(selectors)
cases = {}
for selector in selectors:
    name, fn = selector.split('::')
    t = ast.parse((W / name).read_text(encoding='utf-8'))
    ns = [n for n in t.body if isinstance(n, ast.FunctionDef) and n.name == fn]
    assert len(ns) == 1
    assert sha(ast.dump(ns[0], include_attributes=False).encode('utf-8')) == selected[selector]['function_AST_sha256']
    count = 1
    for dec in ns[0].decorator_list:
        assert isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize'
        names = ast.literal_eval(dec.args[0])
        assert 'request' not in [v.strip() for v in names.split(',')]
        vals = ast.literal_eval(dec.args[1])
        assert type(vals) in (list, tuple) and len(vals) == 2
        count *= len(vals)
    assert count == selected[selector]['literal_cases']
    cases[selector] = count
assert sorted(cases.values()) == [1, 2] and sum(cases.values()) == 3
mfproof = json.loads((B / 'root-remaining235-v1/failed3-mapping-preservation-v1/MANIFEST_PROOF.json').read_text(encoding='utf-8'))
assert mfproof['row_count'] == 321 and len(mfproof['all321physical']) == 321
assert all(sha((W / n).read_bytes()) == pin for n, pin in mfproof['all321physical'].items())
assert sha((B / 'integrated-review-v1/DELTA_NATIVE_FAILED3_MAPPING_REVIEW.json').read_bytes()) == s['Root_source_review']
assert sha((W / 'docs/spec/readme-answers.md').read_bytes()) == '2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9'
E.mkdir()
(E / 'SELECTORS.json').write_text(json.dumps(selectors, indent=2) + '\n', encoding='utf-8', newline='\n')
selection_sha = sha((E / 'SELECTORS.json').read_bytes())
(E / 'PREFLIGHT.json').write_text(json.dumps({'head': s['head'], 'tree': s['tree'], 'source_pins': pins, 'count': 2513, 'selected_cases': cases, 'total_cases': 3, 'selectors_sha256': selection_sha, 'source_catalogue_sha256': sha(selectors_raw), 'source_checkpoint': sha((C / 'CHECKPOINT.json').read_bytes()), 'Root_review': s['Root_source_review'], 'MF': s['MF'], 'all321physical': True, 'preserve_passing232': True, 'scope': 'ONLY_ACTUAL_FAILED3_DIAGNOSTIC_NOT_FORMAL_OR_PHASE_ACCEPTANCE'}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('FAILED3_PREFLIGHT', sha((E / 'PREFLIGHT.json').read_bytes()), selection_sha, cases)
