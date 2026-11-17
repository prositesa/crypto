from pathlib import Path
import hashlib
import json

D = Path(__file__).parent
C = D.parent
P = C.parent
def read(path):
    return json.loads(path.read_text(encoding='utf-8'))
def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
review_path = C / 'b-legs-root-review-v1/RESULT.json'
assert pin(review_path)['sha256'] == 'c425d4b0e98a5a3cd86df62cc9d2502903ec1695695d5ad04f41a5614d9a61fb'
claim = read(C / 'CLAIM.json')
raw_pg = read(C / 'DEFAULT_PG_RESULT.json')
assert raw_pg['source'] == {key: claim[key] for key in ('head', 'tree', 'count')}
assert raw_pg['exit'] == 0 and raw_pg['source_before_after_equal']
lines = (C / 'DEFAULT_PG.stdout').read_text(encoding='utf-8').splitlines()
affected = [json.loads(line.removeprefix('PREGATE-AFFECTED ')) for line in lines if line.startswith('PREGATE-AFFECTED ')]
assert len(affected) == 1 and len(affected[0]) == 7
result = {
    'status': 'FIXED_FIELDS_ONLY_NOT_EXECUTABLE_NO_A_REUSE_OR_AFTER_ADMISSION',
    'source_claim': pin(C / 'CLAIM.json'),
    'pr203_merge': pin(P / 'source-cut-v1/PR203_VERIFIED_DEPENDENCY.json'),
    'dependency_main': 'ca17c2cd193bcecc2613697f897cb3c145985f14',
    'driver_review': pin(P / 'SOURCE_REVIEW.json'),
    'driver_sha256': 'f4d6ff4d9ee27eb3b9390776d879a6a52f60e54971af977984ff41150876b209',
    'b_driver_sha256': '97ff1db3b4520e8aa49fe4c3427275c2c3571d3986529b1e1005af117327b21f',
    'b_driver_review': pin(review_path),
    'b_run_id': 'full7-b-v1',
    'origin_main': claim['default_origin_main'],
    'default_merge_base': claim['default_merge_base'],
    'actual_affected_paths': affected[0],
    'metrics_sha256': '6cb78a9603d8106b547665a6ce9df2deaae293f038ae95bad3351df94b757008',
    'missing_before_release': ['default_pg_qualification', 'original845_reader_qualification', 'a_reuse_admission', 'queue_release']
}
path = D / 'RELEASE_FIXED_DRAFT.json'
assert not path.exists()
path.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
print(json.dumps(pin(path)))
