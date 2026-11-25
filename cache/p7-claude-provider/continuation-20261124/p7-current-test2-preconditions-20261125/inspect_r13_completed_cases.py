import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
base = root / '.cache/p7-claude-provider/continuation-20261124'
packet = base / 'b6-journal-own-seal-adoption-r13-01a20b62'
head = 'bb06d5baadbdecaa69e264a61f4fdb14db1869fb'
mutant_head = '0a38c2e84a6cb9d9fc137fe3dbd400a65c085482'
test = 'tests/unit/brain/test_journal_own_seal_cost_r13.py'
sha = lambda data: hashlib.sha256(data).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *args: subprocess.check_output(['git', *args], cwd=root)
out = Path(__file__).resolve().parent / 'R13_COMPLETED_CASES_PARENT_INSPECTION.json'
assert not out.exists()
after = load(packet / 'DIAG-P7-JOURNAL-REUSE-BB06D5B-B-20261125/result.json')
mutant = load(packet / 'mutant/DIAG-P7-JOURNAL-REPARSE-0A38C2E-B-20261125/result.json')
a = load(root / '.cache/integration/qualifications/QUAL-P7-JOURNAL-BB06D5B-A-20261125/result.json')
archives = {}
for name, result, expected_head, leg, expected_exit in (
    ('AFTER', after, head, 'B', 0),
    ('MUTANT', mutant, mutant_head, 'B', 1),
    ('requiredA', a, head, 'A', 0),
):
    assert result['head'] == expected_head and result['exit'] == expected_exit
    assert result['worktree_removed'] and not Path(result['frozen']).exists()
    receipt = load(Path(result['receipt']))
    assert receipt['state'] == 'TERMINAL' and receipt['exit'] == expected_exit
    assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    for moment in ('before', 'after'):
        assert receipt[moment]['head'] == expected_head
        assert receipt[moment]['detached'] and receipt[moment]['status_porcelain'] == []
    assert receipt['before']['tracked_index_sha256'] == receipt['after']['tracked_index_sha256']
    path = Path(result['archive'])
    assert sha(path.read_bytes()) == result['archive_sha256']
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        assert len(names) == len(set(names)) and z.testzip() is None
        summaries = [n for n in names if n.endswith('/summary.json')]
        assert len(summaries) == 1
        summary = json.loads(z.read(summaries[0]))
        assert summary['head'] == expected_head
        report = summary['steps'][f'pytest-{leg}']['report']
        assert report['skips'] == {} and report['deselected'] == 0
        if name == 'MUTANT':
            assert report['outcomes'] == {'failed': 1, 'passed': 1}
            assert len(report['failures']) == 1
            logs = [n for n in names if n.endswith('/pytest-B.log')]
            assert len(logs) == 1 and b'assert 3 == 1' in z.read(logs[0])
        else:
            assert report['outcomes'] == {'passed': 2} and report['failures'] == []
        archives[name] = {'sha256': sha(path.read_bytes()), 'unique_CRC_members': len(names), 'outcomes': report['outcomes']}
