from pathlib import Path
import hashlib
import json

P = Path(__file__).parent
D = P / 'source-cut-v1'
B = P.parent.parent

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

def save(path, data):
    raw = (json.dumps(data, indent=2) + '\n').encode('utf-8')
    if path.exists():
        assert path.read_bytes() == raw
    else:
        path.write_bytes(raw)

claim = read(D / 'CLAIM.json')
cut = {name: claim[name] for name in ('head', 'tree', 'count')}
merge_path = B / 'safe-public-bootstrap-template-v1/task-ready-packet-v1/ROOT_GITHUB_MERGE_VERIFIED.json'
main_path = B / 'post203-canonical-doc-sync-v1/RESULT.json'
assert pin(merge_path)['sha256'] == 'b2ab394ecf7bd4bc8542b71a5434d41b95f0d50ca5d27177507ed1ec0cd8c905'
assert pin(main_path)['sha256'] == '76ffee997e677ffeb3f6f250e2fdc9846fdde51486d5d4652bba99de63b63ac3'
merge, main = read(merge_path), read(main_path)
assert merge['status'] == 'ACTUAL_GITHUB_MERGE_VERIFIED' and merge['PR'] == 203
assert merge['merge_commit'] == main['parent'] == 'ca17c2cd193bcecc2613697f897cb3c145985f14'
assert main['head'] == claim['default_origin_main'] == 'c1870cc3b6a8b1e290a5520550bd27fa74c1ea03'
assert main['status'] == 'MERGED203_AND_CANONICAL_ADOPTION_HF_MEMORY_RECORDED_MAIN_DOC_PUSH_VERIFIED'
merge_normalized = D / 'PR203_VERIFIED_DEPENDENCY.json'
save(merge_normalized, {'verified': True, 'merge_commit': merge['merge_commit'],
    'actual_merge': pin(merge_path), 'post_adoption_main': pin(main_path),
    'normalization_only': True, 'phase_acceptance': False})
queue_path = D / 'FORMAL_QUEUE_RELEASE.json'
save(queue_path, {'released': True, 'source': cut, 'native_targets': ['test2', 'test3'],
    'x86_max_parallel': 1, 'native_max_parallel': 1,
    'platform_chains': {'x86': ['x86A', 'x86B'], 'native': ['armA', 'armB']},
    'platform_chains_may_overlap': True, 'reserved_for_p5': 'test/172.31.0.3',
    'authority': 'Existing human ONE-FINAL-TRAIN decision in readme-answers.md and AGENTS.md; delegated Root-P5 queue release communicated through Root-P6 to current executor.',
    'release_terms': 'After INPUT_AFTER206 qualifies: x86 A then B in one original Docker slot; native A test2 then B test3 in one native slot. Independent platform chains may overlap. No second native-heavy job; keep test .3 for P5 observer. Main/origin c187, Rsrc and tools held.',
    'condition_after_qualification': pin(D / 'AFTER_INPUT_QUALIFICATION.json'),
    'not_new_human_authorization': True})
draft = {
    'source_claim': pin(D / 'CLAIM.json'), 'pr203_merge': pin(merge_normalized),
    'dependency_main': merge['merge_commit'],
    'default_pg_qualification': pin(D / 'DEFAULT_PG_QUALIFIED.json'),
    'original845_reader_qualification': pin(D / 'ORIGINAL845_READER_QUALIFIED.json'),
    'driver_review': pin(P / 'SOURCE_REVIEW.json'), 'queue_release': pin(queue_path),
    'driver_sha256': 'f4d6ff4d9ee27eb3b9390776d879a6a52f60e54971af977984ff41150876b209',
    'sequence_driver_sha256': '3e1ff32fb3f972f7ed141da242560920537f0be5fc1281bbcb24a946408ddc5b',
    'sequence_run_id': 'full7-v1',
    'origin_main': claim['default_origin_main'], 'default_merge_base': claim['default_merge_base'],
    'actual_affected_paths': read(D / 'DEFAULT_PG_QUALIFIED.json')['actual_affected_paths'],
    'metrics_sha256': '6cb78a9603d8106b547665a6ce9df2deaae293f038ae95bad3351df94b757008',
    'status': 'PREPARED_PENDING_SEQUENCE_SOURCE_REVIEW_PIN'}
save(D / 'FORMAL_RELEASE_DRAFT.json', draft)
print(json.dumps({'merge': pin(merge_normalized), 'queue': pin(queue_path), 'draft': pin(D / 'FORMAL_RELEASE_DRAFT.json')}))
