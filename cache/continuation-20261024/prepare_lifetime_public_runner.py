from pathlib import Path
import hashlib
import difflib
import json

base = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
old = base / 'r12-public-smoke-integrated/runner.py'
expected = '139f4c93993a9f9884fdf9a3cc0d5c38c2bb164807777fee35be7c02dee1dd71'
assert hashlib.sha256(old.read_bytes()).hexdigest() == expected
out = base / 'r12-public-smoke-lifetime'
out.mkdir(exist_ok=True)
new = old.read_text(encoding='utf-8')
changes = [
    ('metric_point\': \'The product prints the native FUTURES pool own_in_window snapshot, not an independently instrumented cumulative counter.',
     'metric_point\': \'The product prints the native FUTURES pool lifetime_charged_weight after hub/resource teardown. The separately pinned source proof is mandatory.'),
    ("        'fresh_budget_source_proof': fresh_budget_source_proof(source),",
     "        'fresh_budget_source_proof': fresh_budget_source_proof(source),\n        'lifetime_metric_source_proof': lifetime_metric_source_proof(source),"),
    ("    assert fresh_budget_source_proof(source) == plan['fresh_budget_source_proof']",
     "    assert fresh_budget_source_proof(source) == plan['fresh_budget_source_proof']\n    assert lifetime_metric_source_proof(source) == plan['lifetime_metric_source_proof']"),
    ('    whole_supported = own is not None and fresh_under60',
     '    whole_supported = own is not None and plan[\'lifetime_metric_source_proof\'][\'post_teardown_lifetime_metric\']'),
    ("'printed_own_in_window': own", "'printed_lifetime_charged_weight': own"),
    ("'weight_scope': 'Actual product native rolling60s own_in_window; no injected counter, trace, fake fact, donated earlier number or raised limits.'",
     "'weight_scope': 'Actual product native lifetime_charged_weight: admitted weights minus once-only proved-never-sent refunds, sampled after hub/resource teardown. No injected counter, trace, donated number or quota changes.'"),
    ("'fresh_pool_source_proof': plan['fresh_budget_source_proof'],",
     "'fresh_pool_source_proof': plan['fresh_budget_source_proof'],\n        'lifetime_metric_source_proof': plan['lifetime_metric_source_proof'],"),
    ("'own_in_window': own", "'lifetime_charged_weight': own"),
    ("Printed own_in_window only. Whole-run support requires fresh native pool source proof and native command upper duration strictly below60s; otherwise whole-run weight UNKNOWN. Missing printed metric is never0.",
     "Native lifetime metric only after verified source proof and hub/resource teardown. Duration does not truncate the observation. Missing printed metric is UNKNOWN, never0."),
    ("Native printed FUTURES own_in_window is a rolling60s metric. Freshprocess/factory proof and native command rounded duration +conservative0.1s upper margin <60 are required for whole-run support. Otherwise whole-run/cumulative-under40 stays UNKNOWN. No metric means UNKNOWN, never0.",
     "Native printed FUTURES lifetime_charged_weight is sampled after hub/resource teardown, from a fresh pool. It records successful admissions minus once-only proved-never-sent refunds even beyond60s. Mandatory source and focused native evidence pins are bound separately. No metric means UNKNOWN, never0."),
]
for before, after in changes:
    assert new.count(before) == 1, before
    new = new.replace(before, after, 1)
marker = '\ndef container_spec(gate, source, label):\n'
extra = '''
def lifetime_metric_source_proof(source):
    proof_path = HERE / 'source-proof.json'
    proof = read(proof_path)
    assert proof['status'] == 'ROOT_BOUND_NATIVE_LIFETIME_METRIC_AFTER_TEARDOWN'
    assert proof['post_teardown_lifetime_metric'] is True
    for rel, digest in proof['source_file_pins'].items():
        assert pin(source / rel)['sha256'] == digest
    for entry in proof['native_focused_evidence']:
        path = Path(entry['path']).resolve()
        assert path.is_relative_to(ROOT / '.cache/continuation-20261024')
        assert pin(path)['sha256'] == entry['sha256']
    return {'proof': pin(proof_path), **proof}

'''
assert new.count(marker) == 1
new = new.replace(marker, '\n' + extra + marker, 1)
new = new.replace("'execution_requires_root_release_after_native13_peer_and_integrated_archive_pins': True", "'execution_requires_root_release_after_clock_and_lifetime_native_controls_and_integrated_archive_pins': True")
target = out / 'runner.py'
assert not target.exists()
target.write_text(new, encoding='utf-8', newline='\n')
compile(new, str(target), 'exec')
(out / 'runner-vs-integrated.patch').write_text(''.join(difflib.unified_diff(old.read_text(encoding='utf-8').splitlines(True), new.splitlines(True), fromfile='preserved-integrated/runner.py', tofile='lifetime/runner.py')), encoding='utf-8', newline='\n')
print(json.dumps({'runner_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'status': 'CACHE_ONLY_PREPARATION_NO_SOURCE_PROOF_NO_EXECUTION', 'original_preserved': hashlib.sha256(old.read_bytes()).hexdigest() == expected, 'native_runs': 0}), flush=True)
