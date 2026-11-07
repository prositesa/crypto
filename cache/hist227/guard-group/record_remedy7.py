from pathlib import Path
import hashlib
import json

q = Path(__file__).parent
r = json.loads((q / 'r7/g/RESULT.json').read_text(encoding='utf-8'))
assert r['qualified_bounded_observation'] and r['outcomes'] == {'passed': 7}
assert r['checks']['source'] == [] and r['checks']['own_containers'] == ''
assert not r['check_errors']
summary = Path(r['summary_path'])
s = json.loads(summary.read_text(encoding='utf-8'))
report = s['steps']['pytest-A']['report']
assert report['skips'] == {} and report['deselected'] == 0 and not report['failures']
out = {
    'executed_source': r['source_head'], 'outcomes': r['outcomes'],
    'platform': s['machine'], 'python': s['python'],
    'raw_path': str(q / 'r7/g/run.log'), 'raw_sha256': r['log_sha256'],
    'summary_path': str(summary),
    'summary_sha256': hashlib.sha256(summary.read_bytes()).hexdigest(),
    'full_git_files': s['steps']['snapshot']['files'],
    'source_zip_sha256': hashlib.sha256((q / 'r7/current.zip').read_bytes()).hexdigest(),
    'all_source_archive_image_caller_index_physical_held': True,
    'own_containers_retired': True,
    'scope': 'New R1/R2 actual Task/barrier2 plus genuinely affected overlap/cancel5.',
    'original9_and_fixture_only27_retained_without_blanket_replay': True,
    'fresh36_or_phase_or_native_factory_or_PAPER_custody_accepted': False,
}
(q / 'remedy-v3/ACTUAL_REMEDY7_QUALIFICATION.json').write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
p = Path('docs/HANDOFF.md')
text = p.read_text(encoding='utf-8')
old = 'Next: freeze this successor and qualify only the two new controls plus genuinely affected overlap/cancel cases, then close the same integrated review.'
new = ('Successor ecfc2912c now has strict7 PASS: new2 plus affected overlap/cancel5. '
       'Raw ' + r['log_sha256'][:12] + '; full2478 ZIP526d2040. No skips, deselections or failures. '
       'Source, index, all physical files, archive, caller and image held; owned container retired. '
       'Evidence: .cache/hist227/guard-group/remedy-v3/ACTUAL_REMEDY7_QUALIFICATION.json. '
       'Next: finish the same Root integrated R1/R2 delta disposition and hand the concrete ABI/source to the actual native publisher and aggregate owners. '
       'This is not a new whole36 result or native factory/PAPER acceptance.')
assert text.count(old) == 3
p.write_text(text.replace(old, new), encoding='utf-8', newline='\n')
print(json.dumps(out, indent=2))
