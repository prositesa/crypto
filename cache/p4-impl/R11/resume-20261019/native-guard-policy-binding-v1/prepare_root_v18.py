"""Preserve unexecuted v17 preparations and bind separate final-LF preparations."""
import ast
from pathlib import Path

here = Path(__file__).resolve().parent
old_sha = 'f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8'
new_sha = '4542605c6c5399f638c8f5d4dc8f15a47f9344a6dd24f45c8da039cee2299328'
for name in ['adopt_actual_seven_v17.py','run_actual211_v17.py','run_actual_statics_v17.py']:
    out = here/name.replace('v17','v18')
    assert not out.exists()
    body = (here/name).read_text().replace('v17','v18').replace(old_sha,new_sha)
    ast.parse(body)
    out.write_bytes(body.encode())
out = here/'review_cache_root_v18.py'
assert not out.exists()
body = (here/'review_cache_root_v17.py').read_text()
body = body.replace("bundle_path = here/'candidate-bundle-v17-pinned.json'","bundle_path = here/'candidate-bundle-v18-pinned.json'")
body = body.replace("assert sha(bundle_path) == '"+old_sha+"'","assert sha(bundle_path) == '"+new_sha+"'")
body = body.replace("else sha(bundle_path)","else '"+old_sha+"'")
body = body.replace("out = here/'cache-v17-root-completed-review-01a16039.json'","out = here/'cache-v18-root-completed-review-01a16039.json'")
insert = '''
lf_path = here/'candidate-v18-LF-only-full-AST-bytecode-proof-v1.json'
ruff_path = here/'statics-v18-final-five/receipt.json'
assert sha(lf_path) == '4dc5c5a07299cce6ee0d2c6335e2f248e325b1b916b939d6b60d1331313db870'
assert sha(ruff_path) == '71faa72b96365f3ddf182cfabf4258fb781f93400e6a14d526ba595dd2e5cf6a'
lf,ruff = json.loads(lf_path.read_text()),json.loads(ruff_path.read_text())
assert ruff['all_pass'] and len(ruff['checks']) == 10
assert lf['runtime211_and_causal1_executed_v17_only'] and not lf['v18_runtime_or_adoption_or_gate_acceptance']
old_bundle = json.loads((here/'candidate-bundle-v17-pinned.json').read_text())
for name,row in bundle['paths'].items():
    old = Path(old_bundle['paths'][name]['candidate']).read_bytes()
    new = Path(row['candidate']).read_bytes()
    assert old.replace(b'\\r\\n',b'\\n') == new
    assert compile(old,name,'exec',dont_inherit=True) == compile(new,name,'exec',dont_inherit=True)
for index,name in enumerate(lf['exact_changed_paths']):
    matched = [r for r in ruff['checks'] if r['file'] == name]
    assert len(matched) == 2 and all(r['exit'] == 0 for r in matched)
for index,row in enumerate(ruff['checks']):
    group = index//2
    for stream in ['stdout','stderr']:
        assert sha(ruff_path.parent/(str(group)+'-'+row['step']+'.'+stream)) == row[stream+'_sha256']
proof_pins.update({lf_path.name:sha(lf_path),'statics-v18-final-five/receipt.json':sha(ruff_path)})
'''
marker = "out = here/'cache-v18-root-completed-review-01a16039.json'"
assert body.count(marker) == 1
body = body.replace(marker,insert+'\n'+marker)
body = body.replace("'unique_successful_cases':211,'runs':runs,'proof_pins':proof_pins,", "'unique_successful_cases':211,'runs':runs,'proof_pins':proof_pins,\n    'runtime_versions':'Passing52 v14, passing159 and functional oldsource1 v17. No v18 pytest execution claimed; final18 only five CRLF-to-LF changes with full code-object/AST equality and final-byte Ruff10. Actual18 statics and211 full focus remain mandatory.',")
ast.parse(body)
out.write_bytes(body.encode())
print('Prepared actual18 helpers and root18 auditor; no actual adoption, tests or source edits')
