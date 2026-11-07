from pathlib import Path
import hashlib
import json

q = Path(__file__).parent
r = json.loads((q / 'r27/g/RESULT.json').read_text(encoding='utf-8'))
assert r['outcomes'] == {'passed': 27} and r['qualified_bounded_observation']
assert r['checks']['source'] == [] and r['checks']['own_containers'] == ''
assert not r['check_errors']
summary = Path(r['summary_path'])
s = json.loads(summary.read_text(encoding='utf-8'))
report = s['steps']['pytest-A']['report']
assert report['skips'] == {} and report['deselected'] == 0
out = {
    'executed_source': r['source_head'],
    'product_source_exact': 'e9f35fccaa765799b879531e8808a8777031759f',
    'outcomes': r['outcomes'],
    'platform': s['machine'],
    'python': s['python'],
    'raw_sha256': r['log_sha256'],
    'summary_sha256': hashlib.sha256(summary.read_bytes()).hexdigest(),
    'all_source_archive_image_caller_index_physical_held': True,
    'own_containers_retired': True,
    'original9_not_replayed': True,
    'original9PASS27FAIL_preserved': True,
    'not_a_fresh36_result': True,
    'native_factory_or_PAPER_writer_accepted': False,
    'phase_accepted': False,
}
(q / 'fixture-paper-v2/ACTUAL_FAILED27_REMEDY_QUALIFICATION.json').write_text(
    json.dumps(out, indent=2) + '\n', encoding='utf-8')
p = Path('docs/HANDOFF.md')
text = p.read_text(encoding='utf-8')
old = 'Next: freeze and run only the failed27; no original9 replay or per-handler product changes in this fixture remedy.'
new = ('Only failed27 now pass strictly in 4.72 seconds on eb888dc3f, rawf0d16db4, '
       'full2478 ZIP2dcbf1ec. No skips, deselections or failures; all source, index, '
       'physical, archive, caller and image guards held, owned container retired. '
       'Original9 passes and original9PASS27FAIL are retained, not a fresh36 result. '
       'Evidence: .cache/hist227/guard-group/fixture-paper-v2/ACTUAL_FAILED27_REMEDY_QUALIFICATION.json. '
       'Next: Root integrated source/result review and the separately recorded '
       'per-handler owner-check concern. No product changes were mixed into this fixture remedy; '
       'actual native factory, PAPER writer, ARM, full gates and phase acceptance remain open.')
assert text.count(old) == 3
p.write_bytes(text.replace(old, new).encode('utf-8'))
print(out['summary_sha256'])