assert archives['AFTER']['sha256'] == '0c0ca92f7f01478b97638831517b01d3277d349df6731059be40184a9d68e9c5'
assert archives['MUTANT']['sha256'] == 'fc7fe6d97eb01d7c07c4191b95c90ffa672b7704a9431b2d4cdd20e47aa62fec'
assert archives['requiredA']['sha256'] == 'ab151cd7585d644d1fc5711d1427b1175aeb0e75366f7ac931085f2a127a0851'
assert a['pregate_exit'] == 0 and a['required'] == [test] and a['status'] == 'GREEN'
assert after['workflow_pins_before'] == after['workflow_pins_after'] == mutant['workflow_pins_before'] == mutant['workflow_pins_after']
assert after['selectors'] == mutant['selectors'] == [test]
assert set(git('diff', '--name-only', head, mutant_head).decode().splitlines()) == {'src/trader/agent/brain/journal.py', 'docs/HANDOFF.md'}
assert git('show', f'{head}:{test}') == git('show', f'{mutant_head}:{test}')
image_after = load(packet / 'AFTER_LIVE_IMAGE_READ.json')['live_image_rows']
image_mutant = load(packet / 'MUTANT_LIVE_IMAGE_READ.json')['live_image_rows']
assert len(image_after) == len(image_mutant) == 1
assert image_after[0]['exit'] == image_mutant[0]['exit'] == 0
assert image_after[0]['image_metadata'] == image_mutant[0]['image_metadata']
assert 'sha256:8115a2d27ad5d3fed6c9a045a9c211ca300af0f0626e59289692a39449a03cce' in image_after[0]['image_metadata']
review_path = packet / 'independent-source-review.json'
assert sha(review_path.read_bytes()) == 'd128d0bf986941529546e552175d86e443a6c9ef14f5d4e18e2a5de251622c6e'
review = load(review_path)
assert review['reviewer'] == '/root/p6_integrated_review'
assert review['actual']['head'] == head and review['findings'] == []
assert review['actual_source_closed0_in_stated_scope']
for row in review['held_support_inputs']:
    assert sha(git('show', f"{head}:{row['path']}")) == row['sha256']
for key in ('source_guard', 'source_context', 'normal_strict_mypy', 'ruff_format', 'bounded_pregate'):
    row = review['existing_evidence'][key]
    data = Path(row['path']).read_bytes()
    assert sha(data) == row['sha256'] and len(data) == row['bytes']
erratum_path = packet / 'AFTER_METADATA_ERRATUM.json'
erratum = load(erratum_path)
assert erratum['effective_descriptive_value_for_AFTER'] is False
originals = erratum['unchanged_originals']
for path_key, hash_key in (('result_path', 'result_sha256'), ('workflow_source_path', 'workflow_source_sha256'), ('official_receipt_path', 'official_receipt_sha256'), ('official_archive', 'official_archive_sha256')):
    assert sha(Path(originals[path_key]).read_bytes()) == originals[hash_key]
hyg = base / 'b6-r13-qualifying-hyg-intersection-20261125'
raw = (hyg / 'MANIFEST.json').read_bytes()
assert sha(raw) == '82a519b17d51fc379fc4e7c159c80fc7739ae924fec97ad3084b7e9d1c73622e'
manifest = json.loads(raw)
bundles = [p for p in hyg.glob('*.zip') if sha(p.read_bytes()) == '5b920431c4b27655b0b0ec9b2ca4eaa92fb5b16f30595beb1c3bcd43426b5860']
assert len(bundles) == 1
with zipfile.ZipFile(bundles[0]) as z:
    assert len(z.namelist()) == len(set(z.namelist())) == 5 and z.testzip() is None
    assert z.read('MANIFEST.json') == raw
    for path, row in manifest['files'].items():
        data = (hyg / path).read_bytes()
        assert sha(data) == row['sha256'] and len(data) == row['bytes'] and z.read(path) == data
result = {
    'format': 'p7.r13.completed-cases.parent-inspection.v1',
    'head': head, 'mutant_head': mutant_head, 'archives': archives,
    'same_image_AFTERMUTANT': image_after[0]['image_metadata'],
    'only_one_assignment_mutated_test_and_other_source_held': True,
    'mutant_only_cost_assertion3vs1_after_durable_recovery': True,
    'same_source_review_sha256': sha(review_path.read_bytes()),
    'review_closed0_for_source2_only': True,
    'erratum_sha256': sha(erratum_path.read_bytes()),
    'raw_originals_held': True, 'literal_required_A': [test],
    'known_HYG8_intersection_manifest_sha256': sha(raw),
    'B31_remains_UNRUN_known_affected_HYG8': True,
    'gain_or_whole_qualification_or_native_or_phase_granted': False,
}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes()), 'archives': archives, 'same_review_closed0': True}))
